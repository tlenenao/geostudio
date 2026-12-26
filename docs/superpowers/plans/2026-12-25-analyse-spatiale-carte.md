# Analyse spatiale liée à la carte — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sélectionner des entités sur la carte d'une app, voir aussitôt le résultat d'une analyse, et utiliser une analyse comme source de données réactive.

**Architecture:** Le calcul reste dans `POST /collections/{id}/analysis` (mini-pipeline DuckDB existant). Le cœur gagne un filtre d'entrée, deux ops et le type de source `analysis`. Le shell relie carte et widget Analyse par le bus d'actions, et affiche le résultat dans une couche locale.

**Tech Stack:** FastAPI, DuckDB spatial, Shapely (STRtree) ; React, react-query, MapLibre, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-25-analyse-spatiale-carte-design.md`

## Global Constraints

- Serveur seul : ni Turf ni nouvelle dépendance, côté shell comme côté cœur.
- Une sélection porte au plus 1 000 identifiants ; un résultat éphémère au plus 5 000 entités.
- Connexion requise ; champs masqués, droits et refus des limites géographiques inchangés.
- Sans filtre, le pipeline généré est identique à aujourd'hui.
- Un champ masqué et un champ inconnu rendent la même erreur 422.
- Textes d'interface en français par le catalogue i18n (fr et en) ; code en anglais ; aucun `style={{}}` littéral.
- Commits conventionnels, sujet en minuscules, lignes de corps ≤ 100 caractères.
- Bundle ≤ `shell/.bundle-size-threshold`, sans relever le seuil ; couverture ≥ seuils.

## Répartition

Les tâches 1, 2, 3 et 6 (cœur) et les tâches 4, 5 et 7 (shell) se mènent en parallèle dans deux arbres de travail. La
tâche 8 suit leur fusion. Une revue par tâche, puis une revue finale de branche.

---

### Task 1: Filtrer l'entrée d'une analyse

**Files:**
- Modify: `core/app/analytics/aggregate.py` (nouvelle fonction après `_build_where`)
- Modify: `core/app/pipelines/analysis.py` (`AnalysisRequest`, `_payload`, `run_analysis`)
- Test: `core/tests/test_analysis.py`

**Interfaces:**
- Produces: `inline_where(filters, bbox, geom_intersects, table_info) -> str | None` ; champs REST `filters: dict[str, str]`, `bbox`, `geomIntersects` de `AnalysisRequest`.

- [ ] **Step 1: tests en échec**

```python
def test_filters_limit_the_analysis_to_the_selection(env):
    _seed(env)
    r = _post(env, {"tool": "centroid", "filters": {"id__in": "1,3"}})
    assert r.status_code == 200, r.text
    ids = {f["properties"]["id"] for f in r.json()["featureCollection"]["features"]}
    assert ids == {1, 3}


def test_filter_value_is_a_literal_never_sql(env):
    _seed(env)
    r = _post(env, {"tool": "centroid", "filters": {"region": "x' OR '1'='1"}})
    assert r.json()["featureCollection"]["features"] == []


@pytest.mark.parametrize("filters", [{"inconnu": "1"}, {"id__in": ",".join(map(str, range(1001)))}])
def test_invalid_filters_are_422(env, filters):
    _seed(env)
    assert _post(env, {"tool": "centroid", "filters": filters}).status_code == 422
```

Ajouter : `bbox` (seule la ville dans l'emprise), champ masqué = même code et même forme de message que champ inconnu,
`output=collection` avec filtre (nombre de lignes écrites), et pipeline sans filtre identique (nœuds `r1`, `t1`, `w0`).

- [ ] **Step 2:** `uv run pytest -p no:cacheprovider --no-cov tests/test_analysis.py -k "filter or bbox"` : échec attendu (champ `filters` refusé).

- [ ] **Step 3: implémentation**

```python
MAX_IN_VALUES = 1_000
_PLACEHOLDER = re.compile(r"\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'|\?")


def inline_where(
    filters: dict[str, str],
    bbox: tuple[float, float, float, float] | None,
    geom_intersects: dict[str, Any] | None,
    table_info: TableInfo,
) -> str | None:
    """Même WHERE que /aggregate, valeurs en littéraux SQL (expression de `transform.filter`)."""
    request = AggregateRequestBody(filters=filters, bbox=bbox, geomIntersects=geom_intersects)
    _validate_fields(request, table_info)
    for name, value in filters.items():
        if name.endswith("__in") and len(split_in_values(value)) > MAX_IN_VALUES:
            raise UnknownAggregateField(f"filters.{name}", f"at most {MAX_IN_VALUES} values")
    where, params = _build_where(request, table_info)
    if not where:
        return None
    values = iter(params)

    def literal(m: re.Match[str]) -> str:
        if m.group() != "?":
            return m.group()  # identifiant ou chaîne : un « ? » dedans n'est pas un paramètre
        v = next(values)
        return repr(float(v)) if isinstance(v, int | float) else _sql_lit(str(v))

    return _PLACEHOLDER.sub(literal, where.removeprefix("WHERE "))
```

`run_analysis` appelle `inline_where` avec `info` (champs masqués déjà retirés), convertit `UnknownAggregateField` en
`AnalysisError`, et passe `where` à `_payload`, qui insère `PipelineNode(id="f1", kind="transform", op="transform.filter", params={"expr": where})` entre `r1` et `t1`.

- [ ] **Step 4:** même commande : succès ; puis tout `tests/test_analysis.py`.
- [ ] **Step 5:** `git commit -m "feat(core): analyse limitée à une sélection ou un filtre"`

---

### Task 2: Ops `transform.nearest` et `transform.cluster`

**Files:**
- Create: `core/app/pipelines/ops/proximity.py`
- Modify: `core/app/pipelines/ops/contracts.py` (contrats et `op_limits`)
- Test: `core/tests/test_pipeline_ops_proximity.py` ; listes de `test_pipeline_ops_schemas.py`, `test_pipeline_ops_contracts.py`, `test_pipeline_routes.py`, `test_pipeline_determinism.py`
- Modify: `docs/reference/operations-pipeline.md` (générateur du dépôt s'il existe)

**Interfaces:**
- Produces: `transform.nearest` (binaire) : `withCollectionId`, `count` 1–10 (1), `maxDistance` > 0 (10 000), `prefix` (`near_`) ; ajoute les champs préfixés de la seconde entrée, `nearest_distance`, `nearest_rank`. Une ligne sans voisin est gardée, valeurs NULL.
- Produces: `transform.cluster` : `distance` > 0, `minPoints` 2–100 (5), `unit` ; ajoute `cluster_id` BIGINT, NULL hors groupe.
- Produces: `MAX_CLUSTER_POINTS = 50_000`, `MAX_CLUSTER_PAIRS = 5_000_000`.

- [ ] **Step 1: tests en échec**, avec résultats calculés à la main :

```python
def test_cluster_finds_two_groups_and_noise():
    xs = [(0, 0), (0, 1), (1, 0), (10, 10), (10, 11), (11, 10), (50, 50)]
    assert labels(xs, distance=1.5, min_points=3) == [1, 1, 1, 2, 2, 2, None]


def test_border_point_joins_the_lowest_cluster():
    # le point 3 touche un cœur de chaque groupe : résultat stable, plus petit numéro
    ...
```

Le second test est écrit avec deux groupes serrés de part et d'autre d'un point à distance exacte. `nearest` : deux
voisins classés, `maxDistance` qui exclut, ligne sans voisin gardée, distance comparée à `pyproj.Geod`, entrée en
EPSG:2154, plan `SPATIAL_JOIN` (patron de `test_pipeline_units.py:231`), conflit de colonnes refusé.

- [ ] **Step 2:** lancer le fichier : échec d'import.

- [ ] **Step 3: implémentation.** `nearest` reprend la forme en mètres de `compile_spatial_join`
(`with_aeqd`, `with_degree_window`, table gauche `MATERIALIZED`, jointure interne puis rattachement par identifiant),
avec `row_number() OVER (PARTITION BY rid ORDER BY d, oid) <= count`. `cluster` passe par
`metric_execute("transform.cluster", …, keep_untouched=True)`, et le cœur de l'algorithme est pur :

```python
def dbscan(points: np.ndarray, distance: float, min_points: int) -> list[int | None]:
    tree = shapely.STRtree(points)
    neighbours: list[np.ndarray] = []
    pairs = 0
    for start in range(0, len(points), _CHUNK):
        left, right = tree.query(points[start : start + _CHUNK], predicate="dwithin", distance=distance)
        pairs += len(left)
        if pairs > MAX_CLUSTER_PAIRS:
            raise PipelineRuntimeError("transform.cluster : trop de voisins, réduire distance")
        order = np.lexsort((right, left))
        counts = np.bincount(left, minlength=min(_CHUNK, len(points) - start))
        neighbours += np.split(right[order], np.cumsum(counts)[:-1])
    core = np.array([len(n) >= min_points for n in neighbours], dtype=bool)
    labels: list[int | None] = [None] * len(points)
    current = 0
    for i in range(len(points)):
        if not core[i] or labels[i] is not None:
            continue
        current += 1
        labels[i] = current
        stack = [i]
        while stack:
            for j in neighbours[stack.pop()]:
                if labels[j] is None:
                    labels[j] = current
                    if core[j]:
                        stack.append(int(j))
    return labels
```

`_CHUNK = 100` borne la mémoire d'un appel. Les lignes sont lues dans l'ordre stable (`numbered`), géométrie vide ou
NULL = hors groupe, géométrie non ponctuelle = son centroïde. Points vérifiés avant calcul (`MAX_CLUSTER_POINTS`).

- [ ] **Step 4:** le fichier de test et les quatre listes : succès.
- [ ] **Step 5:** `git commit -m "feat(core): ops plus proche voisin entre deux jeux et regroupement"`

---

### Task 3: Outils `nearest`, `density`, `cluster`

**Files:**
- Modify: `core/app/pipelines/analysis.py`
- Test: `core/tests/test_analysis.py`

**Interfaces:**
- Consumes: ops de la tâche 2, filtre de la tâche 1.
- Produces: noms d'outils `nearest`, `density`, `cluster` ; colonnes `near_*`, `nearest_distance`, `nearest_rank`, `h3Cell`, `count`, `cluster_id`.

- [ ] **Step 1: tests en échec** : pour chaque outil, aperçu et sortie collection (colonnes et nombre de lignes) ;
`density` sur une source EPSG:2154 donne les mêmes cellules que sa version WGS84.
- [ ] **Step 2:** `-k "nearest or density or cluster"` : 422 « outil inconnu ».
- [ ] **Step 3:** `AnalysisTool` gagne `input_srid: int | None = None` (reprojection insérée avant `t1` si la source
diffère, et prise en compte par `_srids`). `density` : `op_params={"resolution": a.resolution, "metrics": {"count": "count(*)"}}`,
`keep=[]`, `out_geometry=MultiPolygon`, `input_srid=4326`. `nearest` : `_join_added` + distance et rang. Mettre à jour
la docstring du module, qui affirme « aucune nouvelle op ».
- [ ] **Step 4:** tout `tests/test_analysis.py` : succès ; `mypy --strict` et `ruff` propres.
- [ ] **Step 5:** `git commit -m "feat(core): outils plus proche équipement, densité et regroupement"`

---

### Task 4: Sélection multiple sur la carte

**Files:**
- Create: `shell/src/map/MapSelectionTool.tsx`, `shell/src/map/MapSelectionTool.test.tsx`
- Modify: `shell/src/map/MapView.tsx`, `mapLayerBuild.ts` (`makeFeatureClickHandler`), `MapTopLeftTools.tsx`, `MapFeatureList.tsx`
- Modify: `shell/src/builder/widgets/mapWidget.tsx` et test

**Interfaces:**
- Produces: `onFeatureClick(record, { additive: boolean })` ; prop `selection?: { layerId: string; ids: string[]; onChange(ids: string[]): void }` de `MapView`.
- Produces: événement `selectionChanged` : `{ collectionId: string, pkColumn: string, ids: string[], count: number, truncated: boolean }`.
- Produces: `MAX_SELECTION = 1000`, `toggleId(ids, id)`, `idsInBox(map, layerId, pkColumn, box)`.

- [ ] **Step 1: tests en échec** : clic remplace, Maj+clic ajoute puis retire, rectangle prend les entités rendues de
la seule couche liée sans doublon, 1 001 entités → 1 000 et `truncated`, cases de la liste au clavier, Échap et
« Effacer » vident, aucun événement en mode édition, clic simple émet toujours `itemSelected`.
- [ ] **Step 2:** `npx vitest run src/map/MapSelectionTool.test.tsx` : échec.
- [ ] **Step 3:** implémenter. Rectangle par `queryRenderedFeatures([p1, p2], { layers })` ; `dragPan` suspendu pendant
le geste et rétabli au démontage ; `onToolsActiveChange` réutilisé pour l'exclusivité avec mesure et croquis.
Surbrillance par la couche `HIGHLIGHT_ID` existante, plus un cercle pour les points.
- [ ] **Step 4:** tests de `src/map` et de `mapWidget` : succès.
- [ ] **Step 5:** `git commit -m "feat(shell): sélection multiple sur la carte d'une app"`

---

### Task 5: Aperçu automatique et couche de résultat

**Files:**
- Modify: `shell/src/api/types/services.ts` (`AnalysisRequest`), `shell/src/api/domains/analysis.ts` (`signal`)
- Create: `shell/src/builder/analysisParams.tsx` (types, `coerce`, champs de paramètres, extraits de `analysis.tsx`)
- Create: `shell/src/builder/widgets/resultSymbology.ts` et test
- Modify: `shell/src/builder/widgets/analysis.tsx`, `mapWidget.tsx`, `mapSymbology.ts`, `shell/src/map/mapLayerBuild.ts`, `shell/src/api/types/maps.ts`
- Modify: `core/app/configs/builtin_widget_capabilities.json`, `shell/src/builder/templates.data.json` et sa copie `core/app/configs/builder_templates.json`

**Interfaces:**
- Consumes: `selectionChanged` (tâche 4) ; `filters` (tâche 1).
- Produces: `AnalysisRequest.filters?: Record<string, string>`, `bbox?`, `geomIntersects?` ; `runAnalysis(id, body, signal?)`.
- Produces: `<AnalysisParamFields tool raw onChange />` et `paramsFromRaw(tool, raw)`, repris par la tâche 7.
- Produces: `resultSymbology(tool: string, features: GeoJSON.Feature[]): LayerSymbology` ; champ `data?: GeoJSON.FeatureCollection` d'une couche `feature`, jamais enregistré.
- Produces: action `setSelection`, événements `resultComputed` et `resultCleared` (Analyse) ; actions `showResult` et `clearResult` (carte).

- [ ] **Step 1: tests en échec** : sélection reçue → un seul appel après 400 ms (minuteurs simulés) avec
`filters: { id__in: "1,2" }` ; second changement → premier signal annulé et réponse tardive ignorée ; aucun appel sans
sélection ; retour à la collection entière ; enregistrement avec le même filtre. `resultSymbology` : isochrone à trois
durées = trois entrées, `cluster_id` nul en neutre, comptage constant sans domaine dégénéré. `showResult` avec
`{ geometry }` affiche une entité ; `clearResult` retire la couche.
- [ ] **Step 2:** lancer les fichiers : échec.
- [ ] **Step 3:** implémenter. La couche de résultat porte un identifiant par résultat (`__analysis_result__-<n>`) et
`mapRelevantLayer` ignore `data`, pour ne pas sérialiser 5 000 entités à chaque rendu. Gabarit « Analyse sur carte » :
carte, analyse et les trois messages (`selectionChanged → setSelection`, `resultComputed → showResult`,
`resultCleared → clearResult`).
- [ ] **Step 4:** tests des widgets, `templates.test.ts`, et côté cœur les tests des manifestes et des gabarits : succès.
- [ ] **Step 5:** `git commit -m "feat(shell): aperçu d'analyse automatique affiché sur la carte"`

---

### Task 6: Type de source `analysis` dans le cœur

**Files:**
- Modify: `core/app/configs/schemas.py`, `core/app/appexport/guard.py`, `core/app/appexport/datasets.py`, `core/app/configs/guest_access.py`, `core/app/configs/extension_permissions.py`
- Test: `core/tests/test_configs_analysis_source.py` et tests existants de ces modules

**Interfaces:**
- Produces: `AnalysisSource(inputSourceId: str, tool: str, params: dict, otherCollectionId: str | None)` ; `DataSource.analysis: AnalysisSource | None`.

- [ ] **Step 1: tests en échec** : config valide acceptée ; 422 si `analysis` manque pour le type `analysis`, s'il est
présent pour un autre type, si l'entrée est absente, n'est pas `features`/`core`, ou est elle-même une analyse ; export
refusé dans les trois modes avec une raison nommant la source ; un lien de partage ne donne pas accès à
`otherCollectionId` ; une extension limitée à une collection n'accède pas à une analyse d'une autre collection.
- [ ] **Step 2:** lancer : échec.
- [ ] **Step 3:** validateur sur `BuilderConfig` (`model_validator(mode="after")`), qui parcourt `dataSources` par id.
Dans `extension_permissions`, une source d'analyse vaut sa source d'entrée **et** `otherCollectionId`.
- [ ] **Step 4:** tests de `configs`, `appexport`, extensions : succès.
- [ ] **Step 5:** `git commit -m "feat(core): source de données d'analyse validée"`

---

### Task 7: Source réactive dans le shell

**Files:**
- Modify: `shell/src/api/types/apps.ts`, `shell/src/api/domains/datasets.ts` (`analysisFiltersOf`), `shell/src/builder/DataContext.tsx`, `DataSourcePanel.tsx`, `widgets/mapWidget.tsx`, `widgets/mapWidgetPanel.tsx`, `widgets/DataError.tsx`
- Test: fichiers `*.test.tsx` voisins

**Interfaces:**
- Consumes: forme de la tâche 6 ; `AnalysisParamFields`, `paramsFromRaw`, `resultSymbology` (tâche 5).
- Produces: `DataSource.analysis?: { inputSourceId: string; tool: string; params: Record<string, unknown>; otherCollectionId?: string }` ; `DataSourceState.featureCollection?` et `needsLogin?`.

- [ ] **Step 1: tests en échec** : la requête porte les filtres effectifs de l'entrée ; changer un filtre relance après
400 ms et garde l'ancien résultat affiché ; revenir au filtre précédent n'appelle pas le réseau ; anonyme = aucun appel
et message de connexion ; tableau, graphique et carte affichent les enregistrements ; l'éditeur ne propose que des
sources `features` du cœur comme entrée ; supprimer l'entrée signale la source orpheline.
- [ ] **Step 2:** lancer : échec.
- [ ] **Step 3:** `DataContext` résout l'entrée par `mergedQueryFor(input)`, stabilise la clé par un délai de 400 ms, et
appelle `runAnalysis` avec `limit: 5000` et le `signal` de react-query. Les clés de pagination et de tri sont retirées
des filtres ; `bbox` et `geomIntersects` passent dans leurs champs. `useLiveSources` invalide aussi les analyses dont
l'entrée a changé.
- [ ] **Step 4:** toute la suite Vitest, `npx tsc --noEmit`, `npm run lint` : succès.
- [ ] **Step 5:** `git commit -m "feat(shell): sources de données d'analyse réactives"`

---

### Task 8: Contrats, E2E et documentation

**Files:**
- Create: `shell/e2e/analysis-map.spec.ts`
- Modify: OpenAPI et `core-schema.d.ts` (régénérés), `docs/revue/inventaire-fonctionnalites.jsonl`, `docs/guide/`, `CHANGELOG.md`, `docs/superpowers/livre.md`, historique d'exécution

- [ ] **Step 1:** quatre scénarios Playwright : deux points choisis et tampon de 500 m sur la carte ; isochrone à trois
bandes avec légende ; source « Tampon de… » qui suit un filtre ; visiteur anonyme.
- [ ] **Step 2:** régénérer OpenAPI et types, journal d'API, bilan de fonctionnalités ; compatibilité `scripts/check_api_breaking.sh` : aucune rupture.
- [ ] **Step 3:** un essai réel sur une base jetable : sélection, tampon, enregistrement, relecture de la collection.
- [ ] **Step 4:** suites complètes cœur, shell et E2E, taille du bundle, `pre-commit run --all-files`.
- [ ] **Step 5:** revue finale de branche, corrections, puis `git commit -m "docs: analyse spatiale liée à la carte"`.
