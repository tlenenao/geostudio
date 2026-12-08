# v0.6-M « Moteur de dépendances » (couloir DEPS) — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** sur la page de chaque item, montrer ce qu'il utilise et ce qui l'utilise (liste et graphe
accessibles au clavier), détecter 4 incohérences de dépendances (partage manquant pour un groupe, pour
le tenant, pour l'anonyme ; référence indisponible) et les corriger sur confirmation, **sous les droits
de l'utilisateur**, chaque écriture auditée ; proposer les mêmes correctifs dans le dialogue de partage.

**Architecture :** aucun second graphe : `app/lineage/service.py` gagne les arêtes manquantes (source
`features` d'app, couches par URL hébergée), les drapeaux d'accès des nœuds, les références vérifiables
et une borne de profondeur. Un module `app/lineage/dependencies.py` calcule l'analyse (fonctions pures
sur le graphe + 6-8 requêtes groupées) et applique les correctifs en réutilisant les services d'écriture
existants (`set_sharing_service`, `update_item_service`, un `set_collection_sharing_service` et un
`save_config_by_item` extraits de leurs routes), un savepoint par correctif. REST et MCP appellent les
mêmes fonctions. Le shell passe par `ItemClient` ; `DependenciesPanel` remplace `LineagePanel` sur
`ItemDetailPage` ; `ShareForm` remplace la case « Partager aussi… » du couloir UX par des suggestions.

**Tech Stack :** FastAPI, SQLAlchemy 2, PostgreSQL/PostGIS (tests `core_db`), FastMCP, React 19,
TanStack Query, Radix (kit `ui/kit`), Vitest, Playwright + axe-core.

**Spec :** `docs/archive/v0/superpowers/specs/2026-12-07-v06-m-moteur-dependances-design.md` (lire § 5-7 et
§ 10 avant toute tâche).

## Global Constraints

- **Dépend de la fusion de `v1/ux` dans `dev`** (couloir v0.5-F : D13 `mapItemId`,
  `app/configs/map_widgets.py`, `extra_payload` de `set_sharing_service`,
  `app/starter/propagation.py`). Avant la tâche 1 :
  `git merge-base --is-ancestor "$(git rev-parse v1/ux)" dev && echo OK` doit afficher `OK` ;
  sinon **ne pas démarrer**. Puis `git rebase dev` de `v1/deps` (branche de spec seule à ce stade).
- Couloir **DEPS**, worktree `.claude/worktrees/v1-deps`, branche `v1/deps`. Exécution **avant le tag
  v0.6.0**, en parallèle possible de H/I/J/K/L (voir « Fichiers partagés »).
- Migrations : **aucune**. Plage réservée si un besoin apparaît : **0330-0339**.
- ADR : aucun (D13b est dans la feuille de route § 6).
- Base de test : `gs_v1_deps` (conteneur `gs-v1-test`, port 5433) — la créer comme au plan maître § 3.
- `SCRATCH` = répertoire scratchpad de la session de l'implémenteur (jamais `/tmp`).
- Commande cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_deps uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-deps`
- Commande shell : `cd shell && npx vitest run src/<chemin>.test.tsx` ; E2E ciblé :
  `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Aucune tâche ne demande `docker compose up`, un build d'image ni une suite complète.
- Profondeur : `MAX_DEPTH = 5`. Rôle accordé par un correctif : **`viewer` seulement**. Jamais de
  retrait de partage. Plafond : **100** `fixIds` par appel.
- Confidentialité (spec § 7) : un objet illisible n'apparaît que par l'id brut déjà présent dans une
  config lisible ; sortie identique qu'il existe ou non ; jamais de descente à travers un illisible ;
  audiences visibles seulement avec `can(share)` **et le privilège de kind** sur la racine (comme
  `get_sharing_service`). Une référence n'est signalée (C4) que selon sa **clé** (`DANGLING_KEYS`)
  et le **kind de son consommateur** (`DANGLING_SOURCES`), jamais selon l'existence de sa cible :
  une référence de pipeline, un `sourcePipelineId`/`pipelineId`, une URL de couche ne sont jamais
  signalés, que la cible existe ou non (relecture B1).
- Droits d'un correctif = ceux de la route qu'il réutilise : `share` + privilège de kind
  (`privilege_for_kind`) pour un item, + `items.publish` hors groupe ; `write` + privilège de kind
  pour un retrait de référence. Un privilège de kind manquant réutilise `share_required` /
  `write_required` (aucune raison nouvelle).
- Élargissement (décision contrôleur 2026-12-08, à valider par Tanguy, spec § 10 Q15) : dans
  `ShareSuggestions`, seuls les `grant` de **groupe** sont pré-cochés ; `tenant`, `anonymous` et
  `broader` sont proposés **décochés**. Côté MCP, `fix_item_dependencies` saute un correctif
  `broader` (`broader_not_allowed`) sauf `allowBroader: true`.
- Erreurs : `ApiError(status, ErrorCode.X, detail)` avec des codes **déjà catalogués** uniquement
  (`NOT_FOUND`, `ITEM_NOT_FOUND`, `GROUP_NOT_FOUND`, `SHARE_ACCESS_REQUIRED`) :
  `tests/fixtures/error_codes.txt` ne change pas.
- i18n : toute chaîne visible en fr (`shell/src/i18n/domains/automation.ts`) **et** en
  (`shell/src/i18n/en/automation.ts`).
- Route ou modèle modifié → régénérer OpenAPI + types TS (incantation de `CLAUDE.md` § Commandes).
  Surface nouvelle → `docs/revue/inventaire-fonctionnalites.jsonl`.
- Commits conventionnels en français, `git add` ciblé, terminés par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Jamais `.superpowers/`, jamais `git stash`.
- Ledgers : `.superpowers/sdd/v1-deps-progress.md`, `v1-deps-task-NN-report.md` (piège n°9).

**Fichiers partagés touchés (insertions localisées) :** `core/app/configs/routes.py` (extraction de
`save_config_by_item`, **H « contrats gelés » y ajoute les migrateurs `schemaVersion`** : fusionner
DEPS après H ou rebaser avec soin), `core/app/collections/routes.py` (`put_sharing`),
`core/app/items/service.py` (`update_item_service` : paramètre `extra_payload`),
`shell/src/api/types.ts`, `shell/src/api/partialItemClient.ts`, `shell/src/shell/ShareForm.tsx`,
`shell/e2e/mocks.ts` (retrait du mock `sharing/propagate`), `docs/revue/inventaire-fonctionnalites.jsonl`,
`CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `docs/guides/mcp-outils.md` (régénéré).

**Dépendances vers d'autres couloirs :**
- UX (v0.5-F) : voir la première contrainte. Après fusion, relire `core/app/configs/map_widgets.py`
  (`map_item_ids`), `core/app/items/service.py::set_sharing_service(extra_payload=…)`,
  `core/app/starter/{propagation,routes,schemas}.py`, `shell/src/shell/ShareForm.tsx` : ce plan est
  écrit contre `v1/ux` @ `842c5e17` et `dev` @ `7f411b12`.
- SHELL (v0.5-G, fusionné) : `shell/src/api/partialItemClient.ts` (`ITEM_CLIENT_METHODS`) — une ligne
  par méthode d'`ItemClient`.
- URG : scope MCP `mcp:write` exigé par `@write_tool` (rien à faire).
- L (dette) : si son cliquet de clés React Query (`queryKeyBaseline.json`) ou de contrôles natifs
  (`rawControlBaseline.json`) est déjà fusionné, utiliser ses fabriques de clés et le kit (ce plan
  n'utilise que `Checkbox`/`Button`/`Segmented` du kit, aucun contrôle natif).

## Carte des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/app/lineage/service.py` | graphe : `iter_refs`, arêtes `layer`/URL, `flags`, `checked_refs`, `_walk(max_depth, allowed)` | 1 |
| `core/app/lineage/dependencies.py` (créé) | analyse C1-C4, correctifs, `apply_fixes` | 2, 3, 5 |
| `core/app/collections/sharing.py` (créé) | `set_collection_sharing_service` | 4 |
| `core/app/collections/routes.py` | `put_sharing` délègue au service | 4 |
| `core/app/items/service.py` | `update_item_service(extra_payload=…)` | 4 |
| `core/app/configs/routes.py` | `save_config_by_item` extrait de `PUT /configs/by-item` | 4 |
| `core/app/lineage/routes.py` | `GET …/dependencies`, `POST …/dependencies/fixes` | 6 |
| `core/app/mcp/tools/lineage.py` | `get_item_dependencies`, `fix_item_dependencies` | 7 |
| `core/app/mcp/tools/write_tools.py`, `core/tests/test_mcp_read_only_mode.py` | `DESTRUCTIVE_TOOL_NAMES`, inventaire littéral des outils d'écriture | 7 |
| `shell/src/api/dtoParity.types.ts` | parité DTO des 5 types `Dependency*` (SHELL-09) | 8 |
| `core/tests/test_lineage.py`, `core/tests/test_dependencies.py` (créé), `core/tests/test_dependencies_fixes.py` (créé), `core/tests/test_mcp_tools_lineage.py` | tests cœur | 1-7 |
| `shell/src/api/{types.ts,partialItemClient.ts,domains/impact.ts,domains/impact.hooks.ts}` | client | 8 |
| `shell/src/shell/dependencies/{issueText.ts,DependenciesPanel.tsx,DependencyGraph.tsx,ShareSuggestions.tsx}` (créés) | UI | 9, 10, 11 |
| `shell/src/pages/ItemDetailPage.tsx`, `shell/src/shell/ShareForm.tsx` | intégration | 9, 11 |
| `core/app/starter/propagation.py`, `core/tests/test_starter_propagation.py` (supprimés) | remplacés par les correctifs | 11 |
| `shell/e2e/item-dependencies.spec.ts` (créé) | E2E | 12 |

---

### Task 1 : graphe — arêtes `layer` et URL, drapeaux d'accès, références sans objet, borne de profondeur

**Constats :** spec § 2 (trous 1-4), § 4.

**Files :**
- Modify : `core/app/lineage/service.py` (imports, `REF_KEYS` voisinage, `Graph`, `extract_refs`, `build_graph`, `_walk`)
- Test : `core/tests/test_lineage.py` (ajouts en fin de fichier ; fixtures `world`, `_add_item`, `_seed`, `_map` existantes)

**Interfaces :**
- Produit : `iter_refs(node: Any) -> Iterator[tuple[str, str]]` (clé, valeur) ;
  `extract_refs` inchangé en signature ; `Graph.flags: dict[NodeKey, tuple[str, bool, bool]]`
  (`owner_id`, `is_public`, `is_published` — `False` pour une collection) ;
  `Graph.checked_refs: dict[NodeKey, set[str]]` — **toutes** les références (résolues ou non) d'un
  consommateur de `DANGLING_SOURCES` sous une clé de `DANGLING_KEYS` : la base de C4, indépendante
  de l'existence de la cible (relecture B1 : un `dangling` limité aux références sans objet,
  confronté à des arêtes illisibles signalées pour toute clé, était un oracle d'existence) ;
  `DANGLING_KEYS`, `DANGLING_SOURCES` ;
  `_walk(adj, start, max_depth: int | None = None, allowed: set[NodeKey] | None = None) -> dict[NodeKey, int]`.
- Consommé par : tâches 2, 3, 5.

- [ ] **Step 1 : tests rouges** — ajouter à la fin de `core/tests/test_lineage.py` :

```python
# --- DEPS (v0.6-M) : arêtes manquantes, drapeaux, références sans objet, borne ---------------


def test_features_source_layer_is_an_edge_but_not_a_static_one(world):
    _seed(world)
    with world["Session"]() as s:
        live = _add_item(
            s,
            world,
            "app",
            "Saisie",
            {
                "kind": "app",
                "dataSources": [
                    {"id": "d", "type": "features", "service": "core", "layer": "parcelles"}
                ],
            },
        )
        static = _add_item(
            s,
            world,
            "app",
            "Statique",
            {
                "kind": "app",
                # service "core" exprès : seul `type == "static"` doit l'exclure (falsification).
                "dataSources": [{"id": "d", "type": "static", "service": "core", "layer": "parcelles"}],
            },
        )
        # Source externe (WMS) dont le nom de couche coïncide avec un id de collection : le shell ne
        # lit une collection que pour service == "core" (DataContext.tsx, templates.ts).
        external = _add_item(
            s,
            world,
            "app",
            "Externe",
            {
                "kind": "app",
                "dataSources": [
                    {"id": "d", "type": "features", "service": "wms", "layer": "parcelles"},
                    {"id": "e", "type": "features", "service": "arcgis", "layer": "inconnue"},
                ],
            },
        )
        s.commit()
        graph = service.build_graph(s, tenant_id=world["tenant"])
    assert ("collection", "parcelles") in graph.uses[("item", live)]
    assert graph.checked_refs[("item", live)] == {"parcelles"}
    assert ("item", static) not in graph.uses
    assert ("item", external) not in graph.uses
    assert ("item", external) not in graph.checked_refs


def test_hosted_url_layer_is_an_edge_and_external_url_is_ignored(world):
    with world["Session"]() as s:
        raster = _add_item(s, world, "raster", "MNT", {"kind": "raster"})
        hosted = _add_item(
            s,
            world,
            "map",
            "Relief",
            {
                "kind": "map",
                "map": {
                    "layers": [
                        {"id": "r", "url": f"https://h.test/api/v1/raster/{raster}/tiles/{{z}}/{{x}}/{{y}}"},
                        {"id": "x", "url": "https://ext.test/v1/raster/inconnu/tiles/{z}/{x}/{y}"},
                    ]
                },
            },
        )
        s.commit()
        graph = service.build_graph(s, tenant_id=world["tenant"])
    assert graph.uses[("item", hosted)] == {("item", raster)}
    assert ("item", hosted) not in graph.checked_refs  # une URL n'est jamais vérifiée (C4)


def test_checked_refs_are_recorded_for_consumers_but_not_for_pipelines(world):
    with world["Session"]() as s:
        broken = _add_item(s, world, "map", "Carte cassée", _map("disparue"))
        pipe = _add_item(
            s,
            world,
            "pipeline",
            "Pipeline",
            {
                "kind": "pipeline",
                "pipeline": {
                    "nodes": [
                        {"id": "w", "op": "writer.collection", "params": {"collectionId": "a_creer"}}
                    ]
                },
            },
        )
        s.commit()
        graph = service.build_graph(s, tenant_id=world["tenant"])
    assert graph.checked_refs[("item", broken)] == {"disparue"}
    assert ("item", pipe) not in graph.checked_refs


def test_graph_carries_access_flags(world):
    ids = _seed(world)
    with world["Session"]() as s:
        s.get(Item, ids["map1"]).is_published = True
        s.commit()
        graph = service.build_graph(s, tenant_id=world["tenant"])
    assert graph.flags[("collection", "parcelles")] == (world["owner"], True, False)
    assert graph.flags[("item", ids["map1"])] == (world["owner"], True, True)
    assert graph.flags[("item", ids["secret"])] == (world["owner"], False, False)


def test_walk_honours_max_depth_and_allowed():
    a, b, c = ("item", "a"), ("item", "b"), ("item", "c")
    adj = {a: {b}, b: {c}}
    assert service._walk(adj, a) == {b: 1, c: 2}
    assert service._walk(adj, a, max_depth=1) == {b: 1}
    assert service._walk(adj, a, allowed={a, c}) == {}
```

- [ ] **Step 2 : constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_deps uv run pytest tests/test_lineage.py -q --basetemp=$SCRATCH/pt-deps`
Attendu : 5 échecs (`AttributeError: 'Graph' object has no attribute 'checked_refs'`, `TypeError: _walk() got an unexpected keyword argument 'max_depth'`, `KeyError` sur l'arête `layer`/URL).

- [ ] **Step 3 : implémentation** — dans `core/app/lineage/service.py` :

1. Imports (remplacer les lignes `from collections import deque` / `from dataclasses import dataclass` / `from typing import Any`) :

```python
import re
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
```

2. Après `NodeKey = …`, ajouter :

```python
# DEPS (C4) : clés dont la valeur est VÉRIFIÉE (indisponible si elle ne désigne aucun objet lisible
# par l'acteur). Pas les clés d'identité (`itemId` = l'item lui-même), ni `sourcePipelineId`/
# `pipelineItemId`/`pipelineId`, ni les pipelines (un writer peut viser une collection pas encore
# créée), ni les URL. Le critère ne dépend QUE de la clé et du kind du consommateur, jamais de
# l'existence de la cible : sinon « existe mais illisible » et « absent » divergent (spec § 7).
DANGLING_KEYS = frozenset(
    {
        "collectionId",
        "withCollectionId",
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
# désigne un objet du tenant, et n'est jamais déclarée cassée.
_HOSTED_URL = re.compile(r"/v1/(?:raster|tileset3d|terrain3d|collections)/([^/?#]+)")
```

3. Remplacer la classe `Graph` :

```python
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
```

4. Remplacer `extract_refs` par :

```python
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
                match = _HOSTED_URL.search(v)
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
```

5. Dans `build_graph`, remplacer les deux boucles de nœuds et la boucle des configs :

```python
    titles: dict[NodeKey, str] = {}
    kinds: dict[NodeKey, str] = {}
    flags: dict[NodeKey, tuple[str, bool, bool]] = {}
    for item_id, title, rtype, owner_id, is_public, is_published in session.execute(
        select(
            Item.id, Item.title, Item.resource_type, Item.owner_id, Item.is_public, Item.is_published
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
```

6. Remplacer `_walk` :

```python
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
```

Mettre à jour la docstring du module : ajouter après le 2e paragraphe « DEPS (v0.6-M) : les
références vérifiables (clé de `DANGLING_KEYS`, consommateur de `DANGLING_SOURCES`, résolues ou
non) sont gardées dans `Graph.checked_refs` et les drapeaux d'accès dans `Graph.flags`, pour
`app.lineage.dependencies`. »

- [ ] **Step 4 : tests verts** — même commande qu'au Step 2. Attendu : tout vert, y compris
`test_graph_of_5000_items_uses_a_constant_number_of_queries` (aucune requête ajoutée) et
`tests/test_mcp_tools_lineage.py` :
`… uv run pytest tests/test_lineage.py tests/test_mcp_tools_lineage.py -q --basetemp=$SCRATCH/pt-deps`.

- [ ] **Step 5 : falsification** — remplacer temporairement `and node.get("type") != "static"` par
`and True` : `test_features_source_layer_is_an_edge_but_not_a_static_one` doit échouer. Restaurer.
Puis remplacer `node.get("service") == "core"` par `"service" in node` : le même test doit échouer
(source WMS). Restaurer.

- [ ] **Step 6 : commit**

```bash
git add core/app/lineage/service.py core/tests/test_lineage.py
git commit -m "feat(core): graphe complété : sources features, couches par URL, références vérifiables (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : analyse — rapport de dépendances et références indisponibles (C4), sans fuite

**Constats :** spec § 5 (C4), § 7.

**Files :**
- Create : `core/app/lineage/dependencies.py`, `core/tests/test_dependencies.py`

**Interfaces :**
- Consomme : `build_graph`, `_walk`, `_node`, `visible_nodes`, `Graph`, `NodeKey` (`app.lineage.service`).
- Produit : `RENDER_CONSUMERS`, `RENDERED`, `MAX_DEPTH = 5` ;
  `dependency_report(session: Session, user: User, root: NodeKey, *, graph: Graph | None = None) -> dict`
  renvoyant `{"target", "nodes", "edges", "hiddenCount", "sharingChecked", "truncated", "issues"}`
  (`truncated` : l'analyse s'est arrêtée à `MAX_DEPTH` alors qu'un objet lisible restait à
  parcourir — jamais confondu avec une référence indisponible) ;
  issue = `{"id", "code", "consumer": {"type","id"}, "dependency": dict | None, "ref": str | None,
  "audience": dict | None, "ownerName": str | None, "fix": dict | None}`.
- Consommé par : tâches 3, 5, 6, 7.

- [ ] **Step 1 : tests rouges** — `core/tests/test_dependencies.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DEPS (v0.6-M, D13b) : analyse des dépendances d'un item — incohérences et confidentialité.
Base PostGIS de test (core_db) ; configs insérées brutes (l'analyse lit le JSON stocké)."""

import json
import uuid

import pytest
from sqlalchemy import event

from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.db import init_db, make_engine, make_session_factory
from app.items.models import Item
from app.lineage import dependencies
from app.roles.repository import ensure_built_in_roles
from app.sharing import repository as sharing_repo
from app.sharing.models import CollectionShare, ItemShare
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role


@pytest.fixture()
def world(core_db):
    """alice (Créateur) possède l'essentiel ; bob (Lecteur) est membre du groupe « terrain » ;
    carol (Créateur) possède des objets qu'alice ne lit pas."""
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session, "tenant": tenant.id}
        for key, slug in (("alice", "creator"), ("bob", "reader"), ("carol", "creator")):
            user = get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=key,
                username=key,
                email=None,
                first_name="",
                last_name="",
            )
            set_user_role(
                s, tenant_id=tenant.id, user_id=user.id, role_id=roles[slug].id, role_slug=slug
            )
            ids[key] = user.id
        group = sharing_repo.create_group(s, tenant_id=tenant.id, name="terrain", created_by=ids["alice"])
        sharing_repo.add_member(
            s, tenant_id=tenant.id, group_id=group.id, user_id=ids["bob"], caller_id=ids["alice"]
        )
        ids["group"] = group.id
        s.commit()
    yield ids
    engine.dispose()


def item(s, w, kind, title, config, *, owner="alice", public=False, published=False) -> str:
    item_id = uuid.uuid4().hex
    s.add(
        Item(
            id=item_id,
            tenant_id=w["tenant"],
            owner_id=w[owner],
            resource_type=kind,
            title=title,
            is_public=public,
            is_published=published,
        )
    )
    s.flush()
    cfg_id = uuid.uuid4().hex
    s.add(Config(id=cfg_id, tenant_id=w["tenant"], kind=kind, item_id=item_id, current_version=1))
    s.add(ConfigRevision(tenant_id=w["tenant"], config_id=cfg_id, version=1, data=config))
    s.flush()
    return item_id


def collection(s, w, cid, *, owner="alice", public=False) -> str:
    s.add(
        Collection(
            id=cid,
            tenant_id=w["tenant"],
            owner_id=w[owner],
            table_name=cid,
            title=cid.capitalize(),
            pk_column="id",
            is_public=public,
        )
    )
    s.flush()
    return cid


def share_item(s, w, item_id, role="viewer"):
    s.add(ItemShare(item_id=item_id, group_id=w["group"], tenant_id=w["tenant"], role=role))
    s.flush()


def share_collection(s, w, cid, role="viewer"):
    s.add(CollectionShare(collection_id=cid, group_id=w["group"], tenant_id=w["tenant"], role=role))
    s.flush()


def map_config(*collection_ids):
    return {
        "kind": "map",
        "map": {"layers": [{"id": f"l{i}", "collectionId": c} for i, c in enumerate(collection_ids)]},
    }


def app_config(map_item_id):
    return {
        "kind": "app",
        "layout": {
            "type": "grid",
            "items": [
                {"id": "w1", "widget": "map", "x": 0, "y": 0, "w": 6, "h": 4,
                 "props": {"mapItemId": map_item_id}}
            ],
        },
    }


def report(w, who, root_id):
    with w["Session"]() as s:
        return dependencies.dependency_report(s, s.get(User, w[who]), ("item", root_id))


def codes(rep):
    return [(i["code"], i["consumer"]["id"], i["ref"]) for i in rep["issues"]]


def test_unavailable_reference_for_a_missing_collection(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config("disparue"))
        s.commit()
    rep = report(world, "alice", m)
    assert codes(rep) == [("unavailable_reference", m, "disparue")]
    assert rep["issues"][0]["dependency"] is None and rep["issues"][0]["fix"] is None


# Racine (kind, config(ref)) et objet de Carol illisible par alice que `ref` désigne. Les 3 premiers
# cas ne sont jamais signalés (clé hors DANGLING_KEYS / pipeline / URL), le 4e l'est : dans tous les
# cas la sortie doit être la même que la cible existe (illisible) ou non (relecture B1).
HIDDEN_CASES = {
    "pipeline_collection": (
        "pipeline",
        lambda ref: {"kind": "pipeline", "pipeline": {"nodes": [
            {"id": "w", "op": "writer.collection", "params": {"collectionId": ref}}]}},
        lambda s, w: collection(s, w, "secrete", owner="carol"),
    ),
    "dataset_source_pipeline": (
        "dataset",
        lambda ref: {"kind": "dataset", "dataset": {"sourcePipelineId": ref}},
        lambda s, w: item(s, w, "pipeline", "Pipeline de Carol", {"kind": "pipeline"}, owner="carol"),
    ),
    "map_url_layer": (
        "map",
        lambda ref: {"kind": "map", "map": {"layers": [
            {"id": "r", "url": f"https://h.test/api/v1/raster/{ref}/tiles/{{z}}/{{x}}/{{y}}"}]}},
        lambda s, w: item(s, w, "raster", "MNT de Carol", {"kind": "raster"}, owner="carol"),
    ),
    "app_map_widget": (
        "app",
        app_config,
        lambda s, w: item(s, w, "map", "Carte de Carol", map_config(), owner="carol"),
    ),
}


@pytest.mark.parametrize("case", sorted(HIDDEN_CASES))
def test_full_report_is_identical_for_absent_and_unreadable_targets(world, case):
    """Confidentialité (spec § 7) : le rapport ENTIER (nodes, edges, hiddenCount, sharingChecked,
    truncated, issues) est identique octet pour octet, aux ids près, qu'une référence désigne un
    objet existant illisible ou rien du tout."""
    kind, config, make_hidden = HIDDEN_CASES[case]
    with world["Session"]() as s:
        hidden = make_hidden(s, world)
        r_hidden = item(s, world, kind, "Racine", config(hidden))
        r_absent = item(s, world, kind, "Racine", config("absente"))
        s.commit()

    def normalized(root, ref):
        out = json.dumps(report(world, "alice", root), sort_keys=True)
        return out.replace(root, "R").replace(ref, "X")

    seen = normalized(r_hidden, hidden)
    assert seen == normalized(r_absent, "absente")
    assert "de Carol" not in seen
    signalled = case == "app_map_widget"
    assert ('"unavailable_reference"' in seen) is signalled


def test_never_descends_through_an_unreadable_consumer(world):
    with world["Session"]() as s:
        secret = item(s, world, "map", "Carte secrète", map_config("disparue"), owner="carol")
        a = item(s, world, "app", "App", app_config(secret))
        s.commit()
    rep = report(world, "alice", a)
    assert codes(rep) == [("unavailable_reference", a, secret)]  # rien sur « disparue »
    assert all(n["id"] != secret for n in rep["nodes"])


def test_upstream_nodes_are_readable_only_and_hidden_count_is_downstream_only(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles", public=True)
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True)
        item(s, world, "app", "App de Carol", app_config(m), owner="carol")  # dépendant illisible
        s.commit()
    rep = report(world, "alice", m)
    assert {(n["id"], n["direction"]) for n in rep["nodes"]} == {
        ("parcelles", "upstream"),
        (a, "downstream"),
    }
    assert rep["hiddenCount"] == 1
    assert {(e["from"]["id"], e["to"]["id"]) for e in rep["edges"]} == {(m, "parcelles"), (a, m)}


def test_alert_root_reports_its_unreadable_dataset(world):
    with world["Session"]() as s:
        ds = item(s, world, "dataset", "Jeu de Carol", {"kind": "dataset"}, owner="carol")
        al = item(s, world, "alert", "Alerte", {"kind": "alert", "alert": {"datasetItemId": ds}})
        s.commit()
    assert codes(report(world, "alice", al)) == [("unavailable_reference", al, ds)]


def _dataset_chain(s, w, n):
    """n jeux chaînés par crossFilterLinks (arête de rendu dataset -> dataset) ; ids[-1] = tête,
    ids[0] = queue, à la profondeur n - 1 de la tête."""
    ids = [item(s, w, "dataset", "J0", {"kind": "dataset"})]
    for i in range(1, n):
        ids.append(
            item(s, w, "dataset", f"J{i}", {"kind": "dataset", "dataset": {
                "crossFilterLinks": [{"targetDatasetId": ids[-1]}]}})
        )
    return ids


def test_depth_limit_is_truncated_never_a_false_unavailable_reference(world):
    """Les objets de profondeur MAX_DEPTH ont leurs références vérifiées contre des cibles de
    profondeur MAX_DEPTH + 1 : lisibles, elles ne sont pas « introuvables » ; l'arrêt est signalé
    par `truncated` (relecture, tâche 2)."""
    with world["Session"]() as s:
        ids = _dataset_chain(s, world, dependencies.MAX_DEPTH + 2)  # queue à la profondeur 6
        s.commit()
    deep = report(world, "alice", ids[-1])
    assert codes(deep) == [] and deep["truncated"] is True
    shallow = report(world, "alice", ids[-2])  # queue à la profondeur 5 : tout est parcouru
    assert codes(shallow) == [] and shallow["truncated"] is False


def test_report_uses_a_constant_number_of_queries(world):
    with world["Session"]() as s:
        collection(s, world, "big", public=True)
        maps = [item(s, world, "map", f"M{i}", map_config("big", "gone")) for i in range(300)]
        root = item(
            s,
            world,
            "app",
            "Racine",
            {"kind": "app", "layout": {"type": "grid", "items": [
                {"id": f"w{i}", "widget": "map", "x": 0, "y": 0, "w": 1, "h": 1,
                 "props": {"mapItemId": m}} for i, m in enumerate(maps)
            ]}},
        )
        for i in range(1700):
            item(s, world, "map", f"Autre {i}", map_config("big"))
        s.commit()
        user = s.get(User, world["alice"])
        statements: list[str] = []

        def _count(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(s.get_bind(), "before_cursor_execute", _count)
        rep = dependencies.dependency_report(s, user, ("item", root))
        event.remove(s.get_bind(), "before_cursor_execute", _count)
    assert len([i for i in rep["issues"] if i["code"] == "unavailable_reference"]) == 300
    # Une durée mesure la machine (piège n°7) : on compte les requêtes.
    assert len(statements) < 25, f"analyse sur 2 000 items : {len(statements)} requêtes"
```

- [ ] **Step 2 : constater l'échec** — `… uv run pytest tests/test_dependencies.py -q --basetemp=$SCRATCH/pt-deps`
Attendu : `ImportError: cannot import name 'dependencies' from 'app.lineage'`.

- [ ] **Step 3 : implémentation** — `core/app/lineage/dependencies.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DEPS (v0.6-M, décision D13b) : incohérences de dépendances d'un item et leurs correctifs.

Le partage reste strict (aucune lecture transitive) ; ce module DIT ce qui manque et propose de le
corriger sous les droits de l'acteur. Aucun second graphe : `app.lineage.service.build_graph`.

Règles (spec 2026-12-07-v06-m-moteur-dependances-design.md § 4-7) :
- arête « de rendu » = consommateur de RENDER_CONSUMERS vers une dépendance de RENDERED ;
  pipelines, alertes et rapports s'exécutent sous leur propriétaire : jamais de contrôle d'audience ;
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
    up = _walk(graph.uses, root, MAX_DEPTH + 1)
    down = _walk(graph.used_by, root, MAX_DEPTH)
    readable = visible_nodes(session, user, set(up) | set(down)) | {root}
    upstream = _walk(graph.uses, root, MAX_DEPTH, allowed=readable)
    nodes = {k: "upstream" for k in upstream}
    nodes.update({k: "downstream" for k in down if k in readable})
    members = {root, *nodes}
    edges = sorted((a, b) for a in members for b in graph.uses.get(a, ()) if b in members)
    visited, _via, truncated = _reach(graph, root, readable)
    issues = _unavailable(graph, visited, readable)
    return {
        "target": _node(graph, root),
        "nodes": [_node(graph, k, direction=d) for k, d in nodes.items()],
        "edges": [{"from": _ref(a), "to": _ref(b)} for a, b in edges],
        # Seuls les dépendants (aval) illisibles sont comptés : leur id n'est connu de personne.
        # Une dépendance amont illisible est une incohérence C4, jamais un compte (spec § 7).
        "hiddenCount": sum(1 for k in down if k not in readable),
        "sharingChecked": False,
        "truncated": truncated,
        "issues": issues,
    }
```

- [ ] **Step 4 : tests verts** — même commande. Attendu : 10 passed (dont 4 cas paramétrés).

- [ ] **Step 5 : falsification** — (a) dans `_reach`, retirer temporairement `d in readable and` :
`test_never_descends_through_an_unreadable_consumer` doit échouer (« disparue » apparaît). (b) Dans
`_unavailable`, réintroduire l'ancienne règle « toute arête vers un illisible est signalée »
(`refs |= {dep[1] for dep in graph.uses.get(consumer, ()) if dep not in readable}`) :
`test_full_report_is_identical_for_absent_and_unreadable_targets` doit échouer sur les cas
`pipeline_collection`, `dataset_source_pipeline` et `map_url_layer`. (c) Remplacer `MAX_DEPTH + 1`
par `MAX_DEPTH` dans `dependency_report` : `test_depth_limit_…` doit échouer (fausse
`unavailable_reference`). Restaurer après chaque essai.

- [ ] **Step 6 : commit**

```bash
git add core/app/lineage/dependencies.py core/tests/test_dependencies.py
git commit -m "feat(core): analyse des dépendances d'un item, références indisponibles sans fuite (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : analyse — partage manquant pour un groupe, le tenant, l'anonyme (C1-C3) et correctifs proposés

**Constats :** spec § 5 (C1-C3), § 6 (`grant`, `allowed`, `reason`, `broader`), § 7 (audiences).

**Files :**
- Modify : `core/app/lineage/dependencies.py`
- Test : `core/tests/test_dependencies.py` (ajouts)

**Interfaces :**
- Produit : issue `missing_access` avec `audience = {"type": "group"|"tenant"|"anonymous", "id": str|None, "name": str|None}`,
  `fix = {"id": "grant:<type>:<id>:<group:gid|tenant|anonymous>", "kind": "grant", "broader": bool, "allowed": bool, "reason": str|None}` ;
  `dependency_report(...)["sharingChecked"]` vrai si l'acteur peut gérer le partage de la racine.
- Consommé par : tâches 5, 6, 9, 11.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_dependencies.py` :

```python
def access(rep):
    return [
        (i["dependency"]["id"], i["audience"]["type"], i["fix"]["allowed"], i["fix"]["reason"])
        for i in rep["issues"]
        if i["code"] == "missing_access"
    ]


def test_group_missing_access_on_map_and_collection_transitively(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)
        s.commit()
    rep = report(world, "alice", a)
    assert rep["sharingChecked"] is True
    assert access(rep) == [(m, "group", True, None), ("parcelles", "group", True, None)]
    issue = rep["issues"][0]
    assert issue["audience"] == {"type": "group", "id": world["group"], "name": "terrain"}
    assert issue["fix"]["id"] == f"grant:item:{m}:group:{world['group']}"
    assert issue["consumer"]["id"] == a and issue["ownerName"] == "alice"


def test_share_or_public_dependency_satisfies_the_group(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles", public=True)
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        share_item(s, world, m)
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a, role="editor")
        s.commit()
    assert access(report(world, "alice", a)) == []


def test_tenant_and_anonymous_audiences(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True, published=True)
        s.commit()
    rep = report(world, "alice", a)
    assert access(rep) == [
        (m, "anonymous", True, None),  # publique pour le tenant, pas publiée
        ("parcelles", "tenant", True, None),
        ("parcelles", "anonymous", True, None),
    ]
    broader = {i["fix"]["id"]: i["fix"]["broader"] for i in rep["issues"]}
    assert broader["grant:collection:parcelles:tenant"] is True  # publique = anonyme aussi
    assert broader[f"grant:item:{m}:anonymous"] is False


def test_fix_not_allowed_without_share_right_on_the_dependency(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte de Carol", map_config(), owner="carol")
        s.add(ItemShare(item_id=m, group_id=world["group"], tenant_id=world["tenant"], role="viewer"))
        # alice lit la carte via un 2e groupe, sans pouvoir la partager
        g2 = sharing_repo.create_group(s, tenant_id=world["tenant"], name="lecteurs", created_by=world["carol"])
        sharing_repo.add_member(
            s, tenant_id=world["tenant"], group_id=g2.id, user_id=world["alice"], caller_id=world["carol"]
        )
        s.add(ItemShare(item_id=m, group_id=g2.id, tenant_id=world["tenant"], role="viewer"))
        a = item(s, world, "app", "App", app_config(m), public=True)
        s.commit()
    rep = report(world, "alice", a)
    assert access(rep) == [(m, "tenant", False, "share_required")]
    assert rep["issues"][0]["ownerName"] == "carol"


def custom_role(w, who, *privileges):
    """Rôle sur mesure : isole un privilège (le Lecteur n'a ni apps.manage ni maps.manage, ce qui
    masquerait le privilège testé derrière le contrôle de kind)."""
    with w["Session"]() as s:
        role = create_role(
            s, tenant_id=w["tenant"], name=f"r-{uuid.uuid4().hex[:6]}", privileges=list(privileges)
        )
        set_user_role(s, tenant_id=w["tenant"], user_id=w[who], role_id=role.id, role_slug=role.slug)
        s.commit()


def test_publish_fix_requires_items_publish(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob", published=True)
        s.commit()
    # bob possède les deux et détient les privilèges de kind, mais pas items.publish
    custom_role(world, "bob", "maps.manage", "apps.manage")
    assert access(report(world, "bob", a)) == [(m, "anonymous", False, "publish_rights_required")]


def test_grant_requires_the_kind_privilege_of_the_dependency(world):
    """Comme set_sharing_service (require_kind_privilege) : partager une carte exige maps.manage,
    sinon le correctif serait `allowed` puis finirait `rejected` (403 avalé)."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob")
        share_item(s, world, a)
        s.commit()
    custom_role(world, "bob", "apps.manage", "items.publish")
    assert access(report(world, "bob", a)) == [(m, "group", False, "share_required")]


def test_audiences_hidden_without_the_kind_privilege_on_root(world):
    """GET /sharing exige le privilège de kind de la racine : sans lui, pas d'audiences."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob")
        share_item(s, world, a)
        s.commit()
    rep = report(world, "bob", a)  # bob Lecteur : propriétaire mais sans apps.manage
    assert rep["sharingChecked"] is False and access(rep) == []
    assert "terrain" not in json.dumps(rep)


def test_audiences_hidden_without_share_right_on_root(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)  # bob lit l'app (viewer) sans pouvoir la partager
        share_item(s, world, m)
        # Nom distinctif : jamais un mot qui est aussi une clé du schéma (« direction » l'est,
        # sur chaque nœud du lignage).
        g_secret = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="Comité secret Zéphyr", created_by=world["alice"]
        )
        s.add(ItemShare(item_id=a, group_id=g_secret.id, tenant_id=world["tenant"], role="viewer"))
        s.commit()
    rep = report(world, "bob", a)
    assert rep["sharingChecked"] is False and access(rep) == []
    dumped = json.dumps(rep, ensure_ascii=False)
    assert "Comité secret Zéphyr" not in dumped and g_secret.id not in dumped


def test_pipeline_alert_report_edges_never_raise_access_issues(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        ds = item(s, world, "dataset", "Jeu", {"kind": "dataset", "dataset": {"source": "collection", "collectionId": "parcelles"}})
        al = item(s, world, "alert", "Alerte", {"kind": "alert", "alert": {"datasetItemId": ds}})
        share_item(s, world, al)
        s.commit()
    assert access(report(world, "alice", al)) == []
```

Imports à compléter en tête du fichier : `from app.roles.repository import create_role,
ensure_built_in_roles` (remplace l'import d'`ensure_built_in_roles` seul).

Et étendre `test_report_uses_a_constant_number_of_queries` : avant `s.commit()` de la boucle, ajouter
`share_item(s, world, root)` et `s.get(Item, root).is_published = True` (l'analyse des audiences entre
dans la mesure) ; relever son plafond à `< 30` (privilèges de kind : une requête au plus par
privilège distinct ; la propriété testée reste « constant »).

- [ ] **Step 2 : constater l'échec** — même commande. Attendu : les nouveaux tests échouent
(`sharingChecked` faux, `access(...) == []`), sauf `test_audiences_hidden_*` déjà verts tant que
`sharingChecked` vaut toujours `False` (ils ne deviennent probants qu'avec l'implémentation : voir
la falsification).

- [ ] **Step 3 : implémentation** — dans `core/app/lineage/dependencies.py` :

Imports (compléter) :

```python
from sqlalchemy import select

from app.items import repository as items_repo
from app.roles.guards import has_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can, decide
from app.sharing.models import CollectionShare, ItemShare, share_active
from app.sharing.repository import roles_for_collections, roles_for_items
```

Fonctions (avant `dependency_report`) :

```python
def _audiences(session: Session, user: User, root_id: str) -> list[dict[str, Any]] | None:
    """Audiences de la racine (groupes à partage actif, tenant, anonyme), ou None si l'acteur ne
    peut pas en gérer le partage : il ne voit pas ses groupes ailleurs (GET /sharing exige share)."""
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
    """C1-C3 : chaque dépendance de rendu lisible atteinte, pour chaque audience qui ne la lit pas."""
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
```

Dans `dependency_report`, remplacer `visited, _via, truncated = …` jusqu'au `return` exclu par :

```python
    visited, via, truncated = _reach(graph, root, readable)
    audiences = _audiences(session, user, root[1]) if root[0] == "item" else None
    issues = _missing_access(session, user, graph, via, audiences) if audiences else []
    issues += _unavailable(graph, visited, readable)
```

et `"sharingChecked": False` par `"sharingChecked": audiences is not None`.

- [ ] **Step 4 : tests verts** — `… uv run pytest tests/test_dependencies.py tests/test_lineage.py -q --basetemp=$SCRATCH/pt-deps`. Attendu : tout vert.

- [ ] **Step 5 : falsification** — (a) dans `_reads`, remplacer `and audience["type"] != "anonymous"`
par `and True` : `test_tenant_and_anonymous_audiences` doit échouer (la carte publique ne remonte plus
pour l'anonyme). (b) Retirer `and (is_col or graph.kinds[dep] in kinds_ok)` de `_shareable` :
`test_grant_requires_the_kind_privilege_of_the_dependency` doit échouer. (c) Retirer la garde de
privilège de kind de `_audiences` : `test_audiences_hidden_without_the_kind_privilege_on_root` doit
échouer. Restaurer après chaque essai.

- [ ] **Step 6 : commit**

```bash
git add core/app/lineage/dependencies.py core/tests/test_dependencies.py
git commit -m "feat(core): partage manquant pour un groupe, le tenant ou l'anonyme, correctifs proposés (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : services d'écriture réutilisables (partage de collection, publication, config par item)

**Constats :** spec § 6 (écritures réutilisées) ; piège n°14 (jumelles : la route et le correctif
doivent passer par le même code).

**Files :**
- Create : `core/app/collections/sharing.py`, `core/tests/test_write_services_deps.py`
- Modify : `core/app/collections/routes.py` (`put_sharing`, ~l.1185-1227) ;
  `core/app/items/service.py` (`update_item_service`) ; `core/app/configs/routes.py`
  (`update_config_by_item`, ~l.455-497 avant fusion UX)

**Interfaces :**
- Produit :
  - `app.collections.sharing.set_collection_sharing_service(session: Session, *, user: User, col: Collection, sharing: Sharing, actor_kind: str = "user", extra_payload: dict[str, object] | None = None) -> None` — exige `share` (403 `SHARE_ACCESS_REQUIRED`), `items.publish` si `public` change, 404 `GROUP_NOT_FOUND` si un groupe est étranger ; audit `collection.share`.
  - `update_item_service(..., extra_payload: dict[str, object] | None = None)` — fusionné dans le `payload` d'audit.
  - `app.configs.routes.save_config_by_item(session: Session, *, user: User, item_id: str, config: BuilderConfig, if_match: str | None, actor_kind: str = "user", extra_payload: dict[str, object] | None = None) -> ConfigRead` — corps exact de `PUT /configs/by-item` (gardes, validateurs dont `validate_map_references` d'UX, `If-Match`, audit `config.update`).
- Consommé par : tâche 5.

- [ ] **Step 1 : tests rouges** — `core/tests/test_write_services_deps.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DEPS tâche 4 : les écritures réutilisées par les correctifs gardent les gardes de leurs routes
et acceptent un complément d'audit (`fixedFrom`)."""

import uuid

import pytest
from sqlalchemy import select

from app.audit.models import AuditLog
from app.collections.models import Collection
from app.collections.sharing import set_collection_sharing_service
from app.configs.models import Config, ConfigRevision
from app.configs.routes import save_config_by_item
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.errors import ApiError
from app.items.models import Item
from app.items.schemas import ItemUpdatePatch
from app.items.service import update_item_service
from app.roles.repository import ensure_built_in_roles
from app.sharing import repository as sharing_repo
from app.sharing.schemas import GroupShare, Sharing
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role

MAP = {
    "kind": "map",
    "map": {"basemap": {"style": "/styles/vierge.json"}, "view": {"center": [2.0, 46.0], "zoom": 5}},
}


@pytest.fixture()
def w(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session, "tenant": tenant.id}
        for key, slug in (("alice", "creator"), ("bob", "reader")):
            u = get_or_create_user(
                s, tenant_id=tenant.id, oidc_sub=key, username=key, email=None,
                first_name="", last_name="",
            )
            set_user_role(s, tenant_id=tenant.id, user_id=u.id, role_id=roles[slug].id, role_slug=slug)
            ids[key] = u.id
        ids["group"] = sharing_repo.create_group(
            s, tenant_id=tenant.id, name="terrain", created_by=ids["alice"]
        ).id
        s.add(Collection(id="parcelles", tenant_id=tenant.id, owner_id=ids["alice"],
                         table_name="parcelles", title="Parcelles", pk_column="id"))
        ids["map"] = uuid.uuid4().hex
        s.add(Item(id=ids["map"], tenant_id=tenant.id, owner_id=ids["alice"],
                   resource_type="map", title="Carte"))
        s.flush()
        cfg = uuid.uuid4().hex
        s.add(Config(id=cfg, tenant_id=tenant.id, kind="map", item_id=ids["map"], current_version=1))
        s.add(ConfigRevision(tenant_id=tenant.id, config_id=cfg, version=1, data=MAP))
        s.commit()
    yield ids
    engine.dispose()


def _last_audit(s, action):
    return s.scalars(
        select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc())
    ).first()


def test_collection_sharing_service_adds_group_and_audits_extra_payload(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        col = s.get(Collection, "parcelles")
        set_collection_sharing_service(
            s, user=alice, col=col,
            sharing=Sharing(public=False, groups=[GroupShare(groupId=w["group"], role="viewer")]),
            extra_payload={"fixedFrom": "app-1"},
        )
        s.commit()
        audit = _last_audit(s, "collection.share")
        assert audit.payload["fixedFrom"] == "app-1"
        assert [g["groupId"] for g in audit.payload["groups"]] == [w["group"]]


def test_collection_sharing_service_refuses_without_share_or_publish(w):
    with w["Session"]() as s:
        bob = s.get(User, w["bob"])
        col = s.get(Collection, "parcelles")
        with pytest.raises(ApiError) as exc:
            set_collection_sharing_service(s, user=bob, col=col, sharing=Sharing(public=False, groups=[]))
        assert exc.value.status_code == 403
        col.owner_id = w["bob"]  # propriétaire mais sans items.publish
        with pytest.raises(ApiError) as exc:
            set_collection_sharing_service(s, user=bob, col=col, sharing=Sharing(public=True, groups=[]))
        assert exc.value.status_code == 403


def test_update_item_service_merges_extra_payload(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        update_item_service(
            s, item_id=w["map"], user=alice, patch=ItemUpdatePatch(isPublished=True),
            extra_payload={"fixedFrom": "app-1"},
        )
        s.commit()
        assert _last_audit(s, "item.publish").payload == {"fixedFrom": "app-1"}


def test_save_config_by_item_keeps_if_match_and_audits(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        cfg = BuilderConfig.model_validate(MAP)
        saved = save_config_by_item(
            s, user=alice, item_id=w["map"], config=cfg, if_match='"1"',
            extra_payload={"fixedFrom": "app-1"},
        )
        assert saved.version == 2
        with pytest.raises(ApiError) as exc:  # version périmée
            save_config_by_item(s, user=alice, item_id=w["map"], config=cfg, if_match='"1"')
        assert exc.value.status_code == 412
        s.commit()
        assert _last_audit(s, "config.update").payload == {"fixedFrom": "app-1"}
```

- [ ] **Step 2 : constater l'échec** — `… uv run pytest tests/test_write_services_deps.py -q --basetemp=$SCRATCH/pt-deps`
Attendu : `ModuleNotFoundError: No module named 'app.collections.sharing'`.

- [ ] **Step 3 : service de partage de collection** — `core/app/collections/sharing.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Écriture du partage d'une collection, extraite de PUT /collections/{id}/sharing pour être
réutilisée telle quelle par les correctifs de dépendances (DEPS, piège n°14 : une seule garde)."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as repo
from app.collections.models import Collection
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can
from app.sharing.schemas import Sharing
from app.users.models import User


def set_collection_sharing_service(
    session: Session,
    *,
    user: User,
    col: Collection,
    sharing: Sharing,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> None:
    """`col` a déjà été lue sous les droits de `user` (404 sinon, côté appelant)."""
    if not can(
        session,
        user_id=user.id,
        action="share",
        item=repo.get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(403, ErrorCode.SHARE_ACCESS_REQUIRED, "share access required")
    if sharing.public != col.is_public:
        require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # ARC-07
    ok = repo.set_collection_sharing(
        session,
        tenant_id=user.tenant_id,
        collection_id=col.id,
        groups=[
            (g.groupId, g.role, sharing_repo.to_naive_utc(g.expiresAt)) for g in sharing.groups
        ],
    )
    if not ok:
        # Même statut/détail que le chemin items : ne jamais révéler l'existence d'un groupe d'un
        # autre tenant. is_public n'est muté qu'après validation.
        raise ApiError(404, ErrorCode.GROUP_NOT_FOUND, "group not found")
    col.is_public = sharing.public
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind=actor_kind,
        action="collection.share",
        object_type="collection",
        object_id=col.id,
        payload={
            "public": sharing.public,
            "groups": [g.model_dump(mode="json", exclude={"name"}) for g in sharing.groups],
            **(extra_payload or {}),
        },
    )
```

Dans `core/app/collections/routes.py`, `put_sharing` devient (imports : ajouter
`from app.collections.sharing import set_collection_sharing_service`) :

```python
@router.put("/collections/{collection_id}/sharing", response_model=Sharing)
def put_sharing(
    collection_id: str,
    body: Sharing,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections
    )
    set_collection_sharing_service(session, user=user, col=col, sharing=body)
    return {
        "public": col.is_public,
        "groups": [{"groupId": g.groupId, "role": g.role} for g in body.groups],
    }
```

(`model_dump(mode="json")` remplace `model_dump()` dans l'audit : `expiresAt` devient une chaîne ISO,
sérialisable en JSONB ; vérifier que `tests/test_collections_sharing*.py` restent verts.) Aucun test
existant n'asserte la réponse ni ce passage : ajouter à `tests/test_collections_sharing_routes.py` un
test de non-régression REST — `PUT /v1/collections/{id}/sharing` avec un groupe à échéance
(`expiresAt`) → 200, corps exactement `{"public": …, "groups": [{"groupId": …, "role": …}]}`, et
dernier audit `collection.share` dont `payload["groups"][0]["expiresAt"]` est une `str` ISO (reprendre
la fixture/client du fichier).

- [ ] **Step 4 : `extra_payload` de publication** — dans `core/app/items/service.py`,
`update_item_service` : ajouter le paramètre `extra_payload: dict[str, object] | None = None` après
`actor_kind`, et remplacer `payload={},` de son `write_audit` par `payload={**(extra_payload or {})},`.

- [ ] **Step 5 : `save_config_by_item`** — dans `core/app/configs/routes.py`, juste au-dessus de
`@router.put("/configs/by-item/{item_id}", …)`, créer la fonction en **déplaçant tel quel** le corps
actuel de `update_config_by_item` (gardes, tous les `_validate_*`, `validate_map_references` posé par
UX, `_update_guarded`), avec ces deux seules différences dans le `write_audit` final :
`actor_kind=actor_kind` et `payload={**(extra_payload or {})}`. Signature :

```python
def save_config_by_item(
    session: Session,
    *,
    user: User,
    item_id: str,
    config: BuilderConfig,
    if_match: str | None,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> ConfigRead:
    """Corps de PUT /configs/by-item/{id}, réutilisé par les correctifs de dépendances (DEPS)."""
    _require_access(session, user=user, item_id=item_id, action="write")
    existing = repo.get_config_by_item(session, item_id)
    if existing is None:
        raise ApiError(404, ErrorCode.CONFIG_NOT_FOUND, "config not found")
    ...  # ← le reste du corps actuel, à l'identique, jusqu'au `return result`
```

La route devient :

```python
@router.put("/configs/by-item/{item_id}", response_model=ConfigRead)
def update_config_by_item(
    item_id: str,
    config: BuilderConfig,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    if_match: str | None = Header(default=None),
) -> ConfigRead:
    return save_config_by_item(session, user=user, item_id=item_id, config=config, if_match=if_match)
```

(Le `...` ci-dessus désigne un **déplacement** de lignes existantes, pas du code à écrire : relire le
corps réel après la fusion d'UX et de H, qui y ajoute peut-être une migration `schemaVersion`.)
Emplacement : `save_config_by_item` reste dans `configs/routes.py` à côté des helpers qu'il appelle
(`_require_access`, `_validate_*`, `_update_guarded`, tous privés à ce module) ; les déplacer dans
`app/configs/service.py` élargirait le diff et le conflit avec H. Si H a déjà déplacé ces helpers
dans `service.py`, y placer `save_config_by_item` aussi (et l'importer de là en tâche 5).

- [ ] **Step 6 : tests verts** —
`… uv run pytest tests/test_write_services_deps.py tests/test_configs_if_match.py tests/test_configs_privilege_guard.py tests/test_configs_rollback_validation.py tests/test_sharing_routes.py tests/test_collections_sharing_routes.py tests/test_p14_sharing_guards.py -q --basetemp=$SCRATCH/pt-deps`. Attendu : tout vert. Si le style `/styles/vierge.json` est refusé par la validation
de carte, reprendre la valeur de fond d'un test existant (`grep -rn '"basemap"' core/tests | head -3`).

- [ ] **Step 7 : falsification** — retirer temporairement le `if not can(...)` du service :
`test_collection_sharing_service_refuses_without_share_or_publish` doit échouer. Restaurer.

- [ ] **Step 8 : commit**

```bash
git add core/app/collections/sharing.py core/app/collections/routes.py core/app/items/service.py \
  core/app/configs/routes.py core/tests/test_write_services_deps.py
git commit -m "refactor(core): services de partage de collection et d'écriture de config réutilisables (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : correctifs — `apply_fixes` (grant, remove_reference), savepoint par correctif, audit `fixedFrom`

**Constats :** spec § 6 (tableau des correctifs, « jamais »), § 7.

**Files :**
- Modify : `core/app/lineage/dependencies.py`
- Test : `core/tests/test_dependencies.py` (ajouts)

**Interfaces :**
- Consomme : `set_sharing_service(…, extra_payload=…)`, `get_sharing_service` (`app.items.service`, UX) ;
  `update_item_service(…, extra_payload=…)`, `set_collection_sharing_service`, `save_config_by_item`
  (tâche 4) ; `map_item_ids` (`app.configs.map_widgets`, UX) ; `widget_nodes`.
- Produit : `apply_fixes(session: Session, user: User, root_id: str, fix_ids: list[str], *, actor_kind: str = "user", graph: Graph | None = None, allow_broader: bool = True) -> dict`
  → `{"applied": list[str], "skipped": list[{"fixId": str, "reason": str}]}`,
  `reason ∈ {"not_offered", "share_required", "publish_rights_required", "write_required", "broader_not_allowed", "rejected"}`
  (`broader_not_allowed` : seulement si `allow_broader=False`, cas du MCP sans `allowBroader`) ;
  fix `remove_reference` : `{"id": "unref:<consumer>:<ref>", "kind": "remove_reference", "broader": False, "allowed": bool, "reason": "write_required" | None}`.
- Consommé par : tâches 6, 7, 11.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_dependencies.py` :

```python
from app.audit.models import AuditLog
from app.configs.repository import get_config_by_item
from app.error_codes import ErrorCode
from app.errors import ApiError

BASE = {"basemap": {"style": "/styles/vierge.json"}, "view": {"center": [2.0, 46.0], "zoom": 5}}


def valid_map(*layers):
    return {"kind": "map", "map": {**BASE, "layers": [
        {"id": f"l{i}", "title": f"Couche {i}", "kind": "vector", "collectionId": c}
        for i, c in enumerate(layers)
    ]}}


def apply(w, who, root, fix_ids):
    with w["Session"]() as s:
        res = dependencies.apply_fixes(s, s.get(User, w[who]), root, fix_ids)
        s.commit()
    return res


def group_ids(w, item_id):
    with w["Session"]() as s:
        return {(sh.group_id, sh.role) for sh in sharing_repo.list_shares(s, item_id=item_id)}


def last_audit(w, action):
    with w["Session"]() as s:
        return s.scalars(
            select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc())
        ).first()


def test_grant_group_adds_viewer_and_never_retracts(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        g2 = sharing_repo.create_group(s, tenant_id=world["tenant"], name="éditeurs", created_by=world["alice"])
        s.add(ItemShare(item_id=m, group_id=g2.id, tenant_id=world["tenant"], role="editor"))
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)
        s.commit()
    fix = f"grant:item:{m}:group:{world['group']}"
    assert apply(world, "alice", a, [fix]) == {"applied": [fix], "skipped": []}
    assert group_ids(world, m) == {(g2.id, "editor"), (world["group"], "viewer")}
    assert last_audit(world, "item.share").payload["fixedFrom"] == a
    assert access(report(world, "alice", a)) == []


def test_grant_tenant_on_collection_makes_it_public(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True)
        s.commit()
    res = apply(world, "alice", a, ["grant:collection:parcelles:tenant"])
    assert res["applied"] == ["grant:collection:parcelles:tenant"]
    with world["Session"]() as s:
        assert s.get(Collection, "parcelles").is_public is True
    assert last_audit(world, "collection.share").payload["fixedFrom"] == a


def test_grant_anonymous_publishes_the_item(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", app_config(m), published=True)
        s.commit()
    apply(world, "alice", a, [f"grant:item:{m}:anonymous"])
    with world["Session"]() as s:
        assert s.get(Item, m).is_published is True
    assert last_audit(world, "item.publish").payload == {"fixedFrom": a}


def test_forged_and_not_allowed_fix_ids_are_skipped(world):
    with world["Session"]() as s:
        theirs = item(s, world, "map", "Carte de Carol", map_config(), owner="carol")
        a = item(s, world, "app", "App", app_config(theirs), public=True)
        s.commit()
    forged = f"grant:item:{theirs}:group:{world['group']}"  # jamais proposé
    res = apply(world, "alice", a, [forged, forged])
    assert res == {"applied": [], "skipped": [{"fixId": forged, "reason": "not_offered"}]}
    assert group_ids(world, theirs) == set()


def test_each_fix_runs_in_its_own_savepoint(world, monkeypatch):
    with world["Session"]() as s:
        m1 = item(s, world, "map", "Carte 1", map_config())
        m2 = item(s, world, "map", "Carte 2", map_config())
        a = item(s, world, "app", "App", {
            "kind": "app", "layout": {"type": "grid", "items": [
                {"id": "w1", "widget": "map", "x": 0, "y": 0, "w": 1, "h": 1, "props": {"mapItemId": m1}},
                {"id": "w2", "widget": "map", "x": 1, "y": 0, "w": 1, "h": 1, "props": {"mapItemId": m2}},
            ]}})
        share_item(s, world, a)
        s.commit()
    real = dependencies.set_sharing_service

    def flaky(session, *, item_id, **kw):
        real(session, item_id=item_id, **kw)
        if item_id == m2:  # échec APRÈS écriture : le savepoint doit l'annuler
            raise ApiError(409, ErrorCode.NOT_FOUND, "boom")

    monkeypatch.setattr(dependencies, "set_sharing_service", flaky)
    f1, f2 = (f"grant:item:{m}:group:{world['group']}" for m in (m1, m2))
    assert apply(world, "alice", a, [f1, f2]) == {
        "applied": [f1],
        "skipped": [{"fixId": f2, "reason": "rejected"}],
    }
    assert group_ids(world, m1) == {(world["group"], "viewer")}
    assert group_ids(world, m2) == set()


def test_remove_unavailable_layer_from_a_map(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", valid_map("disparue", "parcelles"))
        s.commit()
    issue = report(world, "alice", m)["issues"][0]
    assert issue["fix"] == {
        "id": f"unref:{m}:disparue", "kind": "remove_reference",
        "broader": False, "allowed": True, "reason": None,
    }
    assert apply(world, "alice", m, [f"unref:{m}:disparue"])["applied"] == [f"unref:{m}:disparue"]
    with world["Session"]() as s:
        cfg = get_config_by_item(s, m)
    assert cfg.version == 2 and [l.collectionId for l in cfg.config.map.layers] == ["parcelles"]
    assert last_audit(world, "config.update").payload == {"fixedFrom": m, "removedRef": "disparue"}
    assert report(world, "alice", m)["issues"] == []


def test_remove_unreadable_map_reference_from_an_app_widget(world):
    with world["Session"]() as s:
        theirs = item(s, world, "map", "Carte de Carol", valid_map(), owner="carol")
        a = item(s, world, "app", "App", app_config(theirs))
        s.commit()
    fix = f"unref:{a}:{theirs}"
    assert apply(world, "alice", a, [fix])["applied"] == [fix]
    with world["Session"]() as s:
        layout = get_config_by_item(s, a).config.layout
    assert "mapItemId" not in layout.items[0].props


def test_remove_fix_needs_write_and_is_absent_for_data_sources(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", valid_map("disparue"), public=True)
        a = item(s, world, "app", "App", {
            "kind": "app", "layout": {"type": "grid", "items": []},
            "dataSources": [{"id": "d", "type": "features", "service": "core", "layer": "x", "datasetId": "gone"}],
        })
        s.commit()
    assert report(world, "bob", m)["issues"][0]["fix"]["reason"] == "write_required"
    assert [i["fix"] for i in report(world, "alice", a)["issues"]] == [None]
    # propriétaire mais sans maps.manage (Lecteur) : save_config_by_item le refuserait
    with world["Session"]() as s:
        own = item(s, world, "map", "Carte de Bob", valid_map("disparue"), owner="bob")
        s.commit()
    assert report(world, "bob", own)["issues"][0]["fix"]["reason"] == "write_required"


@pytest.mark.parametrize("breakage", ["validation", "integrity"])
def test_non_api_errors_reject_one_fix_and_keep_the_others(world, monkeypatch, breakage):
    """Une config stockée antérieure au schéma strict (ValidationError) ou une course d'écriture
    (IntegrityError) rejette CE correctif, sans 500 ni perte des correctifs déjà appliqués."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", {
            "kind": "app", "layout": {"type": "grid", "items": [
                {"id": "w1", "widget": "map", "x": 0, "y": 0, "w": 1, "h": 1, "props": {"mapItemId": m}},
                {"id": "w2", "widget": "map", "x": 1, "y": 0, "w": 1, "h": 1,
                 "props": {"mapItemId": "disparue"}},
            ]}})
        share_item(s, world, a)
        s.commit()
    if breakage == "validation":
        monkeypatch.setattr(dependencies, "_strip", lambda kind, data, ref: {"kind": "app", "layout": "x"})
    else:
        def boom(*args, **kwargs):
            raise IntegrityError("UPDATE configs", {}, Exception("course"))

        monkeypatch.setattr(dependencies, "save_config_by_item", boom)
    grant, unref = f"grant:item:{m}:group:{world['group']}", f"unref:{a}:disparue"
    assert apply(world, "alice", a, [grant, unref]) == {
        "applied": [grant],
        "skipped": [{"fixId": unref, "reason": "rejected"}],
    }
    assert group_ids(world, m) == {(world["group"], "viewer")}


def test_broader_fix_is_skipped_unless_explicitly_allowed(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        s.commit()
    fix = "grant:collection:parcelles:tenant"
    with world["Session"]() as s:
        res = dependencies.apply_fixes(s, s.get(User, world["alice"]), m, [fix], allow_broader=False)
        s.commit()
    assert res == {"applied": [], "skipped": [{"fixId": fix, "reason": "broader_not_allowed"}]}
    with world["Session"]() as s:
        assert s.get(Collection, "parcelles").is_public is False
```

Compléter les imports en tête du fichier : `from sqlalchemy import event, select` (remplace
`from sqlalchemy import event`) et `from sqlalchemy.exc import IntegrityError`. Dans `test_unavailable_reference_for_a_missing_collection`
(tâche 2), la carte d'alice est désormais corrigeable : remplacer
`and rep["issues"][0]["fix"] is None` par `and rep["issues"][0]["fix"]["kind"] == "remove_reference"`.

- [ ] **Step 2 : constater l'échec** — `… uv run pytest tests/test_dependencies.py -q --basetemp=$SCRATCH/pt-deps`
Attendu : `AttributeError: module 'app.lineage.dependencies' has no attribute 'apply_fixes'`.

- [ ] **Step 3 : implémentation** — dans `core/app/lineage/dependencies.py`, imports à ajouter :

```python
import copy

from pydantic import ValidationError
from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError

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
from app.items.schemas import ItemUpdatePatch
from app.items.service import get_sharing_service, set_sharing_service, update_item_service
from app.lineage.service import extract_refs
from app.sharing.schemas import GroupShare, Sharing
```

Fonctions (avant `dependency_report`) :

```python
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
            and graph.kinds.get(("item", i["consumer"]["id"])) in ("map", "app", "dashboard", "site")
        }
    )
    if not consumers:
        return
    data = dict(
        session.execute(
            select(Config.item_id, ConfigRevision.data)
            .join(
                ConfigRevision,
                and_(
                    ConfigRevision.config_id == Config.id,
                    ConfigRevision.version == Config.current_version,
                ),
            )
            .where(Config.tenant_id == user.tenant_id, Config.item_id.in_(consumers))
        ).all()
    )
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
```

Dans `dependency_report`, après `issues += _unavailable(...)` : `_attach_remove_fixes(session, user, graph, issues)`.

Puis, en fin de module :

```python
def _apply_grant(
    session: Session, user: User, root_id: str, issue: dict[str, Any], actor_kind: str
) -> None:
    dep, audience = issue["dependency"], issue["audience"]
    payload: dict[str, object] = {"fixedFrom": root_id}
    viewer = [GroupShare(groupId=audience["id"], role="viewer")] if audience["type"] == "group" else []
    if dep["type"] == "item":
        if audience["type"] == "anonymous":
            update_item_service(
                session, item_id=dep["id"], user=user, patch=ItemUpdatePatch(isPublished=True),
                actor_kind=actor_kind, extra_payload=payload,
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
    col = collections_repo.get_collection(session, tenant_id=user.tenant_id, collection_id=dep["id"])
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
                *(GroupShare(groupId=s.group_id, role=s.role, expiresAt=s.expires_at) for s in existing),
                *viewer,
            ],
        ),
        actor_kind=actor_kind,
        extra_payload=payload,
    )


def _apply_remove(
    session: Session, user: User, root_id: str, issue: dict[str, Any], actor_kind: str
) -> None:
    cid, ref = issue["consumer"]["id"], issue["ref"]
    record = configs_repo.get_config_by_item(session, cid)
    if record is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    raw = record.config.model_dump(mode="json", by_alias=True)
    save_config_by_item(
        session,
        user=user,
        item_id=cid,
        config=BuilderConfig.model_validate(_strip(record.kind, raw, ref)),
        if_match=f'"{record.version}"',
        actor_kind=actor_kind,
        extra_payload={"fixedFrom": root_id, "removedRef": ref},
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
    ou périmé est `not_offered`). Un savepoint par correctif ; chaque écriture passe par le service
    de sa route (mêmes gardes, audit + `fixedFrom`). Jamais de retrait de partage.
    `allow_broader=False` (MCP sans `allowBroader`) saute les correctifs `broader`."""
    rep = dependency_report(session, user, ("item", root_id), graph=graph)
    offered = {i["fix"]["id"]: i for i in rep["issues"] if i["fix"] is not None}
    applied: list[str] = []
    skipped: list[dict[str, str]] = []
    for fix_id in dict.fromkeys(fix_ids):
        issue = offered.get(fix_id)
        if issue is None:
            skipped.append({"fixId": fix_id, "reason": "not_offered"})
            continue
        if not issue["fix"]["allowed"]:
            skipped.append({"fixId": fix_id, "reason": issue["fix"]["reason"]})
            continue
        if issue["fix"]["broader"] and not allow_broader:
            skipped.append({"fixId": fix_id, "reason": "broader_not_allowed"})
            continue
        try:
            with session.begin_nested():
                if issue["fix"]["kind"] == "grant":
                    _apply_grant(session, user, root_id, issue, actor_kind)
                else:
                    _apply_remove(session, user, root_id, issue, actor_kind)
        except (ApiError, ValidationError, IntegrityError):
            # ValidationError : config stockée antérieure au schéma strict (« stricte à l'écriture
            # seulement ») ; IntegrityError : course d'écriture. Le savepoint annule CE correctif,
            # les autres restent appliqués (jamais de 500 qui défait tout le lot).
            skipped.append({"fixId": fix_id, "reason": "rejected"})
            continue
        applied.append(fix_id)
    return {"applied": applied, "skipped": skipped}
```

Le plafond de `test_report_uses_a_constant_number_of_queries` (déjà `< 30` depuis la tâche 3) doit
tenir avec les 2 requêtes des correctifs de retrait ; s'il est dépassé, chercher la requête par objet
(N+1) plutôt que relever le plafond. La spec § 9 dit déjà « < 30 ».

- [ ] **Step 4 : tests verts** — `… uv run pytest tests/test_dependencies.py tests/test_write_services_deps.py tests/test_lineage.py -q --basetemp=$SCRATCH/pt-deps`. Attendu : tout vert.

- [ ] **Step 5 : falsification** — dans `apply_fixes`, remplacer `offered.get(fix_id)` par un
recalcul qui accepte tout id `grant:` forgé (`issue = offered.get(fix_id) or {"fix": {"kind": "grant", "allowed": True}, …}`) :
`test_forged_and_not_allowed_fix_ids_are_skipped` doit échouer. Retirer aussi temporairement
`with session.begin_nested():` : `test_each_fix_runs_in_its_own_savepoint` doit échouer. Réduire
l'`except` à `ApiError` : `test_non_api_errors_…` doit échouer (2 cas). Retirer la garde
`allow_broader` : `test_broader_fix_is_skipped_unless_explicitly_allowed` doit échouer. Restaurer.

- [ ] **Step 6 : contrat de couches** — `cd core && uv run lint-imports` : `app.lineage` importe
`app.collections`, `app.configs`, `app.items`, `app.sharing` (tous en dessous dans le contrat) ; attendu : vert.

- [ ] **Step 7 : commit**

```bash
git add core/app/lineage/dependencies.py core/tests/test_dependencies.py
git commit -m "feat(core): correctifs de dépendances appliqués sous les droits de l'acteur, audités (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : routes REST `GET …/dependencies` et `POST …/dependencies/fixes`, OpenAPI, inventaire

**Constats :** spec § 8.1 ; pièges n°1 (OpenAPI/types), porte CI de l'inventaire.

**Files :**
- Modify : `core/app/lineage/routes.py`, `core/openapi.json` (régénéré), `shell/src/api/generated/core-schema.d.ts` (régénéré), `docs/revue/inventaire-fonctionnalites.jsonl`
- Test : `core/tests/test_dependencies_routes.py` (créé)

**Interfaces :**
- Consomme : `dependency_report`, `apply_fixes` (tâches 2-5), `_resolve` (routes existantes).
- Produit : modèles `AudienceRead`, `FixRead`, `IssueRead`, `DependencyReportRead(LineageRead)`,
  `FixRequest {fixIds: list[str], 1..100}`, `SkippedFixRead`, `FixResultRead` ; routes
  `GET /v1/items/{item_id}/dependencies`, `POST /v1/items/{item_id}/dependencies/fixes`
  (`forbid_api_key`).
- Consommé par : tâches 8, 12.

- [ ] **Step 1 : tests rouges** — `core/tests/test_dependencies_routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DEPS : routes REST de l'analyse et des correctifs (mêmes règles que le service)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items.models import Item
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role


@pytest.fixture()
def w(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session}
        for key, slug in (("alice", "creator"), ("bob", "reader")):
            u = get_or_create_user(
                s, tenant_id=tenant.id, oidc_sub=key, username=key, email=None,
                first_name="", last_name="",
            )
            set_user_role(s, tenant_id=tenant.id, user_id=u.id, role_id=roles[slug].id, role_slug=slug)
            ids[key] = u.id
        s.add(Collection(id="parcelles", tenant_id=tenant.id, owner_id=ids["alice"],
                         table_name="parcelles", title="Parcelles", pk_column="id"))
        for key, kind, data, public in (
            ("map", "map", {"kind": "map", "map": {"layers": [{"id": "l", "collectionId": "parcelles"}]}}, True),
        ):
            ids[key] = uuid.uuid4().hex
            s.add(Item(id=ids[key], tenant_id=tenant.id, owner_id=ids["alice"],
                       resource_type=kind, title="Carte", is_public=public))
            s.flush()
            cfg = uuid.uuid4().hex
            s.add(Config(id=cfg, tenant_id=tenant.id, kind=kind, item_id=ids[key], current_version=1))
            s.add(ConfigRevision(tenant_id=tenant.id, config_id=cfg, version=1, data=data))
        s.commit()
    yield ids
    engine.dispose()


def client(w, who):
    app = create_app()

    def override_session():
        with request_scoped_session(w["Session"]) as session:
            yield session

    with w["Session"]() as s:
        user = s.get(User, w[who])
    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    return TestClient(app)


def test_get_dependencies_reports_issue_and_lineage(w):
    body = client(w, "alice").get(f"/v1/items/{w['map']}/dependencies").json()
    assert body["sharingChecked"] is True and body["truncated"] is False
    assert [n["id"] for n in body["nodes"]] == ["parcelles"]
    (issue,) = body["issues"]
    assert issue["code"] == "missing_access" and issue["audience"]["type"] == "tenant"
    assert issue["fix"]["id"] == "grant:collection:parcelles:tenant" and issue["fix"]["broader"] is True


def test_post_fixes_applies_and_reports(w):
    c = client(w, "alice")
    r = c.post(f"/v1/items/{w['map']}/dependencies/fixes",
               json={"fixIds": ["grant:collection:parcelles:tenant", "nope"]})
    assert r.status_code == 200
    assert r.json() == {
        "applied": ["grant:collection:parcelles:tenant"],
        "skipped": [{"fixId": "nope", "reason": "not_offered"}],
    }
    assert c.get(f"/v1/items/{w['map']}/dependencies").json()["issues"] == []


def test_unreadable_item_is_404_and_body_is_bounded(w):
    with w["Session"]() as s:
        s.get(Item, w["map"]).is_public = False
        s.commit()
    bob = client(w, "bob")
    assert bob.get(f"/v1/items/{w['map']}/dependencies").status_code == 404
    assert bob.post(f"/v1/items/{w['map']}/dependencies/fixes", json={"fixIds": ["x"]}).status_code == 404
    alice = client(w, "alice")
    assert alice.post(f"/v1/items/{w['map']}/dependencies/fixes", json={"fixIds": []}).status_code == 422
    too_many = {"fixIds": [str(i) for i in range(101)]}
    assert alice.post(f"/v1/items/{w['map']}/dependencies/fixes", json=too_many).status_code == 422
```

- [ ] **Step 2 : constater l'échec** — `… uv run pytest tests/test_dependencies_routes.py -q --basetemp=$SCRATCH/pt-deps`. Attendu : 404 sur `/dependencies` (route absente).

- [ ] **Step 3 : implémentation** — dans `core/app/lineage/routes.py` :

Imports : `from app.auth.dependency import forbid_api_key, get_current_user` (remplace l'import
actuel) et `from app.lineage import dependencies, service`.

Modèles (après `LineageRead`) :

```python
class AudienceRead(BaseModel):
    type: Literal["group", "tenant", "anonymous"]
    id: str | None = None  # groupe
    name: str | None = None


class FixRead(BaseModel):
    id: str
    kind: Literal["grant", "remove_reference"]
    broader: bool  # le correctif ouvre plus large que l'audience (collection publique = anonyme)
    allowed: bool
    reason: Literal["share_required", "publish_rights_required", "write_required"] | None


class IssueRead(BaseModel):
    id: str
    code: Literal["missing_access", "unavailable_reference"]
    consumer: NodeRef
    dependency: NodeRead | None  # null pour une référence indisponible (jamais de titre)
    ref: str | None  # id brut, seulement pour une référence indisponible
    audience: AudienceRead | None
    ownerName: str | None
    fix: FixRead | None


class DependencyReportRead(LineageRead):
    sharingChecked: bool  # faux : l'acteur ne gère pas le partage, audiences non calculées
    truncated: bool  # analyse arrêtée à la profondeur 5 (≠ référence indisponible)
    issues: list[IssueRead]


class FixRequest(BaseModel):
    fixIds: list[str] = Field(min_length=1, max_length=100)


class SkippedFixRead(BaseModel):
    fixId: str
    reason: Literal[
        "not_offered",
        "share_required",
        "publish_rights_required",
        "write_required",
        "broader_not_allowed",  # MCP sans allowBroader seulement ; jamais émis par REST
        "rejected",
    ]


class FixResultRead(BaseModel):
    applied: list[str]
    skipped: list[SkippedFixRead]
```

Routes (en fin de fichier) :

```python
@router.get("/items/{item_id}/dependencies", response_model=DependencyReportRead)
def item_dependencies(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    """DEPS (D13b) : lignage + incohérences de dépendances + correctifs proposés à l'acteur."""
    key: NodeKey = ("item", item_id)
    return dependencies.dependency_report(session, user, key, graph=_resolve(session, user, key))


@router.post(
    "/items/{item_id}/dependencies/fixes",
    response_model=FixResultRead,
    dependencies=[Depends(forbid_api_key)],  # comme les liens de partage : session interactive
)
def item_dependency_fixes(
    item_id: str,
    body: FixRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    """Applique les correctifs encore proposés, sous les droits de l'acteur (jamais de retrait)."""
    key: NodeKey = ("item", item_id)
    graph = _resolve(session, user, key)
    return dependencies.apply_fixes(session, user, item_id, body.fixIds, graph=graph)
```

Mettre à jour la docstring du module (« … + GET …/dependencies et POST …/dependencies/fixes (DEPS) »).
Le routeur est déjà monté dans `app/main.py` : rien à y changer (vérifier
`grep -n "lineage" core/app/main.py`).

- [ ] **Step 4 : tests verts** — `… uv run pytest tests/test_dependencies_routes.py tests/test_lineage.py -q --basetemp=$SCRATCH/pt-deps`.

- [ ] **Step 5 : régénérer OpenAPI + types TS** (incantation `CLAUDE.md` § Commandes) :

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types
git diff --stat -- ../core/openapi.json src/api/generated/core-schema.d.ts
```

Attendu : les deux fichiers changent (2 chemins, 7 schémas). Si H a remplacé l'export (tous les
flags), utiliser la commande de `ci.yml`, job `api-types-drift`.

- [ ] **Step 6 : inventaire** — ajouter une ligne à `docs/revue/inventaire-fonctionnalites.jsonl`
(une seule ligne JSON ; la ligne MCP est complétée à la tâche 7) :

```json
{"id": "catalogue-dependances-incoherences-et-correctifs", "domaine": "Catalogue/Items", "fonctionnalite": "Moteur de dépendances : incohérences et correctifs confirmés", "description": "Analyse des dépendances d'un item (lignage borné à 5, arêtes de rendu) : partage manquant pour un groupe, le tenant ou l'anonyme, référence indisponible (absente ou illisible, indistinguables) ; correctifs grant (viewer, public, publication) et remove_reference (couche de carte, mapItemId) appliqués sur confirmation sous les droits de l'utilisateur, un savepoint par correctif, audités fixedFrom. D13b, couloir DEPS.", "preuve": ["core/app/lineage/dependencies.py", "core/app/lineage/routes.py", "core/tests/test_dependencies.py"], "surfaces": {"rest": ["GET /v1/items/{item_id}/dependencies", "POST /v1/items/{item_id}/dependencies/fixes"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "haute", "priorite_source": "manuel-deps-v06", "note_sp42": "Entrée créée par le couloir DEPS (v0.6-M).", "note_sp42_date": "2026-12-07", "garde_auto_scopee": ["GET /v1/items/{item_id}/dependencies", "POST /v1/items/{item_id}/dependencies/fixes"]}
```

Vérifier les valeurs admises de `priorite`/`priorite_source` (`grep -o '"priorite": "[a-z]*"' docs/revue/inventaire-fonctionnalites.jsonl | sort | uniq -c`) et prendre `moyenne` si `haute` n'existe pas.
`garde_auto_scopee` est justifié route par route : `_resolve` filtre par `visible_nodes` (404 sinon)
et chaque écriture repasse par le service de sa route.

- [ ] **Step 7 : porte d'inventaire** — `… uv run pytest tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-deps` : vert.

- [ ] **Step 8 : commit**

```bash
git add core/app/lineage/routes.py core/tests/test_dependencies_routes.py core/openapi.json \
  shell/src/api/generated/core-schema.d.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(core): routes d'analyse et de correctifs des dépendances d'un item (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : outils MCP `get_item_dependencies` et `fix_item_dependencies`

**Constats :** spec § 8.2 ; règle CLAUDE.md « MCP = module du cœur, permissions de l'utilisateur, audité ».

**Files :**
- Modify : `core/app/mcp/tools/lineage.py`, `core/app/mcp/tools/write_tools.py`
  (`DESTRUCTIVE_TOOL_NAMES` : + `fix_item_dependencies`, qui réécrit une config en retirant une
  référence), `docs/guides/mcp-outils.md` (régénéré), `docs/revue/inventaire-fonctionnalites.jsonl`
  (champ `mcp` de la ligne de la tâche 6)
- Test : `core/tests/test_mcp_tools_lineage.py` (ajouts ; fixture `app_client` et `call_tool*` existants) ;
  `core/tests/test_mcp_read_only_mode.py` (relecture B3 :
  `test_read_only_tools_constant_matches_the_eleven_write_tools` compare `READ_ONLY_TOOLS` à un
  ensemble **littéral exact** — y ajouter `"fix_item_dependencies"` dans le même geste, plus un test
  de refus en lecture seule) ; `core/tests/test_mcp_annotations.py` (aucune modification : il vérifie
  `readOnlyHint`/`destructiveHint` contre le registre, à relancer)

**Interfaces :**
- Consomme : `dependency_report`, `apply_fixes` ; `write_tool`, `resolve_actor`, `is_read_only_mode`.
- Produit : outils `get_item_dependencies(itemId: str) -> str` (JSON) et
  `fix_item_dependencies(itemId: str, fixIds: list[str], allowBroader: bool = False) -> str` (JSON
  `{applied, skipped}`), `actor_kind="agent"` ; sans `allowBroader: true`, un correctif `broader` est
  sauté (`broader_not_allowed`, décision contrôleur 2026-12-08, spec § 10 Q15).

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_mcp_tools_lineage.py` (la fixture crée
`col1` privée et une carte `Carte` privée de `mockuser` qui la lit ; on rend la carte publique) :

```python
def _make_map_public(app_client):
    """Carte publique (audience « tenant ») ; mockuser Créateur (items.publish) : le correctif
    `grant:collection:col1:tenant` lui est alors permis."""
    from app.db import make_engine, make_session_factory
    from app.roles.repository import ensure_built_in_roles
    from app.users.repository import set_user_role

    engine = make_engine(app_client.app_db_url)  # posé ci-dessous dans la fixture
    with make_session_factory(engine)() as s:
        it = s.get(Item, app_client.map_id)
        it.is_public = True
        roles = ensure_built_in_roles(s, tenant_id=it.tenant_id)
        set_user_role(
            s, tenant_id=it.tenant_id, user_id=it.owner_id,
            role_id=roles["creator"].id, role_slug="creator",
        )
        s.commit()
    engine.dispose()


def test_get_item_dependencies_reports_a_tenant_issue(app_client):
    _make_map_public(app_client)
    with app_client:
        result = call_tool(app_client, "get_item_dependencies", {"itemId": app_client.map_id})
    assert [i["fix"]["id"] for i in result["issues"]] == ["grant:collection:col1:tenant"]


def test_fix_item_dependencies_applies_and_is_a_write_tool(app_client):
    from app.mcp.tools import READ_ONLY_TOOLS

    assert "fix_item_dependencies" in READ_ONLY_TOOLS  # registre des outils d'écriture
    assert "get_item_dependencies" not in READ_ONLY_TOOLS
    _make_map_public(app_client)
    fix = "grant:collection:col1:tenant"  # broader : une collection publique l'est pour l'anonyme
    with app_client:
        refused = call_tool(
            app_client, "fix_item_dependencies", {"itemId": app_client.map_id, "fixIds": [fix]}
        )
        assert refused == {"applied": [], "skipped": [{"fixId": fix, "reason": "broader_not_allowed"}]}
        result = call_tool(
            app_client,
            "fix_item_dependencies",
            {"itemId": app_client.map_id, "fixIds": [fix], "allowBroader": True},
        )
        assert result == {"applied": [fix], "skipped": []}
        again = call_tool(app_client, "get_item_dependencies", {"itemId": app_client.map_id})
    assert again["issues"] == []


def test_dependency_tools_refuse_an_unknown_item(app_client):
    with app_client:
        assert "not found" in call_tool_expecting_error(
            app_client, "get_item_dependencies", {"itemId": "absent"}
        )
        assert "not found" in call_tool_expecting_error(
            app_client, "fix_item_dependencies", {"itemId": "absent", "fixIds": ["x"]}
        )
```

Dans la fixture `app_client`, après `client.map_id = item_id`, ajouter `client.app_db_url = db_url  # type: ignore[attr-defined]`.

Dans `core/tests/test_mcp_read_only_mode.py` : ajouter `"fix_item_dependencies",` à l'ensemble
littéral de `test_read_only_tools_constant_matches_the_eleven_write_tools` (compléter son commentaire
d'une ligne « DEPS : fix_item_dependencies ajouté dans le même geste que son garde ») et, sur le
patron de `test_save_app_config_refuses_in_read_only_mode` :

```python
def test_fix_item_dependencies_refuses_in_read_only_mode(app_client, monkeypatch):
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    with app_client:
        error_text = call_tool_expecting_error(
            app_client, "fix_item_dependencies", {"itemId": "does-not-exist", "fixIds": ["x"]}
        )
    assert READ_ONLY_MESSAGE in error_text
```
(`READ_ONLY_TOOLS` est, malgré son nom, l'alias de `WRITE_TOOL_NAMES` — cf. `app/mcp/tools/__init__.py`.)

- [ ] **Step 2 : constater l'échec** — `… uv run pytest tests/test_mcp_tools_lineage.py -q --basetemp=$SCRATCH/pt-deps`. Attendu : `Unknown tool: get_item_dependencies`.

- [ ] **Step 3 : implémentation** — `core/app/mcp/tools/lineage.py` devient :

```python
# SPDX-License-Identifier: Apache-2.0
"""Tools MCP de dépendances — jumeaux des routes REST : `get_item_impact` (ARC4-F15,
GET …/impact), `get_item_dependencies` et `fix_item_dependencies` (DEPS, GET …/dependencies et
POST …/dependencies/fixes). Mêmes services (`app.lineage`), mêmes règles de visibilité, écritures
sous les droits de l'utilisateur, auditées (`actor_kind="agent"`)."""

import json

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.auth.dependency import is_read_only_mode
from app.db import request_scoped_session
from app.lineage import dependencies, service
from app.mcp.tools.identity import resolve_actor
from app.mcp.tools.write_tools import write_tool


def _readable_graph(session, user, key) -> service.Graph:
    graph = service.build_graph(session, tenant_id=user.tenant_id)
    if key not in graph.titles or key not in service.visible_nodes(session, user, {key}):
        raise ValueError(f"{key[0]} '{key[1]}' not found")
    return graph


def register(server: FastMCP, session_factory) -> None:
    @server.tool(structured_output=False)
    async def get_item_impact(ctx: Context, id: str, type: str = "item") -> str:
        """List what depends on an item (type="item", default) or a collection
        (type="collection") — i.e. what would break if it were deleted: visible
        dependents (transitive, with depth) plus the count of dependents the caller
        cannot read (never named). Returns a JSON object. Read-only."""
        if type not in ("item", "collection"):
            raise ValueError("type must be 'item' or 'collection'")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            key = (type, id)
            graph = _readable_graph(session, user, key)
            return json.dumps(service.impact(session, user, key, graph=graph))

    @server.tool(structured_output=False)
    async def get_item_dependencies(ctx: Context, itemId: str) -> str:
        """Analyse an item's dependencies — what it uses and what uses it (depth 5) — and list
        inconsistencies: `missing_access` (a dependency that the item's audience — one of its
        sharing groups, the whole tenant or anonymous visitors — cannot read; only computed when
        the caller can manage the item's sharing, see `sharingChecked`) and
        `unavailable_reference` (a reference to something missing OR not readable by the caller:
        both look the same on purpose). An issue may carry a `fix` (`fix.id`, `fix.allowed`,
        `fix.reason`, `fix.broader`); apply it with fix_item_dependencies after the user agrees.
        Returns a JSON object. Read-only."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            key = ("item", itemId)
            graph = _readable_graph(session, user, key)
            return json.dumps(dependencies.dependency_report(session, user, key, graph=graph))

    @server.tool(structured_output=False)
    @write_tool
    async def fix_item_dependencies(
        ctx: Context, itemId: str, fixIds: list[str], allowBroader: bool = False
    ) -> str:
        """Apply fixes proposed by get_item_dependencies (by `fix.id`, 1 to 100), under the
        caller's own rights: grant read access to a dependency (viewer share to a group, make it
        public, publish it) or remove an unavailable reference from a map layer or a map widget.
        Never removes a share. The analysis is recomputed first: an id no longer proposed is
        skipped with reason `not_offered`. Confirm with the user before calling. A `broader` fix
        (it opens a collection to anonymous visitors) is skipped with reason
        `broader_not_allowed` unless allowBroader=true, which you may only pass after the user
        explicitly accepted that exposure. Returns {applied, skipped}."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        if not 1 <= len(fixIds) <= 100:
            raise ValueError("fixIds must hold 1 to 100 ids")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            graph = _readable_graph(session, user, ("item", itemId))
            return json.dumps(
                dependencies.apply_fixes(
                    session,
                    user,
                    itemId,
                    fixIds,
                    actor_kind="agent",
                    graph=graph,
                    allow_broader=allowBroader,
                )
            )
```

Vérifier l'ordre réel des décorateurs `@server.tool` / `@write_tool` dans
`core/app/mcp/tools/sharing.py` et l'imiter (ici : `@server.tool(...)` puis `@write_tool`).

Dans `core/app/mcp/tools/write_tools.py`, ajouter `"fix_item_dependencies"` à
`DESTRUCTIVE_TOOL_NAMES` (il remplace une config existante, comme `save_app_config`).

- [ ] **Step 4 : tests verts** — `… uv run pytest tests/test_mcp_tools_lineage.py tests/test_mcp_write_scope.py tests/test_mcp_read_only_mode.py tests/test_mcp_annotations.py -q --basetemp=$SCRATCH/pt-deps`.

- [ ] **Step 5 : catalogue MCP et inventaire** —
`cd core && PYTHONPATH=. uv run python scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md`
(sans argument, le script écrit sur la sortie standard ; invocation de référence :
`tests/test_mcp_catalog_doc.py`), puis dans la ligne
`catalogue-dependances-incoherences-et-correctifs` de l'inventaire :
`"mcp": ["fix_item_dependencies", "get_item_dependencies"]` et ajouter
`"core/app/mcp/tools/lineage.py"` à `preuve`. Relancer `tests/test_feature_inventory.py` et le test du
catalogue MCP (`grep -rln "mcp-outils" core/tests`).

- [ ] **Step 6 : commit**

```bash
git add core/app/mcp/tools/lineage.py core/app/mcp/tools/write_tools.py core/tests/test_mcp_tools_lineage.py \
  core/tests/test_mcp_read_only_mode.py docs/guides/mcp-outils.md docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(core): outils MCP d'analyse et de correction des dépendances (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : `ItemClient` — `getDependencies`, `applyDependencyFixes`, hooks

**Constats :** règle n°1 de CLAUDE.md (`ItemClient` est le sas) ; spec § 8.3.

**Files :**
- Modify : `shell/src/api/types.ts` (types après `Lineage`, ~l.69 ; interface `ItemClient` après `getLineage`, ~l.1032),
  `shell/src/api/partialItemClient.ts` (`ITEM_CLIENT_METHODS`, après `getLineage`),
  `shell/src/api/domains/impact.ts`, `shell/src/api/domains/impact.hooks.ts`,
  `shell/src/api/dtoParity.types.ts` (relecture B4 : `scripts/check-dto-parity.mjs`, lancé par
  `npm run lint`, refuse tout type exporté de `types.ts` sans assertion de parité ni classement)
- Test : `shell/src/api/domains/impact.test.ts` (créé)

**Interfaces :**
- Produit (TS) :

```ts
export type DependencyAudience = { type: "group" | "tenant" | "anonymous"; id?: string | null; name?: string | null };
export type DependencyFix = { id: string; kind: "grant" | "remove_reference"; broader: boolean; allowed: boolean;
  reason: "share_required" | "publish_rights_required" | "write_required" | null };
export type DependencyIssue = { id: string; code: "missing_access" | "unavailable_reference"; consumer: ImpactTarget;
  dependency: Impact["target"] | null; ref: string | null; audience: DependencyAudience | null;
  ownerName: string | null; fix: DependencyFix | null };
export type DependencyReport = Lineage & {
  sharingChecked: boolean;
  /** Analyse arrêtée à la profondeur 5 : à ne jamais confondre avec une référence indisponible. */
  truncated: boolean;
  issues: DependencyIssue[];
};
export type DependencyFixResult = { applied: string[]; skipped: { fixId: string; reason: string }[] };
// ItemClient
getDependencies(itemId: string): Promise<DependencyReport>;
applyDependencyFixes(itemId: string, fixIds: string[]): Promise<DependencyFixResult>;
// hooks
useDependencies(itemId: string): UseQueryResult<DependencyReport>;           // clé ["dependencies", itemId]
useApplyDependencyFixes(itemId: string): UseMutationResult<DependencyFixResult, Error, string[]>;
```

- Consommé par : tâches 9, 10, 11.

- [ ] **Step 1 : test rouge** — `shell/src/api/domains/impact.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../../test/msw/server";
import { createItemClient } from "../itemClient";

const client = () => createItemClient({ coreUrl: "https://core.test", getToken: () => "tok" });

test("DEPS : getDependencies lit GET /v1/items/{id}/dependencies", async () => {
  server.use(
    http.get("https://core.test/v1/items/a%2F1/dependencies", () =>
      HttpResponse.json({
        target: { type: "item", id: "a/1", title: "App", resourceType: "app" },
        nodes: [],
        edges: [],
        hiddenCount: 0,
        sharingChecked: true, truncated: false,
        issues: [],
      }),
    ),
  );
  const report = await client().getDependencies("a/1");
  expect(report.sharingChecked).toBe(true);
});

test("DEPS : applyDependencyFixes poste les identifiants cochés", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/items/a1/dependencies/fixes", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ applied: ["f1"], skipped: [] });
    }),
  );
  const res = await client().applyDependencyFixes("a1", ["f1"]);
  expect(body).toEqual({ fixIds: ["f1"] });
  expect(res.applied).toEqual(["f1"]);
});
```

- [ ] **Step 2 : constater l'échec** — `cd shell && npx vitest run src/api/domains/impact.test.ts`
Attendu : `TypeError: client(...).getDependencies is not a function` (et erreur de type).

- [ ] **Step 3 : implémentation**

`shell/src/api/types.ts`, après le type `Lineage` :

```ts
/** DEPS (v0.6-M, D13b) : miroir de `DependencyReportRead` (core/app/lineage/routes.py). */
export type DependencyAudience = {
  type: "group" | "tenant" | "anonymous";
  id?: string | null;
  name?: string | null;
};
export type DependencyFix = {
  id: string;
  kind: "grant" | "remove_reference";
  /** Le correctif ouvre plus large que l'audience (collection publique = anonyme aussi). */
  broader: boolean;
  allowed: boolean;
  reason: "share_required" | "publish_rights_required" | "write_required" | null;
};
export type DependencyIssue = {
  id: string;
  code: "missing_access" | "unavailable_reference";
  consumer: ImpactTarget;
  /** Null pour une référence indisponible : jamais de titre d'un objet illisible. */
  dependency: Impact["target"] | null;
  ref: string | null;
  audience: DependencyAudience | null;
  ownerName: string | null;
  fix: DependencyFix | null;
};
export type DependencyReport = Lineage & {
  sharingChecked: boolean;
  /** Analyse arrêtée à la profondeur 5 : à ne jamais confondre avec une référence indisponible. */
  truncated: boolean;
  issues: DependencyIssue[];
};
export type DependencyFixResult = { applied: string[]; skipped: { fixId: string; reason: string }[] };
```

Interface `ItemClient`, après `getLineage(itemId: string): Promise<Lineage>;` :

```ts
  /** DEPS : lignage, incohérences et correctifs proposés (GET /v1/items/{id}/dependencies). */
  getDependencies(itemId: string): Promise<DependencyReport>;
  /** DEPS : applique des correctifs encore proposés, sous les droits de l'utilisateur. */
  applyDependencyFixes(itemId: string, fixIds: string[]): Promise<DependencyFixResult>;
```

`shell/src/api/partialItemClient.ts`, après `getLineage: "method",` :

```ts
  getDependencies: "method",
  applyDependencyFixes: "method",
```

`shell/src/api/domains/impact.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import type {
  DependencyFixResult,
  DependencyReport,
  Impact,
  ImpactTarget,
  ItemClient,
  Lineage,
} from "../types";
import type { ItemClientBase } from "../base";

type ImpactMethods = Pick<
  ItemClient,
  "getImpact" | "getLineage" | "getDependencies" | "applyDependencyFixes"
>;

export function createImpactMethods(base: ItemClientBase): ImpactMethods {
  const { request } = base;
  return {
    async getImpact(target: ImpactTarget): Promise<Impact> {
      const root = target.type === "collection" ? "collections" : "items";
      return request<Impact>("GET", `/${root}/${encodeURIComponent(target.id)}/impact`);
    },
    async getLineage(itemId: string): Promise<Lineage> {
      return request<Lineage>("GET", `/items/${encodeURIComponent(itemId)}/lineage`);
    },
    async getDependencies(itemId: string): Promise<DependencyReport> {
      return request<DependencyReport>(
        "GET",
        `/items/${encodeURIComponent(itemId)}/dependencies`,
      );
    },
    async applyDependencyFixes(itemId: string, fixIds: string[]): Promise<DependencyFixResult> {
      return request<DependencyFixResult>(
        "POST",
        `/items/${encodeURIComponent(itemId)}/dependencies/fixes`,
        { fixIds },
      );
    },
  };
}
```

`shell/src/api/domains/impact.hooks.ts`, ajouter (et `useMutation, useQueryClient` à l'import de
`@tanstack/react-query`) :

```ts
/** DEPS : analyse des dépendances d'un item (remplace useLineage sur la page d'item). */
export function useDependencies(itemId: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["dependencies", itemId],
    queryFn: () => client.getDependencies(itemId),
    retry: false,
  });
}

/** DEPS : correctifs confirmés ; le partage, l'item et sa config peuvent avoir changé. */
export function useApplyDependencyFixes(itemId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fixIds: string[]) => client.applyDependencyFixes(itemId, fixIds),
    onSettled: () => {
      for (const key of ["dependencies", "lineage", "sharing", "collection-sharing", "item", "config"])
        void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
}
```

(Vérifier les préfixes réels des clés `sharing`, `collection-sharing`, `item` et de la config d'item :
`grep -rn 'queryKey: \["' shell/src/api/domains/*.hooks.ts | cut -d'"' -f2 | sort -u` ; ajuster la liste.
Si le cliquet de clés du couloir L est fusionné, passer par sa fabrique.)

`shell/src/api/dtoParity.types.ts` (types de l'OpenAPI régénérée en tâche 6) : ajouter
`DependencyAudience`, `DependencyFix`, `DependencyFixResult`, `DependencyIssue`, `DependencyReport` à
l'`import type { … } from "./types"` (ordre alphabétique) et, après `_LineageNode` :

```ts
// DEPS (v0.6-M) : core/app/lineage/routes.py
export type _DependencyAudience = Received<DependencyAudience, G["AudienceRead"]>;
export type _DependencyFix = Received<DependencyFix, G["FixRead"]>;
export type _DependencyIssue = Received<DependencyIssue, G["IssueRead"]>;
export type _DependencyReport = Received<DependencyReport, G["DependencyReportRead"]>;
export type _DependencyFixResult = Received<DependencyFixResult, G["FixResultRead"]>;
```

(Si `tsc` refuse une assertion, c'est un vrai écart de forme : corriger le type TS, jamais classer
le type en `pending` dans `scripts/dto-parity.json`.)

Dans `shell/src/api/domains/items.hooks.ts`, le `onSuccess` de `useSetSharing` invalide déjà
`["sharing"]` : y ajouter `void queryClient.invalidateQueries({ queryKey: ["dependencies"] });` (un
partage change les incohérences — utilisé par la tâche 11).

- [ ] **Step 4 : tests verts** — `npx vitest run src/api/domains/impact.test.ts src/api/partialItemClient.test.ts` ; `npx tsc --noEmit` ;
`node scripts/check-dto-parity.mjs` (vert ; falsification : retirer la ligne `_DependencyFix` → la
porte doit nommer `DependencyFix`, restaurer).
Si `tsc` signale des stubs de `ItemClient` incomplets (clients partiels, mocks de tests typés
`ItemClient`), ajouter les deux méthodes là où le compilateur l'exige (piège n°13 : aucune
réorganisation de paquet).

- [ ] **Step 5 : commit**

```bash
git add shell/src/api/types.ts shell/src/api/partialItemClient.ts shell/src/api/domains/impact.ts \
  shell/src/api/domains/impact.hooks.ts shell/src/api/domains/items.hooks.ts shell/src/api/domains/impact.test.ts \
  shell/src/api/dtoParity.types.ts
git commit -m "feat(shell): ItemClient lit l'analyse des dépendances et applique ses correctifs (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : `DependenciesPanel` sur la page d'item — incohérences, confirmation, vue liste

**Constats :** spec § 6 (confirmation énumérant chaque changement), § 8.3.

**Files :**
- Create : `shell/src/shell/dependencies/issueText.ts`, `shell/src/shell/dependencies/DependenciesPanel.tsx`,
  `shell/src/shell/dependencies/DependenciesPanel.test.tsx`
- Modify : `shell/src/pages/ItemDetailPage.tsx` (l.18 import, l.303 `<LineagePanel …/>`),
  `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`,
  `shell/src/pages/ItemDetailPage.test.tsx` (si un test y affirme le contenu de la lignée)

**Interfaces :**
- Consomme : `useDependencies`, `useApplyDependencyFixes`, types `Dependency*` (tâche 8).
- Produit : `DependenciesPanel({ itemId }: { itemId: string })` ; dans `issueText.ts` :
  `nodeKey(n: ImpactTarget): string`, `titleIndex(r: DependencyReport): Map<string, string>`,
  `audienceLabel(a: DependencyAudience): string`, `issueMessage(i: DependencyIssue, titles): string`,
  `fixLabel(i, titles): string`, `fixReason(i, titles): string`, `resultText(r: DependencyFixResult): string`.
- Consommé par : tâches 10, 11.

- [ ] **Step 1 : i18n** — ajouter avant la fermeture de l'objet `automation`
(`shell/src/i18n/domains/automation.ts`) :

```ts
  // DEPS (v0.6-M) : dépendances d'un item, incohérences, correctifs
  "deps.title": "Dépendances",
  "deps.loading": "Analyse des dépendances…",
  "deps.issuesTitle": "Incohérences ({n})",
  "deps.noIssue": "Aucune incohérence de dépendances.",
  "deps.sharingNotChecked":
    "Le partage des dépendances n'est vérifié que pour les personnes qui gèrent le partage de cet élément.",
  "deps.missingAccess": "« {title} » n'est pas visible pour {audience}.",
  "deps.unavailable":
    "« {consumer} » référence un élément introuvable ou non partagé avec vous ({ref}).",
  "deps.audienceGroup": "le groupe « {name} »",
  "deps.audienceTenant": "tous les utilisateurs",
  "deps.audienceAnonymous": "les visiteurs anonymes",
  "deps.fix": "Corriger",
  "deps.fixAll": "Tout corriger ({n})",
  "deps.confirmTitle": "Corriger les dépendances",
  "deps.confirmMessage":
    "Les changements suivants seront appliqués avec vos droits et inscrits au journal d'audit :",
  "deps.confirmLabel": "Appliquer",
  "deps.fixGrantGroup": "Partager « {title} » en lecture avec le groupe « {name} »",
  "deps.fixGrantTenant": "Rendre « {title} » visible de tous les utilisateurs",
  "deps.fixPublish": "Publier « {title} » (visiteurs anonymes)",
  "deps.fixRemoveRef": "Retirer la référence {ref} de « {consumer} » (pour tous ses lecteurs)",
  "deps.broaderWarning":
    "Attention : une collection publique est aussi visible des visiteurs anonymes.",
  "deps.reasonShare": "Demandez à {owner} : vous ne pouvez pas partager cet élément.",
  "deps.reasonPublish": "Publier exige le privilège « Publier des éléments ».",
  "deps.reasonWrite": "Vous ne pouvez pas modifier « {consumer} ».",
  "deps.openConsumer": "Ouvrir",
  "deps.appliedOne": "{n} correctif appliqué.",
  "deps.appliedMany": "{n} correctifs appliqués.",
  "deps.skippedOne": "{n} ignoré (droits ou état changés).",
  "deps.skippedMany": "{n} ignorés (droits ou état changés).",
  "deps.applyFailed": "Échec de la correction des dépendances.",
  "deps.uses": "Utilise",
  "deps.usedBy": "Utilisé par",
  "deps.flagged": "Incohérence signalée.",
  "deps.truncated":
    "Analyse limitée à 5 niveaux de dépendances : les éléments plus profonds ne sont pas vérifiés.",
```

et dans `shell/src/i18n/en/automation.ts`, les mêmes clés :

```ts
  "deps.title": "Dependencies",
  "deps.loading": "Analysing dependencies…",
  "deps.issuesTitle": "Inconsistencies ({n})",
  "deps.noIssue": "No dependency inconsistency.",
  "deps.sharingNotChecked": "Dependency sharing is only checked for people who manage this item's sharing.",
  "deps.missingAccess": "“{title}” is not visible to {audience}.",
  "deps.unavailable": "“{consumer}” references an item that is missing or not shared with you ({ref}).",
  "deps.audienceGroup": "the “{name}” group",
  "deps.audienceTenant": "all users",
  "deps.audienceAnonymous": "anonymous visitors",
  "deps.fix": "Fix",
  "deps.fixAll": "Fix all ({n})",
  "deps.confirmTitle": "Fix dependencies",
  "deps.confirmMessage": "The following changes will be applied with your rights and recorded in the audit log:",
  "deps.confirmLabel": "Apply",
  "deps.fixGrantGroup": "Share “{title}” read-only with the “{name}” group",
  "deps.fixGrantTenant": "Make “{title}” visible to all users",
  "deps.fixPublish": "Publish “{title}” (anonymous visitors)",
  "deps.fixRemoveRef": "Remove reference {ref} from “{consumer}” (for all its readers)",
  "deps.broaderWarning": "Warning: a public collection is also visible to anonymous visitors.",
  "deps.reasonShare": "Ask {owner}: you cannot share this item.",
  "deps.reasonPublish": "Publishing requires the “Publish items” privilege.",
  "deps.reasonWrite": "You cannot edit “{consumer}”.",
  "deps.openConsumer": "Open",
  "deps.appliedOne": "{n} fix applied.",
  "deps.appliedMany": "{n} fixes applied.",
  "deps.skippedOne": "{n} skipped (rights or state changed).",
  "deps.skippedMany": "{n} skipped (rights or state changed).",
  "deps.applyFailed": "Fixing dependencies failed.",
  "deps.uses": "Uses",
  "deps.usedBy": "Used by",
  "deps.flagged": "Inconsistency flagged.",
  "deps.truncated": "Analysis limited to 5 dependency levels: deeper items are not checked.",
```

(Vérifier le libellé réel du privilège `items.publish` dans `roles.privilege.itemsPublish` et le
reprendre mot pour mot dans `deps.reasonPublish`.)

- [ ] **Step 2 : test rouge** — `shell/src/shell/dependencies/DependenciesPanel.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { DependencyIssue, DependencyReport } from "../../api/types";
import { DependenciesPanel } from "./DependenciesPanel";

const MAP_ISSUE: DependencyIssue = {
  id: "missing_access:item:m1:group:g1",
  code: "missing_access",
  consumer: { type: "item", id: "a1" },
  dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  ref: null,
  audience: { type: "group", id: "g1", name: "Terrain" },
  ownerName: "alice",
  fix: { id: "grant:item:m1:group:g1", kind: "grant", broader: false, allowed: true, reason: null },
};
const COL_ISSUE: DependencyIssue = {
  ...MAP_ISSUE,
  id: "missing_access:collection:c1:tenant",
  consumer: { type: "item", id: "m1" },
  dependency: { type: "collection", id: "c1", title: "Parcelles", resourceType: "collection" },
  audience: { type: "tenant" },
  fix: { id: "grant:collection:c1:tenant", kind: "grant", broader: true, allowed: true, reason: null },
};

function report(issues: DependencyIssue[], sharingChecked = true, truncated = false): DependencyReport {
  return {
    target: { type: "item", id: "a1", title: "App", resourceType: "app" },
    nodes: [
      { type: "item", id: "m1", title: "Carte", resourceType: "map", direction: "upstream" },
      { type: "item", id: "b1", title: "Vue", resourceType: "bookmark", direction: "downstream" },
    ],
    edges: [],
    hiddenCount: 2,
    sharingChecked,
    truncated,
    issues,
  };
}

function renderPanel(client: object) {
  return render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={client as never}>
          <DependenciesPanel itemId="a1" />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("DependenciesPanel (DEPS)", () => {
  it("liste les incohérences, confirme chaque changement puis applique", async () => {
    const client = {
      getDependencies: vi
        .fn()
        .mockResolvedValueOnce(report([MAP_ISSUE, COL_ISSUE]))
        .mockResolvedValue(report([])),
      applyDependencyFixes: vi.fn().mockResolvedValue({ applied: ["a", "b"], skipped: [] }),
    };
    renderPanel(client);
    expect(await screen.findByText("« Carte » n'est pas visible pour le groupe « Terrain ».")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Tout corriger (2)" }));
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getByText("Partager « Carte » en lecture avec le groupe « Terrain »")).toBeInTheDocument();
    expect(within(dialog).getByText(/une collection publique est aussi visible/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Appliquer" }));
    expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", [
      "grant:item:m1:group:g1",
      "grant:collection:c1:tenant",
    ]);
    expect(await screen.findByRole("status")).toHaveTextContent("2 correctifs appliqués.");
    expect(await screen.findByText("Aucune incohérence de dépendances.")).toBeInTheDocument();
  });

  it("montre la raison d'un correctif refusé et un lien vers le consommateur sans correctif", async () => {
    const refused = { ...MAP_ISSUE, fix: { ...MAP_ISSUE.fix!, allowed: false, reason: "share_required" as const } };
    const broken: DependencyIssue = {
      id: "unavailable_reference:b1:x", code: "unavailable_reference",
      consumer: { type: "item", id: "b1" }, dependency: null, ref: "x",
      audience: null, ownerName: null, fix: null,
    };
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([refused, broken])) });
    expect(await screen.findByText("Demandez à alice : vous ne pouvez pas partager cet élément.")).toBeInTheDocument();
    expect(screen.getByText("« Vue » référence un élément introuvable ou non partagé avec vous (x).")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ouvrir" })).toHaveAttribute("href", "/items/b1");
    expect(screen.queryByRole("button", { name: /Corriger/ })).toBeNull();
  });

  it("liste amont/aval, compte les masqués et signale l'audience non vérifiée", async () => {
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([], false, true)) });
    const uses = await screen.findByRole("list", { name: "Utilise" });
    expect(within(uses).getByRole("link", { name: "Carte" })).toHaveAttribute("href", "/items/m1");
    expect(within(screen.getByRole("list", { name: "Utilisé par" })).getByText("Vue")).toBeInTheDocument();
    expect(screen.getByText(/2 éléments masqués/)).toBeInTheDocument();
    expect(screen.getByText(/n'est vérifié que pour les personnes/)).toBeInTheDocument();
    expect(screen.getByText(/Analyse limitée à 5 niveaux/)).toBeInTheDocument();
  });
});
```

- [ ] **Step 3 : constater l'échec** — `cd shell && npx vitest run src/shell/dependencies/DependenciesPanel.test.tsx`
Attendu : `Failed to resolve import "./DependenciesPanel"`.

- [ ] **Step 4 : `issueText.ts`**

```ts
// SPDX-License-Identifier: Apache-2.0
// DEPS : libellés des incohérences et des correctifs — source unique pour le panneau de la page
// d'item, sa confirmation et les suggestions du dialogue de partage.
import type {
  DependencyAudience,
  DependencyFixResult,
  DependencyIssue,
  DependencyReport,
  ImpactTarget,
} from "../../api/types";
import { plural, t } from "../../i18n";
import "../../i18n/domains/automation";

export const nodeKey = (n: ImpactTarget): string => `${n.type}:${n.id}`;

export function titleIndex(report: DependencyReport): Map<string, string> {
  const titles = new Map<string, string>([[nodeKey(report.target), report.target.title]]);
  for (const n of report.nodes) titles.set(nodeKey(n), n.title);
  return titles;
}

function consumerTitle(issue: DependencyIssue, titles: Map<string, string>): string {
  return titles.get(nodeKey(issue.consumer)) ?? issue.consumer.id;
}

export function audienceLabel(a: DependencyAudience): string {
  if (a.type === "group") return t("deps.audienceGroup", { name: a.name ?? a.id ?? "" });
  return a.type === "tenant" ? t("deps.audienceTenant") : t("deps.audienceAnonymous");
}

export function issueMessage(issue: DependencyIssue, titles: Map<string, string>): string {
  if (issue.code === "missing_access" && issue.dependency && issue.audience) {
    return t("deps.missingAccess", {
      title: issue.dependency.title,
      audience: audienceLabel(issue.audience),
    });
  }
  return t("deps.unavailable", { consumer: consumerTitle(issue, titles), ref: issue.ref ?? "" });
}

export function fixLabel(issue: DependencyIssue, titles: Map<string, string>): string {
  if (issue.fix?.kind === "remove_reference") {
    return t("deps.fixRemoveRef", { ref: issue.ref ?? "", consumer: consumerTitle(issue, titles) });
  }
  const title = issue.dependency?.title ?? "";
  const a = issue.audience;
  if (a?.type === "group") return t("deps.fixGrantGroup", { title, name: a.name ?? a.id ?? "" });
  return a?.type === "tenant" ? t("deps.fixGrantTenant", { title }) : t("deps.fixPublish", { title });
}

export function fixReason(issue: DependencyIssue, titles: Map<string, string>): string {
  switch (issue.fix?.reason) {
    case "publish_rights_required":
      return t("deps.reasonPublish");
    case "write_required":
      return t("deps.reasonWrite", { consumer: consumerTitle(issue, titles) });
    default:
      return t("deps.reasonShare", { owner: issue.ownerName ?? "?" });
  }
}

export function resultText(r: DependencyFixResult): string {
  const applied = t(plural(r.applied.length, "deps.appliedOne", "deps.appliedMany"), {
    n: r.applied.length,
  });
  if (r.skipped.length === 0) return applied;
  const skipped = t(plural(r.skipped.length, "deps.skippedOne", "deps.skippedMany"), {
    n: r.skipped.length,
  });
  return `${applied} ${skipped}`;
}
```

- [ ] **Step 5 : `DependenciesPanel.tsx`**

```tsx
// SPDX-License-Identifier: Apache-2.0
// DEPS (v0.6-M, D13b) : dépendances d'un item, incohérences et correctifs confirmés. Le cœur
// recalcule l'analyse et n'applique qu'un correctif encore proposé, sous les droits de l'utilisateur.
import { useState } from "react";
import { Link } from "react-router-dom";
import { useApplyDependencyFixes, useDependencies } from "../../api/hooks";
import type { DependencyFixResult, DependencyIssue, LineageNode } from "../../api/types";
import { Badge } from "../../ui/kit/Badge";
import { Button } from "../../ui/kit/Button";
import { ConfirmDialog } from "../../ui/kit/ConfirmDialog";
import { LoadingState } from "../../ui/kit/LoadingState";
import { plural, t } from "../../i18n";
import { fixLabel, fixReason, issueMessage, nodeKey, resultText, titleIndex } from "./issueText";
import "../../i18n/domains/automation";

function NodeList({
  label,
  nodes,
  flagged,
}: {
  label: string;
  nodes: LineageNode[];
  flagged: Set<string>;
}) {
  const id = `deps-list-${label}`;
  return (
    <div>
      <p id={id} className="text-xs font-medium text-ink-2">
        {label}
      </p>
      {nodes.length === 0 ? (
        <p className="text-xs text-ink-2">{t("lineage.none")}</p>
      ) : (
        <ul aria-labelledby={id} className="text-sm">
          {nodes.map((n) => (
            <li key={nodeKey(n)} className="flex items-center gap-1">
              {/* Pas de page de détail de collection dans le shell : titre seul. */}
              {n.type === "item" ? (
                <Link to={`/items/${n.id}`} className="text-accent hover:underline">
                  {n.title}
                </Link>
              ) : (
                <span>{n.title}</span>
              )}
              {flagged.has(nodeKey(n)) && <Badge variant="warn">{t("deps.flagged")}</Badge>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function DependenciesPanel({ itemId }: { itemId: string }) {
  const q = useDependencies(itemId);
  const apply = useApplyDependencyFixes(itemId);
  const [pending, setPending] = useState<DependencyIssue[] | null>(null);
  const [result, setResult] = useState<DependencyFixResult | null>(null);
  if (q.isLoading) return <LoadingState label={t("deps.loading")} />;
  if (q.isError || !q.data) return null;
  const report = q.data;
  const titles = titleIndex(report);
  const fixable = report.issues.filter((i) => i.fix?.allowed);
  const flagged = new Set(
    report.issues.map((i) => nodeKey(i.dependency ?? i.consumer)),
  );

  async function confirm() {
    if (!pending) return;
    try {
      setResult(await apply.mutateAsync(pending.map((i) => i.fix!.id)));
    } catch {
      /* surfaced via apply.isError */
    } finally {
      setPending(null);
    }
  }

  return (
    <section aria-labelledby="deps-title" className="flex flex-col gap-3">
      <h2 id="deps-title" className="text-sm font-semibold text-ink">
        {t("deps.title")}
      </h2>
      <div className="flex flex-col gap-2">
        <h3 className="text-xs font-medium text-ink-2">
          {t("deps.issuesTitle", { n: report.issues.length })}
        </h3>
        {report.issues.length === 0 ? (
          <p className="text-xs text-ink-2">{t("deps.noIssue")}</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {report.issues.map((issue) => (
              <li key={issue.id} className="flex flex-wrap items-center gap-2">
                <span>{issueMessage(issue, titles)}</span>
                {issue.fix?.allowed ? (
                  <Button size="sm" variant="outline" onClick={() => setPending([issue])}>
                    {t("deps.fix")}
                  </Button>
                ) : issue.fix ? (
                  <span className="text-xs text-ink-2">{fixReason(issue, titles)}</span>
                ) : issue.consumer.type === "item" && issue.consumer.id !== report.target.id ? (
                  <Link to={`/items/${issue.consumer.id}`} className="text-accent hover:underline">
                    {t("deps.openConsumer")}
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {fixable.length > 1 && (
          <Button size="sm" className="w-fit" onClick={() => setPending(fixable)}>
            {t("deps.fixAll", { n: fixable.length })}
          </Button>
        )}
        {!report.sharingChecked && (
          <p className="text-xs text-ink-2">{t("deps.sharingNotChecked")}</p>
        )}
        {report.truncated && <p className="text-xs text-ink-2">{t("deps.truncated")}</p>}
        {result && (
          <p role="status" className="text-xs text-ink-2">
            {resultText(result)}
          </p>
        )}
        {apply.isError && (
          <p role="alert" className="text-sm text-danger">
            {t("deps.applyFailed")}
          </p>
        )}
      </div>
      <NodeList
        label={t("deps.uses")}
        nodes={report.nodes.filter((n) => n.direction === "upstream")}
        flagged={flagged}
      />
      <NodeList
        label={t("deps.usedBy")}
        nodes={report.nodes.filter((n) => n.direction === "downstream")}
        flagged={flagged}
      />
      {report.hiddenCount > 0 && (
        <p className="text-xs text-ink-2">
          {t(plural(report.hiddenCount, "lineage.hiddenOne", "lineage.hiddenMany"), {
            n: report.hiddenCount,
          })}
        </p>
      )}
      <ConfirmDialog
        open={pending !== null}
        title={t("deps.confirmTitle")}
        message={t("deps.confirmMessage")}
        confirmLabel={t("deps.confirmLabel")}
        onConfirm={() => void confirm()}
        onCancel={() => setPending(null)}
        pending={apply.isPending}
      >
        <ul className="mb-3 list-disc pl-5 text-sm">
          {(pending ?? []).map((i) => (
            <li key={i.id}>
              {fixLabel(i, titles)}
              {i.fix?.broader && (
                <strong className="block text-warn">{t("deps.broaderWarning")}</strong>
              )}
            </li>
          ))}
        </ul>
      </ConfirmDialog>
    </section>
  );
}
```

`id` de `NodeList` : les libellés « Utilise »/« Utilisé par » contiennent des espaces/accents ; remplacer
`` `deps-list-${label}` `` par un `useId()` de React (`import { useId } from "react"`, `const id = useId();`).

- [ ] **Step 6 : intégration** — `shell/src/pages/ItemDetailPage.tsx` : remplacer l'import de
`LineagePanel` par `import { DependenciesPanel } from "../shell/dependencies/DependenciesPanel";` et
`<LineagePanel itemId={item.pk} />` par `<DependenciesPanel itemId={item.pk} />`. `LineagePanel` reste
utilisé par `PipelineBuilderPage` (ne pas le supprimer). Puis
`grep -n "getLineage\|Lignée\|Sources" src/pages/ItemDetailPage.test.tsx` : remplacer un éventuel mock
`getLineage` par `getDependencies` renvoyant un rapport vide.

- [ ] **Step 7 : tests verts** — `npx vitest run src/shell/dependencies/DependenciesPanel.test.tsx src/pages/ItemDetailPage.test.tsx src/i18n/domains.test.ts src/i18n/index.test.ts` ; `npx tsc --noEmit`.
Si un composant Radix échoue sous jsdom (piège n°10), stub **local** au fichier de test.

- [ ] **Step 8 : falsification** — dans `DependenciesPanel`, remplacer `fixable.length > 1` par
`fixable.length > 5` : le test 1 doit échouer ; restaurer.

- [ ] **Step 9 : commit**

```bash
git add shell/src/shell/dependencies shell/src/pages/ItemDetailPage.tsx shell/src/pages/ItemDetailPage.test.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(shell): panneau des dépendances sur la page d'item, correctifs confirmés (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : vue graphe accessible au clavier

**Constats :** spec § 8.3 (graphe : colonnes, liens natifs, `aria-describedby`, SVG décoratif) ; § 10 Q11.

**Files :**
- Create : `shell/src/shell/dependencies/DependencyGraph.tsx`, `shell/src/shell/dependencies/DependencyGraph.test.tsx`
- Modify : `shell/src/shell/dependencies/DependenciesPanel.tsx` (sélecteur Liste/Graphe), i18n fr/en (`automation`)

**Interfaces :**
- Consomme : `nodeKey` (tâche 9), `DependencyReport`.
- Produit : `columnsOf(report: DependencyReport): { depth: number; keys: string[] }[]` ;
  `DependencyGraph({ report, flagged }: { report: DependencyReport; flagged: Set<string> })` ;
  paramètre d'URL `deps=graph`.

- [ ] **Step 1 : i18n** — fr (`automation`) :

```ts
  "deps.viewLabel": "Affichage des dépendances",
  "deps.viewList": "Liste",
  "deps.viewGraph": "Graphe",
  "deps.colTarget": "Cet élément",
  "deps.colUpstream": "Utilise (niveau {n})",
  "deps.colDownstream": "Utilisé par (niveau {n})",
  "deps.descUses": "Utilise : {list}.",
  "deps.descUsedBy": "Utilisé par : {list}.",
```

en :

```ts
  "deps.viewLabel": "Dependency view",
  "deps.viewList": "List",
  "deps.viewGraph": "Graph",
  "deps.colTarget": "This item",
  "deps.colUpstream": "Uses (level {n})",
  "deps.colDownstream": "Used by (level {n})",
  "deps.descUses": "Uses: {list}.",
  "deps.descUsedBy": "Used by: {list}.",
```

- [ ] **Step 2 : test rouge** — `shell/src/shell/dependencies/DependencyGraph.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { DependencyReport } from "../../api/types";
import { DependencyGraph, columnsOf } from "./DependencyGraph";

const REPORT: DependencyReport = {
  target: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  nodes: [
    { type: "collection", id: "c1", title: "Parcelles", resourceType: "collection", direction: "upstream" },
    { type: "item", id: "a1", title: "App", resourceType: "app", direction: "downstream" },
    { type: "item", id: "b1", title: "Vue", resourceType: "bookmark", direction: "downstream" },
    { type: "item", id: "h1", title: "Via masqué", resourceType: "app", direction: "downstream" },
  ],
  edges: [
    { from: { type: "item", id: "m1" }, to: { type: "collection", id: "c1" } },
    { from: { type: "item", id: "a1" }, to: { type: "item", id: "m1" } },
    { from: { type: "item", id: "b1" }, to: { type: "item", id: "a1" } },
  ],
  hiddenCount: 0,
  sharingChecked: true, truncated: false,
  issues: [],
};

describe("DependencyGraph (DEPS)", () => {
  it("range les nœuds par profondeur signée, un nœud sans arête visible à ±1", () => {
    expect(columnsOf(REPORT)).toEqual([
      { depth: -1, keys: ["collection:c1"] },
      { depth: 0, keys: ["item:m1"] },
      { depth: 1, keys: ["item:a1", "item:h1"] },
      { depth: 2, keys: ["item:b1"] },
    ]);
  });

  it("se parcourt au Tab dans l'ordre des colonnes, décrit les voisins, ouvre au clavier", async () => {
    render(
      <MemoryRouter initialEntries={["/items/m1"]}>
        <Routes>
          <Route path="/items/m1" element={<DependencyGraph report={REPORT} flagged={new Set(["item:a1"])} />} />
          <Route path="/items/:id" element={<p>page item</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByRole("button", { name: "Parcelles" })).toHaveFocus();
    await user.tab();
    const root = screen.getByRole("button", { name: "Carte" });
    expect(root).toHaveFocus();
    expect(root).toHaveAccessibleDescription("Utilise : Parcelles. Utilisé par : App.");
    await user.keyboard("{Enter}"); // un bouton épingle le surlignage de ses arêtes
    expect(root).toHaveAttribute("aria-pressed", "true");
    await user.tab();
    const app = screen.getByRole("link", { name: "App" });
    expect(app).toHaveFocus();
    expect(app).toHaveAccessibleDescription(/Incohérence signalée\./);
    await user.keyboard("{Enter}");
    expect(await screen.findByText("page item")).toBeInTheDocument();
  });

  it("dessine les arêtes en SVG décoratif", () => {
    const { container } = render(
      <MemoryRouter>
        <DependencyGraph report={REPORT} flagged={new Set()} />
      </MemoryRouter>,
    );
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Utilise (niveau 1)",
      "Cet élément",
      "Utilisé par (niveau 1)",
      "Utilisé par (niveau 2)",
    ]);
  });
});
```

- [ ] **Step 3 : constater l'échec** — `npx vitest run src/shell/dependencies/DependencyGraph.test.tsx`. Attendu : import introuvable.

- [ ] **Step 4 : implémentation** — `shell/src/shell/dependencies/DependencyGraph.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// DEPS : graphe des dépendances en colonnes de profondeur (amont à gauche, item au centre, aval à
// droite). Nœuds = contrôles natifs : liens (items) ou boutons (collections, item courant ; un
// bouton épingle le surlignage de ses arêtes, aria-pressed) — jamais d'élément non interactif rendu
// focalisable (jsx-a11y/no-noninteractive-tabindex, ruleset recommandé actif). Tab les parcourt
// colonne par colonne, Entrée ouvre un item ; au focus, les arêtes du nœud sont surlignées et
// aria-describedby énonce ses voisins. Arêtes en SVG décoratif (aria-hidden) : la
// vue liste reste l'alternative textuelle complète. Pas de bibliothèque de graphe (spec § 10 Q11).
import { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { DependencyReport } from "../../api/types";
import { Badge } from "../../ui/kit/Badge";
import { cn } from "../../lib/utils";
import { t } from "../../i18n";
import { nodeKey } from "./issueText";
import "../../i18n/domains/automation";

type Line = { from: string; to: string; x1: number; y1: number; x2: number; y2: number };

/** Colonnes triées par profondeur signée : amont < 0, item = 0, aval > 0 (plus court chemin sur
 *  les arêtes visibles ; un nœud sans arête visible — atteint via un objet masqué — va à ±1). */
export function columnsOf(report: DependencyReport): { depth: number; keys: string[] }[] {
  const uses = new Map<string, string[]>();
  const usedBy = new Map<string, string[]>();
  for (const e of report.edges) {
    const a = nodeKey(e.from);
    const b = nodeKey(e.to);
    uses.set(a, [...(uses.get(a) ?? []), b]);
    usedBy.set(b, [...(usedBy.get(b) ?? []), a]);
  }
  const root = nodeKey(report.target);
  const depth = new Map<string, number>([[root, 0]]);
  for (const [adj, sign] of [
    [uses, -1],
    [usedBy, 1],
  ] as const) {
    let frontier = [root];
    for (let d = 1; frontier.length > 0; d++) {
      const next: string[] = [];
      for (const k of frontier) {
        for (const n of adj.get(k) ?? []) {
          if (!depth.has(n)) {
            depth.set(n, sign * d);
            next.push(n);
          }
        }
      }
      frontier = next;
    }
  }
  for (const n of report.nodes) {
    if (!depth.has(nodeKey(n))) depth.set(nodeKey(n), n.direction === "upstream" ? -1 : 1);
  }
  const byDepth = new Map<number, string[]>();
  for (const [k, d] of depth) byDepth.set(d, [...(byDepth.get(d) ?? []), k]);
  return [...byDepth.entries()]
    .sort(([a], [b]) => a - b)
    .map(([d, keys]) => ({ depth: d, keys: keys.sort() }));
}

function columnLabel(depth: number): string {
  if (depth === 0) return t("deps.colTarget");
  return depth < 0
    ? t("deps.colUpstream", { n: -depth })
    : t("deps.colDownstream", { n: depth });
}

export function DependencyGraph({
  report,
  flagged,
}: {
  report: DependencyReport;
  flagged: Set<string>;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [focused, setFocused] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const titles = new Map<string, string>([[nodeKey(report.target), report.target.title]]);
  for (const n of report.nodes) titles.set(nodeKey(n), n.title);
  const types = new Map<string, string>([[nodeKey(report.target), report.target.type]]);
  for (const n of report.nodes) types.set(nodeKey(n), n.type);
  const rootKey = nodeKey(report.target);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const origin = el.getBoundingClientRect();
    const pos = new Map<string, DOMRect>();
    el.querySelectorAll<HTMLElement>("[data-node]").forEach((n) =>
      pos.set(n.dataset.node ?? "", n.getBoundingClientRect()),
    );
    setLines(
      report.edges.flatMap((e) => {
        const a = pos.get(nodeKey(e.from)); // consommateur, à droite
        const b = pos.get(nodeKey(e.to)); // dépendance, à gauche
        if (!a || !b) return [];
        return [
          {
            from: nodeKey(e.from),
            to: nodeKey(e.to),
            x1: a.left - origin.left,
            y1: a.top + a.height / 2 - origin.top,
            x2: b.right - origin.left,
            y2: b.top + b.height / 2 - origin.top,
          },
        ];
      }),
    );
  }, [report]);

  function description(k: string): string {
    const uses = report.edges.filter((e) => nodeKey(e.from) === k).map((e) => titles.get(nodeKey(e.to)));
    const usedBy = report.edges.filter((e) => nodeKey(e.to) === k).map((e) => titles.get(nodeKey(e.from)));
    return [
      uses.length ? t("deps.descUses", { list: uses.join(", ") }) : "",
      usedBy.length ? t("deps.descUsedBy", { list: usedBy.join(", ") }) : "",
      flagged.has(k) ? t("deps.flagged") : "",
    ]
      .filter(Boolean)
      .join(" ");
  }

  const chip = (k: string) =>
    cn(
      "inline-block rounded border px-2 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
      k === rootKey ? "border-accent font-semibold text-ink" : "border-rule text-accent",
    );

  return (
    <div ref={box} className="relative overflow-x-auto py-2">
      <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full">
        {lines.map((l) => {
          const hot = [focused, pinned].some((k) => k !== null && (l.from === k || l.to === k));
          return (
            <line
              key={`${l.from}>${l.to}`}
              x1={l.x1}
              y1={l.y1}
              x2={l.x2}
              y2={l.y2}
              className={hot ? "stroke-accent" : "stroke-rule"}
              strokeWidth={hot ? 2 : 1}
            />
          );
        })}
      </svg>
      <div className="relative flex gap-10">
        {columnsOf(report).map((col) => (
          <section
            key={col.depth}
            aria-labelledby={`deps-col-${col.depth}`}
            className="flex min-w-40 flex-col gap-2"
          >
            <h3 id={`deps-col-${col.depth}`} className="text-xs font-medium text-ink-2">
              {columnLabel(col.depth)}
            </h3>
            <ol className="flex flex-col gap-2">
              {col.keys.map((k) => {
                const descId = `deps-desc-${k.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
                const [, id] = k.split(/:(.*)/s);
                return (
                  <li key={k} className="flex items-center gap-1">
                    {types.get(k) === "item" && k !== rootKey ? (
                      <Link
                        to={`/items/${id}`}
                        data-node={k}
                        aria-describedby={descId}
                        onFocus={() => setFocused(k)}
                        onBlur={() => setFocused(null)}
                        className={chip(k)}
                      >
                        {titles.get(k)}
                      </Link>
                    ) : (
                      <button
                        type="button"
                        data-node={k}
                        aria-describedby={descId}
                        aria-pressed={pinned === k}
                        onClick={() => setPinned((p) => (p === k ? null : k))}
                        onFocus={() => setFocused(k)}
                        onBlur={() => setFocused(null)}
                        className={chip(k)}
                      >
                        {titles.get(k)}
                      </button>
                    )}
                    <span id={descId} className="sr-only">
                      {description(k)}
                    </span>
                    {flagged.has(k) && (
                      <span aria-hidden="true">
                        <Badge variant="warn">!</Badge>
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </section>
        ))}
      </div>
    </div>
  );
}
```

(Le test attend `keys` triées : `["item:a1", "item:h1"]` — `keys.sort()` ordonne par clé, stable et
déterministe ; l'ordre visuel par titre n'est pas exigé.)

- [ ] **Step 5 : sélecteur Liste/Graphe** — dans `DependenciesPanel.tsx` : importer
`useUrlSyncedState` (`../../lib/useUrlSyncedState` — SP-B9 ; il préserve `location.state`, AUD-088,
ce qu'un `useSearchParams` direct perdrait), `Segmented` (`../../ui/kit/Segmented`) et
`DependencyGraph`. Au début du composant (avant tout `return`, règle des hooks) :

```tsx
  const [deps, setDeps] = useUrlSyncedState<"graph">("deps", null);
  const view = deps === "graph" ? "graph" : "list";
  const setView = (next: string) => setDeps(next === "graph" ? "graph" : null);
```

et remplacer les deux `<NodeList …/>` par :

```tsx
      <Segmented
        aria-label={t("deps.viewLabel")}
        value={view}
        onValueChange={setView}
        options={[
          { value: "list", label: t("deps.viewList") },
          { value: "graph", label: t("deps.viewGraph") },
        ]}
      />
      {view === "graph" ? (
        <DependencyGraph report={report} flagged={flagged} />
      ) : (
        <>
          <NodeList
            label={t("deps.uses")}
            nodes={report.nodes.filter((n) => n.direction === "upstream")}
            flagged={flagged}
          />
          <NodeList
            label={t("deps.usedBy")}
            nodes={report.nodes.filter((n) => n.direction === "downstream")}
            flagged={flagged}
          />
        </>
      )}
```

Ajouter à `DependenciesPanel.test.tsx` :

```tsx
  it("bascule en vue graphe et le garde dans l'URL", async () => {
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([])) });
    await userEvent.click(await screen.findByRole("radio", { name: "Graphe" }));
    expect(screen.getByRole("heading", { name: "Cet élément" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Utilise" })).toBeNull();
  });
```

- [ ] **Step 6 : tests verts** — `npx vitest run src/shell/dependencies/` ; `npx tsc --noEmit` ;
`npx eslint src/shell/dependencies` (pas `npm run lint -- …` : les arguments iraient à la dernière
commande de la chaîne `lint`, pas à ESLint) — doit être vert, `jsx-a11y` compris.

- [ ] **Step 7 : falsification** — retirer `aria-describedby={descId}` du `<Link>` : le test clavier
doit échouer sur `toHaveAccessibleDescription` ; restaurer.

- [ ] **Step 8 : commit**

```bash
git add shell/src/shell/dependencies shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(shell): vue graphe des dépendances, parcourable au clavier (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : suggestions de partage dans le dialogue, retrait de la propagation UX

**Constats :** spec § 8.3 (suggestions après l'enregistrement), § 10 Q3/Q4 ; mécanismes concurrents
à retirer : propagation UX-03 (`POST /v1/items/{id}/sharing/propagate`, case « Partager aussi les
cartes et données utilisées ») et `UnsharedSource` (j13-008). `PublishDialog` (j03-012) est conservé
(§ 10 Q14) et garde `useReferencedCollectionIds`.

**Files :**
- Create : `shell/src/shell/dependencies/ShareSuggestions.tsx`, `shell/src/shell/dependencies/ShareSuggestions.test.tsx`
- Modify : `shell/src/shell/ShareForm.tsx` (l.399-445 `UnsharedSource`, l.447-489 état et `submit`, l.579 et
  l.615-650 case et rapport de propagation), `shell/src/shell/ShareForm.test.tsx` (l.45-48, l.398-440),
  i18n fr/en (`automation` pour `deps.suggest*` ; retrait de `share.propagate*`, `shareForm.unsharedSource`,
  `shareForm.shareSourceButton`, `shareForm.shareSourceFailed` dans leurs domaines réels — `grep -rn` les clés),
  `shell/e2e/mocks.ts` (`mockWowStarter`, l.1091-1170), `shell/e2e/wow-parcours.spec.ts` (l.18-35),
  `shell/e2e/journeys/j14/wow.spec.ts` (**à adapter** : il coche la case de propagation, l.59-61 sur
  v1/ux)
- Delete : `core/app/starter/propagation.py`, `core/tests/test_starter_propagation.py`, la route
  `post_propagate_sharing` (`core/app/starter/routes.py` l.70-76) et le schéma `PropagationReport`
  (`core/app/starter/schemas.py`), `propagateSharing` (`shell/src/api/domains/starter.ts`, type
  `ItemClient`, `partialItemClient.ts`, stubs Static/Desktop), `usePropagateSharing`
  (`starter.hooks.ts`), le type TS `PropagationReport`, la ligne `demarrage-partage-propage` de
  `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Consomme : `useDependencies`, `useApplyDependencyFixes`, `fixLabel`, `titleIndex`, `issueMessage` (tâches 8-9).
- Produit : `ShareSuggestions({ itemId, onDone }: { itemId: string; onDone: () => void })`.

- [ ] **Step 1 : i18n** — fr (`automation`) :

```ts
  "deps.suggestTitle": "Pour que ces personnes voient tout",
  "deps.suggestIntro": "Ces éléments utilisés ne leur sont pas encore visibles :",
  "deps.suggestApply": "Appliquer ({n})",
  "deps.suggestSkip": "Ignorer",
```

en :

```ts
  "deps.suggestTitle": "So these people can see everything",
  "deps.suggestIntro": "These items in use are not visible to them yet:",
  "deps.suggestApply": "Apply ({n})",
  "deps.suggestSkip": "Skip",
```

- [ ] **Step 2 : test rouge** — `shell/src/shell/dependencies/ShareSuggestions.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { DependencyIssue, DependencyReport } from "../../api/types";
import { ShareSuggestions } from "./ShareSuggestions";

const GRANT: DependencyIssue = {
  id: "missing_access:item:m1:group:g1", code: "missing_access",
  consumer: { type: "item", id: "a1" },
  dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  ref: null, audience: { type: "group", id: "g1", name: "Terrain" }, ownerName: "alice",
  fix: { id: "grant:item:m1:group:g1", kind: "grant", broader: false, allowed: true, reason: null },
};
const TENANT: DependencyIssue = {
  ...GRANT, id: "missing_access:collection:c1:tenant",
  dependency: { type: "collection", id: "c1", title: "Parcelles", resourceType: "collection" },
  audience: { type: "tenant" },
  fix: { id: "grant:collection:c1:tenant", kind: "grant", broader: true, allowed: true, reason: null },
};
const PUBLISH: DependencyIssue = {
  ...GRANT, id: "missing_access:item:m1:anonymous", audience: { type: "anonymous" },
  fix: { id: "grant:item:m1:anonymous", kind: "grant", broader: false, allowed: true, reason: null },
};
const REMOVE: DependencyIssue = {
  ...GRANT, id: "unavailable_reference:a1:x", code: "unavailable_reference", dependency: null, ref: "x",
  audience: null, fix: { id: "unref:item:a1:x", kind: "remove_reference", broader: false, allowed: true, reason: null },
};
const rep = (issues: DependencyIssue[]): DependencyReport => ({
  target: { type: "item", id: "a1", title: "App", resourceType: "app" },
  nodes: [], edges: [], hiddenCount: 0, sharingChecked: true, truncated: false, issues,
});

function renderIt(client: object, onDone = vi.fn()) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={client as never}>
          <ShareSuggestions itemId="a1" onDone={onDone} />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return onDone;
}

it("ne propose que les partages (jamais un retrait de référence), cochés par défaut", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT, REMOVE])),
    applyDependencyFixes: vi.fn().mockResolvedValue({ applied: ["grant:item:m1:group:g1"], skipped: [] }),
  };
  const onDone = renderIt(client);
  const box = await screen.findByRole("checkbox", { name: "Partager « Carte » en lecture avec le groupe « Terrain »" });
  expect(box).toBeChecked();
  expect(screen.queryByText(/Retirer la référence/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Appliquer (1)" }));
  expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", ["grant:item:m1:group:g1"]);
  expect(onDone).toHaveBeenCalled();
});

it("n'élargit jamais l'audience par défaut : tenant, anonyme et broader proposés décochés", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT, TENANT, PUBLISH])),
    applyDependencyFixes: vi.fn().mockResolvedValue({ applied: [], skipped: [] }),
  };
  renderIt(client);
  expect(
    await screen.findByRole("checkbox", { name: /Partager « Carte » en lecture avec le groupe/ }),
  ).toBeChecked();
  const tenant = screen.getByRole("checkbox", { name: /Rendre « Parcelles » visible de tous/ });
  expect(tenant).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: /Publier « Carte »/ })).not.toBeChecked();
  await userEvent.click(tenant); // élargissement délibéré, case par case
  await userEvent.click(screen.getByRole("button", { name: "Appliquer (2)" }));
  expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", [
    "grant:item:m1:group:g1",
    "grant:collection:c1:tenant",
  ]);
});

it("ferme directement s'il n'y a rien à proposer", async () => {
  const onDone = renderIt({ getDependencies: vi.fn().mockResolvedValue(rep([REMOVE])) });
  await vi.waitFor(() => expect(onDone).toHaveBeenCalled());
});

it("Ignorer ferme sans rien appliquer", async () => {
  const client = { getDependencies: vi.fn().mockResolvedValue(rep([GRANT])), applyDependencyFixes: vi.fn() };
  const onDone = renderIt(client);
  await userEvent.click(await screen.findByRole("button", { name: "Ignorer" }));
  expect(client.applyDependencyFixes).not.toHaveBeenCalled();
  expect(onDone).toHaveBeenCalled();
});
```

- [ ] **Step 3 : constater l'échec** — `cd shell && npx vitest run src/shell/dependencies/ShareSuggestions.test.tsx`. Attendu : import introuvable.

- [ ] **Step 4 : `ShareSuggestions.tsx`**

```tsx
// SPDX-License-Identifier: Apache-2.0
// DEPS (D13b) : après l'enregistrement d'un partage, propose les partages des dépendances que la
// nouvelle audience ne lit pas. Partage strict : rien n'est accordé sans clic. Seuls les correctifs
// `grant` autorisés sont proposés ici ; un retrait de référence reste sur la page d'item. Seuls les
// partages de GROUPE sont pré-cochés : tout élargissement (tenant, anonyme, `broader`) doit être
// coché délibérément (décision 2026-12-08, spec § 10 Q15, à valider par Tanguy).
import { useEffect, useMemo, useState } from "react";
import { useApplyDependencyFixes, useDependencies } from "../../api/hooks";
import { Button } from "../../ui/kit/Button";
import { Checkbox } from "../../ui/kit/Checkbox";
import { LoadingState } from "../../ui/kit/LoadingState";
import { t } from "../../i18n";
import type { DependencyIssue } from "../../api/types";
import { fixLabel, titleIndex } from "./issueText";
import "../../i18n/domains/automation";

/** Pré-coché : partage en lecture à un groupe nommé, sans effet `broader`. */
const checkedByDefault = (i: DependencyIssue) => i.audience?.type === "group" && !i.fix?.broader;

export function ShareSuggestions({ itemId, onDone }: { itemId: string; onDone: () => void }) {
  const q = useDependencies(itemId);
  const apply = useApplyDependencyFixes(itemId);
  // Ne lire le rapport qu'après le refetch provoqué par l'invalidation de useSetSharing : un
  // rapport en cache décrirait l'audience d'avant l'enregistrement.
  const ready = q.isSuccess && !q.isFetching;
  const offers = useMemo(
    () => (ready ? q.data.issues.filter((i) => i.fix?.kind === "grant" && i.fix.allowed) : []),
    [ready, q.data],
  );
  // Cases dont l'utilisateur a inversé l'état par défaut (checkedByDefault).
  const [toggled, setToggled] = useState<Set<string>>(new Set());
  const isChecked = (i: DependencyIssue) => checkedByDefault(i) !== toggled.has(i.id);
  useEffect(() => {
    if (q.isError || (ready && offers.length === 0)) onDone();
  }, [q.isError, ready, offers.length, onDone]);
  if (!ready || offers.length === 0) return <LoadingState label={t("deps.loading")} />;
  const titles = titleIndex(q.data);
  const chosen = offers.filter(isChecked);

  async function submit() {
    try {
      await apply.mutateAsync(chosen.map((i) => i.fix!.id));
      onDone();
    } catch {
      /* surfaced via apply.isError */
    }
  }

  return (
    <section aria-labelledby="deps-suggest-title" className="flex flex-col gap-3">
      <h3 id="deps-suggest-title" className="text-sm font-semibold text-ink">
        {t("deps.suggestTitle")}
      </h3>
      <p className="text-xs text-ink-2">{t("deps.suggestIntro")}</p>
      <ul className="flex flex-col gap-2">
        {offers.map((i) => (
          <li key={i.id} className="flex items-start gap-2 text-sm">
            <Checkbox
              id={`sugg-${i.id}`}
              checked={isChecked(i)}
              onCheckedChange={() =>
                setToggled((prev) => {
                  const next = new Set(prev);
                  if (next.has(i.id)) next.delete(i.id);
                  else next.add(i.id);
                  return next;
                })
              }
            />
            <label htmlFor={`sugg-${i.id}`}>
              {fixLabel(i, titles)}
              {i.fix?.broader && (
                <strong className="block text-warn">{t("deps.broaderWarning")}</strong>
              )}
            </label>
          </li>
        ))}
      </ul>
      {apply.isError && (
        <p role="alert" className="text-sm text-danger">
          {t("deps.applyFailed")}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={onDone}>
          {t("deps.suggestSkip")}
        </Button>
        <Button
          type="button"
          size="sm"
          disabled={chosen.length === 0 || apply.isPending}
          onClick={() => void submit()}
        >
          {t("deps.suggestApply", { n: chosen.length })}
        </Button>
      </div>
    </section>
  );
}
```

`onDone` vient de `ShareForm` ; s'il n'est pas stable, l'effet peut se rejouer : appeler `onDone` une
seule fois via un `useRef<boolean>` garde (`if (done.current) return; done.current = true;`).
`Checkbox` : vérifier sa signature (`id`, `checked`, `onCheckedChange`) dans `shell/src/ui/kit/Checkbox.tsx`.

- [ ] **Step 5 : brancher dans `ShareForm`** — dans `shell/src/shell/ShareForm.tsx` :
1. supprimer `UnsharedSource` (l.399-445) et son rendu (l.579) ; supprimer `usePropagateSharing`,
   `showPropagate`, `propagate`, `report`, le type `PropagationReport` importé, la case et le bloc
   de rapport (l.615-650) ;
2. ajouter `const [suggest, setSuggest] = useState(false);` et, dans `submit`, remplacer le bloc
   propagation + `onDone()` par `setSuggest(true);` après `await setSharing.mutateAsync(...)` ;
3. juste avant le `return` principal (après les hooks) :

```tsx
  if (suggest) return <ShareSuggestions itemId={item.pk} onDone={onDone} />;
```

`useReferencedCollectionIds` : si plus rien ne le consomme dans `ShareForm`, retirer l'import (il
reste utilisé par `PublishDialog`).

`ShareForm.test.tsx` : supprimer `propagateUrl`, son handler par défaut et les tests « app: propagates
… » / « app: no propagation … » et ceux de `UnsharedSource` (`grep -n "unsharedSource\|Partager la source" `) ;
ajouter un handler par défaut `http.get("https://core.test/v1/items/:pk/dependencies", () => HttpResponse.json({ target: { type: "item", id: "1", title: "x", resourceType: "app" }, nodes: [], edges: [], hiddenCount: 0, sharingChecked: true, truncated: false, issues: [] }))`
(rien à proposer ⇒ `onDone` est appelé, les tests existants qui attendent `onDone` restent verts), et :

```tsx
test("DEPS : après Enregistrer, propose de partager une dépendance illisible par le groupe", async () => {
  server.use(
    http.get("https://core.test/v1/items/:pk/dependencies", () =>
      HttpResponse.json({
        target: { type: "item", id: "1", title: "App", resourceType: "app" }, nodes: [], edges: [],
        hiddenCount: 0, sharingChecked: true, truncated: false,
        issues: [{ id: "i1", code: "missing_access", consumer: { type: "item", id: "1" },
          dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" }, ref: null,
          audience: { type: "group", id: "g1", name: "Terrain" }, ownerName: "alice",
          fix: { id: "grant:item:m1:group:g1", kind: "grant", broader: false, allowed: true, reason: null } }],
      }),
    ),
  );
  // rendre ShareForm comme les tests voisins (même helper), cocher un groupe, Enregistrer
  // …
  expect(await screen.findByRole("checkbox", { name: /Partager « Carte »/ })).toBeChecked();
});
```

(reprendre le helper de rendu et la séquence « cocher un groupe puis Enregistrer » du test voisin le
plus proche du fichier, l.398 dans v1/ux, au lieu des `// …`.)

- [ ] **Step 6 : retirer la propagation côté cœur et client** — supprimer les fichiers et symboles
listés en « Delete » ; dans `core/app/starter/routes.py`, retirer l'import `propagate_sharing` et la
route ; puis :

```bash
cd core && grep -rn "propagat" app tests | grep -v "^tests/.*lineage" ; cd ../shell && grep -rn "propagateSharing\|PropagationReport\|share\.propagate" src e2e
```

Attendu : aucune occurrence (hors le mot « propagates » de tests sans rapport). Régénérer OpenAPI + types
(§ Commandes de `CLAUDE.md`) : la route disparaît de `core/openapi.json` et de `core-schema.d.ts`.
Retirer la ligne `demarrage-partage-propage` de l'inventaire.

- [ ] **Step 7 : E2E existants** — `shell/e2e/mocks.ts` (`mockWowStarter`) : remplacer la route
`…/dash-wow/sharing/propagate` par :

```ts
  // DEPS : la carte est proposée au partage après l'enregistrement (suggestions, D13b).
  await page.route("https://core.test/v1/items/dash-wow/dependencies", (r) =>
    r.fulfill({
      json: {
        target: { type: "item", id: "dash-wow", title: "Chantiers — tableau de bord", resourceType: "dashboard" },
        nodes: [], edges: [], hiddenCount: 0, sharingChecked: true, truncated: false,
        issues: opts.propagated && opts.propagated.count > 0 ? [] : [
          { id: "i-map", code: "missing_access", consumer: { type: "item", id: "dash-wow" },
            dependency: { type: "item", id: "map-chantiers", title: "Chantiers", resourceType: "map" },
            ref: null, audience: { type: "group", id: "g-terrain", name: "Équipe terrain" }, ownerName: null,
            fix: { id: "grant:item:map-chantiers:group:g-terrain", kind: "grant", broader: false, allowed: true, reason: null } },
        ],
      },
    }),
  );
  await page.route("https://core.test/v1/items/dash-wow/dependencies/fixes", (r) => {
    if (opts.propagated) opts.propagated.count += 1;
    return r.fulfill({ json: { applied: ["grant:item:map-chantiers:group:g-terrain"], skipped: [] } });
  });
```

(reprendre l'`id` réel du groupe « Équipe terrain » du mock.) `wow-parcours.spec.ts` : supprimer
l'attente sur la case « Partager aussi les cartes et données utilisées » ; après `Enregistrer`,
remplacer le bloc propagation/rapport/« Fermer » par :

```ts
  await step(page.getByRole("button", { name: "Appliquer (1)" }));
  await expect.poll(() => propagated.count).toBe(1);
```

Un clic de moins qu'avant (la case de propagation disparaît, « Fermer » devient « Appliquer (1) ») :
le budget « 15 au plus » tient toujours ; ajuster le décompte attendu si le test l'asserte exactement.
`journeys/j14/wow.spec.ts` **est** à adapter de la même façon (il coche la case, l.59-61 sur v1/ux).

- [ ] **Step 8 : tests verts** —

```bash
cd shell && npx vitest run src/shell/dependencies src/shell/ShareForm.test.tsx src/api && npx tsc --noEmit
npx playwright test e2e/wow-parcours.spec.ts --retries=0
# journeys/ est exclu de la config par défaut (testIgnore) : config dédiée
npx playwright test --config playwright.journeys.config.ts e2e/journeys/j14/wow.spec.ts e2e/journeys/j13/sharing-ui.spec.ts --retries=0
cd ../core && uv run pytest tests/test_starter*.py tests/test_feature_inventory.py -q
```

- [ ] **Step 9 : falsification** — retirer `&& !q.isFetching` de `ready` : documenter le résultat
(le test vitest peut rester vert car msw répond instantanément — le garde vise le cache réel ; si
aucun test ne le détecte, ajouter à `ShareSuggestions.test.tsx` un cas où `getDependencies` renvoie
d'abord un rapport sans incohérence puis un rapport avec `GRANT`, sous un `QueryClient` préchargé
via `setQueryData(["dependencies","a1"], rep([]))` : `onDone` ne doit pas être appelé avant le refetch).

- [ ] **Step 10 : commit**

```bash
git add -A core/app/starter core/tests/test_starter_propagation.py core/openapi.json docs/revue/inventaire-fonctionnalites.jsonl \
  shell/src shell/e2e/mocks.ts shell/e2e/wow-parcours.spec.ts shell/e2e/journeys/j14/wow.spec.ts
git status --short   # vérifier : rien hors de ces chemins, jamais .superpowers/
git commit -m "feat(shell): suggestions de partage des dépendances, remplace la propagation (deps)

BREAKING CHANGE: POST /v1/items/{id}/sharing/propagate est retiré ; utiliser
GET /v1/items/{id}/dependencies puis POST /v1/items/{id}/dependencies/fixes.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : E2E `item-dependencies.spec.ts`

**Constats :** CLAUDE.md « chaque feature visible a sa spec E2E Playwright », `retries: 0`.

**Files :**
- Create : `shell/e2e/item-dependencies.spec.ts`

**Interfaces :** consomme `mockCore`, `mockItemDetail` (`shell/e2e/mocks.ts`) et le helper axe des specs
d'accessibilité existantes (`grep -rln "AxeBuilder" shell/e2e | head -1` pour le patron).

- [ ] **Step 1 : spec** —

```ts
// SPDX-License-Identifier: Apache-2.0
// DEPS (v0.6-M, D13b) : panneau des dépendances de la page d'item, correctifs confirmés, graphe au
// clavier, suggestions après l'enregistrement d'un partage.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mockCore, mockItemDetail } from "./mocks";

const TARGET = { type: "item", id: "1", title: "Alpha", resourceType: "app" };
const MAP = { type: "item", id: "m1", title: "Carte chantiers", resourceType: "map" };
const COL = { type: "collection", id: "chantiers", title: "Chantiers", resourceType: "collection" };
const PUBLISH_MAP = {
  id: "missing_access:item:m1:anonymous", code: "missing_access", consumer: { type: "item", id: "1" },
  dependency: MAP, ref: null, audience: { type: "anonymous" }, ownerName: "alice",
  fix: { id: "grant:item:m1:anonymous", kind: "grant", broader: false, allowed: true, reason: null },
};
const BROKEN = {
  id: "unavailable_reference:1:zz", code: "unavailable_reference", consumer: { type: "item", id: "1" },
  dependency: null, ref: "zz", audience: null, ownerName: null,
  fix: { id: "unref:item:1:zz", kind: "remove_reference", broader: false, allowed: true, reason: null },
};

async function mockDependencies(page: Page, initial: object[]) {
  const state = { issues: initial, posted: [] as string[][] };
  await page.route("https://core.test/v1/items/1/dependencies", (r) =>
    r.fulfill({
      json: {
        target: TARGET,
        nodes: [
          { ...MAP, direction: "upstream" },
          { ...COL, direction: "upstream" },
        ],
        edges: [
          { from: { type: "item", id: "1" }, to: { type: "item", id: "m1" } },
          { from: { type: "item", id: "m1" }, to: { type: "collection", id: "chantiers" } },
        ],
        hiddenCount: 0,
        sharingChecked: true, truncated: false,
        issues: state.issues,
      },
    }),
  );
  await page.route("https://core.test/v1/items/1/dependencies/fixes", async (r) => {
    const { fixIds } = r.request().postDataJSON() as { fixIds: string[] };
    state.posted.push(fixIds);
    state.issues = [];
    await r.fulfill({ json: { applied: fixIds, skipped: [] } });
  });
  return state;
}

test.beforeEach(async ({ page }) => {
  await mockCore(page);
  // Signature réelle : mockItemDetail(page, pk, overrides) — défauts resourceType "dataset", title "".
  await mockItemDetail(page, "1", { resourceType: "app", title: "Alpha" });
});

test("corrige toutes les incohérences après confirmation", async ({ page }) => {
  const state = await mockDependencies(page, [PUBLISH_MAP, BROKEN]);
  await page.goto("/items/1");
  const panel = page.getByRole("region", { name: "Dépendances" });
  await expect(panel.getByText("« Carte chantiers » n'est pas visible pour les visiteurs anonymes.")).toBeVisible();
  await panel.getByRole("button", { name: "Tout corriger (2)" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByText("Publier « Carte chantiers » (visiteurs anonymes)")).toBeVisible();
  await expect(dialog.getByText(/Retirer la référence zz/)).toBeVisible();
  await dialog.getByRole("button", { name: "Appliquer" }).click();
  await expect(panel.getByText("Aucune incohérence de dépendances.")).toBeVisible();
  expect(state.posted).toEqual([["grant:item:m1:anonymous", "unref:item:1:zz"]]);
  // Audit borné au panneau : les violations connues du chrome sont gérées par les exclusions de
  // a11y-audit.spec.ts, pas ici.
  const axe = await new AxeBuilder({ page }).include('section[aria-labelledby="deps-title"]').analyze();
  expect(axe.violations).toEqual([]);
});

test("le graphe se parcourt au clavier et ouvre un item", async ({ page }) => {
  await mockDependencies(page, []);
  await page.goto("/items/1?deps=graph");
  const node = page.getByRole("link", { name: "Carte chantiers" });
  await node.focus();
  await expect(node).toHaveAccessibleDescription(/Utilise : Chantiers\..*Utilisé par : Alpha\./);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/items\/m1$/);
});

test("propose le partage des dépendances après l'enregistrement d'un partage", async ({ page }) => {
  const grant = {
    ...PUBLISH_MAP, id: "missing_access:item:m1:group:g1", audience: { type: "group", id: "g1", name: "Terrain" },
    fix: { ...PUBLISH_MAP.fix, id: "grant:item:m1:group:g1" },
  };
  const state = await mockDependencies(page, [grant]);
  await mockSharing(page); // GET/PUT …/items/1/sharing + groupes : ni mockCore ni mockItemDetail ne les servent
  await page.goto("/items/1?panel=share");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  const box = page.getByRole("checkbox", { name: "Partager « Carte chantiers » en lecture avec le groupe « Terrain »" });
  await expect(box).toBeChecked();
  await page.getByRole("button", { name: "Appliquer (1)" }).click();
  await expect.poll(() => state.posted).toEqual([["grant:item:m1:group:g1"]]);
});
```

`mockSharing(page)` est un helper local de la spec à écrire : `GET https://core.test/v1/items/1/sharing`
→ `{ public: false, groups: [] }`, `PUT` même URL → 204, et la liste des groupes consommée par
`ShareForm` (`listGroups`, `shell/src/api/domains/items.ts:212` ; reprendre l'URL exacte et la forme
d'un `Group` dans `e2e/journeys/j13/sharing-ui.spec.ts`) → un groupe `{ id: "g1", name: "Terrain" }`
à cocher avant « Enregistrer » si le formulaire l'exige. Vérifier aussi l'ouverture du partage par
`?panel=share` (`grep -n "panel=share\|useUrlSyncedState" shell/src/pages/ItemDetailPage.tsx`) ;
si le panneau s'ouvre autrement, passer par le menu « Actions » → « Partager » comme
`wow-parcours.spec.ts`. Si `mockItemDetail` fournit déjà une route `…/dependencies` générique,
déclarer `mockDependencies` après (Playwright : la dernière route déclarée gagne).

- [ ] **Step 2 : exécuter** — `cd shell && npx playwright test e2e/item-dependencies.spec.ts --retries=0` — 3 passed.

- [ ] **Step 3 : falsification** — dans `DependenciesPanel`, ne plus afficher « Tout corriger » : le
test 1 échoue ; restaurer.

- [ ] **Step 4 : commit**

```bash
git add shell/e2e/item-dependencies.spec.ts
git commit -m "test(shell): parcours E2E du moteur de dépendances (deps)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : clôture du couloir

**Files :** `CHANGELOG.md` ([Unreleased]), `docs/revue/2026-09-04-backlog.md`,
`docs/superpowers/2026-08-27-historique-execution-continu.md`, `docs/revue/inventaire-fonctionnalites.jsonl`
(déjà touché en tâches 6 et 11), bilan régénéré. **Pas de ligne dans `CLAUDE.md` § Livré** tant que le
couloir n'est pas fusionné dans `dev` (le contrôleur de fusion l'ajoute, une ligne).

- [ ] **Step 1 : portes de qualité** (mêmes invocations qu'en CI) :

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
# app/lineage n'est pas dans le périmètre --strict de la CI : la porte réelle est le cliquet par
# fichier (ci.yml, AUD-125). dependencies.py et collections/sharing.py sont neufs : toute erreur y est
# une régression — les typer complètement.
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run pytest tests/test_lineage.py tests/test_dependencies.py tests/test_write_services_deps.py \
  tests/test_dependencies_routes.py tests/test_mcp_tools_lineage.py tests/test_feature_inventory.py \
  tests/test_mcp_read_only_mode.py tests/test_mcp_annotations.py tests/test_mcp_catalog_doc.py \
  tests/test_configs_if_match.py tests/test_sharing_routes.py tests/test_collections_sharing_routes.py -q
PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write
cd ../shell && npm run lint && npm run format:check && npx tsc --noEmit
npx vitest run src/shell/dependencies src/shell/ShareForm.test.tsx src/pages/ItemDetailPage.test.tsx src/api src/i18n
npx playwright test e2e/item-dependencies.spec.ts e2e/wow-parcours.spec.ts --retries=0
npm run build && node scripts/check-bundle-size.mjs dist/.vite/manifest.json .bundle-size-threshold
```

Puis la suite E2E complète (piège n°6) et `uv run pytest` complet avec `CORE_TEST_DATABASE_URL`
(piège SP-43). Tout rouge est réel (CLAUDE.md) : le diagnostiquer, sauf les 2 intermittents documentés.

- [ ] **Step 2 : jumelles** (piège n°14) —

```bash
grep -rn "sharing/propagate\|propagateSharing\|UnsharedSource" core shell/src shell/e2e docs/guides
grep -rn "getLineage\|useLineage" shell/src | grep -v test
```

Attendu : aucune occurrence de la première commande ; la seconde ne liste que `LineagePanel` (pipeline
builder). Vérifier aussi que le catalogue MCP généré (tâche 7) est committé et que `core/openapi.json`
ne contient plus `propagate`.

- [ ] **Step 3 : documents** —
- `CHANGELOG.md` [Unreleased] : « Ajouté » — analyse des dépendances par item (REST, MCP, panneau,
  graphe, suggestions de partage) ; « Rupture » — retrait de `POST /v1/items/{id}/sharing/propagate`
  et de la case « Partager aussi les cartes et données utilisées » (remplacées par les suggestions).
- Backlog : ouvrir 3 REV (numéros suivants libres, `grep -o "REV-[0-9]*" docs/revue/2026-09-04-backlog.md | sort -t- -k2 -n | tail -1`) :
  `PublishDialog` sans contrôle des cartes D13 ni de l'audience anonyme simulée (§ 10 Q14) ;
  coût de `build_graph` au-delà de 10^4 configs par tenant (pas de cache) ; échéance d'un partage de
  dépendance non alignée sur celle du partage de l'item.
- Historique continu : entrée du couloir DEPS (déviations, falsifications, revues).

- [ ] **Step 4 : revue finale de branche** (piège n°4) — confiée à un relecteur frais, sur le diff
complet `git diff dev...HEAD`, en lui donnant le code et la spec, pas les conclusions.

- [ ] **Step 5 : commit**

```bash
git add CHANGELOG.md docs/revue docs/superpowers/2026-08-27-historique-execution-continu.md
git status --short   # jamais .superpowers/
git commit -m "docs: clôture du couloir deps (moteur de dépendances)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts et hypothèses

**Déjà en place, non refait :** les liens de partage (`configs/guest_access.py`) sont déjà transitifs
par conception (lecture de l'app via le jeton) ; la garde de suppression d'une carte référencée par
une app (v1/ux) couvre la création de références cassées par suppression — DEPS ne détecte que celles
qui existent déjà ou viennent d'un retrait de partage.

**Choix de la relecture du 2026-12-08 (`.superpowers/sdd/v1-deps-plan-review.md`) :**
- doublons « groupe » + « tenant » sur une même dépendance (racine publique ET partagée à un groupe) :
  **conservés** — le correctif tenant n'étant plus pré-coché (Q15), le partage au groupe reste
  l'option étroite proposée par défaut ;
- ordre des incohérences : `missing_access` (ordre de parcours, puis audience) puis
  `unavailable_reference` (ordre de parcours, puis id) — stable ; la spec § 8.1 est alignée (pas de
  tri par titre) ;
- `save_config_by_item` reste dans `configs/routes.py` (helpers privés au module ; cf. tâche 4).

**Reportés (REV ouvertes en tâche 13) :** contrôle avant publication dans `PublishDialog` ;
alignement des échéances de partage ; pages de détail de collection (le shell n'en a pas : nœuds
collection non cliquables) ; parcours sur stack OIDC réelle (nocturne des parcours).

**Hypothèses à vérifier à l'exécution (piège n°3) :**
- les styles de fond de carte (`style` URL externe) ne sont pas des arêtes : acceptés tels quels ;
- `validate_map_references` (v1/ux) est appelé par `save_config_by_item` après la fusion d'UX : un
  retrait de référence (tâche 5) doit le passer (on retire, on n'ajoute pas) ;
- `request_scoped_session` committe en fin de requête : les savepoints de `apply_fixes` (tâche 5)
  supposent une transaction englobante ;
- ordre des décorateurs MCP (`@write_tool` puis enregistrement) : copier un outil d'écriture voisin ;
- cliquets du couloir L (clés de requête, mypy) s'ils sont fusionnés avant DEPS ;
- rôle de l'utilisateur du mock MCP (`mockuser`) : le helper de la tâche 7 lui attribue `creator` ;
- conflit attendu avec le couloir H sur `core/app/configs/routes.py` (extraction de
  `save_config_by_item`) : fusionner après H ou rebaser l'extraction.
