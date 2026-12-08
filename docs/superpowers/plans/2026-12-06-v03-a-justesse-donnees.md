# v0.3-A « Chiffres justes » — justesse des données : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Faire passer la porte V1 « Chiffres justes » : chaque chiffre que GeoStudio calcule ou affiche est prouvé contre un oracle indépendant, porte une unité explicite, est reproductible d'un run à l'autre, est exact ou annoncé comme échantillon, et dit de quand il date.

**Architecture:** Six couloirs internes, dans cet ordre de dépendance :
(1) **oracle** — `hypothesis` + oracles indépendants (Python pur, `zoneinfo`, `pyproj.Geod`/`Transformer`, PostGIS `geography`, formule XYZ) sur agrégats, buckets, géométrie, reprojection, tuiles, filtres ;
(2) **déterminisme** — plus aucun `row_number() OVER ()` sans `ORDER BY` dans `core/app` (module `app/pipelines/ordering.py`), rattachement des résultats par une numérotation stable ;
(3) **unités** — module `app/pipelines/units.py`, `unit: "meters" | "native"` sur toutes les distances d'op, `meters` par défaut, migration 0200 qui fige `native` sur les pipelines stockés ;
(4) **chiffres affichés** — indicateur exact côté serveur quand la page est un échantillon, tableau paginé/trié côté serveur ;
(5) **fraîcheur du lac** — `asOf`/`lagBytes` sur SQL Lab, profil, lecteurs `reader.collection`, option « lac à jour » (attente bornée), mesure CDC v2 rejouable et correction du goulot (`_SETTLE_S` par message) ;
(6) **honnêteté du bilan** — sous-score `oracle` déclaré par AST, plancher CI sur les fonctionnalités `haute` de calcul, colonne « tests » renommée « couverture ».

**Tech Stack:** Python 3.12 / FastAPI / DuckDB 1.5.5 spatial / PostGIS / pyproj 3.7.2 / Shapely 2.1.2 / hypothesis (nouvelle dépendance de test, MPL-2.0) ; React + TanStack Query + Vitest + Playwright.

## Global Constraints

- Constats couverts : DATA-01, DATA-02, DATA-03, DATA-04, DATA-06, DATA-09, QDC-03, QDC-04, UX-04, SHELL-05, AUD-002 (décision B), REV-368 — rapports `docs/revue/analyse-v1.0/03-donnees-etl-analytics.md` (principal), `04-*`, `05-*`, `08-*` ; feuille de route `docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 3.
- Migrations : **plage réservée 0200–0209** ; ce plan n'en utilise qu'**une, `0200`**. `down_revision` = la tête Alembic **au moment de l'exécution** (`cd core && uv run alembic heads`) — aujourd'hui `0180`, mais d'autres couloirs v0.3 peuvent en avoir ajouté. Upgrade **et** downgrade testés sur base **non vide** (piège n°8).
- Base de test : `gs_v1_data` (jamais la base partagée d'une autre session).
- Commandes de test exactes (les seules autorisées dans les étapes) :
  - cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/<f>.py -q --basetemp=$SCRATCH/pt-v03a`
  - shell : `cd shell && npx vitest run src/<path>.test.ts`
  - e2e : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`
  - `$SCRATCH` = répertoire scratchpad de la session d'exécution (jamais `/tmp` du dépôt).
- **Interdits** : `docker compose up`, build d'image, suite complète (pytest / vitest / playwright sans fichier ciblé).
- Régénération OpenAPI + types TS **à chaque changement de route ou de modèle** (piège n°1) : `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json; cd ../shell && npm run gen:api-types`.
- Toute nouvelle surface (route REST, outil MCP, route shell) → une ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`. **Ce plan n'ajoute aucune route, aucun outil MCP, aucune route shell** : il enrichit des réponses existantes (pas de ligne d'inventaire attendue — à revérifier en revue de clôture).
- Toute nouvelle variable d'environnement → `.env.example` + `docker-compose.yml`. **Ce plan n'en ajoute aucune.**
- Fichiers partagés (insertions petites et localisées uniquement) : `core/app/main.py` (non touché), `docker-compose.yml` (non touché), `.env.example` (non touché), `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `docs/revue/inventaire-fonctionnalites.jsonl` (non touché sauf constat contraire en tâche 22), `shell/src/api/itemClient.ts` (non touché). Autres fichiers partagés avec d'autres couloirs touchés ici : `.gitignore`, `core/pyproject.toml`, `core/uv.lock`, `core/tests/conftest.py`, `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`, `shell/src/api/types.ts`, `shell/src/api/base.ts`, `docs/guides/pipelines.md`, `core/scripts/feature_health_thresholds.json`, `docs/revue/bilan-fonctionnalites.{md,html}`, `docs/revue/historique-sante.jsonl`.
- Commits : conventional, **en français**, un sujet, `git add` ciblé (jamais `git add -A`/`.`), pied de message exact :
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
- Docs et messages utilisateur en français ; code et identifiants en anglais ; `CHANGELOG.md` en anglais (section `## [Unreleased]`).
- Licences : `hypothesis` est **MPL-2.0** ; `core/scripts/check_licenses.py` (garde AUD-118) ne refuse que GPL/AGPL/LGPL → accepté (vérifié à l'étape 1.2).
- Unités (D14, tranché ici, voir tâche 13) : `meters` est le défaut de **toute** distance d'op exposée ; `native` est opt-in ; les pipelines stockés avant 0200 sont figés en `native` (comportement inchangé).
- `pytest` tourne avec `filterwarnings=error` : aucun avertissement toléré dans les nouveaux tests.
- `mypy --strict` couvre `app/analytics` : tout code ajouté sous `core/app/analytics/` est typé strictement.
- Contrat de couches (`lint-imports`) : `app.analytics` est la couche la plus basse ; `app/pipelines/units.py` et `app/pipelines/ordering.py` n'importent que la bibliothèque standard, `pyproj` et `app.pipelines.errors`.
- Pas de récit dans `CLAUDE.md` : une ligne dans `### Livré` à la clôture, le détail dans `docs/superpowers/2026-08-27-historique-execution-continu.md`.

**Dépendances vers d'autres couloirs :** tête Alembic (migration 0200 chaînée sur la tête réelle) ; fichiers partagés listés ci-dessus (conflits de fusion textuels possibles sur `CHANGELOG.md`, backlog, `conftest.py`, `pyproject.toml`/`uv.lock`, `openapi.json`/`core-schema.d.ts`, `types.ts`) ; la tâche 20 (attente du lac) dépend de la tâche 17 (acquittement à vide du CDC) — ne pas les réordonner.

---

## Structure des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/tests/test_oracle_aggregates.py` (nouveau) | oracle agrégats + métamorphique | 1 |
| `core/tests/test_oracle_time_buckets.py` (nouveau) | oracle buckets + fuseaux | 2 |
| `core/tests/test_oracle_geodesy.py` (nouveau) | oracle mesure/tampon géodésiques | 3 |
| `core/tests/test_oracle_reprojection.py` (nouveau) | oracle reprojection | 4 |
| `core/tests/test_oracle_tiles_postgis.py` (nouveau) | oracle tuiles MVT | 5 |
| `core/tests/test_oracle_filters.py` (nouveau) | parité filtres lac ↔ PostGIS | 6 |
| `core/app/pipelines/ordering.py` (nouveau) | numérotation stable des lignes | 7, 8 |
| `core/tests/test_pipeline_determinism.py` (nouveau) | 3 runs threads=4 même hash, rattachement, lint | 7, 8 |
| `core/app/pipelines/units.py` (nouveau) | unités de distance, repères métriques | 9–12 |
| `core/tests/test_pipeline_units.py` (nouveau) | oracle des op en mètres | 9–13 |
| `core/alembic/versions/0200_pipeline_distance_units.py` (nouveau) | gel `native` des pipelines stockés | 13 |
| `core/tests/test_v03a_migrations.py` (nouveau) | 0200 sur base non vide, deux sens | 13 |
| `shell/src/builder/widgets/exactAggregate.ts` (nouveau) | bascule exacte serveur de l'indicateur | 14 |
| `shell/src/builder/widgets/data.tsx` | tableau paginé/trié serveur | 15 |
| `shell/e2e/table-server-pagination.spec.ts` (nouveau) | E2E du tableau serveur | 15 |
| `core/scripts/measure_cdc_consumer_throughput.py` | mesure CDC v2 rejouable | 16, 17 |
| `core/app/cdc/consumer.py`, `buffer.py`, `main.py` | drain borné + acquittement à vide | 17 |
| `core/app/analytics/sql_sandbox.py`, `profile.py`, `core/app/features/routes.py` | asOf/lagBytes SQL Lab + profil | 18 |
| `core/app/pipelines/runtime.py` | asOf/lagBytes des lecteurs du lac | 19, 20 |
| `core/app/analytics/lake_lag.py` | `wait_for_lake` | 20 |
| `core/scripts/feature_health/*` | sous-score oracle, plancher | 21 |

---

### Task 1: Dépendance `hypothesis` + oracle des agrégats DuckDB (exact + métamorphique)

**Constats :** DATA-09, QDC-03 (famille « agrégats »).

**Files:**
- Modify: `core/pyproject.toml` (groupe `[dependency-groups] dev`, après la ligne `"pytest-httpserver>=1.0",` ~l.197)
- Modify: `core/uv.lock` (régénéré par `uv lock`)
- Modify: `core/tests/conftest.py` (en tête de module, après les imports)
- Modify: `.gitignore` (une ligne)
- Create: `core/tests/test_oracle_aggregates.py`

**Interfaces:**
- Consumes: `app.analytics.aggregate.run_collection_aggregate(conn, *, base_uri, tenant_id, collection_id, table_info, request, masked_fields=...) -> tuple[str | list[str], list[dict]]`, `AggregateRequestBody`, `AggregateMeasure`.
- Produces: profil hypothesis `geostudio` chargé globalement (60 exemples, `derandomize=True`, pas de base d'exemples) ; convention `ORACLE_FEATURES: tuple[str, ...]` en tête de tout module d'oracle (lue par AST en tâche 21) ; helper local `write_lake(base: Path, rows: list[dict], *, n_files: int, collection_id: str) -> None` (dupliqué volontairement par module, pas de fixture partagée — HealthCheck hypothesis).

- [ ] **Step 1: Ajouter la dépendance et le profil**

`core/pyproject.toml`, dans `dev = [`, après `"pytest-httpserver>=1.0",` et son commentaire :

```toml
    "hypothesis>=6.100",  # v0.3-A (DATA-09/QDC-03) : oracles de justesse par génération, MPL-2.0, dep de test uniquement
```

Puis :

```bash
cd core && uv lock && uv sync
```

`core/tests/conftest.py`, juste après le dernier `import` de tête :

```python
from hypothesis import settings as _hyp_settings

# v0.3-A : profil unique des oracles — reproductible (derandomize), aucune base
# d'exemples écrite sur disque, pas de deadline (DuckDB/PROJ ont un démarrage à froid).
_hyp_settings.register_profile(
    "geostudio", max_examples=60, deadline=None, derandomize=True, database=None, print_blob=True
)
_hyp_settings.load_profile("geostudio")
```

`.gitignore`, à la fin :

```
.hypothesis/
```

- [ ] **Step 2: Vérifier la licence contre la garde AUD-118**

Run: `cd core && uv run python scripts/check_licenses.py`
Expected: sortie 0, `hypothesis` absent des refus (MPL-2.0 n'est ni GPL, ni AGPL, ni LGPL). Si la garde refuse : STOP, revenir au contrôleur (repli prévu par la feuille de route : grilles déterministes + `pyproj.Geod`/PostGIS/Shapely, sans hypothesis).

- [ ] **Step 3: Écrire l'oracle (test qui doit passer ou révéler un défaut réel)**

`core/tests/test_oracle_aggregates.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle de justesse des agrégats du lac (DuckDB).

Chaque cas généré est recalculé en Python pur — état courant = dernière version
par clé (`_lsn`, puis `_seq`), tombstones exclues — puis comparé à
`run_collection_aggregate`. Propriété métamorphique : répartir les mêmes
changements sur 1 ou 3 fichiers Parquet ne change rien au résultat."""

import math
import tempfile
from collections import defaultdict
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point

from app.analytics.aggregate import (
    AggregateMeasure,
    AggregateRequestBody,
    run_collection_aggregate,
)
from app.collections.introspection import ColumnInfo, TableInfo

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
)

TABLE_INFO = TableInfo(
    table_name="mesures",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="cat", type="string", required=False),
        ColumnInfo(name="v", type="integer", required=False),
    ],
)

_CHANGE = st.fixed_dictionaries(
    {
        "id": st.integers(1, 15),
        "cat": st.sampled_from(["a", "b", "c"]),
        "v": st.one_of(st.none(), st.integers(-10_000, 10_000)),
        "op": st.sampled_from(["insert", "insert", "update", "delete"]),
    }
)


def write_lake(base: Path, rows: list[dict], *, n_files: int, collection_id: str = "mesures"):
    part_dir = base / "tenant_id=t1" / f"collection_id={collection_id}" / "dt=2026-12-06"
    part_dir.mkdir(parents=True)
    for k in range(n_files):
        chunk = rows[k::n_files]
        if not chunk:
            continue
        frame = pd.DataFrame(chunk)
        frame["v"] = frame["v"].astype("Int64")  # colonne toute NULL : type stable entre fichiers
        gdf = gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:4326")
        gdf.to_parquet(part_dir / f"part-{k}.parquet")


def _lake_rows(changes: list[dict]) -> list[dict]:
    return [
        {
            "id": c["id"],
            "cat": c["cat"],
            "v": c["v"],
            "_op": c["op"],
            "_lsn": i + 1,
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(0, 0),
        }
        for i, c in enumerate(changes)
    ]


def _python_oracle(changes: list[dict]) -> dict[str, dict]:
    current: dict[int, dict] = {}
    for c in changes:  # ordre = _lsn croissant : le dernier gagne
        current[c["id"]] = c
    groups: dict[str, list] = defaultdict(list)
    for c in current.values():
        if c["op"] != "delete":
            groups[c["cat"]].append(c["v"])
    out = {}
    for cat, values in groups.items():
        nn = [v for v in values if v is not None]
        out[cat] = {
            "n": len(values),
            "s": sum(nn) if nn else None,
            "lo": min(nn) if nn else None,
            "hi": max(nn) if nn else None,
            "avg": (sum(nn) / len(nn)) if nn else None,
        }
    return out


_MEASURES = [
    AggregateMeasure(agg="count", label="n"),
    AggregateMeasure(field="v", agg="sum", label="s"),
    AggregateMeasure(field="v", agg="min", label="lo"),
    AggregateMeasure(field="v", agg="max", label="hi"),
    AggregateMeasure(field="v", agg="avg", label="avg"),
]


def _run(changes: list[dict], n_files: int) -> dict[str, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        write_lake(Path(tmp), _lake_rows(changes), n_files=n_files)
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, rows = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="mesures",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(groupBy="cat", measures=_MEASURES),
            )
        finally:
            conn.close()
    return {r["cat"]: {k: r[k] for k in ("n", "s", "lo", "hi", "avg")} for r in rows}


def _same(actual: dict[str, dict], expected: dict[str, dict]) -> None:
    assert set(actual) == set(expected)
    for cat, exp in expected.items():
        got = actual[cat]
        assert int(got["n"]) == exp["n"], cat
        for key in ("s", "lo", "hi"):
            assert (None if got[key] is None else int(got[key])) == exp[key], (cat, key)
        if exp["avg"] is None:
            assert got["avg"] is None
        else:
            assert math.isclose(float(got["avg"]), exp["avg"], rel_tol=1e-12, abs_tol=1e-9)


@given(st.lists(_CHANGE, min_size=1, max_size=40))
def test_grouped_measures_match_the_python_oracle(changes):
    _same(_run(changes, n_files=1), _python_oracle(changes))


@given(st.lists(_CHANGE, min_size=1, max_size=40))
def test_splitting_the_lake_into_files_changes_nothing(changes):
    assert _run(changes, n_files=3) == _run(changes, n_files=1)
```

- [ ] **Step 4: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_aggregates.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `2 passed`. **Un échec est un défaut réel de l'agrégat** (hypothesis imprime l'exemple minimal) : le consigner dans le rapport de tâche, corriger `app/analytics/aggregate.py` à la racine, garder l'exemple en `@example(...)` au-dessus du test.

- [ ] **Step 5: Falsification (l'oracle mord)**

Dans `app/analytics/aggregate.py`, dans `_dedup_cte`, remplacer temporairement `_lsn DESC` par `_lsn ASC` dans `order_by` (les deux branches). Relancer la commande de l'étape 4.
Expected: FAIL sur `test_grouped_measures_match_the_python_oracle` avec un exemple minimal (2 changements sur le même `id`). Annuler la modification (`git checkout core/app/analytics/aggregate.py`), relancer : PASS.

- [ ] **Step 6: Commit**

```bash
git add core/pyproject.toml core/uv.lock core/tests/conftest.py .gitignore core/tests/test_oracle_aggregates.py
git commit -m "test(core): oracle hypothesis des agrégats du lac (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Oracle des buckets temporels et des fuseaux

**Constats :** DATA-09, QDC-03 (famille « buckets temporels + fuseau »).

**Files:**
- Create: `core/tests/test_oracle_time_buckets.py`

**Interfaces:**
- Consumes: `run_collection_aggregate`, `AggregateRequestBody(groupBy, bucket, agg, timeZone)` ; clé de bucket = `str(TIMESTAMP)` au format `YYYY-MM-DD HH:MM:SS` (cf. `tests/test_analytics_aggregate.py::test_bucket_groups_rows_by_day`).
- Produces: rien de consommé ailleurs.

- [ ] **Step 1: Écrire l'oracle**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle des buckets temporels (hour…year) dans un fuseau IANA.

Référence indépendante : `zoneinfo` + troncature Python (semaine ISO = lundi,
trimestre = mois 1/4/7/10). Les instants sont écrits avec des décalages UTC
arbitraires (comme le CDC), le fuseau demandé est tiré parmi des fuseaux à
demi-heure, quart d'heure et changement d'heure."""

import tempfile
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import geopandas as gpd
import pandas as pd
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point

from app.analytics.aggregate import AggregateRequestBody, run_collection_aggregate
from app.collections.introspection import ColumnInfo, TableInfo

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
)

TABLE_INFO = TableInfo(
    table_name="evts",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="t", type="string", required=False)],
)

ZONES = [
    "UTC",
    "Europe/Paris",
    "America/New_York",
    "Asia/Kolkata",
    "Pacific/Chatham",
    "Australia/Lord_Howe",
]
BUCKETS = ["hour", "day", "week", "month", "quarter", "year"]

_INSTANT = st.datetimes(
    min_value=datetime(2020, 1, 1), max_value=datetime(2030, 12, 31)
).map(lambda d: d.replace(microsecond=0, tzinfo=UTC))
_OFFSET_MIN = st.integers(-12 * 4, 14 * 4).map(lambda q: q * 15)


def _truncate(local: datetime, bucket: str) -> datetime:
    local = local.replace(tzinfo=None, microsecond=0)
    if bucket == "hour":
        return local.replace(minute=0, second=0)
    day = local.replace(hour=0, minute=0, second=0)
    if bucket == "day":
        return day
    if bucket == "week":
        return day - timedelta(days=day.weekday())
    if bucket == "month":
        return day.replace(day=1)
    if bucket == "quarter":
        return day.replace(day=1, month=3 * ((day.month - 1) // 3) + 1)
    return day.replace(day=1, month=1)


def _oracle(instants: list[datetime], bucket: str, zone: str) -> Counter:
    tz = ZoneInfo(zone)
    return Counter(f"{_truncate(i.astimezone(tz), bucket):%Y-%m-%d %H:%M:%S}" for i in instants)


@given(
    st.lists(st.tuples(_INSTANT, _OFFSET_MIN), min_size=1, max_size=30),
    st.sampled_from(BUCKETS),
    st.sampled_from(ZONES),
)
def test_buckets_match_zoneinfo(stamped, bucket, zone):
    rows = [
        {
            "id": i + 1,
            "t": inst.astimezone(timezone(timedelta(minutes=off))).isoformat(sep=" "),
            "_op": "insert",
            "_lsn": i + 1,
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(0, 0),
        }
        for i, (inst, off) in enumerate(stamped)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        part = Path(tmp) / "tenant_id=t1" / "collection_id=evts" / "dt=2026-12-06"
        part.mkdir(parents=True)
        gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs="EPSG:4326").to_parquet(
            part / "p.parquet"
        )
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, out = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="evts",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(
                    groupBy="t", bucket=bucket, agg="count", timeZone=zone
                ),
            )
        finally:
            conn.close()
    got = Counter({r["t"]: int(r["value"]) for r in out})
    assert got == _oracle([inst for inst, _ in stamped], bucket, zone)
```

- [ ] **Step 2: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_time_buckets.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `1 passed`. Un échec = défaut réel (exemple minimal imprimé) : corriger `_bucket_expr`/équivalent dans `app/analytics/aggregate.py`, garder l'exemple en `@example`. **Vérifier d'abord** que DuckDB accepte le suffixe `+HH:MM` produit par `isoformat` (hypothèse H3 des Écarts) : si la clé obtenue est `None` pour tous les cas, le défaut est le format d'entrée du test, pas l'agrégat — passer à `inst.astimezone(...).strftime("%Y-%m-%d %H:%M:%S%z")[:-2]` (format `+HH`, celui des tests existants) et le consigner.

- [ ] **Step 3: Falsification**

Dans `app/analytics/aggregate.py`, retirer temporairement `AT TIME ZONE` de l'expression de bucket (tronquer l'instant UTC). Relancer : FAIL attendu sur un fuseau ≠ UTC. Annuler, relancer : PASS.

- [ ] **Step 4: Commit**

```bash
git add core/tests/test_oracle_time_buckets.py
git commit -m "test(core): oracle des buckets temporels par fuseau IANA (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Oracle géodésique — mesure et tampon en mètres

**Constats :** DATA-09, QDC-03 (famille « géométrie »).

**Files:**
- Create: `core/tests/test_oracle_geodesy.py`

**Interfaces:**
- Consumes: `app.pipelines.ops.quality.execute_measure(conn, *, input_view, view_name, params, input_srid=None)` ; `app.pipelines.compiler.compile_transform_sql(op, params, *, input_view, join_view=None, input_srid=None, input_columns=None, join_columns=None) -> str` ; fixture `pg_engine` (`core/tests/conftest.py`).
- Produces: helper local `duck() -> duckdb.DuckDBPyConnection` (spatial chargé), réutilisé par copie dans les tâches 4, 7, 9–12.

- [ ] **Step 1: Écrire l'oracle**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle géodésique. Référence : pyproj.Geod (GeographicLib, WGS84),
indépendante de DuckDB spatial ; contre-vérification PostGIS `geography`."""

import math

import duckdb
import pytest
import shapely
from hypothesis import given
from hypothesis import strategies as st
from pyproj import Geod
from shapely.geometry import LineString, Polygon
from sqlalchemy import text

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.ops.quality import execute_measure

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
    "automatisation-analyse-spatiale-du-widget-analyse-catalogue-d-outils-et-ex-cution",
)
GEOD = Geod(ellps="WGS84")


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


_LON = st.floats(-170, 170)
_LAT = st.floats(-70, 70)


@st.composite
def regular_polygon(draw):
    lon, lat = draw(_LON), draw(_LAT)
    r = draw(st.floats(0.001, 2.0))
    n = draw(st.integers(3, 12))
    ring = [
        (lon + r * math.cos(2 * math.pi * k / n), lat + r * math.sin(2 * math.pi * k / n))
        for k in range(n)
    ]
    return Polygon(ring)


def _measure(geom, measure: str) -> float:
    c = duck()
    try:
        c.execute("CREATE TABLE src AS SELECT ST_GeomFromText(?) AS geometry", [geom.wkt])
        execute_measure(
            c,
            input_view="src",
            view_name="out",
            params={"measure": measure, "method": "geodesic", "column": "m"},
            input_srid=4326,
        )
        return float(c.execute("SELECT m FROM out").fetchone()[0])
    finally:
        c.close()


@given(regular_polygon())
def test_geodesic_area_and_perimeter_match_geod(poly):
    area, perim = GEOD.geometry_area_perimeter(poly)
    assert math.isclose(_measure(poly, "area"), abs(area), rel_tol=1e-6)
    assert math.isclose(_measure(poly, "perimeter"), perim, rel_tol=1e-6)


@given(st.lists(st.tuples(_LON, _LAT), min_size=2, max_size=8, unique=True))
def test_geodesic_length_matches_geod(points):
    line = LineString(points)
    assert math.isclose(_measure(line, "length"), GEOD.geometry_length(line), rel_tol=1e-6)


@given(_LON, st.floats(-80, 80), st.floats(1.0, 50_000.0))
def test_buffer_in_meters_puts_every_vertex_at_the_requested_ground_distance(lon, lat, d):
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": d, "unit": "meters"},
        input_view="src",
        input_srid=4326,
        input_columns=["geometry"],
    )
    c = duck()
    try:
        c.execute(f"CREATE TABLE src AS SELECT ST_Point({lon}, {lat}) AS geometry")
        wkb = c.execute(f"SELECT ST_AsWKB(geometry) FROM ({sql})").fetchone()[0]
    finally:
        c.close()
    ring = shapely.from_wkb(bytes(wkb)).exterior.coords
    for x, y in ring:
        _, _, dist = GEOD.inv(lon, lat, x, y)
        assert abs(dist - d) <= max(1e-3 * d, 0.01), (x, y, dist, d)


@pytest.mark.postgis
def test_postgis_geography_agrees_with_geod(pg_engine):
    """Deuxième référence indépendante : PostGIS geography (spheroid) sur 3 polygones fixes."""
    polys = [
        Polygon([(2.0, 48.0), (3.0, 48.0), (3.0, 49.0), (2.0, 49.0)]),
        Polygon([(-70.0, -33.0), (-69.5, -33.0), (-69.5, -32.6)]),
        Polygon([(139.0, 35.0), (140.5, 35.0), (140.5, 36.2), (139.0, 36.2)]),
    ]
    with pg_engine.connect() as conn:
        for p in polys:
            pg = conn.execute(
                text("SELECT ST_Area(ST_GeogFromText(:w), true)"), {"w": p.wkt}
            ).scalar_one()
            assert math.isclose(float(pg), abs(GEOD.geometry_area_perimeter(p)[0]), rel_tol=1e-6)
            assert math.isclose(_measure(p, "area"), float(pg), rel_tol=1e-6)
```

- [ ] **Step 2: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_geodesy.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `4 passed`. Échec sur le tampon = constat AUD-005 non soldé (centre aeqd arrondi au degré) : consigner l'exemple minimal ; si l'écart dépasse la tolérance pour des latitudes > 70°, documenter la limite dans le rapport plutôt que d'élargir la tolérance, et revenir au contrôleur.

- [ ] **Step 3: Falsification**

Dans `core/app/pipelines/ops/quality.py`, retirer temporairement `ST_FlipCoordinates(...)` de `execute_measure` (garder `{g}` seul). Relancer : FAIL attendu sur les deux tests de mesure. Annuler, relancer : PASS.

- [ ] **Step 4: Commit**

```bash
git add core/tests/test_oracle_geodesy.py
git commit -m "test(core): oracle géodésique pyproj.Geod + PostGIS geography (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Oracle de reprojection

**Constats :** DATA-09, QDC-03 (famille « reprojection »).

**Files:**
- Create: `core/tests/test_oracle_reprojection.py`

**Interfaces:**
- Consumes: `compile_transform_sql("transform.reproject", {"targetCrs": "EPSG:x"}, input_view=..., input_srid=...)`.
- Produces: rien.

- [ ] **Step 1: Écrire l'oracle**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle de reprojection — pyproj.Transformer (always_xy) contre
transform.reproject (DuckDB ST_Transform), dans l'aire d'usage de chaque CRS."""

import math

import duckdb
from hypothesis import given
from hypothesis import strategies as st
from pyproj import Transformer

from app.pipelines.compiler import compile_transform_sql

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)

# (EPSG cible, (lon min, lon max), (lat min, lat max)) — aire d'usage de chaque CRS.
TARGETS = [
    (2154, (-4.5, 8.5), (41.5, 51.0)),
    (3857, (-179.0, 179.0), (-84.0, 84.0)),
    (32631, (0.2, 5.8), (1.0, 80.0)),
]


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


def _reproject(x: float, y: float, src: int, dst: int) -> tuple[float, float]:
    sql = compile_transform_sql(
        "transform.reproject",
        {"targetCrs": f"EPSG:{dst}"},
        input_view="src",
        input_srid=src,
        input_columns=["geometry"],
    )
    c = duck()
    try:
        c.execute(f"CREATE TABLE src AS SELECT ST_Point({x!r}, {y!r}) AS geometry")
        return c.execute(f"SELECT ST_X(geometry), ST_Y(geometry) FROM ({sql})").fetchone()
    finally:
        c.close()


@st.composite
def target_and_point(draw):
    epsg, (x0, x1), (y0, y1) = draw(st.sampled_from(TARGETS))
    return epsg, draw(st.floats(x0, x1)), draw(st.floats(y0, y1))


@given(target_and_point())
def test_reproject_matches_pyproj_to_the_millimetre(case):
    epsg, lon, lat = case
    ex, ey = Transformer.from_crs(4326, epsg, always_xy=True).transform(lon, lat)
    gx, gy = _reproject(lon, lat, 4326, epsg)
    assert math.hypot(gx - ex, gy - ey) <= 1e-3, (epsg, lon, lat)


@given(target_and_point())
def test_round_trip_returns_the_original_point(case):
    epsg, lon, lat = case
    x, y = _reproject(lon, lat, 4326, epsg)
    blon, blat = _reproject(x, y, epsg, 4326)
    assert abs(blon - lon) <= 1e-9 and abs(blat - lat) <= 1e-9
```

- [ ] **Step 2: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_reprojection.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `2 passed`. Échec systématique d'axe (x↔y inversés) = défaut réel `always_xy` : corriger `_compile_reproject` dans `core/app/pipelines/compiler.py:232-248`.

- [ ] **Step 3: Falsification**

Dans `_compile_reproject`, remplacer temporairement `, true)` par `)` (perte de `always_xy`). Relancer : FAIL attendu. Annuler, relancer : PASS.

- [ ] **Step 4: Commit**

```bash
git add core/tests/test_oracle_reprojection.py
git commit -m "test(core): oracle de reprojection contre pyproj (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Oracle des tuiles MVT (comptes bruts et agrégés)

**Constats :** DATA-09, QDC-03 (famille « tuiles MVT »).

**Files:**
- Create: `core/tests/test_oracle_tiles_postgis.py`

**Interfaces:**
- Consumes: fixture `pg_app` et helpers `_pb`, `_decode_cells` de `core/tests/test_features_tiles_postgis.py` (import de module de test, patron déjà utilisé : `tests/test_apikeys_admin.py:6`) ; `app.features.tiles.MAX_TILE_FEATURES` ; env `CORE_TILE_AGG_MAX_ZOOM`.
- Produces: rien.

- [ ] **Step 1: Écrire l'oracle**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle des tuiles MVT. Référence : formule XYZ Web Mercator en
Python. (1) une tuile brute non tronquée contient exactement les points de son
emprise ; (2) la somme des `point_count` d'une tuile agrégée est ce même nombre."""

import math
import random

import pytest
from sqlalchemy import text

from tests.test_features_tiles_postgis import _decode_cells, _pb, pg_app  # noqa: F401

pytestmark = pytest.mark.postgis

ORACLE_FEATURES = ("features-ogc-api-tuiles-vectorielles-mvt-servies-par-le-cur-avec-rls",)


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    n = 2**z

    def lat(yy: int) -> float:
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))

    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def _feature_count(mvt: bytes) -> int:
    return sum(1 for f, layer in _pb(mvt) for lf, _ in _pb(layer) if lf == 2)


def _seed(Session, rng: random.Random, n: int) -> list[tuple[float, float]]:
    pts = [(rng.uniform(-30, 30), rng.uniform(-60, 60)) for _ in range(n)]
    with Session() as s:
        tenant = s.execute(text("SELECT id FROM tenants LIMIT 1")).scalar_one()
        for lon, lat in pts:
            s.execute(
                text(
                    "INSERT INTO demo_incidents (titre, geom, tenant_id) "
                    "VALUES ('p', ST_SetSRID(ST_MakePoint(:x, :y), 4326), :t)"
                ),
                {"x": lon, "y": lat, "t": tenant},
            )
        s.commit()
    return pts


def _inside(pts, b, eps=1e-6) -> int | None:
    """Nombre de points strictement dans l'emprise ; None si un point frôle un bord
    (sémantique de bord hors du périmètre de l'oracle)."""
    w, s, e, n = b
    count = 0
    for lon, lat in pts:
        near = min(abs(lon - w), abs(lon - e), abs(lat - s), abs(lat - n)) < eps
        if near:
            return None
        count += w < lon < e and s < lat < n
    return count


def test_raw_tiles_hold_exactly_the_points_of_their_extent(pg_app, monkeypatch):
    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 1_000_000)
    rng = random.Random(20261206)
    pts = _seed(Session, rng, 400)
    checked = 0
    for _ in range(25):
        z = rng.randint(1, 6)
        x, y = rng.randrange(2**z), rng.randrange(2**z)
        expected = _inside(pts, tile_bounds(z, x, y))
        if expected is None:
            continue
        r = client.get(f"/v1/collections/demo_incidents/tiles/{z}/{x}/{y}.mvt")
        got = 0 if r.status_code == 204 else _feature_count(r.content)
        assert got == expected, (z, x, y)
        checked += 1
    assert checked >= 15


def test_aggregated_cells_sum_to_the_points_of_the_tile(pg_app, monkeypatch):
    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 2)
    rng = random.Random(7)
    pts = _seed(Session, rng, 300)
    checked = 0
    for _ in range(20):
        z = rng.randint(0, 4)
        x, y = rng.randrange(2**z), rng.randrange(2**z)
        expected = _inside(pts, tile_bounds(z, x, y))
        if expected is None or expected <= 2:
            continue
        r = client.get(f"/v1/collections/demo_incidents/tiles/{z}/{x}/{y}.mvt")
        assert r.headers.get("X-Tile-Aggregated") == "true", (z, x, y)
        assert sum(c[0] for c in _decode_cells(r.content)) == expected, (z, x, y)
        checked += 1
    assert checked >= 5
```

- [ ] **Step 2: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_tiles_postgis.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `2 passed` (et **pas** `2 skipped` : si skippé, `CORE_TEST_DATABASE_URL` ne pointe pas une base PostGIS réelle — piège SP-43). Si `checked` est trop bas, augmenter le nombre d'itérations, jamais baisser le plancher.

- [ ] **Step 3: Falsification**

Dans `core/app/features/tiles.py`, dans la requête d'agrégation (`cells`), remplacer temporairement `count(*)` par `count(*) - 1` (ou l'équivalent dans l'expression `point_count`). Relancer : FAIL attendu sur le second test. Annuler, relancer : PASS.

- [ ] **Step 4: Commit**

```bash
git add core/tests/test_oracle_tiles_postgis.py
git commit -m "test(core): oracle XYZ des tuiles MVT brutes et agrégées (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Parité des filtres et du cross-filter — lac DuckDB ↔ PostGIS ↔ Python

**Constats :** DATA-09, QDC-03 (famille « cross-filter »), DATA-06 (même filtre, même nombre partout).

**Files:**
- Create: `core/tests/test_oracle_filters.py`

**Interfaces:**
- Consumes: `run_collection_aggregate` avec `filters: dict[str, str]` et `bbox` ; route `GET /v1/collections/{id}/items?limit=1&<filtres>&bbox=` (champ `numberMatched`) ; opérateurs communs aux deux moteurs : égalité, `__in`, `__gte`, `__lte` (`app/features/repository.py:105-112` et `app/analytics/aggregate.py:_split_filter_key`) — ce sont ceux qu'émet `derivePatch` côté shell.
- Produces: rien.

- [ ] **Step 1: Écrire l'oracle**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-09/DATA-06 : un même filtre (égalité, __in, __gte, __lte, bbox) compte le même
nombre de lignes dans le lac (agrégat DuckDB), dans PostGIS (numberMatched de /items)
et dans l'oracle Python. C'est la garantie dont dépend le cross-filter."""

import random
import tempfile
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point
from sqlalchemy import text

from app.analytics.aggregate import AggregateRequestBody, run_collection_aggregate
from app.collections.introspection import ColumnInfo, TableInfo
from tests.test_features_tiles_postgis import pg_app  # noqa: F401

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
    "features-ogc-api-lister-lire-les-entites-d-une-collection-bbox-filtres-d-attribu",
    "builder-analytique-globale-contexte-analytique-global-periode-x-emprise-x-cross-",
)

TABLE_INFO = TableInfo(
    table_name="pts",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="cat", type="string", required=False),
        ColumnInfo(name="v", type="integer", required=False),
    ],
)
CATS = ["a", "b", "c", "d"]


def _match(row: dict, filters: dict[str, str], bbox) -> bool:
    for key, raw in filters.items():
        if key == "cat":
            ok = row["cat"] == raw
        elif key == "cat__in":
            ok = row["cat"] in raw.split(",")
        elif key == "v__gte":
            ok = row["v"] is not None and row["v"] >= int(raw)
        elif key == "v__lte":
            ok = row["v"] is not None and row["v"] <= int(raw)
        else:  # pragma: no cover
            raise AssertionError(key)
        if not ok:
            return False
    if bbox:
        w, s, e, n = bbox
        return w <= row["x"] <= e and s <= row["y"] <= n
    return True


_ROW = st.fixed_dictionaries(
    {
        "cat": st.sampled_from(CATS),
        "v": st.one_of(st.none(), st.integers(-50, 50)),
        "x": st.floats(-10, 10),
        "y": st.floats(-10, 10),
    }
)


@st.composite
def filter_set(draw):
    f: dict[str, str] = {}
    if draw(st.booleans()):
        f["cat"] = draw(st.sampled_from(CATS))
    elif draw(st.booleans()):
        f["cat__in"] = ",".join(draw(st.lists(st.sampled_from(CATS), min_size=1, unique=True)))
    if draw(st.booleans()):
        f["v__gte"] = str(draw(st.integers(-60, 60)))
    if draw(st.booleans()):
        f["v__lte"] = str(draw(st.integers(-60, 60)))
    bbox = None
    if draw(st.booleans()):
        w, s = draw(st.floats(-10, 5)), draw(st.floats(-10, 5))
        bbox = (w, s, w + draw(st.floats(0.5, 10)), s + draw(st.floats(0.5, 10)))
    return f, bbox


@given(st.lists(_ROW, min_size=1, max_size=60), filter_set())
def test_lake_aggregate_count_matches_the_oracle(rows, fb):
    filters, bbox = fb
    lake = [
        {
            "id": i + 1,
            "cat": r["cat"],
            "v": r["v"],
            "_op": "insert",
            "_lsn": 1,
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(r["x"], r["y"]),
        }
        for i, r in enumerate(rows)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        part = Path(tmp) / "tenant_id=t1" / "collection_id=pts" / "dt=2026-12-06"
        part.mkdir(parents=True)
        frame = pd.DataFrame(lake)
        frame["v"] = frame["v"].astype("Int64")
        gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:4326").to_parquet(part / "p.parquet")
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, out = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="pts",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(agg="count", filters=filters, bbox=bbox),
            )
        finally:
            conn.close()
    assert int(out[0]["value"]) == sum(_match(r, filters, bbox) for r in rows)


@pytest.mark.postgis
def test_items_number_matched_matches_the_oracle(pg_app):
    client, _, Session = pg_app
    with Session() as s:
        s.execute(text("ALTER TABLE demo_incidents ADD COLUMN IF NOT EXISTS cat text"))
        s.execute(text("ALTER TABLE demo_incidents ADD COLUMN IF NOT EXISTS v integer"))
        s.commit()
    # Introspection à empreinte (introspection_pg._FINGERPRINT_SQL) : ALTER visible sans
    # rafraîchissement ; droits par colonne du rôle RLS : cf. H6 des Écarts.
    rng = random.Random(42)
    rows = [
        {
            "cat": rng.choice(CATS),
            "v": rng.choice([None, *range(-50, 51)]),
            "x": rng.uniform(-10, 10),
            "y": rng.uniform(-10, 10),
        }
        for _ in range(200)
    ]
    with Session() as s:
        tenant = s.execute(text("SELECT id FROM tenants LIMIT 1")).scalar_one()
        for r in rows:
            s.execute(
                text(
                    "INSERT INTO demo_incidents (titre, cat, v, geom, tenant_id) VALUES "
                    "('p', :c, :v, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :t)"
                ),
                {"c": r["cat"], "v": r["v"], "x": r["x"], "y": r["y"], "t": tenant},
            )
        s.commit()
    for _ in range(30):
        filters: dict[str, str] = {}
        if rng.random() < 0.5:
            filters["cat__in"] = ",".join(rng.sample(CATS, rng.randint(1, 3)))
        if rng.random() < 0.5:
            filters["v__gte"] = str(rng.randint(-60, 60))
        if rng.random() < 0.5:
            filters["v__lte"] = str(rng.randint(-60, 60))
        bbox = None
        if rng.random() < 0.5:
            w, s_ = rng.uniform(-10, 5), rng.uniform(-10, 5)
            bbox = (w, s_, w + rng.uniform(0.5, 10), s_ + rng.uniform(0.5, 10))
        params = {"limit": "1", **filters}
        if bbox:
            params["bbox"] = ",".join(f"{c:.6f}" for c in bbox)
            bbox = tuple(float(f"{c:.6f}") for c in bbox)
        r = client.get("/v1/collections/demo_incidents/items", params=params)
        assert r.status_code == 200, r.text
        assert r.json()["numberMatched"] == sum(_match(x, filters, bbox) for x in rows), params
```

- [ ] **Step 2: Lancer**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_filters.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: `2 passed`. Un écart lac ↔ PostGIS est **le** constat de parité : le consigner (exemple minimal), corriger le moteur fautif à la racine (`app/analytics/aggregate.py` ou `app/features/repository.py`), jamais l'oracle.

- [ ] **Step 3: Falsification**

Dans `core/app/features/repository.py:105`, remplacer temporairement `"__gte": ">="` par `"__gte": ">"`. Relancer : FAIL attendu sur le test PostGIS. Annuler, relancer : PASS.

- [ ] **Step 4: Commit**

```bash
git add core/tests/test_oracle_filters.py
git commit -m "test(core): parité des filtres lac/PostGIS contre un oracle Python (DATA-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Déterminisme (1/2) — numérotation stable dans les op compilées + `spatialJoin match=first`

**Constats :** DATA-02 (7 des 19 `row_number() OVER ()` : `compiler.py:311` countWithin, `compiler.py:864` mergeChildren, `ops/attrs.py:215` matcher, `ops/attrs.py:388` spatialRelator, `ops/filtering.py:69` sampler everyNth, `ops/filtering.py:102` neighborFinder, `ops/quality.py:176` spatialJoin ; plus `ORDER BY 1` de `match=first`, `ops/quality.py:181`).

**Files:**
- Create: `core/app/pipelines/ordering.py`
- Modify: `core/app/pipelines/compiler.py:311`, `core/app/pipelines/compiler.py:864`
- Modify: `core/app/pipelines/ops/attrs.py:215`, `core/app/pipelines/ops/attrs.py:388`
- Modify: `core/app/pipelines/ops/filtering.py:69`, `core/app/pipelines/ops/filtering.py:102`
- Modify: `core/app/pipelines/ops/quality.py:139-185` (`compile_spatial_join`)
- Create: `core/tests/test_pipeline_determinism.py`

**Interfaces:**
- Consumes: `compile_transform_sql(op, params, *, input_view, join_view, input_srid, input_columns, join_columns)`.
- Produces (`app/pipelines/ordering.py`) :
  - `STABLE_SRC: str = "__gs_src"` — alias de table obligatoire là où `STABLE_ROW_NUMBER` est utilisé ;
  - `STABLE_ROW_NUMBER: str = "row_number() OVER (ORDER BY __gs_src)"` — rang par tri sur la **ligne entière** (struct de la ligne ; vérifié DuckDB 1.5.5 avec GEOMETRY, MAP, BLOB, JSON, TIMESTAMPTZ, NULL : même hash sur 3 runs à threads=4) ;
  - `numbered(source_sql: str, column: str) -> str` — `(SELECT __gs_src.*, <rang stable> AS <column> FROM <source_sql> __gs_src)`.

- [ ] **Step 1: Écrire le test qui échoue**

`core/tests/test_pipeline_determinism.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : une même entrée produit la même sortie, run après run, quel que soit
l'ordre physique des lignes (insertion mélangée) et le parallélisme (threads=4).
Le hash porte sur la sortie TRIÉE : seul un rattachement ou une sélection dépendant
de l'ordre physique peut le faire varier."""

import hashlib
import random

import duckdb
import pytest

from app.pipelines.compiler import compile_transform_sql

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)

N = 120


def _conn(seed: int) -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial; SET threads=4")
    rows = [(i, f"c{i % 7}", 2.0 + (i % 11) * 0.01, 48.0 + (i // 11) * 0.01) for i in range(N)]
    random.Random(seed).shuffle(rows)
    c.execute("CREATE TABLE src (id INTEGER, cat VARCHAR, geometry GEOMETRY)")
    c.executemany("INSERT INTO src VALUES (?, ?, ST_Point(?, ?))", rows)
    polys = [(k, f"z{k}", 2.0 + k * 0.01, 48.0) for k in range(8)]
    random.Random(seed + 1).shuffle(polys)
    c.execute("CREATE TABLE ref (zid INTEGER, name VARCHAR, geometry GEOMETRY)")
    # 8 bandes verticales larges qui se chevauchent : chaque point touche plusieurs bandes.
    c.executemany(
        "INSERT INTO ref VALUES (?, ?, ST_MakeEnvelope(?, 47.9, ? + 0.05, 48.2))",
        [(k, n, x, x) for k, n, x, _ in polys],
    )
    return c


CASES = [
    ("transform.sampler", {"mode": "everyNth", "value": 3}, False),
    ("transform.neighborFinder", {"count": 2, "unit": "native"}, False),
    ("transform.matcher", {"keyColumns": ["cat"]}, False),
    ("transform.spatialJoin", {"predicate": "intersects", "match": "first"}, True),
    ("transform.countWithin", {"predicate": "intersects"}, True),
    ("transform.spatialRelator", {"predicate": "intersects"}, True),
]


def _digest(op: str, params: dict, binary: bool, seed: int) -> str:
    c = _conn(seed)
    try:
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref" if binary else None,
            input_srid=4326,
            input_columns=["id", "cat", "geometry"],
            join_columns=["zid", "name", "geometry"] if binary else None,
        )
        rows = c.execute(
            f"SELECT * EXCLUDE (geometry), ST_AsText(geometry) AS wkt FROM ({sql})"
        ).fetchall()
    finally:
        c.close()
    return hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()


@pytest.mark.parametrize(("op", "params", "binary"), CASES, ids=[c[0] for c in CASES])
def test_three_runs_with_shuffled_input_give_the_same_hash(op, params, binary):
    assert len({_digest(op, params, binary, seed) for seed in (1, 2, 3)}) == 1
```

> `"unit": "native"` sur `neighborFinder` : le champ n'existe qu'à partir de la tâche 10 ; d'ici là le modèle Pydantic ignore la clé (BaseModel sans `extra="forbid"`, à vérifier à l'étape 2 — si refus, retirer la clé ici et la rajouter en tâche 10).

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_determinism.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL au moins sur `transform.sampler`, `transform.neighborFinder`, `transform.spatialJoin` (hashes différents). `countWithin`/`spatialRelator`/`matcher` peuvent passer par chance (agrégat insensible à l'ordre) — c'est attendu.

- [ ] **Step 3: Créer `core/app/pipelines/ordering.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : numérotation stable des lignes d'une vue DuckDB.

`row_number() OVER ()` numérote dans l'ordre PHYSIQUE de lecture : il change avec
l'ordre d'insertion, le découpage en fichiers et le parallélisme. Toute numérotation
qui sert à rattacher, échantillonner ou départager passe par ce module : le rang est
celui du tri sur la ligne ENTIÈRE (struct de la ligne, alias de table `__gs_src`).
Deux lignes ex-aequo sont identiques en tout point : les intervertir ne change rien."""

STABLE_SRC = "__gs_src"
STABLE_ROW_NUMBER = f"row_number() OVER (ORDER BY {STABLE_SRC})"


def numbered(source_sql: str, column: str) -> str:
    """Sous-requête `source_sql` augmentée de `column` = rang stable (1-based).
    `source_sql` : nom de vue déjà quoté ou sous-requête parenthésée."""
    return (
        f"(SELECT {STABLE_SRC}.*, {STABLE_ROW_NUMBER} AS {column} "
        f"FROM {source_sql} {STABLE_SRC})"
    )
```

- [ ] **Step 4: Remplacer les 6 sites simples**

Ajouter `from app.pipelines.ordering import numbered` en tête de `compiler.py`, `ops/attrs.py`, `ops/filtering.py`, `ops/quality.py`. Puis :

`core/app/pipelines/compiler.py:311` (countWithin) et `:864` (mergeChildren), même remplacement dans les deux :

```python
        f"WITH __gs_b AS (SELECT * FROM {numbered(_qi(input_view), _RID)}), "
```

`core/app/pipelines/ops/attrs.py:215` (matcher) :

```python
        f"FROM {numbered(_qi(input_view), _RID)}"
```

`core/app/pipelines/ops/attrs.py:388` (spatialRelator) :

```python
        f"WITH b AS (SELECT * FROM {numbered(_qi(input_view), _RID)}), "
```

`core/app/pipelines/ops/filtering.py` — en tête de module, après les imports : `_I = '"__i"'` ; puis l.69 (sampler everyNth) :

```python
        f'SELECT * EXCLUDE ("__i") FROM {numbered(src, _I)} '
```

`core/app/pipelines/ops/filtering.py:102` (neighborFinder) :

```python
        f"WITH b AS (SELECT * FROM {numbered(_qi(input_view), _I)}), "
```

- [ ] **Step 5: `spatialJoin` — rattachement stable et `match=first` départagé par une clé**

Dans `core/app/pipelines/ops/quality.py`, remplacer la fin de `compile_spatial_join` (de `_no_clash(...)` jusqu'au `return` final) par :

```python
    oid = '"__gs_oid"'
    _no_clash("transform.spatialJoin", input_columns or [], *out, _RID.strip('"'), "__gs_oid")
    pred = {
        "intersects": "ST_Intersects(t.geometry, o.geometry)",
        "within": "ST_Within(t.geometry, o.geometry)",
        "contains": "ST_Contains(t.geometry, o.geometry)",
        "dwithin": f"ST_DWithin(t.geometry, o.geometry, {p.distance})",
    }[p.predicate]
    join_kw = "LEFT JOIN" if p.how == "left" else "JOIN"
    right_sel = "".join(f", o.{_qi(c)} AS {_qi(n)}" for c, n in zip(right, out, strict=True))
    geom = (
        "t.geometry"
        if p.outputGeometry == "left"
        else (
            "coalesce(ST_Intersection(ST_MakeValid(t.geometry), ST_MakeValid(o.geometry)), "
            "t.geometry)"
        )
    )
    overlap = (
        "ST_Area(ST_Intersection(ST_MakeValid(t.geometry), ST_MakeValid(o.geometry)))"
        if p.match == "largestOverlap"
        else "NULL::DOUBLE"
    )
    # DATA-02 : rangs stables des deux côtés — `first` = la première correspondance dans
    # l'ordre stable de la seconde entrée, `largestOverlap` départagé par ce même rang.
    base = (
        f"SELECT t.* EXCLUDE (geometry), {geom} AS geometry{right_sel}, t.{_RID} AS {_RID}, "
        f"o.{oid} AS {oid}, {overlap} AS __gs_overlap "
        f"FROM {numbered(_qi(input_view), _RID)} t "
        f"{join_kw} {numbered(_qi(join_view), oid)} o ON {pred}"
    )
    drop = f"{_RID}, {oid}, __gs_overlap"
    if p.match == "all":
        return f"SELECT * EXCLUDE ({drop}) FROM ({base})"
    order = f"__gs_overlap DESC NULLS LAST, {oid}" if p.match == "largestOverlap" else oid
    return (
        f"SELECT * EXCLUDE ({drop}) FROM ({base}) "
        f"QUALIFY row_number() OVER (PARTITION BY {_RID} ORDER BY {order}) = 1"
    )
```

Mettre à jour la docstring de `TransformSpatialJoinParams` : « `first` (la première dans l'ordre stable des lignes de la seconde entrée — reproductible) ».

- [ ] **Step 6: Lancer — vert**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_determinism.py tests/test_pipeline_ops_quality.py tests/test_pipeline_compiler.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: tout PASS. Un test existant qui figeait un résultat de `match=first` dépendant de l'ordre physique est à corriger sur la nouvelle règle (documenter dans le message de commit). `tests/test_pipeline_compiler.py` : si le fichier porte un autre nom, `ls core/tests | grep -i compiler` et l'utiliser.

- [ ] **Step 7: Falsification**

Remettre temporairement `row_number() OVER ()` dans `numbered()` (remplacer `{STABLE_ROW_NUMBER}` par `row_number() OVER ()`). Relancer le fichier de déterminisme : FAIL attendu sur sampler/neighborFinder/spatialJoin. Annuler, relancer : PASS.

- [ ] **Step 8: Commit**

```bash
git add core/app/pipelines/ordering.py core/app/pipelines/compiler.py core/app/pipelines/ops/attrs.py core/app/pipelines/ops/filtering.py core/app/pipelines/ops/quality.py core/tests/test_pipeline_determinism.py
git commit -m "fix(core): numérotation stable des lignes dans les op compilées (DATA-02)

spatialJoin match=first départage désormais par le rang stable de la
seconde entrée au lieu de ORDER BY 1.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Déterminisme (2/2) — rattachement par clé stable dans les op à service + garde-fou lint

**Constats :** DATA-02 (12 sites restants : `ops/messaging.py:1246,1341` mcpCall ; `ops/routing.py:94,154` ; `ops/raster.py:152,201` zonalStats ; `ops/raster2.py:195,225,1494,1551,1627` ; `http_call_runtime.py:429`). Ces op lisent l'entrée **deux fois** (une fois pour appeler le service avec un `rn`, une fois pour rattacher le résultat par `rn`) : avec `OVER ()`, rien ne garantit que les deux lectures numérotent pareil — un résultat peut être rattaché à **la mauvaise ligne**.

**Files:**
- Modify: `core/app/pipelines/ops/messaging.py:1246`, `:1341`
- Modify: `core/app/pipelines/ops/routing.py:94`, `:154`
- Modify: `core/app/pipelines/ops/raster.py:152`, `:201`
- Modify: `core/app/pipelines/ops/raster2.py:195`, `:225`, `:1494`, `:1551`, `:1627`
- Modify: `core/app/pipelines/http_call_runtime.py:429`
- Modify: `core/tests/test_pipeline_determinism.py` (2 tests ajoutés)

**Interfaces:**
- Consumes: `STABLE_SRC`, `STABLE_ROW_NUMBER`, `numbered` (tâche 7) ; `app.pipelines.ops.routing._origins(conn, input_view, extra, preview, input_srid=None) -> list[tuple]`, `_materialize(conn, *, input_view, view_name, results, extra_cols, inner_join) -> None`.
- Produces: invariant outillé « 0 `OVER ()` dans `core/app` ».

- [ ] **Step 1: Écrire les tests qui échouent**

Ajouter à `core/tests/test_pipeline_determinism.py` :

```python
import json
import re
from pathlib import Path

from app.pipelines.ops import routing


def test_service_results_are_attached_to_their_own_row():
    """Deux lectures d'une vue à ordre instable (ORDER BY random()) : le résultat calculé
    pour la ligne `rn` doit revenir sur CETTE ligne (rattachement par rang stable)."""
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial; SET threads=4")
    c.execute(
        "CREATE TABLE t AS SELECT i AS id, ST_Point(i * 0.001, 45.0) AS geometry "
        "FROM range(200) r(i)"
    )
    c.execute("CREATE VIEW v AS SELECT * FROM t ORDER BY random()")
    origins = routing._origins(c, "v", [], False, 4326)
    results = [
        {
            "rn": rn,
            "geom": json.dumps({"type": "Point", "coordinates": [x, y]}),
            "routing_status": "ok",
        }
        for rn, x, y in origins
    ]
    routing._materialize(
        c, input_view="v", view_name="out", results=results, extra_cols=[], inner_join=False
    )
    wrong = c.execute(
        "SELECT count(*) FROM out JOIN t USING (id) "
        "WHERE abs(ST_X(out.geometry) - ST_X(t.geometry)) > 1e-12"
    ).fetchone()[0]
    assert wrong == 0


def test_no_unordered_row_number_left_in_core_app():
    app_dir = Path(__file__).resolve().parent.parent / "app"
    offenders = [
        f"{p.relative_to(app_dir)}:{n}"
        for p in app_dir.rglob("*.py")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"OVER\s*\(\s*\)", line)
    ]
    assert offenders == []
```

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_determinism.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL — `wrong > 0` et 12 `offenders`.

- [ ] **Step 3: Remplacer les 12 sites**

Ajouter `from app.pipelines.ordering import STABLE_ROW_NUMBER, STABLE_SRC, numbered` aux 5 fichiers. Deux formes de remplacement, appliquées à chaque site :

**Forme A — lecture « appel service »** (`SELECT row_number() OVER () AS rn, … FROM {_qi(view)} …`) : numéroter avec le rang stable et poser l'alias `STABLE_SRC` sur la table. Exemple exact pour `ops/routing.py:94-95` :

```python
    rows = conn.execute(
        f"SELECT {STABLE_ROW_NUMBER} AS rn, ST_X({pt}), ST_Y({pt}){sel} "
        f"FROM {_qi(input_view)} {STABLE_SRC}{limit}"
    ).fetchall()
```

Même forme pour `ops/messaging.py:1246` :

```python
        f"SELECT {STABLE_ROW_NUMBER} AS rn{sel} FROM {_qi(input_view)} {STABLE_SRC} "
        f"LIMIT {p.maxCalls + 1}"
```

`ops/raster.py:152` :

```python
        f"SELECT {STABLE_ROW_NUMBER} AS rn, ST_AsGeoJSON(geometry) FROM {_qi(input_view)} "
        f"{STABLE_SRC} LIMIT {zonal.MAX_POLYGONS + 1}"
```

`ops/raster2.py:195` :

```python
        f"SELECT {STABLE_ROW_NUMBER} AS rn, CAST({_qi(col)} AS VARCHAR) FROM {_qi(view)} "
        f"{STABLE_SRC} LIMIT {MAX_ROWS + 1}"
```

`ops/raster2.py:1494` et `:1551` : remplacer `row_number() OVER () AS rn` par `{STABLE_ROW_NUMBER} AS rn` et ajouter ` {STABLE_SRC}` juste après `FROM {_qi(input_view)}` de la même requête (lire les 6 lignes de la requête avant d'éditer : la clause `FROM` est quelques lignes plus bas).

**Forme B — lecture « rattachement »** (`FROM (SELECT *, row_number() OVER () AS _rn FROM {_qi(view)}) s`) : remplacer la sous-requête par `numbered(...)`. Exemple exact pour `ops/routing.py:154` :

```python
            f"FROM {numbered(_qi(input_view), '_rn')} s "
```

Même remplacement pour `ops/messaging.py:1341`, `ops/raster.py:201`, `ops/raster2.py:225` (avec `_qi(view)`), `ops/raster2.py:1627`.

**`http_call_runtime.py:429`** (table de staging, lue ensuite `ORDER BY __rn`) :

```python
        f"SELECT ({STABLE_ROW_NUMBER}) - 1 AS __rn, {STABLE_SRC}.*, {cols} "
        f"FROM {_qi(input_view)} {STABLE_SRC}"
```

(lire `cols` avant d'éditer : s'il référence des colonnes qualifiées par un autre alias, les requalifier par `STABLE_SRC`.)

- [ ] **Step 4: Lancer — vert, plus les suites des op touchées**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_determinism.py tests/test_pipeline_ops_routing.py tests/test_pipeline_ops_raster.py tests/test_pipeline_http_call.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS. Noms de fichiers à confirmer par `ls core/tests | grep -E "routing|raster|http_call|mcp_call|messaging"` ; lancer **chacun** des fichiers trouvés (un par op touchée), aucun autre.

- [ ] **Step 5: Falsification**

Remettre `row_number() OVER () AS _rn FROM …` au seul site `ops/routing.py:154` (forme B d'origine). Relancer : FAIL attendu sur `test_service_results_are_attached_to_their_own_row` **et** sur le lint. Annuler, relancer : PASS.

- [ ] **Step 6: Commit**

```bash
git add core/app/pipelines/ops/messaging.py core/app/pipelines/ops/routing.py core/app/pipelines/ops/raster.py core/app/pipelines/ops/raster2.py core/app/pipelines/http_call_runtime.py core/tests/test_pipeline_determinism.py
git commit -m "fix(core): rattachement des résultats de service par rang stable (DATA-02)

Les op à service (mcpCall, routage, zonalStats, raster2, httpCall) lisaient
l'entrée deux fois avec row_number() OVER () : un résultat pouvait revenir
sur une autre ligne. Garde-fou : plus aucun OVER () dans core/app.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Unités (1/4) — module `units.py`, `simplify` et `roundCoordinates` en mètres

**Constats :** DATA-01 (`simplify.tolerance`, `roundCoordinates.gridSize` en unités du CRS — degrés en 4326 — sans le dire).

**Files:**
- Create: `core/app/pipelines/units.py`
- Modify: `core/app/pipelines/ops/schemas.py:445` (`TransformRoundCoordinatesParams`), `:698` (`TransformSimplifyParams`)
- Modify: `core/app/pipelines/compiler.py:435-447` (`_compile_round_coordinates`), `:665-678` (`_compile_simplify`)
- Modify: `core/app/pipelines/analysis.py:109-113` (`SimplifyArgs`)
- Create: `core/tests/test_pipeline_units.py`

**Interfaces:**
- Consumes: `app.pipelines.errors.PipelineRuntimeError`.
- Produces (`app/pipelines/units.py`) — utilisés par les tâches 10–13 :
  - `DistanceUnit = Literal["meters", "native"]`
  - `M_PER_DEG_LAT_MIN = 110_574.0`, `M_PER_DEG_MAX = 111_694.0`, `M_PER_DEG_LON_EQUATOR = 111_319.0`
  - `require_srid(srid: int | None, op: str) -> int`
  - `meters_per_unit(srid: int) -> float | None` (None = CRS géographique)
  - `conservative_native_length(meters: float, srid: int) -> float`
  - `with_aeqd(from_sql: str, srid: int) -> str` (ajoute `__gs_g4`, `__gs_aeqd`)
  - `metric_geometry_select(from_sql: str, srid: int, metric_expr: str, *, drop: tuple[str, ...] = ()) -> str` (`metric_expr` lit la géométrie métrique dans `__gs_m`)
  - `degree_window_sql(g4: str, meters: float) -> str`
  - `meters_distance_sql(a_g4: str, b_g4: str, aeqd: str) -> str`
  - `run_in_local_metric_frame(conn, *, input_view: str, view_name: str, srid: int, run: Callable[[str, str], None]) -> None`
  - `metric_execute(op: str, native: Callable[..., None]) -> Callable[..., None]`

- [ ] **Step 1: Écrire les tests qui échouent**

`core/tests/test_pipeline_units.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : distances d'op en mètres au sol (défaut) ou en unités natives (opt-in).
Oracle : pyproj.Geod (distances au sol WGS84)."""

import math

import duckdb
import pytest
import shapely
from pyproj import Geod

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.units import conservative_native_length, meters_per_unit, require_srid

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)
GEOD = Geod(ellps="WGS84")


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


def _run(op: str, params: dict, wkts: list[str], *, srid: int | None = 4326, join=None):
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        c.executemany(
            "INSERT INTO src VALUES (?, ST_GeomFromText(?))", list(enumerate(wkts))
        )
        if join is not None:
            c.execute("CREATE TABLE ref (name VARCHAR, geometry GEOMETRY)")
            c.executemany("INSERT INTO ref VALUES (?, ST_GeomFromText(?))", join)
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref" if join is not None else None,
            input_srid=srid,
            input_columns=["id", "geometry"],
            join_columns=["name", "geometry"] if join is not None else None,
        )
        return c.execute(
            f"SELECT * EXCLUDE (geometry), ST_AsText(geometry) AS wkt FROM ({sql}) ORDER BY id"
        ).fetchall()
    finally:
        c.close()


def test_meters_per_unit():
    assert meters_per_unit(2154) == 1.0
    assert meters_per_unit(4326) is None
    assert math.isclose(meters_per_unit(2263), 0.3048006096, rel_tol=1e-9)  # US survey foot
    assert conservative_native_length(111_694.0, 4326) == 1.0


def test_meters_without_srid_is_refused():
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        require_srid(None, "transform.simplify")
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        _run("transform.simplify", {"tolerance": 5}, ["LINESTRING(0 0, 1 1)"], srid=None)


def _bent_line(offset_m: float) -> str:
    """Segment de ~1,1 km sur le 60e parallèle, sommet médian décalé de `offset_m` au nord."""
    mid_lon, _, _ = GEOD.fwd(10.0, 60.0, 90.0, 556.0)
    mx, my, _ = GEOD.fwd(mid_lon, 60.0, 0.0, offset_m)
    end_lon, _, _ = GEOD.fwd(10.0, 60.0, 90.0, 1112.0)
    return f"LINESTRING(10 60, {mx!r} {my!r}, {end_lon!r} 60)"


def _vertices(wkt: str) -> int:
    return len(shapely.from_wkt(wkt).coords)


def test_simplify_tolerance_is_in_ground_meters_by_default():
    line = _bent_line(20.0)
    assert _vertices(_run("transform.simplify", {"tolerance": 10}, [line])[0][-1]) == 3
    assert _vertices(_run("transform.simplify", {"tolerance": 40}, [line])[0][-1]) == 2


def test_simplify_native_keeps_the_crs_unit():
    line = _bent_line(20.0)
    out = _run("transform.simplify", {"tolerance": 10, "unit": "native"}, [line])
    assert _vertices(out[0][-1]) == 2  # 10 degrés : tout disparaît (comportement antérieur)


def test_round_coordinates_in_meters_never_moves_a_point_further_than_the_grid():
    pts = [f"POINT({10 + k * 0.0123457!r} {60 + k * 0.0098765!r})" for k in range(20)]
    out = _run("transform.roundCoordinates", {"gridSize": 1.0}, pts)
    for (i, wkt), src in zip(((r[0], r[-1]) for r in out), pts, strict=True):
        a, b = shapely.from_wkt(src), shapely.from_wkt(wkt)
        _, _, d = GEOD.inv(a.x, a.y, b.x, b.y)
        assert d <= 1.0, (i, d)
```

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`ModuleNotFoundError: app.pipelines.units`).

- [ ] **Step 3: Créer `core/app/pipelines/units.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : unités de distance explicites des op de pipeline.

`meters` = mètres AU SOL (défaut de toute distance exposée depuis v0.3, décision D14) ;
`native` = unité du CRS d'entrée (degrés en EPSG:4326 — comportement antérieur à 0200).

Trois stratégies, choisies par op selon ce que la distance contrôle :
- repère azimutal équidistant (aeqd) LOCAL PAR LIGNE (`with_aeqd`,
  `metric_geometry_select`) : exact au centre, pour les op ligne à ligne ;
- repère aeqd UNIQUE PAR OP (`run_in_local_metric_frame`, `metric_execute`) : pour les
  op qui raisonnent sur l'ensemble (couverture, fusion) ou en Python (densify, chop) ;
- conversion CONSERVATRICE en unités natives (`conservative_native_length`) : pour une
  grille, où la contrainte est « au moins aussi fin que demandé ».

Centre aeqd arrondi au degré (même compromis que transform.buffer, AUD-005) : erreur
d'échelle < 3e-5 à moins de ~80 km du centre."""

from collections.abc import Callable
from functools import lru_cache
from typing import Any, Literal

from pyproj import CRS

from app.pipelines.errors import PipelineRuntimeError
from app.sql_ident import quote_ident_duckdb as _qi

DistanceUnit = Literal["meters", "native"]

# Longueur d'un degré sur l'ellipsoïde WGS84 : latitude de 110 574 m (équateur) à
# 111 694 m (pôle) ; longitude a·cos(φ)/√(1−e²sin²φ) ≥ 111 319·cos(φ) m.
M_PER_DEG_LAT_MIN = 110_574.0
M_PER_DEG_MAX = 111_694.0
M_PER_DEG_LON_EQUATOR = 111_319.0

_AEQD = (
    "printf('+proj=aeqd +lat_0=%d +lon_0=%d +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs', "
    "round(ST_Y({c}))::INT, round(ST_X({c}))::INT)"
)


def require_srid(srid: int | None, op: str) -> int:
    if not srid:
        raise PipelineRuntimeError(
            f"{op} : unit='meters' exige un SRID d'entrée connu — déclarer le SRID "
            "(transform.setSrid) ou passer unit='native'"
        )
    return int(srid)


@lru_cache(maxsize=256)
def meters_per_unit(srid: int) -> float | None:
    """Mètres par unité d'un CRS projeté ; None pour un CRS géographique (pas de facteur
    constant)."""
    crs = CRS.from_epsg(srid)
    if crs.is_geographic:
        return None
    return float(crs.axis_info[0].unit_conversion_factor)


def conservative_native_length(meters: float, srid: int) -> float:
    """Longueur native qui ne représente jamais PLUS que `meters` au sol."""
    mpu = meters_per_unit(srid)
    return meters / M_PER_DEG_MAX if mpu is None else meters / mpu


def with_aeqd(from_sql: str, srid: int) -> str:
    """Sous-requête : chaque ligne de `from_sql` + `__gs_g4` (géométrie en EPSG:4326) +
    `__gs_aeqd` (chaîne PROJ du repère aeqd local, centré sur son centroïde)."""
    src = f"'EPSG:{int(srid)}'"
    return (
        f"(SELECT *, {_AEQD.format(c='ST_Centroid(__gs_g4)')} AS __gs_aeqd FROM "
        f"(SELECT *, ST_Transform(geometry, {src}, 'EPSG:4326', true) AS __gs_g4 "
        f"FROM {from_sql}))"
    )


def metric_geometry_select(
    from_sql: str, srid: int, metric_expr: str, *, drop: tuple[str, ...] = ()
) -> str:
    """SELECT de `from_sql` où `geometry` est remplacée par `metric_expr`, évaluée dans le
    repère aeqd local de la ligne (géométrie métrique : `__gs_m`), puis ramenée au CRS
    source."""
    src = f"'EPSG:{int(srid)}'"
    dropped = ", ".join(("geometry", "__gs_g4", "__gs_aeqd", "__gs_m", *drop))
    return (
        f"SELECT * EXCLUDE ({dropped}), "
        f"ST_Transform({metric_expr}, __gs_aeqd, {src}, true) AS geometry FROM "
        f"(SELECT *, ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true) AS __gs_m "
        f"FROM {with_aeqd(from_sql, srid)})"
    )


def degree_window_sql(g4: str, meters: float) -> str:
    """Enveloppe EPSG:4326 contenant tout point à moins de `meters` de `g4` (préfiltre
    conservateur d'un prédicat en mètres)."""
    # ponytail: antiméridien non géré (fenêtre non repliée) ; replier si des données
    # traversent ±180°.
    dlat = meters / M_PER_DEG_LAT_MIN
    lat = f"least(89.9, greatest(abs(ST_YMin({g4})), abs(ST_YMax({g4}))) + {dlat})"
    dlon = f"({meters} / ({M_PER_DEG_LON_EQUATOR} * cos(radians({lat}))))"
    return (
        f"ST_MakeEnvelope(ST_XMin({g4}) - {dlon}, ST_YMin({g4}) - {dlat}, "
        f"ST_XMax({g4}) + {dlon}, ST_YMax({g4}) + {dlat})"
    )


def meters_distance_sql(a_g4: str, b_g4: str, aeqd: str) -> str:
    return (
        f"ST_Distance(ST_Transform({a_g4}, 'EPSG:4326', {aeqd}, true), "
        f"ST_Transform({b_g4}, 'EPSG:4326', {aeqd}, true))"
    )


def run_in_local_metric_frame(
    conn: Any,
    *,
    input_view: str,
    view_name: str,
    srid: int,
    run: Callable[[str, str], None],
) -> None:
    """Projette `input_view` dans UN repère aeqd centré sur son emprise, exécute
    `run(vue_métrique_entrée, vue_métrique_sortie)`, puis ramène la sortie au CRS source
    dans `view_name`."""
    # ponytail: un seul centre pour toute l'entrée — erreur d'échelle ~(r/R)²/6, 0,1 % à
    # 500 km du centre ; découper par tuiles si des couvertures continentales l'exigent.
    src = f"'EPSG:{int(srid)}'"
    row = conn.execute(
        "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT "
        f"ST_Extent_Agg(ST_Transform(geometry, {src}, 'EPSG:4326', true)) AS e "
        f"FROM {_qi(input_view)})"
    ).fetchone()
    lon0, lat0 = (0.0, 0.0) if row is None or row[0] is None else (
        (row[0] + row[2]) / 2,
        (row[1] + row[3]) / 2,
    )
    aeqd = (
        f"'+proj=aeqd +lat_0={lat0:.6f} +lon_0={lon0:.6f} +x_0=0 +y_0=0 "
        "+datum=WGS84 +units=m +no_defs'"
    )
    m_in, m_out = f"{view_name}__m_in", f"{view_name}__m_out"
    conn.execute(
        f"CREATE TEMP TABLE {_qi(m_in)} AS SELECT * EXCLUDE (geometry), "
        f"ST_Transform(geometry, {src}, {aeqd}, true) AS geometry FROM {_qi(input_view)}"
    )
    run(m_in, m_out)
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT * EXCLUDE (geometry), "
        f"ST_Transform(geometry, {aeqd}, {src}, true) AS geometry FROM {_qi(m_out)}"
    )


def metric_execute(op: str, native: Callable[..., None]) -> Callable[..., None]:
    """Enveloppe une op `execute` écrite en unités natives : `unit='meters'` (défaut)
    l'exécute dans un repère aeqd unique (`run_in_local_metric_frame`), `native` telle
    quelle. Le contrat doit porter `needs_runtime_context=True` (réception d'`input_srid`)."""

    def execute(
        conn: Any,
        *,
        input_view: str,
        view_name: str,
        params: dict[str, Any],
        input_srid: int | None = None,
        **_: Any,
    ) -> None:
        if params.get("unit", "meters") == "native":
            native(conn, input_view=input_view, view_name=view_name, params=params)
            return
        run_in_local_metric_frame(
            conn,
            input_view=input_view,
            view_name=view_name,
            srid=require_srid(input_srid, op),
            run=lambda i, o: native(conn, input_view=i, view_name=o, params=params),
        )

    return execute
```

- [ ] **Step 4: Modèles de paramètres**

`core/app/pipelines/ops/schemas.py` : importer `from app.pipelines.units import DistanceUnit` ; dans `TransformRoundCoordinatesParams` (l.445) et `TransformSimplifyParams` (l.698), ajouter après le champ de distance :

```python
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )
```

`core/app/pipelines/analysis.py:109-113` — `SimplifyArgs` : description de `tolerance` → `"Tolérance de simplification (voir unit)."` et ajouter le même champ `unit` que `BufferArgs` (l.77-80), défaut `"meters"`.

- [ ] **Step 5: Compilation**

`core/app/pipelines/compiler.py` — importer `from app.pipelines.units import conservative_native_length, metric_geometry_select, require_srid`.

`_compile_round_coordinates` :

```python
    p = TransformRoundCoordinatesParams.model_validate(params)
    grid = p.gridSize
    if p.unit == "meters":
        # Grille : la contrainte est « au moins aussi fin que demandé » — conversion
        # conservatrice (le plus long degré, 111 694 m), jamais un repère par ligne qui
        # produirait une grille non alignée une fois ramenée au CRS source.
        grid = conservative_native_length(
            p.gridSize, require_srid(input_srid, "transform.roundCoordinates")
        )
    return (
        f"SELECT * EXCLUDE (geometry), ST_ReducePrecision(geometry, {grid!r}) AS geometry "
        f"FROM {_qi(input_view)}"
    )
```

`_compile_simplify` :

```python
    p = TransformSimplifyParams.model_validate(params)
    fn = "ST_SimplifyPreserveTopology" if p.preserveTopology else "ST_Simplify"
    if p.unit == "native":
        return (
            f"SELECT * EXCLUDE (geometry), {fn}(geometry, {p.tolerance}) AS geometry "
            f"FROM {_qi(input_view)}"
        )
    srid = require_srid(input_srid, "transform.simplify")
    return metric_geometry_select(_qi(input_view), srid, f"{fn}(__gs_m, {p.tolerance})")
```

- [ ] **Step 6: Lancer — vert ; puis les suites existantes des op touchées**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py tests/test_pipeline_analysis.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS. Puis repérer les tests existants qui supposent l'ancienne unité : `cd core && grep -rln "transform.simplify\|transform.roundCoordinates\|\"simplify\"" tests/` et lancer **chacun** de ces fichiers avec la même commande. Tout test qui passait une tolérance en degrés reçoit `"unit": "native"` (comportement figé, pas réécrit) — c'est le contrat de rétrocompatibilité D14, à mentionner dans le commit.

- [ ] **Step 7: Falsification**

Dans `metric_geometry_select`, remplacer temporairement `ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true)` par `__gs_g4` (plus de repère métrique). Relancer `test_pipeline_units.py` : FAIL attendu sur `test_simplify_tolerance_is_in_ground_meters_by_default`. Annuler, relancer : PASS.

- [ ] **Step 8: Commit**

```bash
git add core/app/pipelines/units.py core/app/pipelines/ops/schemas.py core/app/pipelines/compiler.py core/app/pipelines/analysis.py core/tests/test_pipeline_units.py
git commit -m "feat(core): unité explicite des distances, simplify et roundCoordinates en mètres (DATA-01)

unit='meters' (défaut) mesure au sol ; unit='native' conserve l'unité du CRS.
Les tests existants qui passaient des degrés reçoivent unit='native'.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter au `git add` les fichiers de tests existants modifiés à l'étape 6, nommément.)

---

### Task 10: Unités (2/4) — `spatialJoin` (dwithin) et `neighborFinder` en mètres

**Constats :** DATA-01 (`spatialJoin.distance`, `neighborFinder.maxDistance` et la colonne `neighbor_distance` en unités du CRS).

**Files:**
- Modify: `core/app/pipelines/ops/quality.py:115-185` (`TransformSpatialJoinParams`, `compile_spatial_join`)
- Modify: `core/app/pipelines/ops/filtering.py:36-44` (`TransformNeighborFinderParams`), `:92-110` (`compile_neighbor_finder`)
- Modify: `core/tests/test_pipeline_units.py`

**Interfaces:**
- Consumes: `with_aeqd`, `degree_window_sql`, `meters_distance_sql`, `require_srid`, `DistanceUnit` (tâche 9) ; `numbered` (tâche 7).
- Produces: `neighbor_distance` exprimée dans l'unité choisie (mètres par défaut).

- [ ] **Step 1: Tests qui échouent**

Ajouter à `core/tests/test_pipeline_units.py` :

```python
from hypothesis import assume, given
from hypothesis import strategies as st

# Sur le 60e parallèle, 900 m vers l'est ≈ 0,0162° ; 1 100 m vers le nord ≈ 0,0099° :
# le plus proche en degrés n'est PAS le plus proche au sol.
P0 = (10.0, 60.0)
P_EAST = GEOD.fwd(10.0, 60.0, 90.0, 900.0)[:2]
P_NORTH = GEOD.fwd(10.0, 60.0, 0.0, 1100.0)[:2]


def _pt(p) -> str:
    return f"POINT({p[0]!r} {p[1]!r})"


def test_neighbor_finder_ranks_by_ground_distance():
    out = _run("transform.neighborFinder", {"count": 1}, [_pt(P0), _pt(P_EAST), _pt(P_NORTH)])
    first = [r for r in out if r[0] == 0][0]
    cols = ["id", "source_index", "neighbor_index", "neighbor_distance", "neighbor_rank", "wkt"]
    row = dict(zip(cols, first, strict=True))
    assert math.isclose(row["neighbor_distance"], 900.0, rel_tol=1e-4)
    native = _run(
        "transform.neighborFinder",
        {"count": 1, "unit": "native"},
        [_pt(P0), _pt(P_EAST), _pt(P_NORTH)],
    )
    nrow = dict(zip(cols, [r for r in native if r[0] == 0][0], strict=True))
    assert nrow["neighbor_distance"] < 0.02  # degrés : le voisin « nord » gagne


def test_spatial_join_dwithin_is_in_ground_meters():
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": 1000.0, "match": "all", "how": "inner"},
        [_pt(P0)],
        join=[("east", _pt(P_EAST)), ("north", _pt(P_NORTH))],
    )
    assert [r[1] for r in out] == ["east"]  # colonnes : id, join_name, wkt


@given(
    st.floats(-60, 60),
    st.floats(-170, 170),
    st.floats(0, 360),
    st.floats(10, 20_000),
    st.floats(10, 20_000),
)
def test_dwithin_meters_agrees_with_geod(lat, lon, az, dist, radius):
    assume(abs(dist - radius) > 1e-3 * radius)
    other = GEOD.fwd(lon, lat, az, dist)[:2]
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": radius, "match": "all", "how": "inner"},
        [_pt((lon, lat))],
        join=[("o", _pt(other))],
    )
    assert bool(out) == (dist <= radius)
```

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL sur les 3 nouveaux tests (distance interprétée en degrés).

- [ ] **Step 3: Modèles**

`TransformSpatialJoinParams` (`ops/quality.py`) et `TransformNeighborFinderParams` (`ops/filtering.py`) : importer `DistanceUnit` et ajouter :

```python
    unit: DistanceUnit = Field(
        "meters",
        description="Unité de `distance`/`maxDistance` et de la distance rapportée : "
        "meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )
```

Docstring de `TransformNeighborFinderParams` : remplacer « (distance en unités du CRS, donc en degrés pour EPSG:4326 — reprojeter avant au besoin) » par « (distance au sol en mètres par défaut, `unit='native'` pour l'unité du CRS) ».

- [ ] **Step 4: `compile_spatial_join` — branche mètres**

Dans la version écrite en tâche 7, remplacer le bloc `pred = {...}[p.predicate]` et la construction de `base` par :

```python
    t_src = numbered(_qi(input_view), _RID)
    o_src = numbered(_qi(join_view), oid)
    t_drop = "geometry"
    pred = {
        "intersects": "ST_Intersects(t.geometry, o.geometry)",
        "within": "ST_Within(t.geometry, o.geometry)",
        "contains": "ST_Contains(t.geometry, o.geometry)",
        "dwithin": f"ST_DWithin(t.geometry, o.geometry, {p.distance})",
    }[p.predicate]
    if p.predicate == "dwithin" and p.unit == "meters":
        # DATA-01 : distance au sol, mesurée dans le repère aeqd de la ligne de gauche ;
        # préfiltre conservateur en degrés pour garder la jointure spatiale indexable.
        srid = require_srid(input_srid, "transform.spatialJoin")
        t_src = with_aeqd(t_src, srid)
        o_src = (
            f"(SELECT *, ST_Transform(geometry, 'EPSG:{srid}', 'EPSG:4326', true) AS __gs_g4 "
            f"FROM {o_src})"
        )
        t_drop = "geometry, __gs_g4, __gs_aeqd"
        pred = (
            f"ST_Intersects({degree_window_sql('t.__gs_g4', p.distance)}, o.__gs_g4) AND "
            f"{meters_distance_sql('t.__gs_g4', 'o.__gs_g4', 't.__gs_aeqd')} <= {p.distance}"
        )
```

et dans `base`, remplacer `t.* EXCLUDE (geometry)` par `t.* EXCLUDE ({t_drop})`, `{numbered(_qi(input_view), _RID)} t` par `{t_src} t`, `{numbered(_qi(join_view), oid)} o` par `{o_src} o`. Imports : `from app.pipelines.units import DistanceUnit, degree_window_sql, meters_distance_sql, require_srid, with_aeqd`.

- [ ] **Step 5: `compile_neighbor_finder` — branche mètres**

Remplacer le corps de `compile_neighbor_finder` par :

```python
    p = TransformNeighborFinderParams.model_validate(params)
    src = numbered(_qi(input_view), _I)
    if p.unit == "native":
        dist = "ST_Distance(a.geometry, c.geometry)"
        near = (
            f"AND ST_DWithin(a.geometry, c.geometry, {float(p.maxDistance)})"
            if p.maxDistance is not None
            else ""
        )
        drop = '"__i"'
    else:
        src = with_aeqd(src, require_srid(input_srid, "transform.neighborFinder"))
        dist = meters_distance_sql("a.__gs_g4", "c.__gs_g4", "a.__gs_aeqd")
        near = (
            f"AND ST_Intersects({degree_window_sql('a.__gs_g4', float(p.maxDistance))}, "
            f"c.__gs_g4) AND {dist} <= {float(p.maxDistance)}"
            if p.maxDistance is not None
            else ""
        )
        drop = '"__i", __gs_g4, __gs_aeqd'
    # ponytail: produit croisé O(n²) borné par la fenêtre quand maxDistance est posé ; index
    # spatial (R-tree) si des entrées de plusieurs dizaines de milliers de lignes l'exigent.
    return (
        f"WITH b AS (SELECT * FROM {src}), "
        f'pairs AS (SELECT a."__i" AS s, c."__i" AS n, {dist} AS d '
        f'FROM b a JOIN b c ON a."__i" <> c."__i" {near}), '
        f"ranked AS (SELECT s, n, d, row_number() OVER (PARTITION BY s ORDER BY d, n) AS r "
        f"FROM pairs) "
        f'SELECT b.* EXCLUDE ({drop}), b."__i" AS source_index, ranked.n AS neighbor_index, '
        f"ranked.d AS neighbor_distance, ranked.r AS neighbor_rank "
        f'FROM b LEFT JOIN ranked ON ranked.s = b."__i" AND ranked.r <= {p.count}'
    )
```

- [ ] **Step 6: Lancer — vert, puis suites existantes**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py tests/test_pipeline_determinism.py tests/test_pipeline_ops_quality.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS. Puis `cd core && grep -rln "spatialJoin\|neighborFinder" tests/` et lancer chacun de ces fichiers ; les cas en degrés reçoivent `"unit": "native"`.

- [ ] **Step 7: Falsification**

Dans la branche mètres de `compile_spatial_join`, remplacer `<= {p.distance}` par `<= {p.distance} * 2`. Relancer : FAIL attendu sur `test_spatial_join_dwithin_is_in_ground_meters` et sur l'oracle hypothesis. Annuler, relancer : PASS.

- [ ] **Step 8: Commit**

```bash
git add core/app/pipelines/ops/quality.py core/app/pipelines/ops/filtering.py core/tests/test_pipeline_units.py
git commit -m "feat(core): spatialJoin dwithin et neighborFinder en mètres au sol (DATA-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter nommément les fichiers de tests existants modifiés à l'étape 6.)

---

### Task 11: Unités (3/4) — `snapToLayer` et `densify` en mètres

**Constats :** DATA-01 (`snapToLayer.tolerance`, `densify.maxSegmentLength`).

**Files:**
- Modify: `core/app/pipelines/ops/schemas.py:713` (`TransformSnapToLayerParams`), `:739-743` (`TransformDensifyParams`)
- Modify: `core/app/pipelines/compiler.py:891-907` (`_compile_snap_to_layer`)
- Modify: `core/app/pipelines/ops/contracts.py:561-568` (contrat `transform.densify`)
- Modify: `core/tests/test_pipeline_units.py`

**Interfaces:**
- Consumes: `metric_geometry_select`, `metric_execute`, `require_srid` (tâche 9) ; `app.pipelines.ops.execute._execute_densify(conn, *, input_view, view_name, params)` (inchangée : devient l'implémentation native).
- Produces: contrat `transform.densify` avec `needs_runtime_context=True`.

- [ ] **Step 1: Tests qui échouent**

Ajouter à `core/tests/test_pipeline_units.py` :

```python
from app.pipelines.ops.contracts import OPERATIONS


def test_snap_tolerance_is_in_ground_meters():
    target = GEOD.fwd(10.0, 60.0, 90.0, 30.0)[:2]
    snapped = _run("transform.snapToLayer", {"tolerance": 50.0}, [_pt(P0)], join=[("r", _pt(target))])
    kept = _run("transform.snapToLayer", {"tolerance": 20.0}, [_pt(P0)], join=[("r", _pt(target))])
    s, k = shapely.from_wkt(snapped[0][-1]), shapely.from_wkt(kept[0][-1])
    assert GEOD.inv(s.x, s.y, *target)[2] < 1e-3
    assert GEOD.inv(k.x, k.y, *P0)[2] < 1e-3


def test_densify_max_segment_length_is_in_ground_meters():
    end = GEOD.fwd(10.0, 60.0, 45.0, 1000.0)[:2]
    c = duck()
    try:
        c.execute(
            f"CREATE TABLE src AS SELECT 1 AS id, "
            f"ST_GeomFromText('LINESTRING(10 60, {end[0]!r} {end[1]!r})') AS geometry"
        )
        OPERATIONS["transform.densify"].execute(
            c,
            input_view="src",
            view_name="out",
            params={"maxSegmentLength": 100.0},
            input_srid=4326,
            secret_resolver=None,
            preview=False,
        )
        wkt = c.execute("SELECT ST_AsText(geometry) FROM out").fetchone()[0]
    finally:
        c.close()
    coords = list(shapely.from_wkt(wkt).coords)
    assert len(coords) >= 11
    for (x0, y0), (x1, y1) in zip(coords, coords[1:], strict=False):
        assert GEOD.inv(x0, y0, x1, y1)[2] <= 100.0 * 1.001
    assert OPERATIONS["transform.densify"].needs_runtime_context
```

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (snap en degrés : tout est accroché ; densify : `TypeError` sur `input_srid` ou segments en degrés).

- [ ] **Step 3: Modèles**

`TransformSnapToLayerParams` et `TransformDensifyParams` : ajouter le champ `unit: DistanceUnit = Field("meters", description=...)` identique à la tâche 9.

- [ ] **Step 4: `_compile_snap_to_layer`**

```python
    p = TransformSnapToLayerParams.model_validate(params)
    assert join_view is not None, "transform.snapToLayer requires join_view"
    # AUD-006 : la référence est réduite à UNE géométrie (union) pour conserver la
    # cardinalité de l'entrée ; référence vide -> NULL -> on garde la géométrie d'origine.
    ref = f"WITH ref AS (SELECT ST_Union_Agg(geometry) AS g FROM {_qi(join_view)}) "
    if p.unit == "native":
        return (
            f"{ref}SELECT t.* EXCLUDE (geometry), "
            f"COALESCE(ST_Snap(t.geometry, ref.g, {p.tolerance}), t.geometry) AS geometry "
            f"FROM {_qi(input_view)} t CROSS JOIN ref"
        )
    srid = require_srid(input_srid, "transform.snapToLayer")
    # ponytail: la référence entière est reprojetée dans le repère de CHAQUE ligne ;
    # découper la référence par emprise si elle compte des centaines de milliers de sommets.
    joined = f"(SELECT t.*, ref.g AS __gs_ref FROM {_qi(input_view)} t CROSS JOIN ref)"
    metric = (
        f"COALESCE(ST_Snap(__gs_m, ST_Transform(__gs_ref, 'EPSG:{srid}', __gs_aeqd, true), "
        f"{p.tolerance}), __gs_m)"
    )
    return ref + metric_geometry_select(joined, srid, metric, drop=("__gs_ref",))
```

- [ ] **Step 5: Contrat `densify`**

`core/app/pipelines/ops/contracts.py:561-568` :

```python
    "transform.densify": OperationContract(
        op="transform.densify",
        kind="transform",
        params_schema=TransformDensifyParams,
        engine="shapely",
        engine_license="BSD-3-Clause (Shapely)",
        execute=metric_execute("transform.densify", _execute._execute_densify),
        needs_runtime_context=True,
    ),
```

avec `from app.pipelines.units import metric_execute` en tête. `_execute_densify` reste inchangée (elle travaille dans l'unité de la vue qu'on lui passe ; en mètres, c'est la vue projetée).

- [ ] **Step 6: Lancer — vert, puis suites existantes**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS. Puis `cd core && grep -rln "snapToLayer\|transform.densify" tests/` et lancer chacun de ces fichiers ; cas en degrés → `"unit": "native"`.

- [ ] **Step 7: Falsification**

Dans `metric_execute`, inverser le test (`!= "native"`). Relancer : FAIL attendu sur `test_densify_max_segment_length_is_in_ground_meters`. Annuler, relancer : PASS.

- [ ] **Step 8: Commit**

```bash
git add core/app/pipelines/ops/schemas.py core/app/pipelines/compiler.py core/app/pipelines/ops/contracts.py core/tests/test_pipeline_units.py
git commit -m "feat(core): snapToLayer et densify en mètres au sol (DATA-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Unités (4/4) — `cleanAreaGapsOverlaps`, `amalgamateAreas`, `chop` en mètres

**Constats :** DATA-01 (op trouvées en plus de la liste du rapport : `cleanAreaGapsOverlaps.maxGapArea`/`gapTolerance`, `amalgamateAreas.distance`/`fillHolesBelowArea`, `chop.maxLength` — longueurs et **surfaces** en unités du CRS).

**Files:**
- Modify: `core/app/pipelines/ops/geom2.py:305-314` (`TransformCleanAreaGapsOverlapsParams`), `:415-422` (`TransformAmalgamateAreasParams`), `:528-540` (`TransformChopParams`), `:1027-1045` (liste des contrats)
- Modify: `core/tests/test_pipeline_units.py`

**Interfaces:**
- Consumes: `metric_execute`, `DistanceUnit` (tâche 9).
- Produces: les 3 contrats avec `needs_runtime_context=True` ; `maxGapArea`/`fillHolesBelowArea` en **m²** quand `unit="meters"`.

- [ ] **Step 1: Tests qui échouent**

Ajouter à `core/tests/test_pipeline_units.py` :

```python
from pyproj import Transformer

_TO_LL = Transformer.from_crs(
    "+proj=aeqd +lat_0=60 +lon_0=10 +datum=WGS84 +units=m", 4326, always_xy=True
)


def _square_ll(x0: float, size: float) -> str:
    ring = [(x0, 0), (x0 + size, 0), (x0 + size, size), (x0, size), (x0, 0)]
    ll = [_TO_LL.transform(x, y) for x, y in ring]
    return "POLYGON((" + ", ".join(f"{x!r} {y!r}" for x, y in ll) + "))"


def _execute(op: str, params: dict, wkts: list[str], srid: int | None = 4326) -> list[str]:
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        c.executemany("INSERT INTO src VALUES (?, ST_GeomFromText(?))", list(enumerate(wkts)))
        OPERATIONS[op].execute(
            c,
            input_view="src",
            view_name="out",
            params=params,
            input_srid=srid,
            secret_resolver=None,
            preview=False,
        )
        return [r[0] for r in c.execute("SELECT ST_AsText(geometry) FROM out").fetchall()]
    finally:
        c.close()


def test_amalgamate_distance_is_in_ground_meters():
    squares = [_square_ll(0, 500), _square_ll(600, 500)]  # 100 m d'écart au sol
    assert len(_execute("transform.amalgamateAreas", {"distance": 150.0}, squares)) == 1
    assert len(_execute("transform.amalgamateAreas", {"distance": 50.0}, squares)) == 2


def test_chop_max_length_is_in_ground_meters():
    end = GEOD.fwd(10.0, 60.0, 30.0, 1000.0)[:2]
    line = f"LINESTRING(10 60, {end[0]!r} {end[1]!r})"
    pieces = _execute("transform.chop", {"maxLength": 100.0}, [line])
    assert len(pieces) == 10
    for wkt in pieces:
        assert GEOD.geometry_length(shapely.from_wkt(wkt)) <= 100.0 * 1.005


@pytest.mark.parametrize(
    ("op", "params"),
    [
        ("transform.cleanAreaGapsOverlaps", {"maxGapArea": 10.0}),
        ("transform.amalgamateAreas", {"distance": 10.0}),
        ("transform.chop", {"maxLength": 10.0}),
    ],
)
def test_geom2_metric_ops_need_a_srid_and_runtime_context(op, params):
    assert OPERATIONS[op].needs_runtime_context
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        _execute(op, params, [_square_ll(0, 100)], srid=None)
    # native : comportement antérieur, sans SRID requis.
    assert _execute(op, {**params, "unit": "native"}, [_square_ll(0, 100)], srid=None)
```

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`extra_forbidden` sur `unit` — modèles `_Strict` — et `TypeError` sur `input_srid`).

- [ ] **Step 3: Modèles `_Strict`**

Dans les trois classes, après le dernier champ de distance/surface, ajouter :

```python
    unit: DistanceUnit = Field(
        "meters",
        description="meters = mètres et m² au sol (défaut, repère azimutal local unique) ; "
        "native = unités du CRS d'entrée.",
    )
```

et mettre à jour chaque docstring (« … `maxGapArea` en m² par défaut (`unit`) »). Import : `from app.pipelines.units import DistanceUnit, metric_execute`.

- [ ] **Step 4: Contrats**

Dans la compréhension `CONTRACTS += [...]` (l.1027) :

```python
_METRIC = {"transform.cleanAreaGapsOverlaps", "transform.amalgamateAreas", "transform.chop"}

CONTRACTS += [
    OperationContract(
        op=op,
        kind="transform",
        params_schema=schema,
        execute=metric_execute(op, fn) if op in _METRIC else fn,
        needs_runtime_context=op in _METRIC,
        **_SHAPELY,
    )
    for op, schema, fn in [
        # … liste inchangée …
    ]
]
```

Si `transform.chop` n'est **pas** dans cette liste (hypothèse H9 des Écarts), appliquer le même `execute=metric_execute(...)`, `needs_runtime_context=True` à son contrat propre.

- [ ] **Step 5: Lancer — vert, puis suites existantes**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_units.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS. Puis `cd core && grep -rln "cleanAreaGapsOverlaps\|amalgamateAreas\|transform.chop" tests/` et lancer chacun ; cas en unités natives → `"unit": "native"`.

- [ ] **Step 6: Falsification**

Retirer `needs_runtime_context=op in _METRIC,` : relancer, FAIL attendu (`test_geom2_metric_ops_need_a_srid_and_runtime_context`). Annuler, relancer : PASS.

- [ ] **Step 7: Commit**

```bash
git add core/app/pipelines/ops/geom2.py core/tests/test_pipeline_units.py
git commit -m "feat(core): couverture, fusion et découpe de géométries en mètres (DATA-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Unités — migration 0200 (rétrocompatibilité D14), registre « aucune distance sans unité », documentation

**Constats :** DATA-01 (rétrocompatibilité des pipelines stockés, D14 ≥ v0.2.0).

**Décision tranchée (D14) :** `meters` est le défaut **pour tout nouveau nœud** (REST, MCP, canevas, widget Analyse) ; les nœuds **déjà stockés** sont figés en `unit: "native"` par la migration 0200 — leur résultat ne change pas d'un octet.
Justification : (1) un défaut `native` perpétuerait le piège (une tolérance « 10 » en EPSG:4326 = 10 degrés ≈ 1 100 km) pour tous les nouveaux utilisateurs, et le produit vise l'utilisateur no-code qui pense en mètres ; (2) changer silencieusement le sens d'un pipeline planifié qui tourne en production serait une rupture invisible — la migration l'interdit ; (3) `transform.buffer` (AUD-005) a déjà posé `meters` par défaut : on aligne.
Alternatives rejetées : défaut `native` (piège maintenu) ; conversion des valeurs stockées en mètres (impossible exactement : le facteur dépend de la latitude de chaque ligne).
Le `downgrade` retire la clé `unit` des nœuds concernés : un nœud créé en `meters` après l'upgrade redevient natif — **perte assumée et documentée** (rupture listée au `CHANGELOG`).

**Files:**
- Create: `core/alembic/versions/0200_pipeline_distance_units.py`
- Create: `core/tests/test_v03a_migrations.py`
- Modify: `core/tests/test_pipeline_units.py` (test de registre)
- Modify: `docs/guides/pipelines.md` (section « Unités des distances »)
- Modify: `CHANGELOG.md` (`## [Unreleased]`, sous-section `### Changed` / note de rupture)

**Interfaces:**
- Consumes: tables `configs(id, tenant_id, kind, item_id, current_version)`, `config_revisions(id, tenant_id, config_id, version, data)` ; nœuds à `data["pipeline"]["nodes"][i]` (`op`, `params`).
- Produces: révision Alembic `"0200"`.

- [ ] **Step 1: Vérifier la tête Alembic**

Run: `cd core && uv run alembic heads`
Expected: une seule tête. Noter son identifiant (aujourd'hui `0180`) : c'est le `down_revision` de 0200. Deux têtes = autre couloir en cours de fusion : STOP, revenir au contrôleur.

- [ ] **Step 2: Écrire le test de migration qui échoue**

`core/tests/test_v03a_migrations.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Migration 0200 (v0.3-A, D14) rejouée pour de vrai sur une base NON vide, dans les deux
sens (piège n°8). Base jetable, jamais le schéma partagé."""

import json

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_l8_migrations import _cfg, migrate, throwaway_url  # noqa: F401

pytestmark = pytest.mark.postgis

PIPELINE = {
    "pipeline": {
        "nodes": [
            {"id": "r", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "c"}},
            {"id": "s", "kind": "transform", "op": "transform.simplify", "params": {"tolerance": 0.01}},
            {
                "id": "j",
                "kind": "transform",
                "op": "transform.spatialJoin",
                "params": {"predicate": "dwithin", "distance": 0.1},
            },
            {
                "id": "b",
                "kind": "transform",
                "op": "transform.buffer",
                "params": {"distance": 5, "unit": "meters"},
            },
            {"id": "k", "kind": "transform", "op": "transform.chop", "params": {"maxVertices": 50}},
        ],
        "edges": [],
    }
}


def _seed(conn) -> None:
    conn.execute(sa.text("INSERT INTO tenants (id, name) VALUES ('t1', 't1') ON CONFLICT DO NOTHING"))
    conn.execute(
        sa.text(
            "INSERT INTO configs (id, tenant_id, kind, item_id, current_version) "
            "VALUES ('cfg1', 't1', 'pipeline', NULL, 2), ('cfg2', 't1', 'app', NULL, 1)"
        )
    )
    for rid, cid, version, data in [
        ("r1", "cfg1", 1, PIPELINE),
        ("r2", "cfg1", 2, PIPELINE),
        ("r3", "cfg2", 1, {"widgets": [{"op": "transform.simplify", "params": {}}]}),
    ]:
        conn.execute(
            sa.text(
                "INSERT INTO config_revisions (id, tenant_id, config_id, version, data) "
                "VALUES (:i, 't1', :c, :v, :d)"
            ).bindparams(sa.bindparam("d", type_=sa.JSON)),
            {"i": rid, "c": cid, "v": version, "d": data},
        )


def _nodes(conn, rid: str) -> dict:
    data = conn.execute(sa.text("SELECT data FROM config_revisions WHERE id = :i"), {"i": rid}).scalar_one()
    doc = data if isinstance(data, dict) else json.loads(data)
    return {n["id"]: n["params"] for n in doc["pipeline"]["nodes"]} if "pipeline" in doc else doc


def test_0200_pins_native_on_stored_pipelines_and_downgrade_restores(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, "0200-1")  # tête précédente, quelle qu'elle soit
    with engine.begin() as conn:
        _seed(conn)
    command.upgrade(cfg, "0200")
    with engine.connect() as conn:
        for rid in ("r1", "r2"):
            n = _nodes(conn, rid)
            assert n["s"]["unit"] == "native"
            assert n["j"]["unit"] == "native"
            assert n["k"]["unit"] == "native"
            assert n["b"] == {"distance": 5, "unit": "meters"}  # buffer : intouché
            assert "unit" not in n["r"]
        assert _nodes(conn, "r3") == {"widgets": [{"op": "transform.simplify", "params": {}}]}
    command.downgrade(cfg, "0200-1")
    with engine.connect() as conn:
        n = _nodes(conn, "r1")
        assert "unit" not in n["s"] and "unit" not in n["j"] and "unit" not in n["k"]
        assert n["b"] == {"distance": 5, "unit": "meters"}
```

> Les colonnes NOT NULL sans défaut de `tenants`/`configs`/`config_revisions` peuvent dépasser celles listées (`created_at`, `owner_id`…) : si l'INSERT échoue en `NotNullViolation`, utiliser le helper `_insert(conn, table, **vals)` de `tests/test_l8_migrations.py` (il complète les colonnes NOT NULL) au lieu des INSERT littéraux — c'est son rôle.

- [ ] **Step 3: Lancer — échec attendu**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_v03a_migrations.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`Can't locate revision identified by '0200'`).

- [ ] **Step 4: Écrire la migration**

`core/alembic/versions/0200_pipeline_distance_units.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""v0.3-A (DATA-01, D14) : fige unit='native' sur les nœuds de pipeline déjà stockés.

Depuis cette révision, toute distance d'op vaut `meters` par défaut. Les pipelines
enregistrés avant gardent leur sens (unités du CRS) : la clé `unit: "native"` est posée
sur chaque nœud concerné, dans TOUTES les révisions (un rollback de config doit rester
fidèle). Downgrade : la clé est retirée — un nœud créé en `meters` après l'upgrade
redevient natif (perte assumée, cf. CHANGELOG).

Revision ID: 0200
Revises: 0180
"""

import json

import sqlalchemy as sa

from alembic import op

revision = "0200"
down_revision = "0180"  # = `uv run alembic heads` au moment de l'écriture (étape 1)
branch_labels = None
depends_on = None

DISTANCE_OPS = frozenset(
    {
        "transform.simplify",
        "transform.roundCoordinates",
        "transform.snapToLayer",
        "transform.densify",
        "transform.spatialJoin",
        "transform.neighborFinder",
        "transform.cleanAreaGapsOverlaps",
        "transform.amalgamateAreas",
        "transform.chop",
    }
)


def _rewrite(change) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT r.id, r.data FROM config_revisions r "
            "JOIN configs c ON c.id = r.config_id WHERE c.kind = 'pipeline'"
        )
    ).all()
    update = sa.text("UPDATE config_revisions SET data = :d WHERE id = :i").bindparams(
        sa.bindparam("d", type_=sa.JSON)
    )
    for rid, data in rows:
        doc = data if isinstance(data, dict) else json.loads(data)
        nodes = (doc.get("pipeline") or {}).get("nodes") or []
        touched = False
        for node in nodes:
            if node.get("op") in DISTANCE_OPS and isinstance(node.get("params"), dict):
                touched |= change(node["params"])
        if touched:
            bind.execute(update, {"d": doc, "i": rid})


def _pin(params: dict) -> bool:
    if "unit" in params:
        return False
    params["unit"] = "native"
    return True


def _unpin(params: dict) -> bool:
    return params.pop("unit", None) is not None


def upgrade() -> None:
    _rewrite(_pin)


def downgrade() -> None:
    _rewrite(_unpin)
```

- [ ] **Step 5: Test de registre « aucune distance sans unité »**

Ajouter à `core/tests/test_pipeline_units.py` :

```python
import re

# Champs de distance/surface exemptés, avec la raison (revue à chaque nouvelle op).
EXEMPT = {
    ("reader.wcs", "width"): "pixels",
    ("reader.wcs", "height"): "pixels",
    ("reader.wms", "width"): "pixels",
    ("reader.wms", "height"): "pixels",
    ("transform.planarityFilter", "tolerance"): "écart RMS en Z (unité verticale), pas une distance au sol",
    ("transform.rasterGeoreference", "cellWidth"): "géoréférencement raster : unités du CRS cible par définition",
    ("transform.rasterGeoreference", "cellHeight"): "géoréférencement raster : unités du CRS cible par définition",
    ("transform.translateGeometry", "dx"): "translation : un « mètre » n'a pas de sens constant en degrés",
    ("transform.translateGeometry", "dy"): "translation : un « mètre » n'a pas de sens constant en degrés",
}
_DIST = re.compile(r"(distance|tolerance|length|gridsize|area|radius|width|height|dx|dy)$", re.I)


def test_every_distance_parameter_has_an_explicit_unit():
    missing = [
        (op, field)
        for op, contract in sorted(OPERATIONS.items())
        if contract.params_schema is not None
        for field in contract.params_schema.model_fields
        if _DIST.search(field)
        and (op, field) not in EXEMPT
        and "unit" not in contract.params_schema.model_fields
    ]
    assert missing == []


def test_unit_defaults_to_meters_everywhere():
    for op, contract in OPERATIONS.items():
        schema = contract.params_schema
        if schema is not None and "unit" in schema.model_fields:
            assert schema.model_fields["unit"].default == "meters", op
```

- [ ] **Step 6: Documentation et CHANGELOG**

`docs/guides/pipelines.md` — ajouter une section :

```markdown
## Unités des distances

Toute distance d'une opération (tampon, simplification, accrochage, jointure à distance,
plus proches voisins, densification, découpe, fusion, nettoyage de couverture, arrondi)
porte un paramètre `unit` :

- `meters` (**défaut**) : mètres — et m² pour les surfaces — **au sol**, quel que soit le
  CRS des données. Le calcul se fait dans une projection azimutale équidistante locale.
- `native` : unités du CRS d'entrée (degrés pour EPSG:4326, mètres pour Lambert-93).

`meters` exige un SRID connu (sinon : déclarer le SRID avec `transform.setSrid`).
Les pipelines enregistrés avant la v0.3 ont été figés en `native` par la migration 0200 :
leur résultat ne change pas. `roundCoordinates` convertit la grille de façon conservatrice
(grille au moins aussi fine que demandée).
```

`CHANGELOG.md`, sous `## [Unreleased]` (créer `### Changed` s'il n'existe pas) :

```markdown
- **Breaking (pipelines):** every distance parameter of a pipeline operation now has an explicit
  `unit` (`meters` by default = ground meters/m², `native` = CRS units): `simplify`,
  `roundCoordinates`, `snapToLayer`, `densify`, `spatialJoin` (dwithin), `neighborFinder`,
  `cleanAreaGapsOverlaps`, `amalgamateAreas`, `chop`, and the Analysis widget `simplify` tool.
  Stored pipelines are pinned to `unit: "native"` by migration 0200 (unchanged results);
  new nodes default to meters. Downgrading 0200 drops the `unit` key (meter nodes become native).
```

- [ ] **Step 7: Lancer — vert**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_v03a_migrations.py tests/test_pipeline_units.py tests/test_migrations_model_parity.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS (et `test_v03a_migrations` **passed**, pas skipped). `test_migrations_model_parity.py` : comparateur modèle↔Alembic (nom à confirmer par `ls core/tests | grep -i -E "parity|alembic|model.*migr"`).

- [ ] **Step 8: Falsification**

Dans `_pin`, remplacer `"native"` par `"meters"`. Relancer `test_v03a_migrations.py` : FAIL attendu. Annuler. Puis retirer temporairement le champ `unit` de `TransformSimplifyParams` : `test_every_distance_parameter_has_an_explicit_unit` doit échouer en nommant `("transform.simplify", "tolerance")`. Annuler, relancer : PASS.

- [ ] **Step 9: Commit**

```bash
git add core/alembic/versions/0200_pipeline_distance_units.py core/tests/test_v03a_migrations.py core/tests/test_pipeline_units.py docs/guides/pipelines.md CHANGELOG.md
git commit -m "feat(core): migration 0200 fige unit=native sur les pipelines stockés (DATA-01, D14)

Défaut meters pour tout nouveau nœud ; garde-fou de registre : aucune
distance d'op sans unité explicite.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Indicateur — valeur exacte côté serveur quand la page est un échantillon (AUD-002 décision B)

**Constats :** DATA-06, UX-04, AUD-002 (décision B : bascule exacte serveur, sinon `SampleBadge`). Défaut réel trouvé à la lecture : `resolveFlatValue` (`shell/src/builder/widgets/indicator.tsx:169-197`) renvoie `data.total` (un **comptage**) pour tout agrégat autre que `sum` — un indicateur `avg`/`min`/`max` sur une source `features` affiche le **nombre de lignes**.

**Files:**
- Create: `shell/src/builder/widgets/exactAggregate.ts`
- Create: `shell/src/builder/widgets/exactAggregate.test.ts`
- Modify: `shell/src/builder/widgets/indicator.tsx:169-197` (`resolveFlatValue`), `:340-410` (`Component`)
- Modify: `shell/src/builder/widgets/indicator.test.tsx` (3 tests ajoutés)

**Interfaces:**
- Consumes: `isSampled(data)` (`./SampleBadge`), `client.queryDataSource(source: DataSource): Promise<DataRecord[]>` ; agrégat serveur mono-mesure → ligne `{ group: "Total", value }` (`core/app/analytics/aggregate.py`, libellé `"value"`).
- Produces (`exactAggregate.ts`) :
  - `EXACT_AGGS: ReadonlySet<string>` = sum, avg, min, max
  - `exactStatisticsSource(source: DataSource | undefined, agg: string, field: string): DataSource | null`
  - `pageAggregate(records: DataRecord[], agg: string, field: string): number | null`

- [ ] **Step 1: Tests qui échouent**

`shell/src/builder/widgets/exactAggregate.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { exactStatisticsSource, pageAggregate } from "./exactAggregate";
import type { DataSource } from "../../api/types";

const features: DataSource = {
  id: "s",
  type: "features",
  service: "core",
  layer: "parcs",
  query: { commune: "Lyon", bbox: "4,45,5,46", limit: 100, sortby: "-nom" },
};

test("exactStatisticsSource builds a statistics source with the same filters, without paging", () => {
  expect(exactStatisticsSource(features, "avg", "surface")).toEqual({
    id: "s#exact",
    type: "statistics",
    service: "core",
    layer: "parcs",
    query: { commune: "Lyon", bbox: "4,45,5,46", agg: "avg", field: "surface" },
  });
});

test("exactStatisticsSource refuses what the aggregate cannot translate", () => {
  expect(exactStatisticsSource(features, "count", "")).toBeNull();
  expect(exactStatisticsSource(features, "avg", "")).toBeNull();
  expect(
    exactStatisticsSource({ ...features, query: { filter: "a > 1" } }, "avg", "surface"),
  ).toBeNull();
  expect(exactStatisticsSource({ ...features, type: "static" }, "avg", "surface")).toBeNull();
  expect(exactStatisticsSource(undefined, "avg", "surface")).toBeNull();
});

test("pageAggregate computes sum/avg/min/max on the page, ignoring non-numeric values", () => {
  const rows = [
    { id: 1, properties: { v: 4 } },
    { id: 2, properties: { v: "10" } },
    { id: 3, properties: { v: null } },
    { id: 4, properties: { v: "n/a" } },
  ];
  expect(pageAggregate(rows, "sum", "v")).toBe(14);
  expect(pageAggregate(rows, "avg", "v")).toBe(7);
  expect(pageAggregate(rows, "min", "v")).toBe(4);
  expect(pageAggregate(rows, "max", "v")).toBe(10);
  expect(pageAggregate([], "avg", "v")).toBeNull();
});
```

Ajouter à `shell/src/builder/widgets/indicator.test.tsx` :

```tsx
test("avg sur une source features complète : moyenne de la page, jamais le nombre de lignes", () => {
  renderIndicator(
    { dataSourceId: "d", label: "Moyenne", agg: "avg", field: "pop" },
    {
      data: state({
        total: 2,
        records: [
          { id: 1, properties: { pop: 10 } },
          { id: 2, properties: { pop: 30 } },
        ],
        resolvedSource: { id: "d", type: "features", service: "core", layer: "c", query: {} },
      }),
    },
  );
  expect(screen.getByText("20")).toBeInTheDocument();
});

test("page échantillonnée : l'indicateur bascule sur l'agrégat exact du serveur, sans badge", async () => {
  const queryDataSource = vi.fn().mockResolvedValue([
    { id: "Total", properties: { group: "Total", value: 123.5 } },
  ]);
  renderIndicator(
    { dataSourceId: "d", label: "Moyenne", agg: "avg", field: "pop" },
    {
      data: state({
        total: 5000,
        records: [{ id: 1, properties: { pop: 10 } }],
        resolvedSource: {
          id: "d",
          type: "features",
          service: "core",
          layer: "c",
          query: { commune: "Lyon" },
        },
      }),
    },
    { queryDataSource },
  );
  expect(await screen.findByText("123,5")).toBeInTheDocument();
  expect(queryDataSource).toHaveBeenCalledWith(
    expect.objectContaining({
      type: "statistics",
      layer: "c",
      query: { commune: "Lyon", agg: "avg", field: "pop" },
    }),
  );
  expect(screen.queryByText(/Échantillon/)).not.toBeInTheDocument();
});

test("page échantillonnée non traduisible (filtre CQL) : valeur de la page + badge d'échantillon", () => {
  renderIndicator(
    { dataSourceId: "d", label: "Moyenne", agg: "avg", field: "pop" },
    {
      data: state({
        total: 5000,
        records: [{ id: 1, properties: { pop: 10 } }],
        resolvedSource: {
          id: "d",
          type: "features",
          service: "core",
          layer: "c",
          query: { filter: "pop > 1" },
        },
      }),
    },
  );
  expect(screen.getByText("10")).toBeInTheDocument();
  expect(screen.getByText(/Échantillon : 1 sur 5/)).toBeInTheDocument();
});
```

(format fr-FR : `formatNumber(123.5)` affiche `123,5` — vérifier contre `lib/format` si l'assertion échoue sur un espace insécable ; `5 000` s'affiche avec une espace fine, d'où la regex partielle.)

- [ ] **Step 2: Lancer — échec attendu**

Run: `cd shell && npx vitest run src/builder/widgets/exactAggregate.test.ts`
Expected: FAIL (module absent).
Run: `cd shell && npx vitest run src/builder/widgets/indicator.test.tsx`
Expected: FAIL sur les 3 nouveaux tests (le premier affiche `2`).

- [ ] **Step 3: `exactAggregate.ts`**

```ts
// SPDX-License-Identifier: Apache-2.0
import type { DataRecord, DataSource } from "../../api/types";

// AUD-002 (décision B) / DATA-06 : agrégats qu'une source `features` peut demander au
// cœur pour obtenir la valeur EXACTE sur toutes les lignes filtrées, au lieu de la page.
export const EXACT_AGGS: ReadonlySet<string> = new Set(["sum", "avg", "min", "max"]);

// Clés OGC que POST /aggregate ne sait pas traduire : leur présence interdit la bascule
// (le résultat exact ne porterait pas le même filtre que la page).
const UNTRANSLATABLE = new Set(["filter", "filter-lang", "filter-crs", "datetime", "crs", "bbox-crs"]);
// Pagination/tri : sans effet sur un agrégat, retirés.
const PAGING = new Set(["limit", "offset", "sortby", "cursor"]);

export function exactStatisticsSource(
  source: DataSource | undefined,
  agg: string,
  field: string,
): DataSource | null {
  if (!source || source.type !== "features" || !EXACT_AGGS.has(agg) || !field) return null;
  const entries = Object.entries(source.query ?? {});
  if (entries.some(([k]) => UNTRANSLATABLE.has(k))) return null;
  const filters = Object.fromEntries(entries.filter(([k]) => !PAGING.has(k)));
  return { ...source, id: `${source.id}#exact`, type: "statistics", query: { ...filters, agg, field } };
}

export function pageAggregate(records: DataRecord[], agg: string, field: string): number | null {
  const values = records
    .map((r) => r.properties[field])
    .filter((v) => v !== null && v !== undefined && v !== "")
    .map(Number)
    .filter((n) => Number.isFinite(n));
  if (values.length === 0) return agg === "sum" ? 0 : null;
  if (agg === "sum") return values.reduce((a, b) => a + b, 0);
  if (agg === "avg") return values.reduce((a, b) => a + b, 0) / values.length;
  if (agg === "min") return Math.min(...values);
  if (agg === "max") return Math.max(...values);
  return null;
}
```

> `pageAggregate([], "avg")` → `null` (test), `sum` d'une page vide → `0` (comportement antérieur conservé).

- [ ] **Step 4: `indicator.tsx`**

Imports : `import { exactStatisticsSource, pageAggregate } from "./exactAggregate";` et `import { isSampled } from "./SampleBadge";` (à côté de `SampleBadge`).

`resolveFlatValue` — remplacer les deux dernières instructions (`if (agg === "sum") …` et `return data.total ?? data.records.length;`) par :

```ts
  // count : numberMatched du cœur est exact (filtres compris) ; la page ne l'est pas.
  if (agg === "count") return data.total ?? data.records.length;
  // DATA-06 : sum/avg/min/max d'une page — exacts seulement si la page est complète ;
  // sinon le Component bascule sur l'agrégat serveur (exactStatisticsSource).
  return pageAggregate(data.records, agg, field);
```

Dans `Component`, juste après l'appel à `useKpiComparison(...)` (avant tout `return`, règle des Hooks) :

```tsx
      const client = useItemClient();
      const exactSource =
        data && !data.loading && isSampled(data)
          ? exactStatisticsSource(data.resolvedSource, agg, field)
          : null;
      const exactQuery = useQuery({
        queryKey: ["indicator-exact", exactSource?.id, exactSource?.query],
        queryFn: () => client.queryDataSource(exactSource as DataSource),
        enabled: Boolean(exactSource),
      });
      const exact = Boolean(exactSource) && !exactQuery.isError;
```

Remplacer `if (!data || data.loading || comparison.loading) return <LoadingState />;` par :

```tsx
      if (!data || data.loading || comparison.loading || (exact && exactQuery.isLoading))
        return <LoadingState />;
```

Remplacer `const flatValue = resolveFlatValue(data, agg, field);` par :

```tsx
      const flatValue = exact
        ? parseAggregateValue(exactQuery.data?.[0]?.properties.value)
        : resolveFlatValue(data, agg, field);
```

Remplacer `{agg !== "count" && <SampleBadge data={data} />}` par :

```tsx
          {agg !== "count" && !exact && <SampleBadge data={data} />}
```

- [ ] **Step 5: Lancer — vert**

Run: `cd shell && npx vitest run src/builder/widgets/exactAggregate.test.ts`
Run: `cd shell && npx vitest run src/builder/widgets/indicator.test.tsx`
Expected: PASS (les tests existants inchangés compris : `sum` sur page complète, statistics, comparaison).

- [ ] **Step 6: Falsification**

Dans `indicator.tsx`, remettre `return data.total ?? data.records.length;` à la place de `return pageAggregate(...)`. Relancer `indicator.test.tsx` : FAIL attendu sur « avg sur une source features complète ». Annuler, relancer : PASS.

- [ ] **Step 7: Commit**

```bash
git add shell/src/builder/widgets/exactAggregate.ts shell/src/builder/widgets/exactAggregate.test.ts shell/src/builder/widgets/indicator.tsx shell/src/builder/widgets/indicator.test.tsx
git commit -m "fix(shell): indicateur exact côté serveur quand la page est un échantillon (AUD-002 B)

avg/min/max sur une source features affichaient le nombre de lignes.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: Tableau paginé et trié côté serveur, total exact ; `bbox` transmis à `/items`

**Constats :** SHELL-05, DATA-06, AUD-002 (B). Défaut annexe trouvé à la lecture : `buildFeaturesUrl` (`shell/src/api/domains/datasets.ts:108-112`) passe par `_queryParams`, qui saute `STAT_KEYS` — or `STAT_KEYS` contient `bbox` : **l'emprise posée par `derivePatch` n'atteint jamais `/items`** (tableau, liste, indicateur `features` ignorent le filtre d'emprise/cross-filter spatial `bbox`).

**Files:**
- Modify: `shell/src/api/base.ts:518-545` (`fetchGeoJsonPage`)
- Modify: `shell/src/api/types.ts:1127-1129` (`queryDataSourcePage?`)
- Modify: `shell/src/api/domains/datasets.ts:108-112` (`buildFeaturesUrl`), `:152-155` (type de retour de `queryPage`)
- Modify: `shell/src/api/itemClient.test.ts` (2 tests ajoutés après l.1624)
- Modify: `shell/src/builder/widgets/data.tsx:285-405` (`Component` du tableau)
- Modify: `shell/src/builder/widgets/data.test.tsx` (2 tests)
- Modify: `shell/src/i18n/domains/widgets.ts` (après l.157), `shell/src/i18n/en/widgets.ts` (après l.147)
- Create: `shell/e2e/table-server-pagination.spec.ts`

**Interfaces:**
- Consumes: route cœur `GET /v1/collections/{id}/items?limit=&offset=&sortby=±champ` (`numberMatched` exact jusqu'à 100 000, `numberMatchedLowerBound: true` au-delà — `core/app/features/routes.py:541`) ; `DataSourceState.collectionId`, `resolvedSource` (`builder/DataContext.tsx`).
- Produces:
  - `queryDataSourcePage?(source) => Promise<{ records; total; lake?; totalIsLowerBound?: boolean }>`
  - `serverPageSource(source: DataSource, o: { page: number; pageSize: number; sortCol: string | null; sortDir: "asc" | "desc" }): DataSource` (exporté par `data.tsx`)
  - clés i18n `widgetData.serverTotal`, `widgetData.serverTotalLowerBound`

- [ ] **Step 1: Vérifier que l'omission de `bbox` n'est pas voulue**

Run: `git log -S'"bbox",' --oneline -- shell/src/api/domains/datasets.ts`
Lire le commit qui a ajouté `bbox` à `STAT_KEYS` : s'il dit explicitement que les sources `features` ne doivent pas recevoir l'emprise, **sauter les étapes `bbox`** (2a/4a) et le consigner dans « Écarts ». Sinon, poursuivre.

- [ ] **Step 2: Tests client qui échouent**

Ajouter à `shell/src/api/itemClient.test.ts` (après le test REV-279a) :

```ts
test("queryDataSourcePage flags a capped total as a lower bound (numberMatchedLowerBound)", async () => {
  server.use(
    http.get("https://core.test/v1/collections/gros/items", () =>
      HttpResponse.json({
        numberMatched: 100000,
        numberMatchedLowerBound: true,
        features: [{ id: 1, properties: { nom: "A" } }],
      }),
    ),
  );
  const page = await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: {},
  });
  expect(page.total).toBe(100000);
  expect(page.totalIsLowerBound).toBe(true);
});

test("a features source forwards its bbox (extent / spatial cross-filter) to /items", async () => {
  let seen = "";
  server.use(
    http.get("https://core.test/v1/collections/gros/items", ({ request }) => {
      seen = new URL(request.url).searchParams.get("bbox") ?? "";
      return HttpResponse.json({ numberMatched: 0, features: [] });
    }),
  );
  await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: { bbox: "4,45,5,46", limit: 10, offset: 20, sortby: "-nom" },
  });
  expect(seen).toBe("4,45,5,46");
});
```

Run: `cd shell && npx vitest run src/api/itemClient.test.ts`
Expected: FAIL sur les 2 nouveaux tests.

- [ ] **Step 3: Client**

`shell/src/api/base.ts`, `fetchGeoJsonPage` : type de retour `Promise<{ records: DataRecord[]; total: number | null; totalIsLowerBound: boolean }>` ; ajouter `numberMatchedLowerBound?: boolean;` au type de `data` ; dernière ligne :

```ts
    return {
      records,
      total: typeof data.numberMatched === "number" ? data.numberMatched : null,
      totalIsLowerBound: data.numberMatchedLowerBound === true,
    };
```

`shell/src/api/types.ts:1127-1129` :

```ts
  queryDataSourcePage?(source: DataSource): Promise<{
    records: DataRecord[];
    total: number | null;
    lake?: LakeFreshness;
    // SHELL-05 : `total` est un plancher (comptage plafonné côté cœur à 100 000).
    totalIsLowerBound?: boolean;
  }>;
```

`shell/src/api/domains/datasets.ts` — type de retour de `queryPage` (l.152-155) : ajouter `totalIsLowerBound?: boolean` ; `buildFeaturesUrl` :

```ts
function buildFeaturesUrl(coreUrl: string, source: DataSource): string {
  const base = `${coreUrl}/collections/${source.layer}/items`;
  const params = new URLSearchParams(_queryParams(source.query));
  // DATA-06 : `bbox` (emprise, cross-filter spatial) est dans STAT_KEYS pour l'agrégat
  // (corps JSON) — il doit AUSSI filtrer /items, sinon la page ignore l'emprise.
  const bbox = parseBboxQueryValue(source.query.bbox);
  if (bbox) params.set("bbox", bbox.join(","));
  const qs = params.toString();
  return qs ? `${base}?${qs}` : base;
}
```

Run: `cd shell && npx vitest run src/api/itemClient.test.ts`
Expected: PASS (tous, existants compris).

- [ ] **Step 4: Tests du tableau qui échouent**

Ajouter à `shell/src/builder/widgets/data.test.tsx` :

```tsx
import { serverPageSource } from "./data";

test("serverPageSource adds limit/offset/sortby to the source query", () => {
  const src: DataSource = { id: "s", type: "features", service: "core", layer: "c", query: { a: "1" } };
  expect(serverPageSource(src, { page: 2, pageSize: 10, sortCol: "nom", sortDir: "desc" }).query).toEqual({
    a: "1",
    limit: 10,
    offset: 20,
    sortby: "-nom",
  });
  expect(serverPageSource(src, { page: 0, pageSize: 5, sortCol: null, sortDir: "asc" }).query).toEqual({
    a: "1",
    limit: 5,
    offset: 0,
  });
});

test("a sampled collection-backed table pages and sorts on the server with the exact total", async () => {
  const page = (offset: number) => ({
    records: Array.from({ length: 10 }, (_, i) => ({
      id: offset + i + 1,
      properties: { nom: `Parc ${offset + i + 1}` },
    })),
    total: 250,
  });
  const queryDataSourcePage = vi.fn(async (s: DataSource) => page(Number(s.query.offset)));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Table = getWidget("table")!.Component;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider
        client={
          {
            queryDataSourcePage,
            getCollectionSchema: vi.fn().mockResolvedValue({ fields: [] }),
          } as unknown as ItemClient
        }
      >
        <Table
          props={{ dataSourceId: "d", pageSize: 10 }}
          ctx={
            {
              mode: "runtime",
              data: state({
                total: 250,
                collectionId: "c",
                records: page(0).records,
                resolvedSource: { id: "d", type: "features", service: "core", layer: "c", query: {} },
              }),
            } as WidgetContext
          }
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Page 1 / 25")).toBeInTheDocument();
  expect(screen.getByText("250 lignes au total")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Suivant" }));
  expect(await screen.findByText("Parc 11")).toBeInTheDocument();
  expect(queryDataSourcePage).toHaveBeenLastCalledWith(
    expect.objectContaining({ query: expect.objectContaining({ limit: 10, offset: 10 }) }),
  );
  await userEvent.click(screen.getByRole("button", { name: /nom/ }));
  await waitFor(() =>
    expect(queryDataSourcePage).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: expect.objectContaining({ offset: 0, sortby: "+nom" }) }),
    ),
  );
});
```

(libellés : `widgetData.next` = « Suivant », à confirmer dans `i18n/domains/widgets.ts` ; le bouton de tri d'en-tête de `DataTable` porte le nom de la colonne.)

Run: `cd shell && npx vitest run src/builder/widgets/data.test.tsx`
Expected: FAIL (`serverPageSource` absent ; tableau paginé côté client « Page 1 / 1 »).

- [ ] **Step 5: i18n**

`shell/src/i18n/domains/widgets.ts`, après `"widgetData.pageOf"` :

```ts
  "widgetData.serverTotal": "{count} lignes au total",
  "widgetData.serverTotalLowerBound": "Au moins {count} lignes",
```

`shell/src/i18n/en/widgets.ts`, après `"widgetData.pageOf"` :

```ts
  "widgetData.serverTotal": "{count} rows in total",
  "widgetData.serverTotalLowerBound": "At least {count} rows",
```

- [ ] **Step 6: `data.tsx` — mode serveur**

Imports : `import { keepPreviousData, useQuery } from "@tanstack/react-query";`, `import { useItemClient } from "../../api/ItemClientProvider";`, `import type { DataSource } from "../../api/types";` (fusionner avec l'import de types existant), `import { formatNumber } from "../../lib/format";`.

Au niveau module :

```tsx
// SHELL-05 / AUD-002 (B) : une page de 100 lignes triée côté client ne trie que la page.
// Dès que la source est un échantillon d'une collection du cœur, le tableau demande au
// cœur la page voulue, triée sur toute la collection, avec le total exact.
export function serverPageSource(
  source: DataSource,
  o: { page: number; pageSize: number; sortCol: string | null; sortDir: "asc" | "desc" },
): DataSource {
  const query: Record<string, unknown> = {
    ...source.query,
    limit: o.pageSize,
    offset: o.page * o.pageSize,
  };
  delete query.sortby;
  if (o.sortCol) query.sortby = `${o.sortDir === "desc" ? "-" : "+"}${o.sortCol}`;
  return { ...source, query };
}
```

Dans `Component`, après `const data = ctx.data;` et le `useCollectionSchema(...)` existant (toujours avant les `return` anticipés) :

```tsx
      const client = useItemClient();
      const pageSize = Number(props.pageSize) || 10;
      const resolved = data?.resolvedSource;
      const serverMode = Boolean(
        resolved?.type === "features" &&
          data?.collectionId &&
          client.queryDataSourcePage &&
          data.total != null &&
          data.total > data.records.length,
      );
      const serverPage = useQuery({
        queryKey: ["table-page", resolved?.id, resolved?.query, page, pageSize, sortCol, sortDir],
        queryFn: () =>
          client.queryDataSourcePage!(
            serverPageSource(resolved as DataSource, { page, pageSize, sortCol, sortDir }),
          ),
        enabled: serverMode,
        placeholderData: keepPreviousData,
      });
```

Supprimer la ligne `const pageSize = Number(props.pageSize) || 10;` existante (déplacée ci-dessus). Remplacer le bloc `const sorted = …` jusqu'à `const shown = …` par :

```tsx
      let shown: DataRecord[];
      let pageCount: number;
      let current: number;
      if (serverMode) {
        const total = serverPage.data?.total ?? data.total ?? 0;
        pageCount = Math.max(1, Math.ceil(total / pageSize));
        current = Math.min(page, pageCount - 1);
        shown = serverPage.data?.records ?? [];
      } else {
        const sorted = [...data.records];
        if (sortCol) {
          const dir = sortDir === "asc" ? 1 : -1;
          sorted.sort((a, b) => {
            const av = a.properties[sortCol];
            const bv = b.properties[sortCol];
            if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
            return String(av ?? "").localeCompare(String(bv ?? "")) * dir;
          });
        }
        pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
        current = Math.min(page, pageCount - 1);
        shown = sorted.slice(current * pageSize, current * pageSize + pageSize);
      }
      const serverTotal = serverPage.data?.total ?? data.total ?? 0;
      const lowerBound = Boolean(serverPage.data?.totalIsLowerBound);
```

Remplacer le bloc `{data.total != null && data.total > data.records.length && (…truncated…)}` par :

```tsx
          {serverMode ? (
            <p role="status" className="pt-1 text-xs text-[var(--gs-color-muted)]">
              {t(lowerBound ? "widgetData.serverTotalLowerBound" : "widgetData.serverTotal", {
                count: formatNumber(serverTotal, 0),
              })}
            </p>
          ) : (
            data.total != null &&
            data.total > data.records.length && (
              <p role="status" className="pt-1 text-xs text-[var(--gs-color-muted)]">
                {t("widgetData.truncated", { count: data.records.length, total: data.total })}
              </p>
            )
          )}
```

(`formatNumber(250, 0)` doit rendre `250` — si sa signature diffère, `grep -n "export function formatNumber" shell/src/lib/format.ts` et adapter ; si le total est passé brut ailleurs (`widgetData.truncated`), passer `serverTotal` brut pour rester cohérent avec l'assertion du test.)

- [ ] **Step 7: Lancer — vert**

Run: `cd shell && npx vitest run src/builder/widgets/data.test.tsx`
Expected: PASS (tests existants du tableau client compris).

- [ ] **Step 8: E2E**

`shell/e2e/table-server-pagination.spec.ts` :

```ts
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";

// SHELL-05 / AUD-002 (B) : le tableau d'une collection volumineuse pagine et trie sur le
// serveur — le cœur ne renvoie qu'une page (10 lignes) d'un total de 250.
test("table on a large collection pages and sorts server-side with the exact total", async ({
  page,
}) => {
  await mockCore(page);
  const requests: URL[] = [];
  await page.route("**/collections/parcs/items*", (route) => {
    const url = new URL(route.request().url());
    requests.push(url);
    const offset = Number(url.searchParams.get("offset") ?? 0);
    const desc = (url.searchParams.get("sortby") ?? "").startsWith("-");
    const ids = Array.from({ length: 250 }, (_, i) => i + 1);
    if (desc) ids.reverse();
    return route.fulfill({
      json: {
        type: "FeatureCollection",
        numberMatched: 250,
        features: ids.slice(offset, offset + 10).map((i) => ({
          type: "Feature",
          id: i,
          properties: { nom: `Parc ${String(i).padStart(3, "0")}` },
          geometry: null,
        })),
      },
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  await page.getByRole("dialog", { name: "Nouvel élément" }).getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill("App tableau");
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);
  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page.getByLabel(/Collection de la source/).fill("parcs");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await page.goto("/apps/9");
  await expect(page.getByText("250 lignes au total")).toBeVisible();
  await expect(page.getByText("Page 1 / 25")).toBeVisible();
  await page.getByRole("button", { name: "Suivant" }).click();
  await expect(page.getByText("Parc 011")).toBeVisible();
  await page.getByRole("button", { name: /nom/ }).click(); // tri ascendant, page 1
  await page.getByRole("button", { name: /nom/ }).click(); // tri descendant
  await expect(page.getByText("Parc 250")).toBeVisible();
  expect(requests.some((u) => u.searchParams.get("sortby") === "-nom")).toBe(true);
});
```

Run: `cd shell && npx playwright test e2e/table-server-pagination.spec.ts --project=chromium`
Expected: PASS. Si le bouton de palette ne s'appelle pas « Table » (hypothèse H10), `grep -n "label:" shell/src/builder/widgets/data.tsx` et utiliser le libellé i18n réel du widget `table`.

- [ ] **Step 9: Falsification**

Dans `data.tsx`, forcer `const serverMode = false;`. Relancer `data.test.tsx` : FAIL attendu (« Page 1 / 1 »). Annuler. Retirer la ligne `params.set("bbox", …)` de `buildFeaturesUrl` : FAIL attendu sur le test `bbox` de `itemClient.test.ts`. Annuler, relancer les deux : PASS.

- [ ] **Step 10: Commit**

```bash
git add shell/src/api/base.ts shell/src/api/types.ts shell/src/api/domains/datasets.ts shell/src/api/itemClient.test.ts shell/src/builder/widgets/data.tsx shell/src/builder/widgets/data.test.tsx shell/src/i18n/domains/widgets.ts shell/src/i18n/en/widgets.ts shell/e2e/table-server-pagination.spec.ts
git commit -m "feat(shell): tableau paginé et trié côté serveur avec total exact (SHELL-05, AUD-002 B)

Corrige aussi l'emprise (bbox) qui n'était jamais transmise à /items par
une source features.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16: Mesure du débit CDC v2 — script rejouable (lot transactionnel, slot dédié)

**Constats :** DATA-04, REV-368 (mesure exigée **avant** correction). Le script existant (`core/scripts/measure_cdc_consumer_throughput.py`) ne mesure que des INSERT individuels et **supprime le slot de production** (`SLOT_NAME`) — dangereux sur une base partagée.

**Files:**
- Modify: `core/app/cdc/consumer.py:258-280` (`_start_replication_with_retry`), `:282-331` (`stream_changes`) — paramètre `slot_name`
- Modify: `core/scripts/measure_cdc_consumer_throughput.py`
- Modify: `core/tests/test_cdc_consumer.py` (1 test)
- Create: `docs/revue/2026-12-06-mesure-debit-cdc-v2.md`

**Interfaces:**
- Consumes: `consumer.SLOT_NAME`, `decode_wal2json_message`, `OUTPUT_PLUGIN`.
- Produces:
  - `_start_replication_with_retry(raw_dsn: str, slot_name: str = SLOT_NAME)`
  - `stream_changes(raw_dsn, *, on_message, is_flush_due, do_flush, should_stop=…, poll_timeout_s=1.0, slot_name: str = SLOT_NAME)` (les paramètres `has_pending`/`clock` arrivent en tâche 17)
  - script : `uv run python scripts/measure_cdc_consumer_throughput.py [N] [--mode individual|bulk] [--slot NAME]`, slot par défaut `geostudio_cdc_measure_slot`.

- [ ] **Step 1: Test qui échoue**

Ajouter à `core/tests/test_cdc_consumer.py` :

```python
class _ReplCur:
    def __init__(self, messages=()):
        self.started = None
        self.wal_end = 1000
        self.feedback = []
        self.messages = list(messages)

    def start_replication(self, slot_name, options):
        self.started = slot_name

    def read_message(self):
        return self.messages.pop(0) if self.messages else None

    def send_feedback(self, flush_lsn, reply, force):
        self.feedback.append(flush_lsn)

    def close(self):
        pass


def _stop_after(n):
    calls = {"n": 0}

    def should_stop():
        calls["n"] += 1
        return calls["n"] > n

    return should_stop


def test_stream_changes_uses_the_requested_slot(monkeypatch):
    cur = _ReplCur()
    monkeypatch.setattr(consumer, "_connect", lambda dsn: (_FakeConn(), cur))
    monkeypatch.setattr(consumer.select, "select", lambda *a: ([], [], []))
    consumer.stream_changes(
        "dsn",
        on_message=lambda p, lsn: None,
        is_flush_due=lambda: False,
        do_flush=lambda: None,
        should_stop=_stop_after(1),
        slot_name="geostudio_cdc_measure_slot",
    )
    assert cur.started == "geostudio_cdc_measure_slot"
```

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_cdc_consumer.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`unexpected keyword argument 'slot_name'`).

- [ ] **Step 2: Paramètre `slot_name`**

`_start_replication_with_retry(raw_dsn: str, slot_name: str = SLOT_NAME)` : remplacer `slot_name=SLOT_NAME` par `slot_name=slot_name` dans `cur.start_replication(...)`. `stream_changes(..., poll_timeout_s: float = 1.0, slot_name: str = SLOT_NAME)` : appeler `_start_replication_with_retry(raw_dsn, slot_name)`. Docstring : « `slot_name` : slot de production par défaut ; un slot dédié pour les mesures (scripts/measure_cdc_consumer_throughput.py) ».

Run: même commande. Expected: PASS.

- [ ] **Step 3: Script v2**

Remplacer `core/scripts/measure_cdc_consumer_throughput.py` par :

```python
# SPDX-License-Identifier: Apache-2.0
"""Mesure rejouable (REV-368, DATA-04) du débit réel de stream_changes().

Deux modes :
- `individual` : N INSERT, un commit chacun (N écritures OGC API Features séparées) ;
- `bulk`       : N INSERT dans UNE transaction (import, writer.collection, sync).

Utilise un slot DÉDIÉ (`--slot`, défaut `geostudio_cdc_measure_slot`) : ne touche jamais
au slot de production. Exige `wal_level=logical` et wal2json sur la base visée.

Usage :
    cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data \\
        uv run python scripts/measure_cdc_consumer_throughput.py 2000 --mode bulk
"""

import argparse
import os
import sys
import time

import psycopg2
import psycopg2.extras
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cdc.consumer import (  # noqa: E402
    OUTPUT_PLUGIN,
    decode_wal2json_message,
    stream_changes,
)

TABLE = "t_cdc_throughput_measure"
PUB = "throughput_measure_pub"


def _raw_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def _slot(raw_dsn: str, name: str, *, create: bool) -> None:
    conn = psycopg2.connect(raw_dsn, connection_factory=psycopg2.extras.LogicalReplicationConnection)
    cur = conn.cursor()
    try:
        try:
            cur.drop_replication_slot(name)
        except psycopg2.Error:
            pass
        if create:
            cur.create_replication_slot(name, output_plugin=OUTPUT_PLUGIN)
    finally:
        cur.close()
        conn.close()


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=2000)
    ap.add_argument("--mode", choices=["individual", "bulk"], default="bulk")
    ap.add_argument("--slot", default="geostudio_cdc_measure_slot")
    args = ap.parse_args(argv)
    if args.slot == "geostudio_cdc_slot":
        sys.exit("refus : le slot de production ne sert jamais à une mesure")
    url = os.environ["CORE_TEST_DATABASE_URL"]
    raw_dsn = _raw_dsn(url)
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(f"DROP PUBLICATION IF EXISTS {PUB}"))
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
        conn.execute(text(f"CREATE TABLE {TABLE} (id serial PRIMARY KEY, v text)"))
        conn.execute(text(f"CREATE PUBLICATION {PUB} FOR TABLE {TABLE}"))
    _slot(raw_dsn, args.slot, create=True)
    try:
        t0 = time.monotonic()
        with engine.connect() as conn:
            if args.mode == "bulk":
                with conn.begin():
                    for i in range(args.n):
                        conn.execute(text(f"INSERT INTO {TABLE} (v) VALUES (:v)"), {"v": f"row-{i}"})
            else:
                for i in range(args.n):
                    with conn.begin():
                        conn.execute(text(f"INSERT INTO {TABLE} (v) VALUES (:v)"), {"v": f"row-{i}"})
        write_s = time.monotonic() - t0
        seen: set[str] = set()

        def on_message(payload, lsn):
            for d in decode_wal2json_message(payload, lsn=lsn, collection_meta={TABLE: ("id", None)}):
                seen.add(d.row.columns.get("v"))

        t1 = time.monotonic()
        stream_changes(
            raw_dsn,
            on_message=on_message,
            is_flush_due=lambda: False,
            do_flush=lambda: None,
            should_stop=lambda: len(seen) >= args.n or time.monotonic() - t1 > 600,
            poll_timeout_s=0.2,
            slot_name=args.slot,
        )
        consume_s = time.monotonic() - t1
    finally:
        _slot(raw_dsn, args.slot, create=False)
        with engine.begin() as conn:
            conn.execute(text(f"DROP PUBLICATION IF EXISTS {PUB}"))
            conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
    assert seen == {f"row-{i}" for i in range(args.n)}, f"perte : {len(seen)}/{args.n}"
    print("=== REPORT ===")
    print(f"mode                : {args.mode}")
    print(f"N messages          : {args.n}")
    print(f"Temps écriture      : {write_s:.3f}s")
    print(f"Temps consommation  : {consume_s:.3f}s")
    print(f"Débit mesuré        : {args.n / consume_s:.1f} messages/s")
    print("Aucune perte, aucun doublon de contenu : OK")


if __name__ == "__main__":
    main(sys.argv[1:])
```

- [ ] **Step 4: Mesure de référence (avant correction)**

Prérequis (hypothèse H11) : `psql postgresql://gis:gis@localhost:5433/gs_v1_data -c "SHOW wal_level"` → `logical`. Sinon : STOP, la mesure ne peut pas être faite sur cette base ; revenir au contrôleur (ne pas modifier la config d'une base partagée).

Run (deux fois chaque mode, retenir la médiane) :
`cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run python scripts/measure_cdc_consumer_throughput.py 2000 --mode bulk`
`cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run python scripts/measure_cdc_consumer_throughput.py 300 --mode individual`
Expected: `Aucune perte … OK`. Ordre de grandeur attendu (doc antérieure : 65–210 msg/s en individuel) : le mode bulk doit plafonner vers ~20 msg/s (≈ 2 messages par settle de 100 ms) — c'est le goulot à prouver.

- [ ] **Step 5: Rapport de mesure**

Créer `docs/revue/2026-12-06-mesure-debit-cdc-v2.md` avec : la commande exacte, la machine (`nproc`, `free -g`), la version PostgreSQL (`SELECT version()`), et **les blocs `=== REPORT ===` copiés tels quels** pour chaque run, sous un titre « Avant correction (commit <sha court>) ». Ajouter une section vide « Après correction » remplie en tâche 17. Pas de chiffre arrondi ni réécrit à la main.

- [ ] **Step 6: Falsification**

Dans le script, remplacer temporairement `slot_name=args.slot` par rien (retour au slot de production par défaut) : lancer `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_cdc_consumer.py -q --basetemp=$SCRATCH/pt-v03a` reste vert (le test vise `stream_changes`, pas le script) — la falsification utile est sur le test : retirer `slot_name=slot_name` dans `_start_replication_with_retry` → FAIL attendu. Annuler, relancer : PASS.

- [ ] **Step 7: Commit**

```bash
git add core/app/cdc/consumer.py core/scripts/measure_cdc_consumer_throughput.py core/tests/test_cdc_consumer.py docs/revue/2026-12-06-mesure-debit-cdc-v2.md
git commit -m "test(core): mesure CDC v2 rejouable, lot transactionnel et slot dédié (REV-368)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17: CDC — drain borné (un settle par lot) et acquittement à vide

**Constats :** DATA-04 (`stream_changes` traite **au plus 2 messages par itération** avec un `select` de 100 ms entre les deux : ~20 msg/s sur un import) ; DATA-03 (sans changement de table suivie, `confirmed_flush_lsn` n'avance jamais : le retard en octets mesuré par `lake_lag_bytes` croît sans fin sur une instance calme — et l'attente « lac à jour » de la tâche 20 ne pourrait jamais aboutir).

**Files:**
- Modify: `core/app/cdc/consumer.py:120-130` (constantes), `:282-331` (`stream_changes`)
- Modify: `core/app/cdc/buffer.py:46-78` (`CdcBufferManager.has_pending`)
- Modify: `core/app/cdc/main.py:289-295` (appel de `stream_changes`)
- Modify: `core/tests/test_cdc_consumer.py`, `core/tests/test_cdc_buffer.py`
- Modify: `docs/revue/2026-12-06-mesure-debit-cdc-v2.md` (section « Après correction »)
- Modify: `docs/revue/2026-09-04-backlog.md` (entrée REV-368, l.~3938)

**Interfaces:**
- Consumes: `_ReplCur`, `_stop_after`, `_FakeConn` (tâche 16, `test_cdc_consumer.py`).
- Produces:
  - `consumer._DRAIN_MAX = 500`, `consumer._IDLE_ACK_S = 1.0`
  - `stream_changes(..., slot_name=SLOT_NAME, has_pending: Callable[[], bool] = lambda: True, clock: Callable[[], float] = time.monotonic)` — `has_pending` par défaut `True` = aucun acquittement à vide (comportement antérieur pour les appelants qui ne le passent pas)
  - `CdcBufferManager.has_pending() -> bool`

- [ ] **Step 1: Tests qui échouent**

Ajouter à `core/tests/test_cdc_consumer.py` :

```python
class _Msg:
    def __init__(self, i):
        self.payload = f"m{i}"


def _settles(monkeypatch):
    calls = []
    monkeypatch.setattr(consumer.select, "select", lambda r, w, x, t: calls.append(t) or ([], [], []))
    return calls


def test_a_burst_is_drained_with_one_settle_per_batch(monkeypatch):
    cur = _ReplCur([_Msg(i) for i in range(1000)])
    monkeypatch.setattr(consumer, "_connect", lambda dsn: (_FakeConn(), cur))
    calls = _settles(monkeypatch)
    seen = []
    consumer.stream_changes(
        "dsn",
        on_message=lambda p, lsn: seen.append((p, lsn)),
        is_flush_due=lambda: False,
        do_flush=lambda: None,
        should_stop=_stop_after(1),
    )
    assert len(seen) == 1000  # 2 × _DRAIN_MAX dans UNE itération
    assert calls.count(consumer._SETTLE_S) == 1
    assert {lsn for _, lsn in seen} == {1000}  # LSN lue une fois, après le settle


def test_idle_stream_acknowledges_the_wal_end_when_nothing_is_pending(monkeypatch):
    cur = _ReplCur()
    cur.wal_end = 4242
    monkeypatch.setattr(consumer, "_connect", lambda dsn: (_FakeConn(), cur))
    _settles(monkeypatch)
    ticks = iter([0.0, 0.5, 1.2, 1.3])
    consumer.stream_changes(
        "dsn",
        on_message=lambda p, lsn: None,
        is_flush_due=lambda: False,
        do_flush=lambda: None,
        should_stop=_stop_after(4),
        has_pending=lambda: False,
        clock=lambda: next(ticks),
    )
    assert cur.feedback == [4242, 4242]  # t=0 et t=1.2 ; t=0.5 et t=1.3 limités à 1/s


def test_no_idle_ack_while_rows_wait_in_the_buffer(monkeypatch):
    cur = _ReplCur()
    monkeypatch.setattr(consumer, "_connect", lambda dsn: (_FakeConn(), cur))
    _settles(monkeypatch)
    consumer.stream_changes(
        "dsn",
        on_message=lambda p, lsn: None,
        is_flush_due=lambda: False,
        do_flush=lambda: None,
        should_stop=_stop_after(3),
        has_pending=lambda: True,
    )
    assert cur.feedback == []
```

Ajouter à `core/tests/test_cdc_buffer.py` (adapter le constructeur de `ChangeRow` à celui déjà utilisé dans ce fichier — `grep -n "ChangeRow(" core/tests/test_cdc_buffer.py`) :

```python
def test_has_pending_reflects_buffered_rows():
    mgr = CdcBufferManager()
    assert mgr.has_pending() is False
    mgr.add("t", _row(lsn=10))
    assert mgr.has_pending() is True
    mgr.drain("t", flush_ts=1.0)
    assert mgr.has_pending() is False
```

(`_row(lsn=…)` : helper de ce fichier ; s'il n'existe pas, construire le `ChangeRow` comme les tests voisins.)

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_cdc_consumer.py tests/test_cdc_buffer.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (2 messages par itération ; `has_pending`/`clock` inconnus).

- [ ] **Step 2: `CdcBufferManager.has_pending`**

```python
    def has_pending(self) -> bool:
        """Vrai tant qu'une ligne reçue n'a pas été écrite dans le lac (acquittement à
        vide interdit : confirmed_flush_lsn ne doit jamais dépasser une ligne non écrite)."""
        return any(buf.rows for buf in self._buffers.values())
```

- [ ] **Step 3: `stream_changes`**

Constantes, après `_SETTLE_S = 0.1` :

```python
# DATA-04 : messages lus par passe de drain. Un lot entier partage UNE LSN (cur.wal_end lu
# après UN settle) — même règle que l'ancienne paire msg/extra, étendue au lot.
_DRAIN_MAX = 500
# DATA-03 : cadence maximale de l'acquittement à vide (flux sans ligne en attente).
_IDLE_ACK_S = 1.0
```

Remplacer la signature et la boucle de `stream_changes` par :

```python
def _drain(cur, limit: int) -> list:
    out = []
    while len(out) < limit:
        msg = cur.read_message()
        if not msg:
            break
        out.append(msg)
    return out


def stream_changes(
    raw_dsn: str,
    *,
    on_message,
    is_flush_due,
    do_flush,
    should_stop=lambda: False,
    poll_timeout_s: float = 1.0,
    slot_name: str = SLOT_NAME,
    has_pending=lambda: True,
    clock=time.monotonic,
) -> None:
    """(docstring existante conservée, complétée :)

    DATA-04 : les messages disponibles sont lus par lots (`_DRAIN_MAX`), avec UN settle
    par lot et non par message — le plafond de ~20 msg/s d'un import disparaît. Tous les
    messages d'un lot reçoivent la même LSN (`cur.wal_end` lue après le settle).

    DATA-03 : quand plus aucune ligne n'attend dans le tampon (`has_pending()` faux), tout
    le WAL lu jusqu'à `cur.wal_end` est traité : on l'acquitte (au plus une fois par
    `_IDLE_ACK_S`), sinon `confirmed_flush_lsn` reste figé sur une instance sans écriture
    de table suivie et le retard mesuré (`lake_lag_bytes`) croît sans fin."""
    conn, cur = _start_replication_with_retry(raw_dsn, slot_name)
    last_idle_ack = float("-inf")
    try:
        while not should_stop():
            batch = _drain(cur, _DRAIN_MAX)
            if batch:
                select.select([conn], [], [], _SETTLE_S)
                batch += _drain(cur, _DRAIN_MAX)
                lsn = cur.wal_end
                for msg in batch:
                    on_message(msg.payload, lsn)
            if is_flush_due():
                ack_lsn = do_flush()
                if ack_lsn is not None:
                    cur.send_feedback(flush_lsn=ack_lsn, reply=True, force=True)
            elif not has_pending():
                now = clock()
                if now - last_idle_ack >= _IDLE_ACK_S:
                    cur.send_feedback(flush_lsn=cur.wal_end, reply=True, force=True)
                    last_idle_ack = now
            if not batch:
                select.select([conn], [], [], poll_timeout_s)
    finally:
        cur.close()
        conn.close()
```

Mettre à jour la docstring de module (paragraphe « settle ») : « un settle par **lot** de messages (≤ 2 × `_DRAIN_MAX`), plus par message ».

- [ ] **Step 4: Câblage `main.py`**

`core/app/cdc/main.py:289` :

```python
    consumer.stream_changes(
        raw_dsn,
        on_message=_on_message,
        is_flush_due=lambda: bool(buffer.tables_due_for_flush()),
        do_flush=_do_flush,
        should_stop=shutdown.should_stop,
        has_pending=buffer.has_pending,
    )
```

- [ ] **Step 5: Lancer — vert, y compris le test PostGIS réel du consommateur**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_cdc_consumer.py tests/test_cdc_buffer.py tests/test_cdc_main.py tests/test_cdc_consumer_postgis.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS ; `test_cdc_consumer_postgis.py` **passed** (pas skipped — sinon `wal_level` n'est pas `logical`, cf. H11) : c'est lui qui prouve l'absence de perte sur un vrai flux.

- [ ] **Step 6: Falsification**

Remettre `_DRAIN_MAX = 1` : FAIL attendu sur `test_a_burst_is_drained_with_one_settle_per_batch`. Remplacer `elif not has_pending():` par `elif False:` : FAIL attendu sur l'acquittement à vide. Annuler, relancer : PASS.

- [ ] **Step 7: Re-mesure et clôture REV-368**

Rejouer exactement les commandes de l'étape 4 de la tâche 16 ; coller les blocs `=== REPORT ===` dans la section « Après correction » du rapport, avec le gain (rapport des médianes). Dans `docs/revue/2026-09-04-backlog.md`, entrée REV-368 : statut `fermé` + une ligne de preuve (rapport, commit). Si le gain bulk est < ×5, **ne pas fermer** : laisser `partiellement fermé` avec les chiffres et revenir au contrôleur.

- [ ] **Step 8: Commit**

```bash
git add core/app/cdc/consumer.py core/app/cdc/buffer.py core/app/cdc/main.py core/tests/test_cdc_consumer.py core/tests/test_cdc_buffer.py docs/revue/2026-12-06-mesure-debit-cdc-v2.md docs/revue/2026-09-04-backlog.md
git commit -m "fix(core): drain CDC par lots et acquittement à vide (DATA-03, DATA-04, REV-368)

Un settle par lot au lieu d'un par message ; confirmed_flush_lsn avance
quand rien n'attend dans le tampon.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18: Fraîcheur — `asOf` et retard du lac sur SQL Lab et le profil

**Constats :** DATA-03 (seul `POST /aggregate` dit de quand datent ses chiffres ; SQL Lab et `GET /profile` lisent le même lac sans le dire — `profile` a `asOf` mais pas `lagBytes`, SQL Lab n'a rien).

**Files:**
- Modify: `core/app/analytics/sql_sandbox.py:231-276` (`run_analyst_sql`, kwarg `as_of_out`)
- Modify: `core/app/analytics/profile.py:78-88` (`CollectionProfileResponse.lagBytes`)
- Modify: `core/app/features/routes.py:86` (près de `SqlQueryBody` : `SqlQueryResponse`), `:570-618` (aggregate), `:620-657` (profile), `:860-940` (analytics_sql)
- Modify: `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts` (régénérés)
- Modify: `shell/src/api/types.ts:1266-1268` (`runAnalyticsSql`)
- Modify: `shell/src/pages/SqlLabPage.tsx:86` (`SqlResult`), `:364-368` (avis)
- Modify: `shell/src/i18n/domains/automation.ts` (après l.76), `shell/src/i18n/en/automation.ts` (après l.68)
- Modify: `core/tests/test_analytics_sql_routes.py`, `shell/src/pages/SqlLabPage.test.tsx`

**Interfaces:**
- Consumes: `lake_as_of(conn, base_uri, tenant_id, collection_id) -> str | None` (`app/analytics/aggregate.py:815`), `lake_lag_bytes(session) -> int | None` (`app/analytics/lake_lag.py`).
- Produces:
  - `run_analyst_sql(..., as_of_out: dict[str, str | None] | None = None)` — rempli **avant** `_lock_down` (après, l'accès fichier est coupé)
  - `SqlQueryResponse { columns: list[str]; rows: list[list[Any]]; truncated: bool; asOf: dict[str, str | None]; lagBytes: int | None }`
  - `CollectionProfileResponse.lagBytes: int | None`
  - helper de route `_instance_lag(session, user) -> int | None` (retard slot-global réservé à `settings.instance.manage`)
  - shell : `runAnalyticsSql(sql) => Promise<{ columns; rows; truncated; asOf?: Record<string, string | null>; lagBytes?: number | null }>`

- [ ] **Step 1: Tests cœur qui échouent**

Ajouter à `core/tests/test_analytics_sql_routes.py` :

```python
def test_sql_lab_says_when_each_queried_collection_dates_from(env_with_analyst):
    app, client, analyst, _tmp, _tid, col, _Session = env_with_analyst
    _as(app, analyst)
    resp = client.post("/v1/analytics/sql", json={"sql": f"SELECT count(*) FROM {col['id']}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["asOf"] == {col["id"]: "1970-01-01T00:00:01+00:00"}  # _ts = 1.0 dans la fixture
    assert body["lagBytes"] is None  # analyste : retard slot-global non exposé


def test_sql_lab_without_collection_has_an_empty_as_of(env):
    app, client, admin, _r, _tmp, _tid, _Session = env
    _as(app, admin)
    body = client.post("/v1/analytics/sql", json={"sql": "SELECT 1"}).json()
    assert body["asOf"] == {}
```

Ajouter au fichier de tests du profil (`ls core/tests | grep -i profile` ; ex. `test_analytics_profile_routes.py`) un test analogue : la réponse contient la clé `lagBytes` (valeur `None` pour un non-exploitant). Si le fichier construit son application comme `test_analytics_sql_routes.py`, réutiliser sa fixture ; sinon ajouter le test à `test_analytics_sql_routes.py` en appelant `GET /v1/collections/{col['id']}/profile` avec la fixture `env_with_analyst`.

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_analytics_sql_routes.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`KeyError: 'asOf'`).

- [ ] **Step 2: `run_analyst_sql`**

`core/app/analytics/sql_sandbox.py` : import `from app.analytics.aggregate import _EXCLUDED_PROPERTIES, _dedup_cte, _has_any_file, lake_as_of` ; signature + boucle :

```python
def run_analyst_sql(
    conn: duckdb.DuckDBPyConnection,
    *,
    sql: str,
    allowed: dict[str, TableInfo],
    base_uri: str,
    tenant_id: str,
    masked_fields_by_collection: dict[str, frozenset[str]] | None = None,
    as_of_out: dict[str, str | None] | None = None,
) -> tuple[list[str], list[list[object]], bool]:
```

et dans la boucle de matérialisation, juste après l'appel à `_materialize(...)` :

```python
            if as_of_out is not None:
                # DATA-03 : fraîcheur lue tant que l'accès fichier est ouvert (avant _lock_down).
                as_of_out[name] = lake_as_of(conn, base_uri, tenant_id, name)
```

Docstring : ajouter « `as_of_out` (facultatif) reçoit, par collection lue, l'horodatage du dernier flush CDC présent dans le lac (None = pas encore répliquée) ».

- [ ] **Step 3: Routes**

`core/app/features/routes.py`, après `class SqlQueryBody` :

```python
class SqlQueryResponse(BaseModel):
    """DATA-03 : `asOf` = par collection lue, dernier flush CDC présent dans le lac (None :
    pas encore répliquée) ; `lagBytes` = retard slot-global en octets de WAL, exposé aux
    seuls exploitants (settings.instance.manage)."""

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    asOf: dict[str, str | None] = {}
    lagBytes: int | None = None


def _instance_lag(session: Session, user) -> int | None:
    # Retard slot-global de l'instance : réservé aux exploitants authentifiés.
    if user is None or not has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value):
        return None
    return lake_lag_bytes(session)
```

(`Any` : importer depuis `typing` si absent.)

- `aggregate` (l.~604-610) : remplacer le bloc `lag_bytes = (...)` par `lag_bytes = _instance_lag(session, user)`.
- `profile_collection` : `return CollectionProfileResponse(**result, asOf=as_of, pending=as_of is None, lagBytes=_instance_lag(session, user))`.
- `analytics_sql` : décorateur `@router.post("/analytics/sql", response_model=SqlQueryResponse)` ; avant `conn = conn_factory()` : `as_of: dict[str, str | None] = {}` ; passer `as_of_out=as_of` à `run_analyst_sql` ; **avant** le `write_audit` de succès (`lake_lag_bytes` fait un `session.rollback()` en cas d'échec de mesure, qui effacerait l'audit en attente) : `lag_bytes = _instance_lag(session, user)` ; retour :

```python
    return SqlQueryResponse(
        columns=columns, rows=rows, truncated=truncated, asOf=as_of, lagBytes=lag_bytes
    )
```

`core/app/analytics/profile.py`, `CollectionProfileResponse` : ajouter `lagBytes: int | None = None` (commentaire : « REV-280f / DATA-03 : retard slot-global, exploitants seulement »).

- [ ] **Step 4: Lancer — vert ; mypy strict sur `app/analytics`**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_analytics_sql_routes.py tests/test_analytics_sql_sandbox.py tests/test_features_aggregate_routes.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS (noms à confirmer par `ls core/tests | grep -E "sql_sandbox|aggregate_routes|profile"` ; lancer chaque fichier trouvé).
Run: `cd core && uv run mypy --strict app/analytics`
Expected: `Success`.

- [ ] **Step 5: OpenAPI + types TS**

Run: `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json; cd ../shell && npm run gen:api-types`
Expected: diff non vide sur `core/openapi.json` (`SqlQueryResponse`, `lagBytes` du profil) et `shell/src/api/generated/core-schema.d.ts`.

- [ ] **Step 6: Shell — test qui échoue**

Ajouter à `shell/src/pages/SqlLabPage.test.tsx` :

```tsx
test("dit de quand datent les données du lac interrogées (DATA-03)", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({
        columns: ["n"],
        rows: [[3]],
        truncated: false,
        asOf: { parcs: "2026-12-06T08:00:00+00:00", arbres: null },
        lagBytes: null,
      }),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select count(*) as n from parcs, arbres");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(
    await screen.findByText(/Données du lac à jour au .* — pas encore répliquée : arbres/),
  ).toBeInTheDocument();
});
```

Run: `cd shell && npx vitest run src/pages/SqlLabPage.test.tsx`
Expected: FAIL.

- [ ] **Step 7: Shell — implémentation**

`shell/src/api/types.ts:1266-1268` :

```ts
  runAnalyticsSql(sql: string): Promise<{
    columns: string[];
    rows: unknown[][];
    truncated: boolean;
    // DATA-03 : dernier flush CDC par collection lue (null = pas encore répliquée).
    asOf?: Record<string, string | null>;
    lagBytes?: number | null;
  }>;
```

`shell/src/pages/SqlLabPage.tsx:86` :

```tsx
type SqlResult = {
  columns: string[];
  rows: unknown[][];
  truncated: boolean;
  asOf?: Record<string, string | null>;
};

// DATA-03 : la plus ancienne fraîcheur des collections lues borne celle du résultat.
export function lakeFreshnessNotice(asOf: Record<string, string | null> | undefined): string | null {
  const entries = Object.entries(asOf ?? {});
  if (entries.length === 0) return null;
  const dated = entries.filter(([, v]) => v !== null).map(([, v]) => v as string).sort();
  const pending = entries.filter(([, v]) => v === null).map(([k]) => k);
  const parts: string[] = [];
  if (dated.length) parts.push(t("sqlLab.lakeAsOf", { date: formatDateTime(dated[0]) }));
  if (pending.length) parts.push(t("sqlLab.lakePending", { collections: pending.join(", ") }));
  return parts.join(" — ");
}
```

(importer `formatDateTime` depuis `../lib/format` s'il ne l'est pas.) Après le bloc `{result.truncated && (...)}` (l.~364-368) :

```tsx
                  {lakeFreshnessNotice(result.asOf) && (
                    <p role="status" className="mt-1 text-xs text-ink-2">
                      {lakeFreshnessNotice(result.asOf)}
                    </p>
                  )}
```

i18n fr (`i18n/domains/automation.ts`, après `sqlLab.truncatedMessage`) :

```ts
  "sqlLab.lakeAsOf": "Données du lac à jour au {date}",
  "sqlLab.lakePending": "pas encore répliquée : {collections}",
```

i18n en (`i18n/en/automation.ts`) :

```ts
  "sqlLab.lakeAsOf": "Lake data as of {date}",
  "sqlLab.lakePending": "not replicated yet: {collections}",
```

Run: `cd shell && npx vitest run src/pages/SqlLabPage.test.tsx`
Expected: PASS.

- [ ] **Step 8: Falsification**

Dans `run_analyst_sql`, déplacer temporairement le remplissage de `as_of_out` **après** `_lock_down(conn)` (dans une boucle séparée) : relancer le test cœur — FAIL attendu (`asOf` à `None` : lecture refusée une fois verrouillé). Annuler, relancer : PASS.

- [ ] **Step 9: Commit**

```bash
git add core/app/analytics/sql_sandbox.py core/app/analytics/profile.py core/app/features/routes.py core/openapi.json core/tests/test_analytics_sql_routes.py shell/src/api/generated/core-schema.d.ts shell/src/api/types.ts shell/src/pages/SqlLabPage.tsx shell/src/pages/SqlLabPage.test.tsx shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(core): SQL Lab et profil disent de quand datent les données du lac (DATA-03)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter nommément le fichier de test du profil s'il a été modifié.)

---

### Task 19: Fraîcheur — `asOf` et retard des lecteurs du lac d'un pipeline

**Constats :** DATA-03 (un run de pipeline `reader.collection` — et la seconde entrée `withCollectionId` des op binaires — lit le lac sans dire de quand il date).

**Files:**
- Modify: `core/app/pipelines/runtime.py:43` (imports), `:102` (import `has_privilege`), `:696-857` (`_prepare`), `:862-1010` (`_execute_transform_chain`), `:1665-1720` (`run_pipeline`)
- Create: `core/tests/test_pipeline_lake_freshness.py`
- Modify: `shell/src/api/types.ts:1963-1975` (`PipelineNodeStat`)
- Modify: `shell/src/builder/pipeline/PipelineRunPanel.tsx:137-141`
- Modify: `shell/src/builder/pipeline/PipelineRunPanel.test.tsx`
- Modify: `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`

**Interfaces:**
- Consumes: `lake_as_of`, `lake_lag_bytes`, `has_privilege` ; helpers de test `_write_partition`, `_row`, `_table_info_for`, `_FakeS3`, `_no_masking_by_default` de `core/tests/test_pipeline_runtime.py`.
- Produces:
  - `_prepare(..., lake_reads: dict[str, dict[str, Any]] | None = None)` ; `_execute_transform_chain(..., lake_reads=None)`
  - `NodeStat.extra` des nœuds lecteurs : `lakeAsOf: str | None` (reader.collection), `joinLakeAsOf: str | None` (seconde entrée lue au lac), `lakeLagBytes: int | None` (exploitants seulement) — persistés dans `node_stats` sans migration (JSON)
  - shell : `PipelineNodeStat.lakeAsOf?`, `joinLakeAsOf?`, `lakeLagBytes?` ; clés i18n `pipelineRun.lakeAsOf`, `pipelineRun.lakePending`

- [ ] **Step 1: Test cœur qui échoue**

`core/tests/test_pipeline_lake_freshness.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-03 : un run qui lit le lac dit, par nœud lecteur, de quand datent les données."""

from app.configs.schemas import PipelinePayload
from app.pipelines import runtime
from tests.test_pipeline_runtime import (  # noqa: F401
    _FakeS3,
    _no_masking_by_default,
    _row,
    _table_info_for,
    _write_partition,
)


def _payload() -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                {"id": "r1", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "villes"}},
                {"id": "w1", "kind": "writer", "op": "writer.export", "params": {"format": "csv", "key": "o.csv"}},
            ],
            "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
        }
    )


def test_reader_stat_carries_the_lake_as_of(tmp_path, monkeypatch):
    _write_partition(tmp_path, rows=[_row(1, "Nord", 10)])
    monkeypatch.setattr(runtime, "_table_info_for_collection", lambda s, collection_id: _table_info_for(collection_id))
    monkeypatch.setattr(
        runtime,
        "_require_readable_collection_id",
        lambda session, *, tenant_id, user, collection_id: collection_id,
    )
    stats = runtime.run_pipeline(
        None,
        payload=_payload(),
        tenant_id="t1",
        user=None,
        endpoint_url="http://localhost:9000",
        access_key="x",
        secret_key="y",
        base_uri=str(tmp_path),
        s3_client=_FakeS3(),
        exports_bucket="exports",
    )
    reader = next(s for s in stats if s.nodeId == "r1").to_dict()
    assert reader["lakeAsOf"] == "1970-01-01T00:00:01+00:00"
    assert reader.get("lakeLagBytes") is None  # pas d'utilisateur exploitant
```

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_lake_freshness.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`KeyError: 'lakeAsOf'`).

- [ ] **Step 2: Runtime**

Imports : `from app.analytics.aggregate import _dedup_cte, _has_any_file, lake_as_of` ; `from app.analytics.lake_lag import lake_lag_bytes` ; `from app.roles.guards import has_privilege, require_privilege`.

`_prepare` : ajouter le kwarg `lake_reads: dict[str, dict[str, Any]] | None = None`. Dans la boucle des readers, juste après `view_by_node[node.id] = view_name` (cas non-checkpoint) :

```python
        if lake_reads is not None and node.op == "reader.collection":
            # DATA-03 : fraîcheur lue avant _lock_down (accès fichier encore ouvert).
            lake_reads[node.id] = {
                "lakeAsOf": lake_as_of(conn, base_uri, tenant_id, node.params["collectionId"])
            }
```

Dans la boucle des jointures, après `join_srid_by_node[node.id] = table_info.srid or 4326` :

```python
        if lake_reads is not None:
            lake_reads.setdefault(node.id, {})["joinLakeAsOf"] = lake_as_of(
                conn, base_uri, tenant_id, p.withCollectionId
            )
```

Juste avant le calcul de `writer_file_dirs` :

```python
    if lake_reads and session is not None and user is not None:
        if has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value):
            lag = lake_lag_bytes(session)
            for entry in lake_reads.values():
                entry["lakeLagBytes"] = lag
```

`_execute_transform_chain` : kwarg `lake_reads: dict[str, dict[str, Any]] | None = None` ; après la création de la `NodeStat` du reader (l.~894) **et** après celle d'un transform (l.~1003) :

```python
            stat.extra.update((lake_reads or {}).get(node.id, {}))
```

`run_pipeline` : `lake_reads: dict[str, dict[str, Any]] = {}` avant `with _RunGuard(...)`, passé à `_prepare(..., lake_reads=lake_reads)` et à `_execute_transform_chain(..., lake_reads=lake_reads)`. `Any` : importer depuis `typing` si absent.

- [ ] **Step 3: Lancer — vert, plus la suite runtime**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_pipeline_lake_freshness.py tests/test_pipeline_runtime.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS (un test existant qui compare `to_dict()` d'un reader à un dict exact doit accepter la clé `lakeAsOf` : le mettre à jour en conséquence).

- [ ] **Step 4: Shell — test qui échoue**

Ajouter à `shell/src/builder/pipeline/PipelineRunPanel.test.tsx` :

```tsx
test("le détail d'un run dit de quand datent les données lues au lac (DATA-03)", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-12-06T10:00:00Z",
        finishedAt: "2026-12-06T10:00:02Z",
        error: null,
        nodeStats: {
          r1: { nodeId: "r1", op: "reader.collection", rowCount: 42, lakeAsOf: "2026-12-06T09:59:30Z" },
          r2: { nodeId: "r2", op: "reader.collection", rowCount: 0, lakeAsOf: null },
        },
      },
    ]),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Détail du run run-0" }));
  expect(
    screen.getByText(`Lac à jour au ${formatDateTime("2026-12-06T09:59:30Z")}`),
  ).toBeInTheDocument();
  expect(screen.getByText("Lac pas encore alimenté")).toBeInTheDocument();
});
```

Run: `cd shell && npx vitest run src/builder/pipeline/PipelineRunPanel.test.tsx`
Expected: FAIL.

- [ ] **Step 5: Shell — implémentation**

`shell/src/api/types.ts`, `PipelineNodeStat` :

```ts
  // DATA-03 : fraîcheur du lac lu par un nœud lecteur (null = pas encore alimenté).
  lakeAsOf?: string | null;
  joinLakeAsOf?: string | null;
  lakeLagBytes?: number | null;
```

`shell/src/builder/pipeline/PipelineRunPanel.tsx` : importer `formatDateTime` (`../../lib/format`) ; dans le `<li>` de chaque nœud (l.137-141), après `<RunNodeWriteReport stat={stat} />` :

```tsx
              {"lakeAsOf" in stat && (
                <span className="ml-1 text-ink-3">
                  {stat.lakeAsOf
                    ? t("pipelineRun.lakeAsOf", { date: formatDateTime(stat.lakeAsOf) })
                    : t("pipelineRun.lakePending")}
                </span>
              )}
```

i18n fr (`i18n/domains/automation.ts`) : `"pipelineRun.lakeAsOf": "Lac à jour au {date}",` et `"pipelineRun.lakePending": "Lac pas encore alimenté",` ; en (`i18n/en/automation.ts`) : `"pipelineRun.lakeAsOf": "Lake as of {date}",` et `"pipelineRun.lakePending": "Lake not fed yet",`.

(classe `text-ink-3` : utiliser la classe de ton atténué déjà employée dans ce fichier — `grep -n "text-ink" PipelineRunPanel.tsx` ; le garde-fou de couleurs Tailwind brutes refuse toute autre.)

Run: `cd shell && npx vitest run src/builder/pipeline/PipelineRunPanel.test.tsx`
Expected: PASS.

- [ ] **Step 6: Falsification**

Retirer temporairement `stat.extra.update(...)` du chemin reader : FAIL attendu côté cœur. Annuler, relancer : PASS.

- [ ] **Step 7: Commit**

```bash
git add core/app/pipelines/runtime.py core/tests/test_pipeline_lake_freshness.py shell/src/api/types.ts shell/src/builder/pipeline/PipelineRunPanel.tsx shell/src/builder/pipeline/PipelineRunPanel.test.tsx shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts
git commit -m "feat(core): les lecteurs du lac d'un run disent de quand datent leurs données (DATA-03)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 20: Option « lac à jour » sur `reader.collection` (attente bornée)

**Constats :** DATA-03 (un pipeline planifié juste après un import lit un lac en retard de ~30 s — sans moyen de demander « les données écrites avant le lancement du run »).

**Prérequis :** tâche 17 (acquittement à vide) — sans elle, `confirmed_flush_lsn` ne rattrape jamais `pg_current_wal_lsn()` sur une instance où d'autres tables écrivent, et l'attente expire toujours.

**Files:**
- Modify: `core/app/analytics/lake_lag.py` (`wait_for_lake`)
- Modify: `core/app/pipelines/ops/schemas.py:45-46` (`ReaderCollectionParams`)
- Modify: `core/app/pipelines/runtime.py:315-353` (`_read_collection`)
- Create: `core/tests/test_lake_wait.py`
- Modify: `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts` (régénérés ; diff vide légitime si `ReaderCollectionParams` n'apparaît pas dans l'OpenAPI)

**Interfaces:**
- Consumes: `IN_PREVIEW` (`app/pipelines/ops/operation_contract.py`), `_CDC_SLOT` (`lake_lag.py`).
- Produces:
  - `wait_for_lake(session: Session, *, max_wait_s: float, poll_s: float = 2.0, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> bool`
  - `ReaderCollectionParams.waitForLake: bool = False`, `maxWaitSeconds: int = 120` (1–900)

- [ ] **Step 1: Tests qui échouent**

`core/tests/test_lake_wait.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-03 : attente bornée « lac à jour » — cible = LSN courante figée à l'appel."""

import pytest

from app.analytics.lake_lag import wait_for_lake
from app.pipelines import runtime
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.operation_contract import IN_PREVIEW


class _Res:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value

    def first(self):
        return None if self.value is None else (self.value,)


class _Session:
    """1er execute = pg_current_wal_lsn() ; suivants = confirmed_flush_lsn >= cible."""

    def __init__(self, reached):
        self.reached = list(reached)
        self.calls = 0

    def execute(self, *_a, **_k):
        self.calls += 1
        if self.calls == 1:
            return _Res("0/16B3748")
        return _Res(self.reached.pop(0))

    def rollback(self):
        pass


def test_returns_true_as_soon_as_the_slot_confirms_the_target():
    sleeps = []
    s = _Session([False, False, True])
    assert wait_for_lake(s, max_wait_s=60, poll_s=2.0, sleep=sleeps.append, clock=lambda: 0.0)
    assert sleeps == [2.0, 2.0]


def test_gives_up_after_the_deadline():
    ticks = iter([0.0, 1.0, 5.0, 11.0])
    s = _Session([False, False, False, False])
    assert not wait_for_lake(s, max_wait_s=10, poll_s=2.0, sleep=lambda _: None, clock=lambda: next(ticks))


def test_no_slot_means_no_wait():
    assert not wait_for_lake(_Session([None]), max_wait_s=10, sleep=lambda _: None, clock=lambda: 0.0)


class _Reached(Exception):
    """Levée par la résolution du schéma : prouve que le lecteur a continué après l'attente."""


def _reached(*_a, **_k):
    raise _Reached


def _call_reader(monkeypatch, *, wait_result, params):
    calls = []
    monkeypatch.setattr(runtime, "wait_for_lake", lambda s, **k: calls.append(k) or wait_result)
    monkeypatch.setattr(runtime, "_require_readable_collection_id", lambda *a, **k: "villes")
    monkeypatch.setattr(runtime, "_readable_table_info", _reached)
    with pytest.raises((PipelineRuntimeError, _Reached)) as exc:
        runtime._read_collection(
            None, session=object(), tenant_id="t1", node_id="r1", params=params,
            view_name="v", user=object(), base_uri="/nowhere",
        )
    return calls, exc


def test_reader_waits_then_fails_loudly_when_the_lake_stays_behind(monkeypatch):
    calls, exc = _call_reader(
        monkeypatch, wait_result=False, params={"collectionId": "villes", "waitForLake": True, "maxWaitSeconds": 30}
    )
    assert calls == [{"max_wait_s": 30}]
    assert exc.type is PipelineRuntimeError and "30 s" in str(exc.value)


def test_reader_does_not_wait_in_preview(monkeypatch):
    token = IN_PREVIEW.set(True)
    try:
        calls, exc = _call_reader(
            monkeypatch, wait_result=False, params={"collectionId": "villes", "waitForLake": True}
        )
    finally:
        IN_PREVIEW.reset(token)
    assert calls == [] and exc.type is _Reached  # a continué jusqu'à la lecture


def test_wait_for_lake_param_is_bounded():
    from app.pipelines.ops.schemas import ReaderCollectionParams

    with pytest.raises(ValueError):  # ValidationError Pydantic est une ValueError
        ReaderCollectionParams.model_validate({"collectionId": "c", "maxWaitSeconds": 5000})
    p = ReaderCollectionParams.model_validate({"collectionId": "c"})
    assert (p.waitForLake, p.maxWaitSeconds) == (False, 120)
```

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_lake_wait.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (`ImportError: wait_for_lake`).

- [ ] **Step 2: `wait_for_lake`**

`core/app/analytics/lake_lag.py` :

```python
import time
from collections.abc import Callable

...

def wait_for_lake(
    session: Session,
    *,
    max_wait_s: float,
    poll_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """DATA-03 : attend que le worker CDC ait confirmé TOUT le WAL écrit avant l'appel
    (cible = `pg_current_wal_lsn()` figée maintenant). Le slot est global : une fois la
    cible atteinte, toutes les collections sont à jour au moins jusqu'à cet instant.
    False si le délai expire, sans slot, ou si la mesure est impossible."""
    try:
        target = session.execute(text("SELECT pg_current_wal_lsn()::text")).scalar_one()
        deadline = clock() + max_wait_s
        while True:
            row = session.execute(
                text(
                    "SELECT confirmed_flush_lsn >= CAST(:t AS pg_lsn) "
                    "FROM pg_replication_slots WHERE slot_name = :n"
                ),
                {"t": target, "n": _CDC_SLOT},
            ).first()
            if row is None:
                return False
            if row[0]:
                return True
            if clock() >= deadline:
                return False
            sleep(poll_s)
    except Exception as exc:  # droits, base sans WAL logique : même repli que lake_lag_bytes
        logger.warning("attente du lac impossible (%s)", type(exc).__name__)
        session.rollback()
        return False
```

- [ ] **Step 3: Paramètres et lecteur**

`ReaderCollectionParams` (`ops/schemas.py:45`) :

```python
class ReaderCollectionParams(BaseModel):
    collectionId: str = Field(..., json_schema_extra={"format": "collection-id"})
    # DATA-03 : « lac à jour » — attendre (borné) que le lac contienne tout ce qui a été
    # écrit en base avant le lancement du run ; échec explicite si le délai expire.
    waitForLake: bool = Field(
        False, description="Attendre que le lac ait rattrapé la base avant de lire."
    )
    maxWaitSeconds: int = Field(
        120, ge=1, le=900, description="Attente maximale (secondes) si waitForLake."
    )
```

`_read_collection` (`runtime.py`), juste après `table_name = _require_readable_collection_id(...)` et **avant** `_readable_table_info(...)` (aucune lecture du lac avant l'attente ; l'autorisation est vérifiée d'abord) :

```python
    if p.waitForLake and not IN_PREVIEW.get():
        if session is None or not wait_for_lake(session, max_wait_s=p.maxWaitSeconds):
            raise PipelineRuntimeError(
                f"reader.collection : le lac n'a pas rattrapé la base en {p.maxWaitSeconds} s "
                "(réplication CDC en retard ou arrêtée)",
                node_id=node_id,
            )
```

Import : `from app.analytics.lake_lag import lake_lag_bytes, wait_for_lake`.

> Le test simule `_readable_table_info` par une exception `_Reached` : elle prouve que le lecteur continue après une attente réussie (ou sautée en aperçu).

- [ ] **Step 4: Lancer — vert ; mypy ; OpenAPI**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_lake_wait.py tests/test_pipeline_lake_freshness.py tests/test_pipeline_runtime.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS.
Run: `cd core && uv run mypy --strict app/analytics` → `Success`.
Run: `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json; cd ../shell && npm run gen:api-types` — diff éventuellement vide (paramètres d'op servis par `GET /pipelines/ops`, pas par un modèle OpenAPI) : légitime, le noter.

- [ ] **Step 5: Falsification**

Remplacer `not IN_PREVIEW.get()` par `True` : FAIL attendu sur `test_reader_does_not_wait_in_preview`. Remplacer `>=` par `>` dans la requête SQL : aucun test unitaire ne le voit (session factice) — c'est assumé ; la preuve réelle est l'étape 6. Annuler, relancer : PASS.

- [ ] **Step 6: Preuve sur base réelle (PostGIS + slot)**

Ajouter à `core/tests/test_lake_wait.py` :

```python
@pytest.mark.postgis
def test_wait_for_lake_against_a_real_slot(pg_engine):
    """Slot réel créé sans consommateur : la cible ne peut être atteinte → False borné."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    with pg_engine.connect() as c:
        c.execution_options(isolation_level="AUTOCOMMIT")
        exists = c.execute(
            text("SELECT 1 FROM pg_replication_slots WHERE slot_name = 'geostudio_cdc_slot'")
        ).first()
    if exists:
        pytest.skip("slot de production présent sur cette base : ne jamais le manipuler")
    with pg_engine.connect() as c:
        c.execution_options(isolation_level="AUTOCOMMIT")
        c.execute(text("SELECT pg_create_logical_replication_slot('geostudio_cdc_slot', 'wal2json')"))
    try:
        with Session(pg_engine) as s:
            s.execute(text("SELECT txid_current()"))  # avance le WAL
            assert wait_for_lake(s, max_wait_s=1, poll_s=0.2) is False
    finally:
        with pg_engine.connect() as c:
            c.execution_options(isolation_level="AUTOCOMMIT")
            c.execute(text("SELECT pg_drop_replication_slot('geostudio_cdc_slot')"))
```

Run: même commande que l'étape 4 ; Expected: PASS (ou skip explicite si le slot de production existe — jamais de manipulation du slot réel).

- [ ] **Step 7: Commit**

```bash
git add core/app/analytics/lake_lag.py core/app/pipelines/ops/schemas.py core/app/pipelines/runtime.py core/tests/test_lake_wait.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): option « lac à jour » sur reader.collection, attente bornée (DATA-03)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 21: Bilan de santé honnête — sous-score `oracle`, plancher CI, colonne « couverture »

**Constats :** QDC-04 (le sous-score « tests » mesure une **couverture** de lignes et un E2E, jamais la justesse ; une fonctionnalité de calcul peut afficher 100 sans un seul oracle).

**Files:**
- Create: `core/scripts/feature_health/oracle.py`
- Modify: `core/scripts/feature_health/scoring.py:23-42` (`Thresholds.oracle_required`, `load_thresholds`)
- Modify: `core/scripts/feature_health_cli.py:53-82` (`compute`), `:184-205` (`main`)
- Modify: `core/scripts/feature_health_thresholds.json`
- Modify: `core/scripts/feature_health/render_md.py:14-25`, `:99-117`
- Modify: `core/scripts/feature_health/assets/bilan.js:30-33`, `:289-292`, `:296`, `:363`
- Modify: `core/scripts/feature_health/assets/bilan-body.html:4-8`, `:60`
- Create: `core/tests/test_feature_health_oracle.py`

**Interfaces:**
- Consumes: convention `ORACLE_FEATURES: tuple[str, ...]` en tête des modules `core/tests/test_*.py` (tâches 1–8) ; `SubScore(value, evidence)` (`scripts/feature_health/model.py`) ; `load_inventory`.
- Produces:
  - `oracle_features(repo: pathlib.Path) -> dict[str, list[str]]` (identifiant → fichiers de test)
  - `score_oracle(feature, facts) -> SubScore` (100 si au moins un oracle, `None` sinon — **non pondéré** : n'entre pas dans `ponderations`)
  - `check_oracle_required(required, known, facts) -> list[str]` (messages d'échec)
  - seuil JSON `"oracle_requis": [...]` (fonctionnalités `haute` de calcul : agrégats, pipeline, tuiles, items)

- [ ] **Step 1: Tests qui échouent**

`core/tests/test_feature_health_oracle.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-04 : le bilan distingue couverture et justesse (oracle indépendant déclaré)."""

import pathlib

from scripts.feature_health.model import load_inventory
from scripts.feature_health.oracle import check_oracle_required, oracle_features
from scripts.feature_health.scoring import load_thresholds

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_oracle_declarations_are_read_by_ast(tmp_path):
    tests = tmp_path / "core" / "tests"
    tests.mkdir(parents=True)
    (tests / "test_a.py").write_text('ORACLE_FEATURES = ("f1", "f2")\nimport nothing_at_all\n')
    (tests / "test_b.py").write_text('ORACLE_FEATURES = ("f1",)\n')
    (tests / "test_c.py").write_text("X = 1\n")
    assert oracle_features(tmp_path) == {"f1": ["test_a.py", "test_b.py"], "f2": ["test_a.py"]}


def test_check_fails_on_missing_or_unknown_ids():
    facts = {"a": ["test_x.py"], "typo": ["test_y.py"]}
    failures = check_oracle_required(["a", "b"], known={"a", "b"}, facts=facts)
    assert any("b" in f and "aucun oracle" in f for f in failures)
    assert any("typo" in f and "inconnu" in f for f in failures)


def test_the_repository_satisfies_its_own_oracle_floor():
    thresholds = load_thresholds(REPO / "core/scripts/feature_health_thresholds.json")
    known = {f.identifier for f in load_inventory(REPO / "docs/revue/inventaire-fonctionnalites.jsonl")}
    assert len(thresholds.oracle_required) == 4
    assert check_oracle_required(thresholds.oracle_required, known, oracle_features(REPO)) == []
```

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_feature_health_oracle.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: FAIL (module absent).

- [ ] **Step 2: `oracle.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-04 : fonctionnalités dont la JUSTESSE est prouvée par un oracle indépendant
(Python pur, zoneinfo, pyproj, PostGIS geography, formule XYZ…), pas seulement couvertes.

Déclaration : constante de module `ORACLE_FEATURES = ("<id inventaire>", ...)` dans un
fichier `core/tests/test_*.py`. Lue par AST : aucun module de test n'est importé."""

from __future__ import annotations

import ast
import pathlib
from collections.abc import Iterable

from scripts.feature_health.model import Feature, SubScore


def oracle_features(repo: pathlib.Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in sorted((repo / "core" / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "ORACLE_FEATURES" for t in node.targets
            ):
                for identifier in ast.literal_eval(node.value):
                    out.setdefault(identifier, []).append(path.name)
    return out


def score_oracle(feature: Feature, facts: dict[str, list[str]]) -> SubScore:
    files = facts.get(feature.identifier)
    if not files:
        return SubScore(None, {"raison": "aucun oracle déclaré"})
    return SubScore(100.0, {"fichiers": files})


def check_oracle_required(
    required: Iterable[str], known: set[str], facts: dict[str, list[str]]
) -> list[str]:
    failures = [
        f"{identifier} : aucun oracle de justesse (ORACLE_FEATURES) alors qu'il est requis"
        for identifier in required
        if identifier not in facts
    ]
    failures += [
        f"{identifier} : identifiant ORACLE_FEATURES inconnu de l'inventaire ({', '.join(files)})"
        for identifier, files in sorted(facts.items())
        if identifier not in known
    ]
    return failures
```

- [ ] **Step 3: Seuils**

`core/scripts/feature_health_thresholds.json` — ajouter la clé (garder les autres intactes) :

```json
  "oracle_requis": [
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
    "features-ogc-api-tuiles-vectorielles-mvt-servies-par-le-cur-avec-rls",
    "features-ogc-api-lister-lire-les-entites-d-une-collection-bbox-filtres-d-attribu"
  ]
```

`scoring.py` : champ `oracle_required: frozenset[str] = frozenset()` dans `Thresholds` ; dans `load_thresholds` : `oracle_required=frozenset(document.get("oracle_requis", ())),`.

- [ ] **Step 4: CLI**

`feature_health_cli.py` : `from scripts.feature_health.oracle import check_oracle_required, oracle_features, score_oracle`.

`compute()` : `oracles = oracle_features(repo)` à côté des autres collectes ; dans `subscores`, ajouter `"oracle": score_oracle(feature, oracles),` (hors `ponderations` : `weighted_health` l'ignore — la santé ne bouge pas, le bilan l'affiche).

Nouvelle fonction :

```python
def _check_oracle(repo: pathlib.Path, thresholds) -> int:
    known = {f.identifier for f in load_inventory(repo / INVENTORY)}
    failures = check_oracle_required(thresholds.oracle_required, known, oracle_features(repo))
    for failure in failures:
        print(f"ÉCHEC : {failure}", file=sys.stderr)
    return 1 if failures else 0
```

Dans `main` : branche `--check-snapshot` → `return max(_check(rows, thresholds), 1 if missing else 0, _check_oracle(repo, thresholds))` ; dernière ligne → `return max(_check(rows, thresholds), _check_oracle(repo, thresholds)) if arguments.check else 0`.

- [ ] **Step 5: Rendus — « tests » devient « couverture », colonne « oracle »**

`render_md.py` : dans `_COLUMNS`, remplacer `"tests"` par `"couverture"` et ajouter `"oracle"` en dernier ; format de ligne : `"| {tests} | {reach} | {guard} | {debt} | {oracle} |"` avec `oracle=_cell(subscores["oracle"].value) if "oracle" in subscores else "—",`.

`assets/bilan.js` :

```js
  var SUBSCORE_KEYS = ["tests", "atteignabilite", "garde", "dette", "oracle"];
  var SUBSCORE_LABEL = {
    tests: "Couverture", atteignabilite: "Atteignabilité", garde: "Garde", dette: "Dette",
    oracle: "Oracle"
  };
```

ligne de tableau (après `subCell(r.sous_scores.dette)`) : `'<td>' + subCell(r.sous_scores.oracle) + '</td>' +` ; `colspan="10"` → `colspan="11"` aux deux endroits (l.296, l.363). Si `subCell(undefined)` lève sur un ancien instantané sans `oracle`, garder `subCell(r.sous_scores.oracle || null)` et vérifier que `subCell(null)` affiche « — ».

`assets/bilan-body.html` : `<th data-sort="tests">…Tests…` → libellé `Couverture` ; ajouter après la colonne Dette : `<th data-sort="oracle"><button type="button">Oracle <span class="arrow"></span></button></th>` ; sous-titre : « quatre sous-scores calculés (couverture de tests, … ) » → « quatre sous-scores pondérés (couverture de tests — pas la justesse —, atteignabilité, garde d'autorisation, dette ouverte) et un indicateur de justesse non pondéré (oracle indépendant déclaré) ».

- [ ] **Step 6: Lancer — vert ; garde CI sans artefact**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_feature_health_oracle.py tests/test_feature_health_cli.py tests/test_feature_health_coverage.py -q --basetemp=$SCRATCH/pt-v03a`
Expected: PASS (un test de rendu qui figeait l'en-tête « tests » est mis à jour vers « couverture » + « oracle »).
Run: `cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check-snapshot`
Expected: sortie 0 (aucun `ÉCHEC` oracle).

> **Pas de `--write` dans ce plan** : il exige l'artefact `coverage.xml` d'une suite complète (interdite ici) ; régénérer le bilan sans lui ferait chuter tous les sous-scores « couverture ». Report au contrôleur (cf. Écarts).

- [ ] **Step 7: Falsification**

Retirer `ORACLE_FEATURES` de `core/tests/test_oracle_tiles_postgis.py` : `--check-snapshot` doit sortir 1 avec `features-ogc-api-tuiles-… : aucun oracle`. Remettre, relancer : 0.

- [ ] **Step 8: Commit**

```bash
git add core/scripts/feature_health/oracle.py core/scripts/feature_health/scoring.py core/scripts/feature_health_cli.py core/scripts/feature_health_thresholds.json core/scripts/feature_health/render_md.py core/scripts/feature_health/assets/bilan.js core/scripts/feature_health/assets/bilan-body.html core/tests/test_feature_health_oracle.py
git commit -m "feat(core): sous-score oracle et plancher de justesse du bilan (QDC-04)

La colonne « tests » devient « couverture » : elle n'a jamais mesuré la
justesse. Les fonctionnalités haute de calcul exigent un oracle déclaré.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter nommément les tests de rendu modifiés à l'étape 6.)

---

### Task 22: Revue de clôture du couloir v0.3-A

**Constats :** tous (vérification croisée, piège n°4 — revue de branche ≠ revue par tâche).

**Files:**
- Modify: `CHANGELOG.md` (`## [Unreleased]`)
- Modify: `docs/revue/2026-09-04-backlog.md` (l.3927 AUD-002 ; REV-368 déjà traité en tâche 17)
- Modify: `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` (entrée AUD-002 si présente)
- Modify (si un défaut est trouvé) : le fichier fautif, avec son test

**Interfaces:**
- Consumes: tout ce qui précède.
- Produces: branche prête à la revue finale du contrôleur.

- [ ] **Step 1: Portes statiques (mêmes invocations qu'en CI)**

```bash
cd core && uv run ruff check . && uv run ruff format --check .
cd core && uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py
cd core && (uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
cd core && uv run lint-imports
cd shell && npm run lint && npm run format:check
cd shell && npx tsc --noEmit
```

Expected: tout vert. Le cliquet mypy ne doit **pas** monter pour `app/pipelines/units.py`, `ordering.py`, `ops/geom2.py`, `compiler.py`, `runtime.py` ; si un fichier nouveau y apparaît, le typer plutôt que relever la base. `lint-imports` : `app.pipelines.units` n'importe que stdlib, `pyproj`, `app.pipelines.errors`, `app.sql_ident`.

- [ ] **Step 2: Tests ciblés de tous les fichiers touchés (jamais la suite complète)**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data uv run pytest tests/test_oracle_aggregates.py tests/test_oracle_time_buckets.py tests/test_oracle_geodesy.py tests/test_oracle_reprojection.py tests/test_oracle_tiles_postgis.py tests/test_oracle_filters.py tests/test_pipeline_determinism.py tests/test_pipeline_units.py tests/test_v03a_migrations.py tests/test_cdc_consumer.py tests/test_cdc_buffer.py tests/test_cdc_main.py tests/test_cdc_consumer_postgis.py tests/test_analytics_sql_routes.py tests/test_pipeline_lake_freshness.py tests/test_lake_wait.py tests/test_pipeline_runtime.py tests/test_feature_health_oracle.py tests/test_feature_health_cli.py -q --basetemp=$SCRATCH/pt-v03a
```

Expected: PASS ; **compter les `skipped`** : les fichiers `postgis` (`test_oracle_tiles_postgis`, `test_oracle_filters` partie PostGIS, `test_v03a_migrations`, `test_cdc_consumer_postgis`) doivent être **passed** (piège SP-43). Puis relancer, un par un, les fichiers de tests existants modifiés en tâches 7–13 (listés dans les messages de commit).

```bash
cd shell && npx vitest run src/builder/widgets/exactAggregate.test.ts
cd shell && npx vitest run src/builder/widgets/indicator.test.tsx
cd shell && npx vitest run src/builder/widgets/data.test.tsx
cd shell && npx vitest run src/api/itemClient.test.ts
cd shell && npx vitest run src/pages/SqlLabPage.test.tsx
cd shell && npx vitest run src/builder/pipeline/PipelineRunPanel.test.tsx
cd shell && npx playwright test e2e/table-server-pagination.spec.ts --project=chromium
cd shell && npx playwright test e2e/data-widget.spec.ts --project=chromium
```

Expected: PASS. (`data-widget.spec.ts` : régression du mock `parcs` partagé.)

- [ ] **Step 3: Revue de croisement (défauts invisibles par tâche — piège n°4 et n°14)**

Vérifier, en lisant le code (pas les rapports de tâche) :
1. **Jumelles d'unité** : toute op qui reçoit `unit` la lit dans **les deux** chemins (compile ET execute) ; le widget Analyse (`analysis.py`) transmet `unit` jusqu'à l'op (`op_params` par défaut = `model_dump()`) — si un `op_params` explicite filtre les clés, y ajouter `unit`.
2. **Jumelles de rang stable** : `grep -rn "row_number()" core/app | grep -v "ORDER BY"` → vide.
3. **Chemin de lecture shell** : `lakeAsOf`/`totalIsLowerBound`/`asOf` survivent du client au composant (aucun mapping intermédiaire qui jette les clés inconnues, cf. piège n°5 pour `toFrontLayer`).
4. **Migration** : 0200 est l'**unique** tête (`uv run alembic heads`) ; `down_revision` = tête réelle au moment de la fusion.
5. **i18n** : chaque clé ajoutée existe en fr **et** en en (`npm run lint` lance le détecteur).
6. **OpenAPI** : rejouer la régénération — diff vide attendu après les commits des tâches 18/20.

- [ ] **Step 4: CHANGELOG**

`CHANGELOG.md`, `## [Unreleased]` (à côté de l'entrée « Breaking (pipelines) » de la tâche 13) :

```markdown
### Added
- Correctness oracles (hypothesis, MPL-2.0 test dependency) for lake aggregates, time buckets
  and time zones, geodesic measures and buffers, reprojection, MVT tiles and filter parity
  between the DuckDB lake and PostGIS.
- `asOf` (per queried collection) and `lagBytes` on `POST /analytics/sql`; `lagBytes` on
  `GET /collections/{id}/profile`; `lakeAsOf`/`joinLakeAsOf`/`lakeLagBytes` in pipeline run node
  stats; SQL Lab and the run panel show lake freshness.
- `reader.collection` `waitForLake` / `maxWaitSeconds`: bounded wait until the lake has caught up
  with the database before reading (run fails explicitly on timeout; skipped in preview).
- Feature health report: non-weighted `oracle` indicator and an `oracle_requis` CI floor; the
  `tests` column is renamed `couverture` (it measures coverage, not correctness).

### Fixed
- Pipelines are deterministic: no more `row_number() OVER ()` without ordering; `spatialJoin`
  `match=first` picks the first match in a stable order; service operations (mcpCall, routing,
  zonalStats, raster, httpCall) attach each result to its own row.
- Indicator widget: `avg`/`min`/`max` on a `features` source no longer display the row count;
  a sampled page switches to the exact server aggregate (sample badge otherwise).
- Table widget on a large core collection pages and sorts server-side with the exact total
  ("at least N" beyond the 100,000 count cap); `bbox` (extent / spatial cross-filter) is now
  sent to `/items` by `features` sources.
- CDC consumer drains messages in batches (one settle per batch instead of per message) and
  acknowledges the WAL position when nothing is buffered (lake lag no longer grows forever on a
  quiet instance).
```

- [ ] **Step 5: Backlog et AUD**

`docs/revue/2026-09-04-backlog.md` l.3927 (reliquat AUD-002) : remplacer la phrase « **Décision pour Tanguy** : avg/min/max sur source échantillonnée retombent sur count (`indicator.tsx`)… » par « **Fermé v0.3-A (décision B)** : indicateur exact côté serveur quand la page est un échantillon (`exactAggregate.ts`), tableau paginé/trié serveur avec total exact ; `bbox` transmis à `/items`. » ; mettre à jour le sommaire chiffré du backlog s'il compte les entrées par statut (recalcul mécanique, cf. mémoire « sommaire agrégé »). Même mise à jour dans `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` si AUD-002 y figure (`grep -n "AUD-002" docs/revue/audit-2026-10-16/100-reliquats-partiels.md`).

**Ne pas modifier `CLAUDE.md`** dans ce plan : la ligne `### Livré` est posée par le contrôleur à la fusion du couloir (une ligne, aucun récit).

- [ ] **Step 6: Commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/revue/audit-2026-10-16/100-reliquats-partiels.md
git commit -m "docs(revue): clôture du couloir v0.3-A chiffres justes (AUD-002, CHANGELOG)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(retirer du `git add` le fichier de reliquats s'il n'a pas changé.)

---

## Écarts

### Constats déjà corrigés (preuve dans le code, rien à refaire)

- **UX-04 — badge d'échantillon de l'indicateur** : déjà présent — `shell/src/builder/widgets/indicator.tsx` rend `{agg !== "count" && <SampleBadge data={data} />}` et `SampleBadge.tsx` porte `isSampled` (AUD-002, SP-L0). Le plan ne le recrée pas ; il ajoute la bascule exacte (tâche 14) et corrige `avg/min/max` = comptage (défaut réel, consigné au backlog l.3927 comme « décision pour Tanguy »).
- **DATA-03 — fraîcheur de l'agrégat** : `POST /aggregate` renvoie déjà `asOf`, `pending` et `lagBytes` (`core/app/features/routes.py:570-618`, `AggregateResponse`), et le shell affiche déjà `lakeNotice` (`shell/src/builder/WidgetHost.tsx:40`). Le plan étend aux autres lecteurs du lac (SQL Lab, profil, pipelines).
- **MCP `run_analytics_query`** : renvoie déjà `asOf` ; `lagBytes` volontairement non ajouté (cf. reportés).
- **Total exact de `/items`** : déjà exact jusqu'à 100 000 lignes (`EXACT_COUNT_CAP`), plancher signalé au-delà (`numberMatchedLowerBound`, `routes.py:541`) — aucun changement cœur pour SHELL-05 ; le shell l'affiche désormais (« Au moins N »).
- **`transform.buffer` en mètres** : déjà livré (AUD-005, aeqd par ligne, `compiler.py:193-226`) — sert de modèle, non modifié. **`transform.measure`** : déjà `planar`/`geodesic` — exempté.
- **DATA-04 « 2 messages par itération »** : confirmé à la lecture (`consumer.py:308-321` : `read_message` + settle 100 ms + un `extra`) ; la doc antérieure mesurait 65–210 msg/s en écritures individuelles seulement — le cas lot n'avait jamais été mesuré (tâche 16).

### Constats reportés (avec raison)

- **Distances exemptées d'unité** (liste raisonnée dans `EXEMPT`, tâche 13) : `reader.wcs/wms` width/height (pixels), `planarityFilter.tolerance` (écart RMS en Z), `rasterGeoreference` cellWidth/cellHeight (géoréférencement en unités du CRS cible par définition), `translateGeometry` dx/dy (un « mètre » de translation n'a pas de sens constant en degrés). `rotateGeometry`/`scaleGeometry`/`removeSpikes`/`localCoordinateSystem` ne portent pas de distance au sol (angle, facteur, origine).
- **Antiméridien** : `degree_window_sql` et le repère unique de `run_in_local_metric_frame` ne replient pas ±180° (`ponytail:` posé) — à traiter si des données le traversent.
- **`sampler mode=first`** (`LIMIT` sans `ORDER BY`) : sémantique « premières lignes de l'entrée », conservée ; hors du lint (pas de `row_number`). L'ordre de la liste d'enfants de `mergeChildren` n'est pas couvert par le test de déterminisme (site converti, mais `list()` non ordonné éventuel à vérifier dans un couloir ultérieur).
- **`lagBytes` côté MCP** : le MCP agit avec les permissions de l'utilisateur ; l'exposer exigerait le même filtrage `settings.instance.manage` — non demandé par les constats.
- **Régénération du bilan (`feature_health_cli.py --write`)** : exige `coverage.xml` d'une suite complète, interdite par le brief ; sans lui, tous les sous-scores « couverture » chuteraient. À faire par le contrôleur à la fusion, après un passage CI complet (artefact `bilan-fonctionnalites`).
- **Ligne `### Livré` de `CLAUDE.md`** : posée par le contrôleur à la fusion (une ligne).
- **Inventaire** : aucune surface nouvelle (pas de route, d'outil MCP ni de route shell) — pas de ligne ajoutée ; à revérifier en tâche 22 étape 3.
- **Configs d'apps (widget Analyse)** : si les arguments de l'outil `simplify` sont **persistés** dans l'AppConfig (H14), ils ne sont pas migrés par 0200 (seuls les pipelines le sont).

### Hypothèses à vérifier en premier par l'implémenteur

- **H1** — `check_licenses.py` accepte MPL-2.0 (tâche 1, étape 2) ; sinon repli sans hypothesis (grilles + oracles conservés).
- **H2** — `TransformNeighborFinderParams` ignore une clé inconnue avant la tâche 10 (tâche 7).
- **H3** — DuckDB parse `YYYY-MM-DD HH:MM:SS+HH:MM` en `TIMESTAMPTZ` (tâche 2).
- **H4** — `ST_Transform` avec une chaîne PROJ par ligne accepte une géométrie **vide** ou **NULL** (centroïde vide → `printf` NULL) : tester une ligne `GEOMETRYCOLLECTION EMPTY` et une `NULL` en `unit="meters"` dès la tâche 9 ; si erreur, envelopper dans `CASE WHEN geometry IS NULL OR ST_IsEmpty(geometry) THEN geometry ELSE … END`.
- **H5** — la seconde entrée (`join_view`) est dans le **même SRID** que l'entrée principale pour `spatialJoin`/`snapToLayer` (hypothèse déjà faite par les prédicats existants) ; lire l'usage de `join_srid_by_node` dans `runtime.py:~990` — s'il peut différer, transformer le côté `o` depuis son propre SRID.
- **H6** — un `ALTER TABLE … ADD COLUMN` sur `demo_incidents` est lisible par le rôle RLS (droits table et non par colonne) (tâche 6) ; sinon créer la table avec `cat`/`v` dans une fixture locale.
- **H7** — `row_number() OVER (ORDER BY <alias>)` reste déterministe pour des colonnes `LIST`/`STRUCT` imbriquées et à travers l'inlining de CTE (vérifié pour GEOMETRY, MAP, BLOB, JSON, TIMESTAMPTZ, NULL).
- **H8** — colonne `config_revisions.data` `json` ou `jsonb` (le `bindparam(type_=sa.JSON)` convient aux deux) ; colonnes NOT NULL réelles de `tenants`/`configs`/`config_revisions` (tâche 13 : `_insert` sinon).
- **H9** — `transform.chop` figure dans la compréhension de contrats de `geom2.py:1027` (tâche 12).
- **H10** — libellés « Table » (palette) et « Suivant » (pagination) (tâche 15).
- **H11** — `gs_v1_data` en `wal_level=logical` avec wal2json (tâches 16, 17, 20) ; sinon les tests `postgis` CDC skippent et la mesure est impossible : revenir au contrôleur.
- **H12** — `formatNumber(250, 0)` → `250`, `formatNumber(123.5)` → `123,5` (tâches 14, 15).
- **H13** — tête Alembic = `0180` au moment de l'écriture de 0200 (tâche 13, étape 1).
- **H14** — persistance des arguments du widget Analyse dans l'AppConfig (tâche 9/13).
- **H15** — l'acquittement à vide est sûr parce que `_on_message` (`cdc/main.py`) bufferise **synchrone** (aucun backfill différé dans un thread) ; le lire avant la tâche 17.
- **H16** — `node.params["collectionId"]` est présent tel quel dans `_prepare` (paramètres de run déjà résolus à ce stade) (tâche 19).
