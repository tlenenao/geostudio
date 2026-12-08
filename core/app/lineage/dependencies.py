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

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.items import repository as items_repo
from app.lineage.service import Graph, NodeKey, _node, _walk, build_graph, visible_nodes
from app.roles.guards import has_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can, decide
from app.sharing.models import CollectionShare, ItemShare, share_active
from app.sharing.repository import roles_for_collections, roles_for_items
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


def _audiences(session: Session, user: User, root_id: str) -> list[dict[str, Any]] | None:
    """Audiences de la racine (groupes à partage actif, tenant, anonyme), ou None si l'acteur ne
    peut pas en gérer le partage : il ne voit pas ses groupes ailleurs (GET /sharing exige
    share)."""
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=root_id)
    if facts is None or not can(session, user_id=user.id, action="share", item=facts):
        return None
    # Même garde que get_sharing_service (require_kind_privilege) : sans le privilège du kind de
    # la racine, l'acteur ne voit pas ses groupes ailleurs.
    if not has_privilege(session, user, privilege_for_kind(facts.resource_type or "")):
        return None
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
    return [
        {
            "id": f"missing_access:{d[0]}:{d[1]}:{_audience_key(a)}",
            "code": "missing_access",
            "consumer": _ref(via[d]),
            "dependency": _node(graph, d),
            "ref": None,
            "audience": a,
            "ownerName": owners.get(graph.flags[d][0]),
            "fix": _grant_fix(d, a, can_share=d in shareable, can_publish=can_publish),
        }
        for d, a in pending
    ]


def dependency_report(
    session: Session, user: User, root: NodeKey, *, graph: Graph | None = None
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
    audiences = _audiences(session, user, root[1]) if root[0] == "item" else None
    issues = _missing_access(session, user, graph, via, audiences) if audiences else []
    issues += _unavailable(graph, visited, readable)
    return {
        "target": _node(graph, root),
        "nodes": [_node(graph, k, direction=d) for k, d in nodes.items()],
        "edges": [{"from": _ref(a), "to": _ref(b)} for a, b in edges],
        # Seuls les dépendants (aval) illisibles VOISINS DIRECTS d'un objet lisible atteint sont
        # comptés, jamais ce qui est derrière eux. Une dépendance amont illisible est une
        # incohérence C4, jamais un compte (spec § 7).
        "hiddenCount": len(hidden),
        "sharingChecked": audiences is not None,
        "truncated": truncated,
        "issues": issues,
    }
