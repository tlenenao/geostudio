# SPDX-License-Identifier: Apache-2.0
"""DEPS (v0.6-M, décision D13b) : incohérences de dépendances d'un item et leurs correctifs.

Le partage reste strict (aucune lecture transitive) ; ce module DIT ce qui manque et propose de le
corriger sous les droits de l'acteur. Aucun second graphe : `app.lineage.service.build_graph`.

Règles (spec 2026-12-07-v06-m-moteur-dependances-design.md § 4-7) :
- arête « de rendu » = consommateur de RENDER_CONSUMERS vers une dépendance de RENDERED ;
  pipelines, alertes et rapports s'exécutent sous leur propriétaire : aucun contrôle d'audience ;
- on ne descend qu'à travers des objets que l'acteur peut lire, à MAX_DEPTH au plus ;
- une référence vers un objet absent OU illisible est la même incohérence `unavailable_reference`,
  rapportée par son seul id brut (déjà présent dans une config lisible) ;
- les audiences de la racine ne sont calculées que si l'acteur peut en gérer le partage."""

import copy
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.collections import repository as collections_repo
from app.collections.sharing import set_collection_sharing_service
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.map_widgets import map_item_ids
from app.configs.models import Config, ConfigRevision
from app.configs.routes import save_config_by_item
from app.configs.schemas import BuilderConfig
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.items.schemas import ItemUpdatePatch
from app.items.service import get_sharing_service, set_sharing_service, update_item_service
from app.lineage.service import (
    Graph,
    NodeKey,
    _node,
    _walk,
    build_graph,
    extract_refs,
    visible_nodes,
)
from app.roles.guards import has_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can, decide
from app.sharing.models import CollectionShare, ItemShare, share_active
from app.sharing.repository import roles_for_collections, roles_for_items
from app.sharing.schemas import GroupShare, Sharing
from app.users.models import User

RENDER_CONSUMERS = frozenset({"app", "dashboard", "site", "map", "dataset", "bookmark"})
RENDERED = frozenset(
    {
        "map",
        "dataset",
        "collection",
        "raster",
        "tileset3d",
        "terrain3d",
        "external",
        "app",
        "dashboard",
        "site",
    }
)
MAX_DEPTH = 5


def _ref(key: NodeKey) -> dict[str, str]:
    return {"type": key[0], "id": key[1]}


def _is_render_edge(graph: Graph, consumer: NodeKey, dep: NodeKey) -> bool:
    return graph.kinds.get(consumer) in RENDER_CONSUMERS and graph.kinds.get(dep) in RENDERED


def _reach(
    graph: Graph, root: NodeKey, readable: set[NodeKey]
) -> tuple[list[NodeKey], dict[NodeKey, NodeKey], bool]:
    """Objets lisibles atteints par des arêtes de rendu (racine en tête, ordre de parcours), pour
    chaque dépendance atteinte son premier consommateur, et `truncated` : un objet de profondeur
    MAX_DEPTH a encore une dépendance de rendu lisible non parcourue."""
    visited = [root]
    via: dict[NodeKey, NodeKey] = {}
    depth = {root: 0}
    truncated = False
    i = 0
    while i < len(visited):
        cur = visited[i]
        i += 1
        deps = [
            d
            for d in sorted(graph.uses.get(cur, ()))
            if d in readable and _is_render_edge(graph, cur, d) and d not in depth
        ]
        if depth[cur] >= MAX_DEPTH:
            truncated = truncated or bool(deps)
            continue
        for dep in deps:
            depth[dep] = depth[cur] + 1
            via[dep] = cur
            visited.append(dep)
    return visited, via, truncated


def _unavailable(
    graph: Graph, visited: list[NodeKey], readable: set[NodeKey]
) -> list[dict[str, Any]]:
    """C4 : références vérifiables (`Graph.checked_refs` : clé de DANGLING_KEYS, consommateur de
    DANGLING_SOURCES) de la racine et des objets atteints qui ne désignent aucun objet lisible.
    Le critère ne regarde jamais si la cible existe : absent et illisible sont identiques (§ 7)."""
    issues: list[dict[str, Any]] = []
    for consumer in visited:
        refs = {
            ref
            for ref in graph.checked_refs.get(consumer, ())
            if ("item", ref) not in readable and ("collection", ref) not in readable
        }
        for ref in sorted(refs):
            issues.append(
                {
                    "id": f"unavailable_reference:{consumer[1]}:{ref}",
                    "code": "unavailable_reference",
                    "consumer": _ref(consumer),
                    "dependency": None,
                    "ref": ref,
                    "audience": None,
                    "ownerName": None,
                    "fix": None,
                }
            )
    return issues


def _audiences(
    session: Session, user: User, root_id: str, *, simulate_anonymous: bool = False
) -> list[dict[str, Any]] | None:
    """Audiences de la racine (groupes à partage actif, tenant, anonyme), ou None si l'acteur ne
    peut pas en gérer le partage : il ne voit pas ses groupes ailleurs (GET /sharing exige
    share). `simulate_anonymous` (REV-500) : la seule audience anonyme, comme si la racine était
    publiée — contrôle avant publication, sans rien écrire."""
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=root_id)
    if facts is None or not can(session, user_id=user.id, action="share", item=facts):
        return None
    # Même garde que get_sharing_service (require_kind_privilege) : sans le privilège du kind de
    # la racine, l'acteur ne voit pas ses groupes ailleurs.
    if not has_privilege(session, user, privilege_for_kind(facts.resource_type or "")):
        return None
    if simulate_anonymous:
        return [{"type": "anonymous", "id": None, "name": None}]
    shares = sharing_repo.list_shares(session, item_id=root_id)
    names = sharing_repo.group_names(
        session, tenant_id=user.tenant_id, group_ids=[s.group_id for s in shares]
    )
    out: list[dict[str, Any]] = [
        {"type": "group", "id": gid, "name": names.get(gid)}
        for gid in sorted({s.group_id for s in shares}, key=lambda g: (names.get(g) or "", g))
    ]
    if facts.is_public:
        out.append({"type": "tenant", "id": None, "name": None})
    if facts.is_published:
        out.append({"type": "anonymous", "id": None, "name": None})
    return out


def _group_grants(
    session: Session, tenant_id: str, deps: list[NodeKey], group_ids: list[str]
) -> set[tuple[NodeKey, str]]:
    """(dépendance, groupe) couverts par un partage actif, en deux requêtes."""
    out: set[tuple[NodeKey, str]] = set()
    item_ids = [i for t, i in deps if t == "item"]
    col_ids = [i for t, i in deps if t == "collection"]
    if group_ids and item_ids:
        for iid, gid in session.execute(
            select(ItemShare.item_id, ItemShare.group_id).where(
                ItemShare.tenant_id == tenant_id,
                ItemShare.item_id.in_(item_ids),
                ItemShare.group_id.in_(group_ids),
                share_active(ItemShare),
            )
        ):
            out.add((("item", iid), gid))
    if group_ids and col_ids:
        for cid, gid in session.execute(
            select(CollectionShare.collection_id, CollectionShare.group_id).where(
                CollectionShare.tenant_id == tenant_id,
                CollectionShare.collection_id.in_(col_ids),
                CollectionShare.group_id.in_(group_ids),
                share_active(CollectionShare),
            )
        ):
            out.add((("collection", cid), gid))
    return out


def _reads(
    graph: Graph, dep: NodeKey, audience: dict[str, Any], grants: set[tuple[NodeKey, str]]
) -> bool:
    """L'audience lit-elle `dep` ? Collection publique = tous, anonyme compris ; item publié =
    tous ; item public = tout le tenant ; sinon partage actif au groupe."""
    _owner, public, published = graph.flags[dep]
    if dep[0] == "collection":
        if public:
            return True
    elif published or (public and audience["type"] != "anonymous"):
        return True
    return audience["type"] == "group" and (dep, audience["id"]) in grants


def _kinds_held(session: Session, user: User, kinds: set[str]) -> set[str]:
    """Kinds dont l'acteur détient le privilège (`privilege_for_kind`) : un appel par privilège
    distinct, pas par objet."""
    held = {p for p in {privilege_for_kind(k) for k in kinds} if has_privilege(session, user, p)}
    return {k for k in kinds if privilege_for_kind(k) in held}


def _shareable(session: Session, user: User, graph: Graph, deps: list[NodeKey]) -> set[NodeKey]:
    """Dépendances dont l'acteur peut gérer le partage : decide(share) (une requête de rôles par
    type) ET, pour un item, le privilège de son kind — les gardes de set_sharing_service /
    update_item_service. Une collection n'en exige pas (PUT /collections/{id}/sharing)."""
    item_ids = [i for t, i in deps if t == "item"]
    kinds_ok = _kinds_held(session, user, {graph.kinds[d] for d in deps if d[0] == "item"})
    col_ids = [i for t, i in deps if t == "collection"]
    roles_i = roles_for_items(session, tenant_id=user.tenant_id, user_id=user.id, item_ids=item_ids)
    roles_c = roles_for_collections(
        session, tenant_id=user.tenant_id, user_id=user.id, collection_ids=col_ids
    )
    admin = user.acts_as_admin()
    out: set[NodeKey] = set()
    for dep in deps:
        owner, public, published = graph.flags[dep]
        is_col = dep[0] == "collection"
        if decide(
            action="share",
            kind="collection" if is_col else "item",
            is_owner=owner == user.id,
            is_public=public,
            is_published=published,
            roles=(roles_c if is_col else roles_i).get(dep[1], frozenset()),
            actor_is_admin=admin and is_col,
        ) and (is_col or graph.kinds[dep] in kinds_ok):
            out.add(dep)
    return out


def _audience_key(audience: dict[str, Any]) -> str:
    return f"group:{audience['id']}" if audience["type"] == "group" else audience["type"]


def _grant_fix(
    dep: NodeKey, audience: dict[str, Any], *, can_share: bool, can_publish: bool
) -> dict[str, Any]:
    needs_publish = audience["type"] != "group"
    if not can_share:
        allowed, reason = False, "share_required"
    elif needs_publish and not can_publish:
        allowed, reason = False, "publish_rights_required"
    else:
        allowed, reason = True, None
    return {
        "id": f"grant:{dep[0]}:{dep[1]}:{_audience_key(audience)}",
        "kind": "grant",
        # Une collection n'a pas de « public au tenant » : la rendre publique l'ouvre à l'anonyme.
        "broader": dep[0] == "collection" and audience["type"] == "tenant",
        "allowed": allowed,
        "reason": reason,
    }


def _missing_access(
    session: Session,
    user: User,
    graph: Graph,
    via: dict[NodeKey, NodeKey],
    audiences: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """C1-C3 : chaque dépendance de rendu lisible atteinte, pour chaque audience qui ne la lit
    pas."""
    deps = list(via)
    grants = _group_grants(
        session, user.tenant_id, deps, [a["id"] for a in audiences if a["type"] == "group"]
    )
    pending = [(d, a) for d in deps for a in audiences if not _reads(graph, d, a, grants)]
    if not pending:
        return []
    shareable = _shareable(session, user, graph, sorted({d for d, _ in pending}))
    can_publish = has_privilege(session, user, Privilege.ITEMS_PUBLISH.value)
    owners = sharing_repo.usernames_by_id(
        session, user_ids=sorted({graph.flags[d][0] for d, _ in pending})
    )
    # Racine publique ET publiée : publier la dépendance comble aussi l'écart du tenant ; les
    # deux issues portent alors le même correctif (une seule écriture, jamais `broader`).
    anonymous_gap = {d: a for d, a in pending if a["type"] == "anonymous"}
    return [
        {
            "id": f"missing_access:{d[0]}:{d[1]}:{_audience_key(a)}",
            "code": "missing_access",
            "consumer": _ref(via[d]),
            "dependency": _node(graph, d),
            "ref": None,
            "audience": dict(a),
            "ownerName": owners.get(graph.flags[d][0]),
            "fix": _grant_fix(
                d,
                anonymous_gap.get(d, a) if a["type"] == "tenant" else a,
                can_share=d in shareable,
                can_publish=can_publish,
            ),
        }
        for d, a in pending
    ]


_REMOVE_CONSUMERS = ("map", "app", "dashboard", "site")


def _removable(kind: str, data: dict[str, Any], ref: str) -> bool:
    """Les 2 seuls cas retirés automatiquement (spec § 6) : couche de carte, `mapItemId` d'un
    widget carte (le widget retombe alors sur la vue par défaut, comportement D13)."""
    if kind == "map":
        layers = (data.get("map") or {}).get("layers") or []
        return any(ref in extract_refs(layer) for layer in layers)
    if kind in ("app", "dashboard", "site"):
        return ref in map_item_ids(data)
    return False


def _strip(kind: str, data: dict[str, Any], ref: str) -> dict[str, Any]:
    out = copy.deepcopy(data)
    if kind == "map":
        out["map"]["layers"] = [ly for ly in out["map"]["layers"] if ref not in extract_refs(ly)]
        return out
    for node in widget_nodes(out):
        props = node.get("props") or {}
        if node.get("widget") == "map" and props.get("mapItemId") == ref:
            props.pop("mapItemId")
    return out


def _writable(session: Session, user: User, graph: Graph, item_ids: list[str]) -> set[str]:
    """write (decide) ET privilège du kind : les gardes de save_config_by_item
    (`_require_privilege_for_kind`)."""
    roles = roles_for_items(session, tenant_id=user.tenant_id, user_id=user.id, item_ids=item_ids)
    kinds_ok = _kinds_held(session, user, {graph.kinds[("item", i)] for i in item_ids})
    out: set[str] = set()
    for iid in item_ids:
        owner, public, published = graph.flags[("item", iid)]
        if graph.kinds[("item", iid)] in kinds_ok and decide(
            action="write",
            kind="item",
            is_owner=owner == user.id,
            is_public=public,
            is_published=published,
            roles=roles.get(iid, frozenset()),
            actor_is_admin=False,
        ):
            out.add(iid)
    return out


def _attach_remove_fixes(
    session: Session, user: User, graph: Graph, issues: list[dict[str, Any]]
) -> None:
    """Propose `remove_reference` sur les C4 retirables (une requête de configs, une de rôles)."""
    consumers = sorted(
        {
            i["consumer"]["id"]
            for i in issues
            if i["code"] == "unavailable_reference"
            and graph.kinds.get(("item", i["consumer"]["id"])) in _REMOVE_CONSUMERS
        }
    )
    if not consumers:
        return
    data: dict[str, dict[str, Any]] = {
        iid: cfg
        for iid, cfg in session.execute(
            select(Config.item_id, ConfigRevision.data)
            .join(
                ConfigRevision,
                and_(
                    ConfigRevision.config_id == Config.id,
                    ConfigRevision.version == Config.current_version,
                ),
            )
            .where(Config.tenant_id == user.tenant_id, Config.item_id.in_(consumers))
        )
    }
    writable = _writable(session, user, graph, consumers)
    for issue in issues:
        cid = issue["consumer"]["id"]
        if issue["code"] != "unavailable_reference" or cid not in data:
            continue
        if not _removable(graph.kinds[("item", cid)], data[cid], issue["ref"]):
            continue
        issue["fix"] = {
            "id": f"unref:{cid}:{issue['ref']}",
            "kind": "remove_reference",
            "broader": False,
            "allowed": cid in writable,
            "reason": None if cid in writable else "write_required",
        }


def dependency_report(
    session: Session,
    user: User,
    root: NodeKey,
    *,
    graph: Graph | None = None,
    simulate_anonymous: bool = False,
) -> dict[str, Any]:
    """Analyse de `root` (que l'appelant a vérifié lisible : 404 sinon, cf. routes)."""
    graph = graph or build_graph(session, tenant_id=user.tenant_id)
    # MAX_DEPTH + 1 : la lisibilité des dépendances des objets de profondeur MAX_DEPTH doit être
    # connue, sinon leurs références lisibles passeraient pour « introuvables ».
    # Idem en aval : la lisibilité des voisins directs des objets de profondeur MAX_DEPTH entre
    # dans hiddenCount. Ces parcours non restreints ne servent qu'à borner `visible_nodes`.
    up = _walk(graph.uses, root, MAX_DEPTH + 1)
    down_all = _walk(graph.used_by, root, MAX_DEPTH + 1)
    readable = visible_nodes(session, user, set(up) | set(down_all)) | {root}
    upstream = _walk(graph.uses, root, MAX_DEPTH, allowed=readable)
    # On ne descend jamais à travers un illisible (spec § 5, § 7), en aval comme en amont.
    down = _walk(graph.used_by, root, MAX_DEPTH, allowed=readable)
    hidden = {d for k in (root, *down) for d in graph.used_by.get(k, ()) if d not in readable}
    nodes = {k: "upstream" for k in upstream}
    nodes.update({k: "downstream" for k in down})
    members = {root, *nodes}
    edges = sorted((a, b) for a in members for b in graph.uses.get(a, ()) if b in members)
    visited, via, truncated = _reach(graph, root, readable)
    audiences = (
        _audiences(session, user, root[1], simulate_anonymous=simulate_anonymous)
        if root[0] == "item"
        else None
    )
    issues = _missing_access(session, user, graph, via, audiences) if audiences else []
    issues += _unavailable(graph, visited, readable)
    _attach_remove_fixes(session, user, graph, issues)
    return {
        "target": _node(graph, root),
        "nodes": [_node(graph, k, direction=d) for k, d in nodes.items()],
        "edges": [{"from": _ref(a), "to": _ref(b)} for a, b in edges],
        # Seuls les dépendants (aval) illisibles VOISINS DIRECTS d'un objet lisible atteint sont
        # comptés, jamais ce qui est derrière eux. Une dépendance amont illisible est une
        # incohérence C4, jamais un compte (spec § 7).
        "hiddenCount": len(hidden),
        "sharingChecked": audiences is not None,
        # Dépendances de rendu atteintes : les seules dont l'audience est contrôlée (C1-C3). Le
        # reste de l'amont (pipeline d'un dataset, ses entrées) n'a jamais d'état de partage.
        "renderedDependencies": [_ref(k) for k in via],
        "truncated": truncated,
        "issues": issues,
    }


def _apply_grant(
    session: Session, user: User, root_id: str, issue: dict[str, Any], actor_kind: str
) -> None:
    dep, audience = issue["dependency"], issue["audience"]
    payload: dict[str, object] = {"fixedFrom": root_id}
    group = audience["type"] == "group"
    # REV-502 : la dépendance n'est jamais ouverte au groupe plus longtemps que la racine.
    expiry = next(
        (
            s.expires_at
            for s in (sharing_repo.list_shares(session, item_id=root_id) if group else ())
            if s.group_id == audience["id"]
        ),
        None,
    )
    viewer = [GroupShare(groupId=audience["id"], role="viewer", expiresAt=expiry)] if group else []
    if dep["type"] == "item":
        if audience["type"] == "anonymous":
            update_item_service(
                session,
                item_id=dep["id"],
                user=user,
                patch=ItemUpdatePatch(isPublished=True),
                actor_kind=actor_kind,
                extra_payload=payload,
            )
            return
        current = get_sharing_service(session, item_id=dep["id"], user=user)
        set_sharing_service(
            session,
            item_id=dep["id"],
            user=user,
            sharing=Sharing(
                public=current.public or audience["type"] == "tenant",
                groups=[*current.groups, *viewer],
            ),
            actor_kind=actor_kind,
            extra_payload=payload,
        )
        return
    col = collections_repo.get_collection(
        session, tenant_id=user.tenant_id, collection_id=dep["id"]
    )
    if col is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    existing = collections_repo.get_collection_sharing(
        session, tenant_id=user.tenant_id, collection_id=col.id
    )
    set_collection_sharing_service(
        session,
        user=user,
        col=col,
        sharing=Sharing(
            public=col.is_public or audience["type"] != "group",
            groups=[
                *(
                    GroupShare.model_validate(
                        {"groupId": s.group_id, "role": s.role, "expiresAt": s.expires_at}
                    )
                    for s in existing
                ),
                *viewer,
            ],
        ),
        actor_kind=actor_kind,
        extra_payload=payload,
    )


def _apply_remove(
    session: Session, user: User, root_id: str, consumer_id: str, refs: list[str], actor_kind: str
) -> None:
    """Retire toutes les références mortes `refs` d'un consommateur en UNE écriture de config."""
    record = configs_repo.get_config_by_item(session, consumer_id)
    if record is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    raw = record.config.model_dump(mode="json", by_alias=True)
    for ref in refs:
        raw = _strip(record.kind, raw, ref)
    save_config_by_item(
        session,
        user=user,
        item_id=consumer_id,
        config=BuilderConfig.model_validate(raw),
        if_match=f'"{record.version}"',
        actor_kind=actor_kind,
        extra_payload={"fixedFrom": root_id}
        | ({"removedRef": refs[0]} if len(refs) == 1 else {"removedRefs": refs}),
    )


def apply_fixes(
    session: Session,
    user: User,
    root_id: str,
    fix_ids: list[str],
    *,
    actor_kind: str = "user",
    graph: Graph | None = None,
    allow_broader: bool = True,
) -> dict[str, Any]:
    """Applique les correctifs ENCORE proposés à l'acteur (l'analyse est recalculée : un id forgé
    ou périmé est `not_offered`). Un savepoint par correctif (retraits : un par consommateur) ;
    chaque écriture passe par le service de sa route (mêmes gardes, audit + `fixedFrom`). Jamais
    de retrait de partage. `allow_broader=False` (MCP sans `allowBroader`) saute les `broader`."""
    rep = dependency_report(session, user, ("item", root_id), graph=graph)
    # Les issues tenant et anonyme d'une même dépendance partagent l'id `…:anonymous` : on retient
    # celle dont l'audience est celle de l'id (jamais l'ordre de la liste).
    offered: dict[str, dict[str, Any]] = {}
    for i in rep["issues"]:
        fix = i["fix"]
        if fix is None:
            continue
        own = i.get("audience") and fix["id"].endswith(f":{_audience_key(i['audience'])}")
        if own or fix["id"] not in offered:
            offered[fix["id"]] = i
    outcome: dict[str, str] = {}  # fix_id -> "applied" | motif de saut (ordre de `fix_ids`)
    removals: dict[str, list[tuple[str, str]]] = {}  # consommateur -> [(fix_id, ref)]
    for fix_id in dict.fromkeys(fix_ids):
        issue = offered.get(fix_id)
        if issue is None:
            outcome[fix_id] = "not_offered"
            continue
        if not issue["fix"]["allowed"]:
            outcome[fix_id] = issue["fix"]["reason"]
            continue
        if issue["fix"]["broader"] and not allow_broader:
            outcome[fix_id] = "broader_not_allowed"
            continue
        if issue["fix"]["kind"] != "grant":
            outcome[fix_id] = (
                "applied"  # provisoire : rétrogradé en "rejected" si l'écriture échoue
            )
            removals.setdefault(issue["consumer"]["id"], []).append((fix_id, issue["ref"]))
            continue
        try:
            with session.begin_nested():
                _apply_grant(session, user, root_id, issue, actor_kind)
        except (ApiError, ValidationError, IntegrityError):
            # ValidationError : config stockée antérieure au schéma strict (« stricte à l'écriture
            # seulement ») ; IntegrityError : course d'écriture. Le savepoint annule CE correctif,
            # les autres restent appliqués (jamais de 500 qui défait tout le lot).
            outcome[fix_id] = "rejected"
            continue
        outcome[fix_id] = "applied"
    for consumer_id, fixes in removals.items():
        try:
            with session.begin_nested():
                _apply_remove(
                    session,
                    user,
                    root_id,
                    consumer_id,
                    list(dict.fromkeys(r for _, r in fixes)),
                    actor_kind,
                )
        except (ApiError, ValidationError, IntegrityError):
            for fix_id, _ in fixes:
                outcome[fix_id] = "rejected"
    return {
        "applied": [f for f, o in outcome.items() if o == "applied"],
        "skipped": [{"fixId": f, "reason": o} for f, o in outcome.items() if o != "applied"],
    }
