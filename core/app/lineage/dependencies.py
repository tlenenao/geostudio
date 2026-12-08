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

from sqlalchemy.orm import Session

from app.lineage.service import Graph, NodeKey, _node, _walk, build_graph, visible_nodes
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
    visited, _via, truncated = _reach(graph, root, readable)
    issues = _unavailable(graph, visited, readable)
    return {
        "target": _node(graph, root),
        "nodes": [_node(graph, k, direction=d) for k, d in nodes.items()],
        "edges": [{"from": _ref(a), "to": _ref(b)} for a, b in edges],
        # Seuls les dépendants (aval) illisibles VOISINS DIRECTS d'un objet lisible atteint sont
        # comptés, jamais ce qui est derrière eux. Une dépendance amont illisible est une
        # incohérence C4, jamais un compte (spec § 7).
        "hiddenCount": len(hidden),
        "sharingChecked": False,
        "truncated": truncated,
        "issues": issues,
    }
