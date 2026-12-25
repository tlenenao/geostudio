# SPDX-License-Identifier: Apache-2.0
"""Lineage et vue d'impact (ARC4-F15) : graphe de dépendances DÉRIVÉ des configs,
calculé à la demande — aucune table. Un nœud est un item (`item`) ou une collection
(`collection`) ; une arête `A -> B` signifie « A utilise B » (carte -> collection,
dataset -> collection/pipeline, application -> dataset, alerte -> dataset, rapport ->
bookmark, pipeline -> collection…).

Les références sont repérées par NOM de clé dans le JSON de la config courante (le
schéma est trop large pour un parcours typé : widgets libres, params d'op) et ne sont
retenues que si l'identifiant désigne réellement un item ou une collection du tenant.

Visibilité : un dépendant que l'utilisateur ne peut pas lire est COMPTÉ (`hiddenCount`)
sans jamais être nommé, mais il reste traversé pour que les dépendants transitifs
visibles et le compte restent exacts.

DEPS (v0.6-M) : les références vérifiables (clé de `DANGLING_KEYS`, consommateur de
`DANGLING_SOURCES`, résolues ou non) sont gardées dans `Graph.checked_refs` et les drapeaux
d'accès dans `Graph.flags`, pour `app.lineage.dependencies`."""

import re
import threading
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.items.models import Item
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.sharing.authorization import decide
from app.sharing.repository import roles_for_collections, roles_for_items
from app.users.models import User

# clés de config qui portent un identifiant d'item ou de collection
REF_KEYS = frozenset(
    {
        "collectionId",
        "withCollectionId",
        "otherCollectionId",
        "datasetId",
        "datasetItemId",
        "targetDatasetId",
        "arcgisItemId",
        "sourcePipelineId",
        "pipelineItemId",
        "pipelineId",
        "mapId",
        "mapItemId",
        "bookmarkItemId",
        "appId",
        "itemId",
    }
)

NodeKey = tuple[str, str]  # ("item" | "collection", id)

# DEPS (C4) : clés dont la valeur est VÉRIFIÉE (indisponible si elle ne désigne aucun objet lisible
# par l'acteur). Pas les clés d'identité (`itemId` = l'item lui-même), ni `sourcePipelineId`/
# `pipelineItemId`/`pipelineId`, ni les pipelines (un writer peut viser une collection pas encore
# créée), ni les URL. Le critère ne dépend QUE de la clé et du kind du consommateur, jamais de
# l'existence de la cible : sinon « existe mais illisible » et « absent » divergent (spec § 7).
DANGLING_KEYS = frozenset(
    {
        "collectionId",
        "withCollectionId",
        "otherCollectionId",
        "datasetId",
        "datasetItemId",
        "targetDatasetId",
        "arcgisItemId",
        "mapId",
        "mapItemId",
        "bookmarkItemId",
        "appId",
        "layer",
    }
)
DANGLING_SOURCES = frozenset(
    {"app", "dashboard", "site", "map", "dataset", "bookmark", "alert", "report"}
)
# Couche servie par le cœur (raster, tileset 3D, terrain, collection) : l'id est dans le chemin.
# Toujours sous /v1/ depuis SP-57b ; une URL externe de même forme ne crée une arête que si l'id
# désigne un objet du tenant, et n'est jamais déclarée cassée. Cherchée dans le seul chemin de
# l'URL (REV-503 m7) : ni requête ni fragment (`?next=/v1/raster/x`) ne créent d'arête.
_HOSTED_URL = re.compile(r"/v1/(?:raster|tileset3d|terrain3d|collections)/([^/?#]+)")


@dataclass(frozen=True)
class Graph:
    titles: dict[NodeKey, str]
    kinds: dict[NodeKey, str]  # resource_type d'un item, "collection" sinon
    uses: dict[NodeKey, set[NodeKey]]  # A -> {B} : A utilise B
    used_by: dict[NodeKey, set[NodeKey]]  # B -> {A}
    # (owner_id, is_public, is_published) ; is_published vaut False pour une collection.
    flags: dict[NodeKey, tuple[str, bool, bool]] = field(default_factory=dict)
    # Toutes les références (DANGLING_KEYS) d'un consommateur (DANGLING_SOURCES), résolues ou non.
    checked_refs: dict[NodeKey, set[str]] = field(default_factory=dict)


def iter_refs(node: Any) -> Iterator[tuple[str, str]]:
    """(clé, identifiant) de chaque référence du JSON `node` : valeurs des REF_KEYS, `layer` d'une
    source de données d'app qui lit une collection du cœur (`service == "core"`, ni `static` ni
    `datasetId` : une source externe WMS/WFS/ArcGIS porte un nom de couche, pas un id), id d'une
    URL de couche servie par le cœur (clé rapportée : "url")."""
    if isinstance(node, dict):
        layer = node.get("layer")
        if (
            isinstance(layer, str)
            and layer
            and node.get("service") == "core"
            and node.get("type") != "static"
            and not node.get("datasetId")
        ):
            yield "layer", layer
        for k, v in node.items():
            if k in REF_KEYS and isinstance(v, str) and v:
                yield k, v
            elif k == "url" and isinstance(v, str):
                match = _HOSTED_URL.search(urlsplit(v).path)
                if match:
                    yield "url", match.group(1)
            else:
                yield from iter_refs(v)
    elif isinstance(node, list):
        for v in node:
            yield from iter_refs(v)


def extract_refs(node: Any, out: set[str] | None = None) -> set[str]:
    """Identifiants référencés n'importe où dans le JSON `node` (cf. iter_refs)."""
    out = set() if out is None else out
    out.update(value for _key, value in iter_refs(node))
    return out


# REV-501 : le graphe d'un tenant est recalculé seulement si items, collections ou configs ont
# changé. L'empreinte (nombre de lignes + somme des hachages id/xmin, la colonne système qu'écrit
# toute insertion ou mise à jour, SQL brut compris) ne lit aucun JSON : elle reste un parcours
# étroit, là où build_graph désérialise et parcourt toutes les configs. Valable entre process
# (aucune invalidation à propager) ; une révision de config est immuable, `configs` suffit.
_FINGERPRINT = text(
    """
    SELECT (SELECT count(*) || ':' || coalesce(sum(hashtextextended(id || ':' || xmin::text, 0)), 0)
              FROM items WHERE tenant_id = :t)
        || '|' || (SELECT count(*) || ':'
              || coalesce(sum(hashtextextended(id || ':' || xmin::text, 0)), 0)
              FROM collections WHERE tenant_id = :t)
        || '|' || (SELECT count(*) || ':'
              || coalesce(sum(hashtextextended(id || ':' || xmin::text, 0)), 0)
              FROM configs WHERE tenant_id = :t)
    """
)
_CACHE_MAX_TENANTS = 32
_cache: dict[str, tuple[str, "Graph"]] = {}
_cache_lock = threading.Lock()


def build_graph(session: Session, *, tenant_id: str) -> Graph:
    """Graphe du tenant, servi depuis le cache tant que son empreinte n'a pas bougé (le `Graph`
    rendu est partagé : ne jamais le muter)."""
    fingerprint = session.execute(_FINGERPRINT, {"t": tenant_id}).scalar_one()
    with _cache_lock:
        hit = _cache.get(tenant_id)
    if hit is not None and hit[0] == fingerprint:
        return hit[1]
    graph = _build_graph(session, tenant_id=tenant_id)
    with _cache_lock:
        _cache.pop(tenant_id, None)
        # ponytail: éviction du plus ancien inséré (pas un vrai LRU), suffit à borner la mémoire.
        while len(_cache) >= _CACHE_MAX_TENANTS:
            _cache.pop(next(iter(_cache)))
        _cache[tenant_id] = (fingerprint, graph)
    return graph


def _build_graph(session: Session, *, tenant_id: str) -> Graph:
    titles: dict[NodeKey, str] = {}
    kinds: dict[NodeKey, str] = {}
    flags: dict[NodeKey, tuple[str, bool, bool]] = {}
    for item_id, title, rtype, owner_id, is_public, is_published in session.execute(
        select(
            Item.id,
            Item.title,
            Item.resource_type,
            Item.owner_id,
            Item.is_public,
            Item.is_published,
        ).where(Item.tenant_id == tenant_id)
    ):
        titles[("item", item_id)] = title
        kinds[("item", item_id)] = rtype
        flags[("item", item_id)] = (owner_id, bool(is_public), bool(is_published))
    for col_id, title, owner_id, is_public in session.execute(
        select(Collection.id, Collection.title, Collection.owner_id, Collection.is_public).where(
            Collection.tenant_id == tenant_id
        )
    ):
        titles[("collection", col_id)] = title
        kinds[("collection", col_id)] = "collection"
        flags[("collection", col_id)] = (owner_id, bool(is_public), False)

    uses: dict[NodeKey, set[NodeKey]] = {}
    used_by: dict[NodeKey, set[NodeKey]] = {}
    checked_refs: dict[NodeKey, set[str]] = {}
    rows = session.execute(
        select(Config.item_id, ConfigRevision.data)
        .join(
            ConfigRevision,
            and_(
                ConfigRevision.config_id == Config.id,
                ConfigRevision.version == Config.current_version,
            ),
        )
        .where(Config.tenant_id == tenant_id)
    )
    for item_id, data in rows:
        src: NodeKey = ("item", item_id)
        for key, ref in iter_refs(data):
            for dst in (("item", ref), ("collection", ref)):
                if dst in titles and dst != src:
                    uses.setdefault(src, set()).add(dst)
                    used_by.setdefault(dst, set()).add(src)
            # Résolue ou non : la décision C4 se prend plus tard contre `readable` (tâche 2).
            if key in DANGLING_KEYS and kinds.get(src) in DANGLING_SOURCES:
                checked_refs.setdefault(src, set()).add(ref)
    return Graph(titles, kinds, uses, used_by, flags, checked_refs)


def _walk(
    adj: dict[NodeKey, set[NodeKey]],
    start: NodeKey,
    max_depth: int | None = None,
    allowed: set[NodeKey] | None = None,
) -> dict[NodeKey, int]:
    """Parcours en largeur : profondeur minimale de chaque nœud atteignable (≠ start), au plus
    `max_depth`, en n'entrant que dans les nœuds de `allowed` s'il est donné."""
    depth = {start: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        if max_depth is not None and depth[cur] >= max_depth:
            continue
        for nxt in adj.get(cur, ()):
            if nxt not in depth and (allowed is None or nxt in allowed):
                depth[nxt] = depth[cur] + 1
                queue.append(nxt)
    del depth[start]
    return depth


def visible_nodes(session: Session, user: User, nodes: set[NodeKey]) -> set[NodeKey]:
    """Sous-ensemble de `nodes` que `user` peut lire (deux requêtes de rôles en tout)."""
    item_ids = [i for t, i in nodes if t == "item"]
    col_ids = [i for t, i in nodes if t == "collection"]
    visible: set[NodeKey] = set()
    if item_ids:
        roles = roles_for_items(
            session, tenant_id=user.tenant_id, user_id=user.id, item_ids=item_ids
        )
        for row in session.execute(
            select(Item.id, Item.owner_id, Item.is_public, Item.is_published).where(
                Item.tenant_id == user.tenant_id, Item.id.in_(item_ids)
            )
        ):
            if decide(
                action="read",
                kind="item",
                is_owner=row.owner_id == user.id,
                is_public=row.is_public,
                is_published=row.is_published,
                roles=roles.get(row.id, frozenset()),
                actor_is_admin=False,
            ):
                visible.add(("item", row.id))
    if col_ids:
        admin = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        roles = roles_for_collections(
            session, tenant_id=user.tenant_id, user_id=user.id, collection_ids=col_ids
        )
        for row in session.execute(
            select(Collection.id, Collection.owner_id, Collection.is_public).where(
                Collection.tenant_id == user.tenant_id, Collection.id.in_(col_ids)
            )
        ):
            if admin or decide(
                action="read",
                kind="collection",
                is_owner=row.owner_id == user.id,
                is_public=row.is_public,
                is_published=False,
                roles=roles.get(row.id, frozenset()),
                actor_is_admin=False,
            ):
                visible.add(("collection", row.id))
    return visible


def _node(graph: Graph, key: NodeKey, **extra) -> dict:
    return {
        "type": key[0],
        "id": key[1],
        "title": graph.titles[key],
        "resourceType": graph.kinds[key],
        **extra,
    }


def impact(session: Session, user: User, target: NodeKey, *, graph: Graph | None = None) -> dict:
    """Dépendants (transitifs) de `target` : ce qui casserait s'il disparaissait."""
    graph = graph or build_graph(session, tenant_id=user.tenant_id)
    depths = _walk(graph.used_by, target)
    visible = visible_nodes(session, user, set(depths))
    shown = sorted(
        (k for k in depths if k in visible), key=lambda k: (depths[k], graph.titles[k].lower())
    )
    return {
        "target": _node(graph, target),
        "dependents": [_node(graph, k, depth=depths[k], direct=depths[k] == 1) for k in shown],
        "hiddenCount": len(depths) - len(shown),
    }


def lineage(session: Session, user: User, target: NodeKey, *, graph: Graph | None = None) -> dict:
    """Amont (ce que `target` utilise) et aval (ce qui l'utilise), avec les arêtes entre
    nœuds visibles (`from` utilise `to`)."""
    graph = graph or build_graph(session, tenant_id=user.tenant_id)
    upstream = _walk(graph.uses, target)
    downstream = _walk(graph.used_by, target)
    visible = visible_nodes(session, user, set(upstream) | set(downstream))
    nodes = {k: "upstream" for k in upstream if k in visible}
    nodes.update({k: "downstream" for k in downstream if k in visible})
    members = {target, *nodes}
    edges = sorted((a, b) for a in members for b in graph.uses.get(a, ()) if b in members)
    return {
        "target": _node(graph, target),
        "nodes": [_node(graph, k, direction=d) for k, d in nodes.items()],
        "edges": [
            {"from": {"type": a[0], "id": a[1]}, "to": {"type": b[0], "id": b[1]}} for a, b in edges
        ],
        "hiddenCount": len(set(upstream) | set(downstream)) - len(nodes),
    }
