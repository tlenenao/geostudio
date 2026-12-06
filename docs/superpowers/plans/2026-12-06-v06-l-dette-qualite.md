# v0.6-L « Dette technique et qualité 1.0 » : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** solder avant la 1.0 les constats d'ingénierie, de qualité et d'exploitation de l'analyse v1.0 qu'aucun autre plan ne couvre : file de jobs sur API publique et idiome unique, lac sans erreur transitoire, import sans copie mémoire, vivacité locale des workers, images tierces épinglées, migrations rebasées sur v0.2.0, cliquets mypy/contrôles natifs/horloge qui ne font que baisser, tests sur les défauts livrés, mocks E2E typés, `main.py` découpé, documentation de pilotage allégée.

**Architecture :** deux phases. **Phase L1** (8 tâches, en parallèle du couloir K « Enrichissements produit ») : uniquement des fichiers que K ne touche pas (`app/jobs`, `app/cdc`, `app/ingestion`, scripts de worker, compose aux lignes `image:`/`command:`, chaîne Alembic ≤ 0180, CI). **Phase L2** (16 tâches, **dernière vague avant REL**, après la fusion de K) : les refactorisations mécaniques larges (horloge, mypy, contrôles natifs, clés React Query, `form.tsx`, `main.py`), chacune découpée en lots relisibles avec un cliquet qui ne peut que baisser. Aucune nouvelle table : la révision de base garde l'identifiant `0180`.

**Tech Stack :** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, procrastinate 3.9, DuckDB, pyogrio/GDAL, mypy, mutmut ; React 19 + TanStack Query 5, Vitest, Playwright, openapi-typescript ; Docker Compose, Helm, GitHub Actions, Dependabot.

## Global Constraints

- Constats couverts : CORE-10, CORE-12 (idiome unique seulement), CORE-13, CORE-18, CORE-19, CORE-20, CORE-24, SHELL-15, SHELL-16, SHELL-17, SHELL-22, SHELL-23, SHELL-24, QDC-06, QDC-08, QDC-16 (captures), QDC-17, QDC-18, QDC-19, QDC-21, QDC-23, QDC-24, OPS-14, OPS-18, OPS-20 (reliquat), DATA-10 (partie S), DATA-17, SEC-25. Constats écartés : section « Écarts ».
- Sources : `docs/revue/analyse-v1.0/01-core-architecture.md`, `03-donnees-etl-analytics.md`, `04-shell-frontend.md`, `06-deploiement-ops.md`, `08-qualite-docs-communaute.md`, `02-securite-tenant.md` ; feuille de route `docs/vision/2026-12-06-feuille-de-route-v1.0.md` § 6 (D14 : **mise à jour supportée depuis ≥ v0.2.0**).
- Migrations : plage réservée **0320-0329, aucune utilisée**. La tâche 7 remplace les révisions `0001`→`0180` par une révision de base qui **garde l'identifiant `0180`** (tête de v0.2.0) : aucune instance v0.2.0 ne rejoue rien.
- ADR : **0036** (révision de base 1.0 et plancher de mise à jour). Le couloir K utilise 0033-0035.
- Base de test : `gs_v1_debt`. `$SCRATCH` = scratchpad de la session d'exécution.
- Commandes de test (les seules autorisées dans les étapes) :
  - cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-v06l`
  - shell : `cd shell && npx vitest run src/<chemin>.test.ts(x)`
  - E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`
  - workflow : `uvx --from actionlint-py actionlint .github/workflows/<fichier>.yml`
- Interdits : `docker compose up`, build d'image, suite complète (pytest/vitest/playwright sans fichier), `mypy app/` complet hors des tâches 12-14 (qui le lancent une fois, en foreground).
- Ce plan s'exécute **après** v0.3-B (CORE) : toute lecture de configuration passe par `app.settings.get_settings()` (garde `test_env_reads_go_through_settings`), toute erreur HTTP par `app.error_codes.ApiError(status_code, code, detail)`, plus de SQLite dans le code de production ni dans les tests (`core_db`, `pg_engine`).
- Toute route/modèle modifié → régénérer OpenAPI + types TS (piège n°1) :
  `cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json && cd ../shell && npm run gen:api-types`. Seule la tâche 24 (titre OpenAPI) change le contrat.
- Aucune surface nouvelle (route REST, outil MCP, route shell) : `inventaire-fonctionnalites.jsonl` n'est touché que par la tâche 23 (champ `domaine`).
- Aucune variable d'environnement nouvelle. Les constantes ajoutées (délai de grâce du lac, fichier de battement) sont des constantes de code (`ponytail:` si plafond).
- Conventions shell : `h-9` par défaut ; tokens `--gs-*` ; tout texte via `t()` (fr **et** en) ; `aria-expanded`/`aria-controls` sur tout déclencheur de panneau.
- Commits : conventionnels, en français, `git add` ciblé, pied exact `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. `CHANGELOG.md` en anglais, section `## [Unreleased]`. Aucun récit dans `CLAUDE.md` § Livré.
- Ledgers : `.superpowers/sdd/v1-debt-progress.md`, `.superpowers/sdd/v1-debt-task-NN-report.md` (piège n°9).

**Ordonnancement (décision de ce plan) :**

| Phase | Tâches | Quand | Fichiers interdits pendant la phase |
|---|---|---|---|
| L1 | 1-8 | après la fusion de v0.6 (H, I, J), **en parallèle de K** | `core/app/main.py`, `core/app/**/models.py`, `core/app/pipelines/**`, `core/tests/conftest.py`, `shell/**`, `docs/revue/inventaire-fonctionnalites.jsonl`, `CLAUDE.md`, `core/.mypy-baseline.json`, `CHANGELOG.md` (réservé à la tâche 25) |
| L2 | 9-25 | **après la fusion de K**, dernière vague avant REL (`2026-12-06-v10-sortie.md`) | aucun (L est alors le seul couloir ouvert) |

**Fichiers partagés touchés (insertions petites et localisées) :**
- `docker-compose.yml` : lignes `image:` des images tierces (T5), `command:` et `healthcheck:` des services worker (T4) ; `docker-compose.prod.yml` (T5) ; `deploy/helm/geostudio/templates/{worker,etl-worker}.yaml` (T4).
- `docs/revue/2026-09-04-backlog.md` : REV-391/392/393 (T5), entrées ouvertes en clôture (T25).
- `core/app/main.py` : T24 seulement (phase L2).
- `CHANGELOG.md` : T25 seulement. `CLAUDE.md` : T23 (structure) et T14 (liste mypy strict).
- `docs/revue/inventaire-fonctionnalites.jsonl` : T23 (champ `domaine` seulement, ids inchangés).
- **Non touchés** : `shell/src/api/itemClient.ts`, `.env.example`.

**Dépendances amont (ce plan suppose fusionnés) :** URG (OPS-19 Trivy bloquant, récits de `CLAUDE.md` corrigés) ; CORE v0.3-B (`Settings`, `ApiError`, `core_db`, SQLite retiré, `jobs.common` au contrat) ; OPS v0.4-C (compose sur images publiées T1, `scripts/upgrade.sh` T13, job de montée N-1 → N T15, REV-400 + desktop-etl gelé T19) ; ETL v0.4-E (service `etl-worker` T5/T6) ; SHELL v0.5-G (`partialItemClient` T8, `ui/` legacy supprimé T14) ; v0.6-H (export OpenAPI tous flags) ; v0.6-I (index déclaratifs T12-14) ; v0.6-J (0 op expérimentale T10, références générées T15, README EN T17).

---

## Carte des fichiers

| Fichier | Rôle | Tâche |
|---|---|---|
| `core/app/jobs/__init__.py` | pool synchrone posé par `App.open(pool)` | 1 |
| `core/app/cdc/compaction.py`, `core/app/analytics/duckdb_conn.py` (+ 4 sites de lecture) | corbeille différée, relecture unique | 2 |
| `core/app/ingestion/{storage,parsers,importer,tasks}.py` | téléchargement sur disque, parseurs sur chemin | 3 |
| `core/scripts/run_worker.py`, `core/scripts/healthcheck_worker_alive.py` (nouveaux) | worker avec fichier de battement, sonde locale | 4 |
| `docker-compose*.yml`, `.github/dependabot.yml`, `core/tests/test_third_party_images.py` (nouveau) | digests des images tierces, Dependabot sans desktop | 5 |
| `core/scripts/dump_baseline_schema.py`, `core/alembic/baseline/v0_2_0_*.sql` (nouveaux) | instantané du schéma v0.2.0 | 6 |
| `core/alembic/versions/0180_baseline_v0_2_0.py` (nouveau), `core/alembic/env.py`, `core/app/migration_guard.py` | révision de base, plancher D14 | 7 |
| `core/scripts/mutation_scores.py`, `.github/workflows/mutation.yml` (nouveaux) | mutation nocturne sur 5 modules | 8 |
| `core/app/jobs/enqueue.py` (nouveau) | idiome unique de mise en file | 9 |
| `core/app/clock.py` (nouveau) | `utcnow()`, `naive_utcnow()` | 10, 11 |
| `core/scripts/mypy_ratchet.py`, `core/.mypy-baseline.json` | cliquet strict (baisse obligatoire) | 12-14 |
| `core/tests/conftest.py`, `core/tests/test_shipped_defaults.py` (nouveau) | suite sur les défauts livrés | 15 |
| `scripts/add-license-headers.py`, `.pre-commit-config.yaml` | SPDX vérifié en hook | 16 |
| `shell/src/api/queryKeys.ts` (nouveau) | fabrique de clés React Query | 17 |
| `shell/src/builder/widgets/form/` (nouveau dossier) | `form.tsx` découpé | 18 |
| `shell/src/test/largeFileGuard.test.ts` + baseline (nouveaux) | cliquet de taille des fichiers | 18 |
| `shell/src/test/rawControlBaseline.json` | cliquet des contrôles natifs | 19, 20 |
| `shell/src/map/ConvertedUploadButton.tsx` (nouveau), `shell/src/test/imgLazyGuard.test.ts` (nouveau) | upload dédoublonné, vignettes paresseuses | 21 |
| `shell/e2e/tsconfig.json`, `shell/e2e/typedRoute.ts` (nouveaux) | E2E typés | 22 |
| `CLAUDE.md`, `docs/superpowers/livre.md` (nouveau), `CONTRIBUTING.md`, inventaire | documentation de pilotage | 23 |
| `core/app/bootstrap/{errors,middleware,wiring}.py` (nouveaux) | `create_app` découpé | 24 |

---

# Phase L1 — en parallèle du couloir K

### Task 1 : procrastinate sans attribut privé (CORE-13)

**Constats :** CORE-13 (`app/jobs/__init__.py:118-133` écrit `connector._pool` et lit `_pool_args`).

**Files:**
- Modify: `core/app/jobs/__init__.py` (fonction `open_sync_defer`, l.110-133)
- Test: `core/tests/test_jobs_sync_pool.py` (nouveau)

**Interfaces:**
- Consomme : `procrastinate.App.open(pool_or_engine)` (API publique, procrastinate 3.9 : `app.py:373`, appelle `get_sync_connector().open(pool)` qui marque le pool « externe » et ignore les rappels suivants) ; `get_settings().database_url` (v0.3-B).
- Produit : `app.jobs._sync_pool() -> psycopg_pool.ConnectionPool` (singleton de process, ouvert sans attendre, fermé par `atexit`) ; `open_sync_defer()` garde sa signature (`contextmanager`, rien à céder).

- [ ] **Step 1 : test rouge** — `core/tests/test_jobs_sync_pool.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-13 : le cœur ne touche aucun attribut privé de procrastinate."""

import ast
import pathlib

import pytest

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def test_no_private_procrastinate_attribute_in_app():
    offenders = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in {"_pool", "_pool_args", "_sync_connector", "_async_pool"}:
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
    assert offenders == []


@pytest.mark.postgis
def test_open_sync_defer_is_reentrant_and_defers(core_db, monkeypatch):
    """create_app() est appelé N fois par process (suite de tests) : chaque entrée doit permettre
    un defer, sans rouvrir de pool ni lever AppNotOpen."""
    from app import jobs

    monkeypatch.setattr(jobs, "_SYNC_POOL", None)
    with jobs.open_sync_defer():
        first = jobs._sync_pool()
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")
    with jobs.open_sync_defer():
        assert jobs._sync_pool() is first
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")
```

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_jobs_sync_pool.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL — `test_no_private_procrastinate_attribute_in_app` liste `app/jobs/__init__.py:12x` ; le second échoue sur `AttributeError: _SYNC_POOL`.

- [ ] **Step 3 : implémentation** — dans `core/app/jobs/__init__.py`, ajouter `import atexit` en tête et remplacer `open_sync_defer` (docstring comprise) par :

```python
_SYNC_POOL: psycopg_pool.ConnectionPool | None = None


def _sync_pool() -> psycopg_pool.ConnectionPool:
    """Pool SYNC des `task.defer(...)` des routes (threadpool FastAPI), un par process.
    Ouvert SANS attendre (`wait=False`) : une base momentanément injoignable au démarrage
    ne bloque ni ne fait tomber l'API, les `defer` échouent seulement le temps de
    l'indisponibilité. Fermé à la sortie du process (le connecteur ne ferme jamais un
    pool qu'on lui a fourni)."""
    global _SYNC_POOL
    if _SYNC_POOL is None:
        _SYNC_POOL = psycopg_pool.ConnectionPool(
            conninfo=_conninfo(),
            kwargs=dict(CONNECTION_KWARGS),
            configure=_utc_sync,
            open=False,
            check=psycopg_pool.ConnectionPool.check_connection,
        )
        _SYNC_POOL.open(wait=False)
        atexit.register(_SYNC_POOL.close)
    return _SYNC_POOL


@contextlib.contextmanager
def open_sync_defer() -> Iterator[None]:
    """Ouvre le connecteur SYNC de `app` pour les `task.defer(...)` des routes (RC-1,
    sans quoi `AppNotOpen`). API publique seulement (CORE-13) : `App.open(pool)` marque
    le pool comme externe ; un second appel (create_app() rappelé par la suite de tests)
    est sans effet. Le worker, lui, ouvre l'App via `scripts.run_worker`."""
    app.open(_sync_pool())
    yield
```

Si la branche « process sans base Postgres » existe encore (retirée par v0.3-B tâche 14), la conserver en tête de `open_sync_defer` telle quelle.

- [ ] **Step 4 : falsification** — remettre temporairement `connector._pool = pool` dans `open_sync_defer` : `test_no_private_procrastinate_attribute_in_app` doit échouer. Retirer.

- [ ] **Step 5 : tests verts**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_jobs_sync_pool.py tests/test_jobs.py tests/test_ingestion_routes.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add core/app/jobs/__init__.py core/tests/test_jobs_sync_pool.py
git commit -m "refactor(core): pool de defer synchrone posé par l'API publique de procrastinate (CORE-13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : lac — suppression différée à la compaction, relecture unique côté lecteur (DATA-10, partie S)

**Constats :** DATA-10 (`cdc/compaction.py:116-120` écrit puis supprime ; un lecteur qui a listé le glob avant la suppression échoue ; `analytics/snapshot.py:153` prend cette `IOException` pour un lac vide). DuckLake : post-1.0 (feuille de route § 4).

**Conception :** la compaction n'efface plus ses entrées : elle les inscrit dans un manifeste `cdc-trash/<epoch>-<uuid>.json` (préfixe **hors** de `cdc/`, donc jamais listé comme partition). Chaque cycle commence par vider les manifestes plus vieux que `TRASH_GRACE_SECONDS = 3600`. Pendant la grâce, un lecteur voit à la fois le fichier fusionné et ses entrées : sans effet, puisque **tous** les lecteurs du lac réduisent par `(pk, max(_lsn), _seq)` (`_dedup_cte`, consommé par `aggregate`, `profile`, `sql_sandbox`, `analysis` ; le snapshot dédoublonne aussi). Une requête plus longue que la grâce (run de pipeline) est couverte par une relecture unique sur fichier disparu.

**Files:**
- Modify: `core/app/cdc/compaction.py` (`compact_partition`, `run_compaction_cycle`, docstring du module)
- Modify: `core/app/analytics/duckdb_conn.py` (nouvelle fonction `retry_on_vanished_file`)
- Modify: `core/app/analytics/aggregate.py:764,825`, `core/app/analytics/profile.py:126`, `core/app/analytics/sql_sandbox.py` (appel `execute` de la requête analyste), `core/app/analytics/snapshot.py:143-155`
- Test: `core/tests/test_cdc_compaction.py`, `core/tests/test_lake_vanished_file.py` (nouveau)

**Interfaces:**
- Produit : `compaction.TRASH_PREFIX = "cdc-trash/"`, `compaction.TRASH_GRACE_SECONDS = 3600`, `compaction.purge_trash(client, *, bucket: str, now: float, grace_seconds: int = TRASH_GRACE_SECONDS) -> int` (nombre d'objets effacés) ; `compact_partition(...)` renvoie toujours le nombre d'entrées fusionnées mais **n'efface plus** ; `CompactionReport` gagne `files_trashed: int`.
- Produit : `duckdb_conn.retry_on_vanished_file(fn: Callable[[], T]) -> T`.

- [ ] **Step 1 : tests rouges** — dans `core/tests/test_cdc_compaction.py`, remplacer `test_compact_partition_merges_eligible_files_and_removes_originals` par :

```python
def test_compact_partition_keeps_originals_until_the_trash_is_purged():
    client = _FakeS3Client()
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        client.objects[f"{prefix}part-{i}.parquet"] = _parquet_bytes(i)
    files = [{"key": k, "size": len(v)} for k, v in client.objects.items()]

    merged = compact_partition(
        client, bucket="b", partition_prefix=prefix, files=files, size_threshold_bytes=10**9
    )

    assert merged == 3
    assert client.deleted == []  # rien d'effacé pendant la grâce
    manifests = [k for k in client.objects if k.startswith(TRASH_PREFIX)]
    assert len(manifests) == 1
    listed = json.loads(client.objects[manifests[0]])["keys"]
    assert sorted(listed) == sorted(f["key"] for f in files)
    assert sum(k.startswith(prefix) for k in client.objects) == 4  # 3 entrées + 1 fusionné


def test_purge_trash_deletes_only_manifests_older_than_the_grace():
    client = _FakeS3Client()
    client.objects["cdc/x/old.parquet"] = b"1"
    client.objects["cdc/x/new.parquet"] = b"2"
    client.objects[f"{TRASH_PREFIX}1000-a.json"] = json.dumps({"keys": ["cdc/x/old.parquet"]}).encode()
    client.objects[f"{TRASH_PREFIX}9000-b.json"] = json.dumps({"keys": ["cdc/x/new.parquet"]}).encode()

    removed = purge_trash(client, bucket="b", now=5000.0, grace_seconds=3600)

    assert removed == 1
    assert "cdc/x/old.parquet" not in client.objects
    assert f"{TRASH_PREFIX}1000-a.json" not in client.objects
    assert "cdc/x/new.parquet" in client.objects  # 9000 > 5000 - 3600 : encore en grâce
```

Ajouter `import json` et `from app.cdc.compaction import TRASH_PREFIX, purge_trash` aux imports ; si `_parquet_bytes(i)` n'existe pas dans le fichier, l'écrire à partir du patron de `test_merge_geoparquet_concatenates_and_preserves_crs` (un GeoDataFrame d'un point `Point(i, i)`, colonne `id=i`, `to_parquet` dans un `BytesIO`). Adapter `test_compact_partition_writes_merged_file_before_deleting_originals_on_crash` : l'échec simulé porte désormais sur `put_object` du manifeste (le fichier fusionné reste, les entrées aussi : doublons inoffensifs).

`core/tests/test_lake_vanished_file.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-10 : un fichier du lac effacé entre le listage et la lecture coûte une relecture,
jamais une erreur ni un « lac vide »."""

import duckdb
import pytest

from app.analytics.duckdb_conn import retry_on_vanished_file


def test_retries_once_on_a_vanished_file():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise duckdb.IOException('IO Error: No files found that match the pattern "s3://b/x"')
        return 42

    assert retry_on_vanished_file(flaky) == 42
    assert len(calls) == 2


def test_does_not_retry_other_io_errors():
    def broken():
        raise duckdb.IOException("IO Error: Permission denied")

    with pytest.raises(duckdb.IOException):
        retry_on_vanished_file(broken)


def test_second_failure_propagates():
    def gone():
        raise duckdb.HTTPException("HTTP Error: HTTP GET error on 's3://b/x' (HTTP 404)")

    with pytest.raises(duckdb.IOException):
        retry_on_vanished_file(gone)
```

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && uv run pytest tests/test_cdc_compaction.py tests/test_lake_vanished_file.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (`ImportError: cannot import name 'TRASH_PREFIX'` / `'retry_on_vanished_file'`).

- [ ] **Step 3 : vérification tiers (piège n°3)** — confirmer que `duckdb.HTTPException` hérite de `duckdb.IOException` dans la version verrouillée : `cd core && uv run python -c "import duckdb; print(issubclass(duckdb.HTTPException, duckdb.IOException))"`. Attendu `True` ; sinon attraper `(duckdb.IOException, duckdb.HTTPException)` dans l'étape 4 et consigner l'écart.

- [ ] **Step 4 : implémentation** — `core/app/cdc/compaction.py` : ajouter `import json`, `import time` et, sous `CDC_PREFIX` :

```python
# DATA-10 : les entrées fusionnées ne sont effacées qu'après une grâce, pour qu'un lecteur
# qui a listé la partition avant la fusion ne lise jamais un fichier disparu. Hors de `cdc/` :
# jamais listé comme partition. ponytail: grâce fixe ; un run plus long est couvert par
# retry_on_vanished_file (une relecture), un vrai instantané = DuckLake (post-1.0).
TRASH_PREFIX = "cdc-trash/"
TRASH_GRACE_SECONDS = 3600


def _trash(client, *, bucket: str, keys: list[str]) -> None:
    name = f"{TRASH_PREFIX}{int(time.time())}-{uuid.uuid4().hex}.json"
    storage.upload_bytes(client, bucket=bucket, key=name, data=json.dumps({"keys": keys}).encode())


def purge_trash(
    client, *, bucket: str, now: float, grace_seconds: int = TRASH_GRACE_SECONDS
) -> int:
    removed = 0
    for obj in storage.list_objects(client, bucket=bucket, prefix=TRASH_PREFIX):
        stamp = obj["key"][len(TRASH_PREFIX) :].split("-", 1)[0]
        if not stamp.isdigit() or int(stamp) > now - grace_seconds:
            continue
        keys = json.loads(download_object(client, bucket=bucket, key=obj["key"]))["keys"]
        storage.delete_objects(client, bucket=bucket, keys=keys)
        storage.delete_objects(client, bucket=bucket, keys=[obj["key"]])
        removed += len(keys)
    return removed
```

Dans `compact_partition`, remplacer `storage.delete_objects(client, bucket=bucket, keys=[f["key"] for f in to_merge])` par `_trash(client, bucket=bucket, keys=[f["key"] for f in to_merge])`. Dans `run_compaction_cycle`, en première instruction : `files_trashed = purge_trash(client, bucket=bucket, now=time.time())` ; ajouter `files_trashed: int = 0` au dataclass `CompactionReport` (en dernier champ, avec défaut) et le passer au constructeur final. Mettre à jour la docstring du module : « le fichier fusionné est écrit, puis ses entrées sont inscrites à la corbeille (`cdc-trash/`) et effacées au premier cycle après `TRASH_GRACE_SECONDS` ». Vérifier que `storage.list_objects` renvoie bien des dicts à clé `"key"` (sinon adapter au nom réel, cf. `group_by_partition`).

`core/app/analytics/duckdb_conn.py` : ajouter `import logging`, `from collections.abc import Callable`, `from typing import TypeVar`, puis :

```python
_T = TypeVar("_T")
_VANISHED = ("no files found", "http 404", "nosuchkey", "not found")
logger = logging.getLogger(__name__)


def retry_on_vanished_file(fn: Callable[[], _T]) -> _T:
    """DATA-10 : une compaction peut effacer un fichier listé par un glob en cours de
    lecture (après sa grâce). Une seule relecture : le glob est réévalué."""
    try:
        return fn()
    except duckdb.IOException as exc:
        if not any(m in str(exc).lower() for m in _VANISHED):
            raise
        logger.info("lac : fichier disparu pendant la lecture, relecture unique (%s)", exc)
        return fn()
```

Brancher aux quatre points de lecture, sans changer la requête : dans `aggregate.py:764` et `:825`, `profile.py:126`, envelopper l'appel `conn.execute(...).fetchall()` (ou équivalent) déjà présent dans le bloc `with statement_timeout(conn):` par `retry_on_vanished_file(lambda: conn.execute(sql, params).fetchall())` (garder les noms de variables réels du site) ; même chose pour l'exécution de la requête analyste dans `sql_sandbox.py`. Dans `snapshot.py`, envelopper la lecture des fichiers bruts (l.143-152) avant le `except duckdb.IOException` existant : une `IOException` qui survit à la relecture reste « lac vide » (comportement inchangé pour un lac réellement vide).

- [ ] **Step 5 : falsification** — remettre `storage.delete_objects(...)` à la place de `_trash(...)` : `test_compact_partition_keeps_originals_until_the_trash_is_purged` échoue. Retirer `"no files found"` de `_VANISHED` : `test_retries_once_on_a_vanished_file` échoue. Restaurer.

- [ ] **Step 6 : tests verts**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_cdc_compaction.py tests/test_lake_vanished_file.py tests/test_cdc_jobs.py tests/test_analytics_aggregate.py tests/test_analytics_sql_sandbox.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: PASS (si `tests/test_analytics_aggregate.py` porte un autre nom, prendre le fichier de test d'`aggregate.py` : `ls core/tests | grep aggregate`).

- [ ] **Step 7 : commit**

```bash
git add core/app/cdc/compaction.py core/app/analytics/duckdb_conn.py core/app/analytics/aggregate.py core/app/analytics/profile.py core/app/analytics/sql_sandbox.py core/app/analytics/snapshot.py core/tests/test_cdc_compaction.py core/tests/test_lake_vanished_file.py
git commit -m "fix(lac): corbeille différée à la compaction et relecture unique sur fichier disparu (DATA-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : import en flux depuis le disque, sans copie mémoire du fichier (DATA-17)

**Constats :** DATA-17 (reste d'AUD-014 : `ingestion/tasks.py:128` charge jusqu'à 512 Mo en `bytes` via `download_object`, puis chaque parseur texte le décode en `str` : 2 copies dans un worker de 2 Go).

**Files:**
- Modify: `core/app/ingestion/storage.py` (nouvelle `download_object_to_file`)
- Modify: `core/app/ingestion/parsers.py` (type `Source`, `_temp_file`, `parse_geojson`, `parse_csv_latlon`, `parse_jsonlines`, `parse_xlsx_sheet`, `_is_geoparquet_from_bytes`, `parse_geoparquet`, `parse_parquet_tabular`, `parse_xml_generic`, `_find_repeated_path`)
- Modify: `core/app/ingestion/importer.py:270-330,374-390,608-641` (`content: bytes` → `content: Source`)
- Modify: `core/app/ingestion/tasks.py:127-129`
- Test: `core/tests/test_ingestion_stream_from_disk.py` (nouveau)

**Interfaces:**
- Produit : `parsers.Source = bytes | pathlib.Path` ; tout parseur public accepte un `Source` (les appelants `bytes` existants — inspection, tests — restent valides).
- Produit : `storage.download_object_to_file(client, *, bucket: str, key: str, dest: pathlib.Path, max_bytes: int | None = None) -> pathlib.Path` (lève `ObjectTooLarge` comme `download_object`).
- Produit : `run_import(..., content: Source, ...)`, `run_append(..., content: Source, ...)` (signature inchangée sinon).

- [ ] **Step 1 : tests rouges** — `core/tests/test_ingestion_stream_from_disk.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""DATA-17 : un fichier importé est lu depuis le disque, jamais chargé en mémoire."""

import json
import tracemalloc
from pathlib import Path

from app.ingestion import parsers
from app.ingestion.parsers import GeometryMode
from app.ingestion.storage import download_object_to_file


def _csv(path: Path, rows: int) -> Path:
    with path.open("w", encoding="utf-8") as f:
        f.write("lat,lon,name\n")
        for i in range(rows):
            f.write(f"45.{i % 1000:03d},4.{i % 1000:03d},{'x' * 40}{i}\n")
    return path


def _peak_while(gen) -> tuple[int, int]:
    tracemalloc.start()
    n = sum(1 for _ in gen)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return n, peak


def test_csv_from_path_streams(tmp_path):
    path = _csv(tmp_path / "big.csv", 200_000)  # ~12 Mo
    n, peak = _peak_while(parsers.parse_csv_latlon(path, GeometryMode(kind="latlon")))
    assert n == 200_000
    assert peak < path.stat().st_size / 4  # un fichier en mémoire dépasserait sa taille


def test_jsonlines_from_path_streams(tmp_path):
    path = tmp_path / "big.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for i in range(100_000):
            f.write(json.dumps({"lat": 45.0, "lon": 4.0, "name": "y" * 60, "i": i}) + "\n")
    n, peak = _peak_while(parsers.parse_jsonlines(path, GeometryMode(kind="latlon")))
    assert n == 100_000
    assert peak < path.stat().st_size / 4


def test_bytes_and_path_give_the_same_rows(tmp_path):
    path = _csv(tmp_path / "small.csv", 10)
    mode = GeometryMode(kind="latlon")
    as_bytes = [p for _, p in parsers.parse_csv_latlon(path.read_bytes(), mode)]
    as_path = [p for _, p in parsers.parse_csv_latlon(path, mode)]
    assert as_bytes == as_path


def test_gpkg_signature_still_checked_from_path(tmp_path):
    fake = tmp_path / "x.gpkg"
    fake.write_bytes(b"<OGRVRTDataSource>")
    try:
        list(parsers.parse_gpkg(fake))
    except parsers.IngestionParseError as exc:
        assert "VRT" in str(exc)
    else:
        raise AssertionError("VRT accepté depuis un chemin")


class _Body:
    def __init__(self, data: bytes):
        self._data, self._pos = data, 0

    def read(self, n=-1):
        chunk = self._data[self._pos :] if n < 0 else self._data[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk


class _S3:
    def __init__(self, data: bytes):
        self.data = data

    def head_object(self, Bucket, Key):  # noqa: N803
        return {"ContentLength": len(self.data)}

    def get_object(self, Bucket, Key):  # noqa: N803
        return {"Body": _Body(self.data)}


def test_download_object_to_file_copies_by_chunks(tmp_path):
    dest = download_object_to_file(_S3(b"a" * 3_000_000), bucket="b", key="k", dest=tmp_path / "f.csv")
    assert dest.stat().st_size == 3_000_000
```

Vérifier le constructeur réel de `GeometryMode` (`grep -n "class GeometryMode" -A10 core/app/ingestion/parsers.py`) et adapter `GeometryMode(kind="latlon")` à sa forme réelle (mode d'auto-détection lat/lon).

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && uv run pytest tests/test_ingestion_stream_from_disk.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (`ImportError: download_object_to_file`, puis `AttributeError: 'PosixPath' object has no attribute 'decode'`).

- [ ] **Step 3 : implémentation** — `storage.py`, sous `download_object` :

```python
def download_object_to_file(
    client, *, bucket: str, key: str, dest: Path, max_bytes: int | None = None
) -> Path:
    """DATA-17 : copie par blocs de 1 Mio vers `dest` (jamais tout le fichier en mémoire)."""
    if max_bytes is not None:
        size = client.head_object(Bucket=bucket, Key=key)["ContentLength"]
        if size > max_bytes:
            raise ObjectTooLarge(f"fichier trop volumineux ({size} > {max_bytes} octets)")
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    with dest.open("wb") as out:
        while chunk := body.read(1024 * 1024):
            out.write(chunk)
    return dest
```

(`from pathlib import Path` en tête.) `parsers.py` : en tête, `from pathlib import Path` et `Source = bytes | Path`, puis les helpers :

```python
def _head(src: Source, n: int = 4096) -> bytes:
    if isinstance(src, Path):
        with src.open("rb") as f:
            return f.read(n)
    return src[:n]


def _open_text(src: Source):
    """Texte UTF-8 (BOM toléré) ligne à ligne, depuis un fichier ou des octets."""
    if isinstance(src, Path):
        return src.open(encoding="utf-8-sig", newline="")
    return io.StringIO(src.decode("utf-8-sig"), newline="")
```

`_reject_vrt_and_check_signature(content, suffix)` lit `_head(content)` au lieu de `content[:4096]`/`content.startswith(...)`, et ouvre le zip par `zipfile.ZipFile(content if isinstance(content, Path) else io.BytesIO(content))` ; même changement dans `_zip_dataset_path`. `_temp_file(content, suffix)` : si `content` est un `Path`, valider le suffixe et la signature puis **céder un lien symbolique** portant le suffixe (GDAL choisit le driver sur l'extension) :

```python
    if isinstance(content, Path):
        with tempfile.TemporaryDirectory() as d:
            link = Path(d) / f"source{suffix}"
            link.symlink_to(content)
            yield str(link)
        return
```

Parseurs texte : `parse_csv_latlon` lit l'en-tête et le séparateur sur `_head(src, 65536).decode("utf-8-sig", errors="ignore")` puis `csv.DictReader(_open_text(src), delimiter=...)` (fichier fermé dans un `with` autour de la boucle) ; `UnicodeDecodeError` levée pendant l'itération → `IngestionParseError("encodage invalide, attendu UTF-8")`. `parse_jsonlines` itère `for i, line in enumerate(_open_text(src), start=1)` au lieu de `text.splitlines()`. `parse_geojson` : `text = src.read_text(encoding="utf-8-sig") if isinstance(src, Path) else src.decode("utf-8-sig")` avec le commentaire `# ponytail: GeoJSON décodé en une str (1 copie au lieu de 2) ; un scanner sur mmap si un import le justifie`. `parse_xlsx_sheet`/`read_xlsx_header_fields`/`list_xlsx_sheets` : `load_workbook(src if isinstance(src, Path) else io.BytesIO(src), ...)`. Parquet (`_is_geoparquet_from_bytes`, `parse_geoparquet`, `parse_parquet_tabular`) et XML (`_find_repeated_path`, `parse_xml_generic` : `iterparse(src if isinstance(src, Path) else io.BytesIO(src), ...)`) : même patron. Les parseurs GDAL (`parse_gpkg`, `parse_flatgeobuf`, `parse_shapefile_zip`, `parse_filegdb_zip`, `parse_dxf`, `parse_dgn`, `parse_kml`, `parse_gml`) n'ont qu'à changer leur annotation `content: bytes` → `content: Source` (ils passent déjà par `_temp_file`). `importer.py` : annotations `content: Source` ; `decimal_comma = sniff_delimiter(content.decode("utf-8-sig"))` (l.322) devient `sniff_delimiter(parsers._head(content, 65536).decode("utf-8-sig", errors="ignore"))`.

`tasks.py:127-129` : remplacer le téléchargement par

```python
        s3 = _make_s3_client_from_env()
        workdir = tempfile.TemporaryDirectory(prefix="ingest-")
        content = download_object_to_file(
            s3,
            bucket=_uploads_bucket(),
            key=source_key,
            dest=Path(workdir.name) / Path(filename).name,
            max_bytes=max_upload_bytes(),
        )
```

et ajouter `workdir.cleanup()` dans un `finally` qui englobe tout le reste du corps de la tâche (annulation, import, ajout, erreur). Imports : `tempfile`, `from pathlib import Path`, `download_object_to_file`. Le fichier temporaire va dans le `TMPDIR` du worker : en Helm, `/scratch` (emptyDir) — vérifier que `TMPDIR=/scratch` est posé sur le conteneur worker (`grep -n TMPDIR deploy/helm/geostudio/templates/worker.yaml docker-compose.yml`) ; s'il ne l'est pas, l'ajouter à l'`env:` du worker Helm (une ligne) et le consigner.

- [ ] **Step 4 : falsification** — dans `parse_csv_latlon`, remplacer `_open_text(src)` par `io.StringIO(src.read_text())` : `test_csv_from_path_streams` échoue (pic ≥ taille). Restaurer.

- [ ] **Step 5 : tests verts**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_ingestion_stream_from_disk.py tests/test_ingestion_parsers.py tests/test_ingestion_gdal_formats.py tests/test_ingestion_tasks.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: PASS (noms réels des fichiers : `ls core/tests | grep ingestion` ; prendre ceux des parseurs, des formats GDAL et des tâches).

- [ ] **Step 6 : commit**

```bash
git add core/app/ingestion/storage.py core/app/ingestion/parsers.py core/app/ingestion/importer.py core/app/ingestion/tasks.py core/tests/test_ingestion_stream_from_disk.py
git commit -m "perf(ingestion): fichier importé lu en flux depuis le disque du worker (DATA-17)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : vivacité du worker locale au processus (OPS-14)

**Constats :** OPS-14 (`healthcheck_worker_stalled.py:40-53` échoue si la base est injoignable ou si un job est bloqué sur **n'importe quel** worker ; en Helm cette sonde est la `livenessProbe` (`worker.yaml:39-50`) : une panne Postgres ou un worker tué par OOM redémarre tous les workers sains).

**Conception :** le worker est lancé par `scripts/run_worker.py` (mêmes options que le CLI procrastinate) qui fait tourner, dans la boucle du worker, une tâche asyncio qui touche un fichier de battement toutes les 10 s. La liveness Helm ne lit que ce fichier (boucle bloquée ⇒ fichier périmé ⇒ redémarrage de **ce** pod). La sonde « jobs bloqués » et `procrastinate healthchecks` restent dans le `healthcheck` compose (qui ne redémarre rien : statut lisible) et ne sont plus jamais une liveness.

**Files:**
- Create: `core/scripts/run_worker.py`, `core/scripts/healthcheck_worker_alive.py`
- Modify: `docker-compose.yml` (`command:` et `healthcheck:` de `worker`, `export-worker`, `etl-worker`)
- Modify: `deploy/helm/geostudio/templates/worker.yaml` (commande, `startupProbe`/`livenessProbe`), `deploy/helm/geostudio/templates/etl-worker.yaml` (posé par v0.4-E tâche 6 ; même changement)
- Test: `core/tests/test_worker_liveness.py` (nouveau)

**Interfaces:**
- Produit : `python -m scripts.run_worker -c N --shutdown-graceful-timeout S -q a,b` (options identiques au CLI) ; `scripts.run_worker.HEARTBEAT_FILE = Path("/tmp/geostudio-worker.alive")`, `beat(path: Path, interval: float, stop: asyncio.Event | None = None) -> Coroutine` ; `python -m scripts.healthcheck_worker_alive` (0 si battement < 60 s, sinon 1) ; `scripts.healthcheck_worker_alive.is_alive(path: Path, now: float, max_age: float = 60.0) -> bool`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_worker_liveness.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""OPS-14 : la liveness d'un worker ne dépend ni de la base ni des autres réplicas."""

import asyncio
import os
import pathlib
import re

import yaml

from scripts.healthcheck_worker_alive import is_alive
from scripts.run_worker import beat, parse_args

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_is_alive_reads_only_the_local_heartbeat(tmp_path):
    hb = tmp_path / "alive"
    assert not is_alive(hb, now=1000.0)  # jamais battu
    hb.touch()
    os.utime(hb, (1000.0, 1000.0))
    assert is_alive(hb, now=1030.0)
    assert not is_alive(hb, now=1061.0)


def test_beat_touches_the_file_until_stopped(tmp_path):
    hb = tmp_path / "alive"

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(beat(hb, interval=0.01, stop=stop))
        await asyncio.sleep(0.05)
        stop.set()
        await task

    asyncio.run(scenario())
    assert hb.exists()


def test_parse_args_mirrors_the_procrastinate_cli():
    args = parse_args(["-c", "4", "--shutdown-graceful-timeout", "270", "-q", "a,b"])
    assert (args.concurrency, args.shutdown_graceful_timeout, args.queues) == (4, 270.0, ["a", "b"])


def _services():
    return yaml.safe_load((REPO / "docker-compose.yml").read_text())["services"]


def test_every_compose_worker_runs_through_run_worker():
    workers = {n: s for n, s in _services().items() if "procrastinate" in str(s.get("command", "")) or "run_worker" in str(s.get("command", ""))}
    assert {"worker", "export-worker"} <= set(workers)
    for name, svc in workers.items():
        cmd = str(svc["command"])
        assert "scripts.run_worker" in cmd and "procrastinate --app app.jobs.app worker" not in cmd, name
        assert "healthcheck_worker_alive" in str(svc["healthcheck"]["test"]), name


def test_helm_liveness_is_the_local_heartbeat_only():
    for tpl in ("worker.yaml", "etl-worker.yaml"):
        path = REPO / "deploy/helm/geostudio/templates" / tpl
        if not path.exists():
            continue
        text = path.read_text()
        live = re.search(r"livenessProbe:\s*\n(?P<body>(?:\s{12,}.*\n)+)", text)
        assert live, tpl
        body = live["body"]
        assert "healthcheck_worker_alive" in body, tpl
        assert "healthcheck_worker_stalled" not in body and "healthchecks" not in body, tpl
        assert "scripts.run_worker" in text, tpl
```

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && uv run pytest tests/test_worker_liveness.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (`ModuleNotFoundError: scripts.healthcheck_worker_alive`).

- [ ] **Step 3 : implémentation** — `core/scripts/run_worker.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Lance le worker procrastinate (mêmes options que `procrastinate worker`) avec un fichier
de battement local (OPS-14) : la liveness lit ce fichier, jamais la base ni les autres
réplicas. Boucle d'événements bloquée = fichier périmé = redémarrage de CE worker.

Usage : python -m scripts.run_worker -c 4 --shutdown-graceful-timeout 270 -q ingestion,etl"""

import argparse
import asyncio
import contextlib
import sys
from pathlib import Path

HEARTBEAT_FILE = Path("/tmp/geostudio-worker.alive")
HEARTBEAT_INTERVAL_S = 10.0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="run_worker")
    p.add_argument("-c", "--concurrency", type=int, default=1)
    p.add_argument("--shutdown-graceful-timeout", type=float, default=None)
    p.add_argument("-q", "--queues", type=lambda s: [q for q in s.split(",") if q], default=None)
    return p.parse_args(argv)


async def beat(path: Path, interval: float = HEARTBEAT_INTERVAL_S, stop: asyncio.Event | None = None) -> None:
    stop = stop or asyncio.Event()
    while not stop.is_set():
        path.touch()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)


async def _main(args: argparse.Namespace) -> None:
    from app.jobs import app

    async with app.open_async():
        heartbeat = asyncio.create_task(beat(HEARTBEAT_FILE))
        try:
            await app.run_worker_async(
                queues=args.queues,
                concurrency=args.concurrency,
                shutdown_graceful_timeout=args.shutdown_graceful_timeout,
            )
        finally:
            heartbeat.cancel()


if __name__ == "__main__":
    asyncio.run(_main(parse_args(sys.argv[1:])))
```

`core/scripts/healthcheck_worker_alive.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Liveness d'un worker (OPS-14) : 0 si le battement local (scripts.run_worker) a moins de
60 s, sinon 1. Ne touche ni la base ni les autres réplicas."""

import sys
import time
from pathlib import Path

from scripts.run_worker import HEARTBEAT_FILE


def is_alive(path: Path, now: float, max_age: float = 60.0) -> bool:
    try:
        return now - path.stat().st_mtime < max_age
    except FileNotFoundError:
        return False


if __name__ == "__main__":
    sys.exit(0 if is_alive(HEARTBEAT_FILE, time.time()) else 1)
```

Vérification tiers (piège n°3) : confirmer les noms de paramètres de `App.run_worker_async` (`queues`, `concurrency`, `shutdown_graceful_timeout`) et l'installation des gestionnaires de signaux par défaut (`install_signal_handlers=True`) dans `procrastinate/worker.py` de la version verrouillée ; consigner tout écart.

`docker-compose.yml` : dans la commande de `worker`, remplacer `exec python -m procrastinate --app app.jobs.app worker` par `exec python -m scripts.run_worker` (les options `-c`, `--shutdown-graceful-timeout`, `-q` restent identiques, **sur la même ligne**, cf. j05b-006) ; même chose pour `export-worker` (`command: python -m scripts.run_worker --shutdown-graceful-timeout … -q export`) et pour `etl-worker`. Healthcheck des trois services :

```yaml
      test: [
          "CMD-SHELL",
          "python -m scripts.healthcheck_worker_alive && python -m procrastinate --app app.jobs.app healthchecks && python -m scripts.healthcheck_worker_stalled",
        ]
```

avec, au-dessus, le commentaire : « OPS-14 : en compose, un `unhealthy` ne redémarre rien (statut lisible : base, jobs bloqués) ; la liveness Helm ne lit que le battement local. »

Helm `worker.yaml` : commande `… && exec python -m scripts.run_worker -c {{ .Values.worker.concurrency }} --shutdown-graceful-timeout … -q …` ; remplacer l'ancre `&probe` partagée par deux sondes distinctes :

```yaml
          # OPS-14 : la liveness ne lit que le battement local (jamais la base ni les autres
          # réplicas : une panne Postgres ne doit pas redémarrer tous les workers).
          startupProbe:
            exec:
              command: ["python", "-m", "scripts.healthcheck_worker_alive"]
            periodSeconds: 10
            timeoutSeconds: 5
            failureThreshold: 12
          livenessProbe:
            exec:
              command: ["python", "-m", "scripts.healthcheck_worker_alive"]
            periodSeconds: 30
            timeoutSeconds: 5
            failureThreshold: 3
```

Même changement dans `etl-worker.yaml`. Mettre à jour la docstring de `healthcheck_worker_stalled.py` : « sonde de **statut** (healthcheck compose), jamais une liveness (OPS-14) ».

- [ ] **Step 4 : falsification** — remettre `healthcheck_worker_stalled` dans la `livenessProbe` Helm : `test_helm_liveness_is_the_local_heartbeat_only` échoue. Restaurer.

- [ ] **Step 5 : tests verts**

Run: `cd core && uv run pytest tests/test_worker_liveness.py tests/test_deployability.py tests/test_helm_chart.py -q --basetemp=$SCRATCH/pt-v06l` puis `helm lint deploy/helm/geostudio` et `docker compose config -q`.
Expected: PASS ; `test_deployability.py` peut contenir une règle qui exigeait la commande procrastinate littérale (`test_sh_c_commands_have_no_orphan_option_line`, règle de sonde worker) : l'adapter au nouveau nom de module, sans en affaiblir le sens. (`ls core/tests | grep -i helm` pour le nom réel du test Helm.)

- [ ] **Step 6 : commit**

```bash
git add core/scripts/run_worker.py core/scripts/healthcheck_worker_alive.py core/scripts/healthcheck_worker_stalled.py docker-compose.yml deploy/helm/geostudio/templates/worker.yaml deploy/helm/geostudio/templates/etl-worker.yaml core/tests/test_worker_liveness.py core/tests/test_deployability.py
git commit -m "fix(deploy): liveness du worker sur un battement local, plus sur la base (OPS-14)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : images tierces épinglées par digest, Dependabot sans bruit, backlog de la chaîne d'approvisionnement (OPS-18, OPS-20, SEC-25)

**Constats :** OPS-18 (images tierces du compose par tag seul : pgbouncer, valhalla, otel-lgtm, postgres-exporter, busybox, keycloak, traefik, docker-socket-proxy, tailscale ; REV-392 partiel) ; OPS-20 (reliquat après v0.4-C tâche 19 : 1 run CI sur 2 rouge, surtout des PR Dependabot de `desktop-etl` gelé) ; SEC-25 (REV-391 « ouvert » alors que cosign est vert depuis v0.2.0 ; REV-393 postgis ; tag local `v0.1.0` d'avant réécriture).

**Files:**
- Modify: `docker-compose.yml` (l.55, 876, 905, 963, 991, 1001, 1010, 1128 à date ; relire), `docker-compose.prod.yml` (l.354, 364), et toute surcouche `deploy/ingress/*.yml` qui déclare une image tierce (posées par v0.4-C tâche 4)
- Modify: `.github/dependabot.yml` (entrées `cargo` et `npm` de `desktop-etl` retirées, groupe `uv`)
- Modify: `docs/revue/2026-09-04-backlog.md` (REV-391, REV-392, REV-393)
- Test: `core/tests/test_third_party_images.py` (nouveau)

**Interfaces:**
- Produit : règle « toute image hors `ghcr.io/tlenenao/` déclarée dans un compose du dépôt porte `:<tag>@sha256:<64 hex>` ». Dependabot `docker-compose` (déjà configuré) met à jour tag + digest ensemble.

- [ ] **Step 1 : test rouge** — `core/tests/test_third_party_images.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""OPS-18 / REV-392 : images tierces des compose épinglées par tag ET digest."""

import pathlib
import re

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
PINNED = re.compile(r"^[\w.\-/]+(:[\w.\-]+)@sha256:[0-9a-f]{64}$")


def _compose_files():
    yield from sorted(REPO.glob("docker-compose*.yml"))
    yield from sorted((REPO / "deploy").rglob("*.yml"))


def _third_party_images():
    for path in _compose_files():
        doc = yaml.safe_load(path.read_text()) or {}
        for name, svc in (doc.get("services") or {}).items():
            image = (svc or {}).get("image")
            if image and not image.startswith("ghcr.io/tlenenao/") and "${" not in image:
                yield path.relative_to(REPO), name, image


def test_third_party_images_are_pinned_by_tag_and_digest():
    bad = [f"{p}:{n} -> {i}" for p, n, i in _third_party_images() if not PINNED.match(i)]
    assert bad == []


def test_there_are_third_party_images_to_check():
    assert len(list(_third_party_images())) >= 9  # garde contre un glob qui ne voit plus rien


def test_dependabot_no_longer_watches_frozen_desktop():
    text = (REPO / ".github/dependabot.yml").read_text()
    assert "/desktop-etl" not in text
```

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && uv run pytest tests/test_third_party_images.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (9+ images sans digest ; `/desktop-etl` présent).

- [ ] **Step 3 : relever les digests (piège n°3 : la valeur vient du registre, jamais de la mémoire)** — pour chaque image listée par le test, sans tirer l'image :

```bash
for img in edoburu/pgbouncer:v1.26.1-p0 ghcr.io/gis-ops/docker-valhalla/valhalla:3.5.1 grafana/otel-lgtm:0.42.0 \
  prometheuscommunity/postgres-exporter:v0.20.1 busybox:1.38.0 quay.io/keycloak/keycloak:26.8.2 traefik:v3.7.13 \
  tecnativa/docker-socket-proxy:0.3.0 tailscale/tailscale:v1.102.3; do
  printf '%s@%s\n' "$img" "$(docker buildx imagetools inspect "$img" --format '{{json .Manifest}}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["digest"])')"
done
```

(Prendre la liste **réelle** sortie par le test de l'étape 2, pas celle-ci si elle a changé.) Le digest retenu est celui de l'**index multi-arch** (manifest list), pas d'une architecture : le portage arm64 (OCI) en dépend.

- [ ] **Step 4 : implémentation** — réécrire chaque ligne `image:` en `image: <nom>:<tag>@sha256:<digest>`. `.github/dependabot.yml` : supprimer les entrées `package-ecosystem: "cargo"` (`/desktop-etl/src-tauri`) et `npm` (`/desktop-etl/e2e`) avec un commentaire « desktop-etl gelé (v0.4-C tâche 19) : ses PR Dependabot étaient la moitié des runs CI rouges (OPS-20) » ; dans l'entrée `uv`, ajouter

```yaml
    # OPS-20 : une PR hebdomadaire au lieu d'une par paquet (groups/patterns est supporté
    # pour uv ; seule l'option dependency-type ne l'est pas, cf. commentaire ci-dessus).
    groups:
      core-python:
        patterns: ["*"]
```

Backlog : REV-391 → `fermé` (« cosign signé et vérifié sur la release v0.2.0 du 2026-12-05 : `gh run list --workflow release.yml` ; vérification consommateur par `scripts/install.sh`/`upgrade.sh` depuis v0.4-C ») après avoir relancé la commande et collé l'identifiant du run vert ; REV-392 → `fermé` (« FROM des Dockerfile et images tierces des compose épinglés par digest, Dependabot docker + docker-compose ») ; REV-393 → `fermé par décision` (« postgis : entrypoint officiel root → `gosu postgres` après `chown` du volume, patron standard de l'image amont ; minio/titiler non-root ; limite assumée consignée dans `SECURITY.md` » — ajouter cette ligne à la section durcissement de `SECURITY.md`).

- [ ] **Step 5 : falsification** — retirer le digest d'une seule image : `test_third_party_images_are_pinned_by_tag_and_digest` échoue en la nommant. Restaurer.

- [ ] **Step 6 : tests verts**

Run: `cd core && uv run pytest tests/test_third_party_images.py tests/test_deployability.py tests/test_release_workflows.py -q --basetemp=$SCRATCH/pt-v06l` puis `docker compose config -q` et `docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q`.
Expected: PASS ; `config` sans erreur (un digest mal formé y échoue).

- [ ] **Step 7 : commit** (le tag local `v0.1.0` n'est **pas** modifié par l'agent : action du contrôleur en tâche 25)

```bash
git add docker-compose.yml docker-compose.prod.yml deploy/ingress .github/dependabot.yml docs/revue/2026-09-04-backlog.md SECURITY.md core/tests/test_third_party_images.py
git commit -m "build(deploy): images tierces épinglées par digest, Dependabot sans desktop gelé (OPS-18, OPS-20, SEC-25)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : instantané du schéma v0.2.0 (révision 0180), prouvé identique à la chaîne (CORE-24, 1/2)

**Constats :** CORE-24 (91 révisions, ~40 tests de migrations qui rejouent la chaîne depuis la base vide ; des instances v0.1/v0.2 existent : fusion destructive exclue).

**Recommandation (tranchée ici, ADR 0036 en tâche 7) : oui, rebaser.** D14 fixe le plancher à v0.2.0, dont la tête Alembic est `0180` (`git ls-tree v0.2.0 core/alembic/versions/` : dernière révision `0180_user_locale_timezone.py`). On remplace `0001`→`0180` par **une seule révision qui garde l'identifiant `0180`** et crée d'un coup le schéma de v0.2.0 : une instance v0.2.0 (déjà en `0180`) ne rejoue rien et continue sur `0190`+ ; une installation neuve exécute un seul script ; une instance < v0.2.0 est refusée avec un message clair. Gains : installation et CI plus rapides (chaque test de migration rejouait 90 révisions), ~38 fichiers de tests de migrations historiques supprimés, plus de `downgrade()` historiques à maintenir. Risque principal (schéma rebasé ≠ schéma de la chaîne) couvert par la preuve de cette tâche et par `test_model_alembic_parity.py`.

**Files:**
- Create: `core/scripts/dump_baseline_schema.py`
- Create: `core/alembic/baseline/v0_2_0_schema.sql`, `core/alembic/baseline/v0_2_0_data.sql` (générés)
- Test: `core/tests/test_baseline_schema.py` (nouveau)

**Interfaces:**
- Produit : `dump_baseline_schema.normalize(sql: str) -> str` ; `dump_baseline_schema.dump(url: str, *, data: bool) -> str` (appelle `pg_dump`, binaire donné par la variable de shell `PG_DUMP`, défaut `pg_dump`) ; `main(argv)` (`--write` : migre une base jetable à `0180` puis écrit les deux fichiers).
- Produit : `ROLES_PRELUDE: str` (blocs `DO … CREATE ROLE gis_rls / gis_rls_masked NOLOGIN` repris de 0008/0042, rôles de cluster absents de `pg_dump`).

- [ ] **Step 1 : test rouge** — `core/tests/test_baseline_schema.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-24 : l'instantané v0.2.0 recrée exactement le schéma de la chaîne 0001→0180."""

import pytest
import sqlalchemy as sa

from alembic import command
from scripts import dump_baseline_schema as dbs
from tests.test_migrations_p09 import _cfg
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway


def test_normalize_drops_noise_and_keeps_ddl():
    raw = (
        "\\restrict abc\n-- comment\nSET statement_timeout = 0;\n"
        "SELECT pg_catalog.set_config('search_path', '', false);\n"
        "CREATE TABLE public.t (id integer);\nALTER TABLE public.t OWNER TO gis;\n\n\n"
        "GRANT SELECT ON TABLE public.t TO gis_rls;\n\\unrestrict abc\n"
    )
    assert dbs.normalize(raw) == (
        "CREATE TABLE public.t (id integer);\n\nGRANT SELECT ON TABLE public.t TO gis_rls;\n"
    )


def test_snapshot_equals_the_chain(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), "0180")
    from_chain = dbs.normalize(dbs.dump(url, data=False))
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        for ext in ("postgis", "vector", "pg_trgm"):
            conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
    dbs.apply_snapshot(url)
    assert dbs.normalize(dbs.dump(url, data=False)) == from_chain
```

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_baseline_schema.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (`ImportError: scripts.dump_baseline_schema`).

- [ ] **Step 3 : vérification tiers (piège n°3)** — `pg_dump` doit être de la même version majeure que le serveur : `docker exec gs-v1-test pg_dump --version` et `psql … -c 'show server_version'`. Le script s'appelle donc avec `PG_DUMP="docker exec -i gs-v1-test pg_dump"` ; l'URL passée à `pg_dump` est alors celle vue **depuis le conteneur** (`postgresql://gis:gis@localhost:5432/<base>`) : le script remplace le port hôte `5433` par `5432` quand `PG_DUMP` commence par `docker exec`. Vérifier aussi si ce `pg_dump` émet les lignes `\restrict`/`\unrestrict` (correctif CVE-2025-8714, 16.10+) : `normalize` les retire de toute façon.

- [ ] **Step 4 : implémentation** — `core/scripts/dump_baseline_schema.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-24 : instantané du schéma de v0.2.0 (révision 0180), source de la révision de base.

Usage (une fois, puis commit des deux fichiers) :
  cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" \
    CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt \
    PYTHONPATH=. uv run python scripts/dump_baseline_schema.py --write
"""

import os
import re
import shlex
import subprocess
import sys
import uuid
from pathlib import Path

import sqlalchemy as sa

BASELINE = Path(__file__).resolve().parents[1] / "alembic/baseline"
SCHEMA_SQL = BASELINE / "v0_2_0_schema.sql"
DATA_SQL = BASELINE / "v0_2_0_data.sql"

ROLES_PRELUDE = (
    "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gis_rls') "
    "THEN CREATE ROLE gis_rls NOLOGIN; END IF; END $$;\n"
    "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gis_rls_masked') "
    "THEN CREATE ROLE gis_rls_masked NOLOGIN; END IF; END $$;\n"
)

_DROP = re.compile(
    r"^(\\|--|SET |SELECT pg_catalog\.set_config|CREATE SCHEMA public|COMMENT ON SCHEMA public)"
    r"|OWNER TO "
)


def normalize(sql: str) -> str:
    kept = [line for line in sql.splitlines() if not _DROP.search(line)]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip("\n")
    return text + "\n"


def _pg_url(url: str) -> str:
    url = url.replace("postgresql+psycopg://", "postgresql://")
    if os.environ.get("PG_DUMP", "pg_dump").startswith("docker exec"):
        url = url.replace(":5433/", ":5432/")
    return url


def dump(url: str, *, data: bool) -> str:
    cmd = shlex.split(os.environ.get("PG_DUMP", "pg_dump")) + [
        "--data-only" if data else "--schema-only",
        "--no-owner",
        "--schema=public",
        "--exclude-table=public.alembic_version",
        "--exclude-table=public.spatial_ref_sys",
        _pg_url(url),
    ]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def apply_snapshot(url: str) -> None:
    """Exécute le prélude des rôles, le schéma puis les données (même chemin que la révision)."""
    import psycopg

    with psycopg.connect(_pg_url(url).replace(":5432/", ":5433/") if "docker" in os.environ.get("PG_DUMP", "") else _pg_url(url), autocommit=True) as conn:
        conn.execute(ROLES_PRELUDE)
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        data = DATA_SQL.read_text(encoding="utf-8")
        if data.strip():
            conn.execute(data)


def main(argv: list[str]) -> int:
    if "--write" not in argv:
        print(__doc__)
        return 2
    from alembic import command
    from tests.test_migrations_p09 import _cfg

    base = os.environ["CORE_TEST_DATABASE_URL"]
    name = f"baseline_{uuid.uuid4().hex[:8]}"
    admin = sa.create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = re.sub(r"/[^/?]+(\?.*)?$", rf"/{name}\1", base)
    try:
        with sa.create_engine(url, isolation_level="AUTOCOMMIT").connect() as conn:
            for ext in ("postgis", "vector", "pg_trgm"):
                conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
        os.environ["DATABASE_URL"] = url
        command.upgrade(_cfg(), "0180")
        BASELINE.mkdir(exist_ok=True)
        SCHEMA_SQL.write_text(normalize(dump(url, data=False)), encoding="utf-8")
        DATA_SQL.write_text(normalize(dump(url, data=True)), encoding="utf-8")
    finally:
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    print(f"écrit : {SCHEMA_SQL.name} ({SCHEMA_SQL.stat().st_size} o), {DATA_SQL.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

Simplifier `apply_snapshot` si la connexion psycopg se fait toujours depuis l'hôte (l'URL de test pointe le port hôte `5433` : c'est elle qu'il faut utiliser, sans transformation ; seul `pg_dump` dans le conteneur voit `5432`). Garder **une** seule conversion d'URL, testée.

Puis générer : `cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt PYTHONPATH=. uv run python scripts/dump_baseline_schema.py --write`. Relire les deux fichiers : aucun `OWNER TO`, aucun nom de base, les `CREATE EXTENSION IF NOT EXISTS` présents, les `GRANT … TO gis_rls/gis_rls_masked` présents, les politiques RLS (`CREATE POLICY`), triggers et fonctions (scellement de l'`audit_log`) présents ; `v0_2_0_data.sql` ne contient que les lignes semées par les migrations (`grep -c INSERT`/`COPY` ; s'il contient des `COPY … FROM stdin`, relancer `dump` avec `--inserts` ajouté à la commande `--data-only` pour qu'il soit exécutable par psycopg, et l'écrire dans le script).

- [ ] **Step 5 : falsification** — supprimer une ligne `CREATE INDEX` de `v0_2_0_schema.sql` : `test_snapshot_equals_the_chain` échoue en montrant l'index manquant. Restaurer.

- [ ] **Step 6 : tests verts**

Run: `cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_baseline_schema.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: PASS.

- [ ] **Step 7 : commit**

```bash
git add core/scripts/dump_baseline_schema.py core/alembic/baseline/v0_2_0_schema.sql core/alembic/baseline/v0_2_0_data.sql core/tests/test_baseline_schema.py
git commit -m "build(core): instantané du schéma v0.2.0 prouvé identique à la chaîne 0001→0180 (CORE-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : révision de base `0180`, plancher de mise à jour ≥ v0.2.0, tests historiques retirés (CORE-24, 2/2)

**Constats :** CORE-24 ; D14.

**Files:**
- Create: `core/alembic/versions/0180_baseline_v0_2_0.py`, `docs/adr/0036-revision-de-base-et-plancher-de-mise-a-jour.md`
- Delete: `core/alembic/versions/0001_*.py` … `0172_*.py`, `core/alembic/versions/0180_user_locale_timezone.py`
- Modify: `core/alembic/env.py` (garde du plancher), `core/app/migration_guard.py` (entrées ≤ 0180 de `DROPPED_TABLES` retirées), `docs/adr/README.md`, `docs/runbooks/2026-10-17-montee-de-version.md`
- Modify/Delete: tests de migrations historiques (règle à l'étape 4) ; `core/tests/test_migrations_p09.py` garde ses helpers (`throwaway_database_url`, `_cfg`, `_seed_base`, `_scalar`, importés par v0.4-D, v0.6-I et ce plan)
- Test: `core/tests/test_upgrade_floor.py` (nouveau), `core/tests/test_baseline_schema.py` (adapté)

**Interfaces:**
- Produit : révision `revision = "0180"`, `down_revision = None` ; `downgrade()` lève `RuntimeError` ; `env.py` : `check_upgrade_floor(connection, script) -> None` lève `RuntimeError` (message D14) si `alembic_version` porte une révision inconnue du script.

- [ ] **Step 1 : tests rouges** — `core/tests/test_upgrade_floor.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""D14 / CORE-24 : une base antérieure à v0.2.0 est refusée avec un message actionnable ;
une base v0.2.0 (révision 0180) monte à head sans rien rejouer."""

import pathlib

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
VERSIONS = pathlib.Path(__file__).resolve().parents[1] / "alembic/versions"


def test_chain_starts_at_the_v0_2_0_baseline():
    roots = [p.name for p in VERSIONS.glob("*.py") if "down_revision = None" in p.read_text()]
    assert roots == ["0180_baseline_v0_2_0.py"]
    assert not list(VERSIONS.glob("0001_*.py"))


def test_pre_v0_2_0_database_is_refused(throwaway_database_url):
    url = throwaway_database_url
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO alembic_version VALUES ('0095')"))
    with pytest.raises(RuntimeError, match="v0.2.0"):
        command.upgrade(_cfg(), "head")


def test_populated_v0_2_0_database_upgrades_to_head(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), "0180")
    with sa.create_engine(url).begin() as conn:
        _seed_base(conn)
    command.upgrade(_cfg(), "head")
    assert _scalar(url, "SELECT count(*) FROM users") == 1


def test_baseline_cannot_be_downgraded(throwaway_database_url):
    command.upgrade(_cfg(), "0180")
    with pytest.raises(RuntimeError, match="v0.2.0"):
        command.downgrade(_cfg(), "base")
```

Dans `test_baseline_schema.py`, `test_snapshot_equals_the_chain` devient `test_baseline_revision_applies_the_committed_snapshot` : `command.upgrade(_cfg(), "0180")` puis comparer `normalize(dump(url))` à `SCHEMA_SQL.read_text()` (la chaîne historique n'existe plus ; la preuve d'équivalence a été faite en tâche 6, commit `git log -1 --format=%h -- core/alembic/baseline`, à citer dans l'ADR).

- [ ] **Step 2 : vérifier l'échec**

Run: `cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_upgrade_floor.py -q --basetemp=$SCRATCH/pt-v06l`
Expected: FAIL (`roots == ['0001_baseline.py']`, refus non levé).

- [ ] **Step 3 : implémentation** — `core/alembic/versions/0180_baseline_v0_2_0.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Révision de base 1.0 : schéma complet de v0.2.0 (ADR 0036, CORE-24, D14).

Remplace les révisions 0001→0180, en GARDANT l'identifiant 0180 : une instance v0.2.0 est
déjà à 0180 et ne rejoue rien ; une installation neuve exécute ce seul script. Une base
antérieure à v0.2.0 est refusée par alembic/env.py (check_upgrade_floor). Instantané généré
par core/scripts/dump_baseline_schema.py --write ; ne jamais l'éditer à la main.

Revision ID: 0180
Revises:
"""

from pathlib import Path

from alembic import op

revision = "0180"
down_revision = None
branch_labels = None
depends_on = None

_BASELINE = Path(__file__).resolve().parents[1] / "baseline"


def upgrade() -> None:
    from scripts.dump_baseline_schema import ROLES_PRELUDE

    # SQL brut via le pilote : text() interpréterait les « :nom » des corps de fonctions.
    raw = op.get_bind().connection.driver_connection
    raw.execute(ROLES_PRELUDE)
    raw.execute((_BASELINE / "v0_2_0_schema.sql").read_text(encoding="utf-8"))
    data = (_BASELINE / "v0_2_0_data.sql").read_text(encoding="utf-8")
    if data.strip():
        raw.execute(data)


def downgrade() -> None:
    raise RuntimeError(
        "La révision de base v0.2.0 ne se descend pas : restaurer une sauvegarde "
        "(deploy/backup/restore.sh). Plancher de mise à jour : v0.2.0 (D14)."
    )
```

Vérifier que `scripts` est importable depuis le processus Alembic de l'image (`core/Dockerfile` copie-t-il `scripts/` ? `grep -n scripts core/Dockerfile`) ; sinon déplacer `ROLES_PRELUDE` dans `core/alembic/baseline/roles.sql` lu par les deux. Vérifier aussi (piège n°3) que `driver_connection.execute(<script multi-instructions>)` sans paramètres passe avec psycopg 3 (protocole simple) sur une base jetable avant d'aller plus loin.

`core/alembic/env.py`, dans `run_migrations_online()` après l'acquisition du verrou et avant `context.run_migrations()` :

```python
def check_upgrade_floor(connection, script: ScriptDirectory) -> None:
    """D14 : une base dont la révision n'existe plus dans la chaîne (antérieure à v0.2.0)
    est refusée avant toute étape, avec la marche à suivre."""
    current = connection.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalars().all() if connection.dialect.has_table(connection, "alembic_version") else []
    unknown = [r for r in current if script.get_revision(r) is None] if current else []
    if unknown:
        raise RuntimeError(
            f"Base à la révision {', '.join(unknown)} : antérieure à v0.2.0. GeoStudio 1.0 ne "
            "monte que depuis v0.2.0 (D14) : installer d'abord v0.2.0 (scripts/upgrade.sh v0.2.0), "
            "puis la version cible."
        )
```

`script.get_revision` lève `ResolutionError` pour un id inconnu dans certaines versions d'Alembic : envelopper par `try/except Exception` et compter l'id comme inconnu (vérifier sur la version verrouillée, piège n°3). Appeler `check_upgrade_floor(connection, ScriptDirectory.from_config(config))` **avant** `_guard_destructive_downgrade`.

`migration_guard.py` : retirer de `DROPPED_TABLES` toutes les clés ≤ `"0180"` (révisions qui n'existent plus) et ajouter à la docstring « Révisions ≤ 0180 : remplacées par la révision de base (ADR 0036), qui refuse tout downgrade. »

- [ ] **Step 4 : retirer l'historique** —

```bash
cd core
git rm -q $(ls alembic/versions/0*.py | awk -F/ '{print $NF}' | awk '$0 < "0180_baseline" || $0 == "0180_user_locale_timezone.py"' | sed 's|^|alembic/versions/|')
grep -lE 'upgrade\([^)]*"0(0[0-9][0-9]|1[0-7][0-9])"' tests/*.py tests/**/*.py
```

Pour chaque fichier listé : s'il ne teste que des migrations historiques (`test_migration_00xx_*.py`, `test_migration_01xx_*.py`, `test_l4_migrations.py`, `test_l8_migrations.py`, `test_migrations_populated.py`, `test_*_migration_alembic.py`, `test_notifications_migration.py`, `test_roles_migration.py`, `test_migration_0024_downgrade.py`) → `git rm` ; s'il mélange (ex. `test_pipeline_webhook_tokens.py:365`, `test_relations_postgis.py`, `test_attachments_migration*`) → supprimer **seulement** les fonctions de test qui montent ou descendent une révision < 0180. `test_migrations_p09.py` : supprimer ses fonctions `test_*`, garder helpers et fixture. `test_migration_concurrent.py` (verrou ARC-32) et `test_model_alembic_parity.py` restent. Puis `grep -rnE '"0(0[0-9][0-9]|1[0-7][0-9])"' core/app core/scripts core/alembic deploy scripts` : 0 référence à une révision disparue hors commentaires.

ADR `docs/adr/0036-revision-de-base-et-plancher-de-mise-a-jour.md` (Statut : acceptée ; Contexte : CORE-24, D14, 91 révisions, ~40 tests ; Décision : révision `0180` rebasée sur l'instantané, refus < v0.2.0 dans `env.py`, downgrade de la base refusé, instantané régénérable par `dump_baseline_schema.py`, preuve d'équivalence = commit de la tâche 6 ; Conséquences : une instance v0.1.x ou v0.2.0-rc* (< 0180) monte d'abord en v0.2.0 ; les migrations ≥ 0190 restent incrémentales et testées sur base peuplée dans les deux sens ; prochain rebasage possible au plancher suivant). Ligne dans `docs/adr/README.md`. Runbook de montée de version : paragraphe « Plancher : v0.2.0 » avec la commande en deux temps.

- [ ] **Step 5 : falsification** — dans `check_upgrade_floor`, remplacer `if unknown:` par `if False:` : `test_pre_v0_2_0_database_is_refused` échoue (Alembic lève sa propre erreur cryptique `Can't locate revision`, sans « v0.2.0 »). Restaurer.

- [ ] **Step 6 : tests verts**

Run: `cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_upgrade_floor.py tests/test_baseline_schema.py tests/test_model_alembic_parity.py tests/test_migration_concurrent.py tests/test_upgrade_script.py -q --basetemp=$SCRATCH/pt-v06l`, puis chaque fichier de test de migration ≥ 0190 des couloirs fusionnés (`ls core/tests | grep -E 'migration.*0(19|2[0-9]|3[0-9])'`, un par un).
Expected: PASS. Puis `cd core && uv run alembic heads` (avec `DATABASE_URL` de test) : une seule tête.

- [ ] **Step 7 : commit**

```bash
git add -A core/alembic/versions core/alembic/env.py core/app/migration_guard.py core/tests docs/adr/0036-revision-de-base-et-plancher-de-mise-a-jour.md docs/adr/README.md docs/runbooks/2026-10-17-montee-de-version.md
git commit -m "feat(core)!: révision de base v0.2.0 et plancher de mise à jour D14 (CORE-24, ADR 0036)

Les révisions 0001→0180 sont remplacées par une révision 0180 qui crée le
schéma de v0.2.0 ; une base antérieure à v0.2.0 est refusée.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git add -A core/tests` est volontaire ici : il porte les suppressions de fichiers ; vérifier `git show --stat` qu'aucun fichier hors migrations n'y figure.)

---

### Task 8 : tests de mutation nocturnes sur 5 modules de sécurité (QDC-21)

**Constats :** QDC-21 (aucun test de mutation ; cible : nocturne sur autorisation, egress, sandbox SQL, quotas).

**Files:**
- Modify: `core/pyproject.toml` (dépendance de dev `mutmut`, section `[tool.mutmut]`), `core/uv.lock`
- Create: `core/scripts/mutation_scores.py`, `core/scripts/mutation_thresholds.json`, `.github/workflows/mutation.yml`
- Test: `core/tests/test_mutation_scores.py` (nouveau)

**Interfaces:**
- Produit : `mutation_scores.parse_results(text: str) -> dict[str, tuple[int, int]]` (module → (tués, total)) ; `mutation_scores.check(scores, thresholds: dict[str, float]) -> list[str]` (modules sous le plancher) ; `main(argv)` (`results.txt thresholds.json` → code 1 si régression). Cinq modules : `app.sharing.authorization`, `app.egress_guard`, `app.net_pin`, `app.analytics.sql_sandbox`, `app.quotas.service`.

- [ ] **Step 1 : vérification tiers (piège n°3)** — `cd core && uv add --dev mutmut` puis lire, dans le paquet installé, le nom des options de `[tool.mutmut]` (`paths_to_mutate`, sélection des tests) et le format exact de `mutmut results --all true` (une ligne par mutant `<nom>: <statut>` attendue, statuts `killed`/`survived`/`timeout`/`no tests`…). Noter la version et le format dans le rapport de tâche ; adapter `parse_results` et le fixture du test au format **réel**.

- [ ] **Step 2 : test rouge** — `core/tests/test_mutation_scores.py` (format à confirmer à l'étape 1) :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module, plancher qui ne peut que monter."""

from scripts.mutation_scores import check, parse_results

RESULTS = """\
    app.egress_guard.x_check_url__mutmut_1: killed
    app.egress_guard.x_check_url__mutmut_2: survived
    app.net_pin.x_pin__mutmut_1: killed
    app.quotas.service.x_enforce__mutmut_3: timeout
"""


def test_parse_results_groups_by_module_and_counts_timeouts_as_killed():
    assert parse_results(RESULTS) == {
        "app.egress_guard": (1, 2),
        "app.net_pin": (1, 1),
        "app.quotas.service": (1, 1),
    }


def test_check_flags_modules_under_their_floor_and_missing_ones():
    scores = {"app.egress_guard": (1, 2), "app.net_pin": (1, 1)}
    assert check(scores, {"app.egress_guard": 0.6, "app.net_pin": 0.9, "app.quotas.service": 0.5}) == [
        "app.egress_guard: 50.0 % < 60.0 %",
        "app.quotas.service: aucun mutant (module non muté ?)",
    ]
```

- [ ] **Step 3 : vérifier l'échec** — Run: `cd core && uv run pytest tests/test_mutation_scores.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (module absent).

- [ ] **Step 4 : implémentation** — `core/scripts/mutation_scores.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module depuis `mutmut results --all true`.
Usage : mutmut results --all true > results.txt
        python scripts/mutation_scores.py results.txt scripts/mutation_thresholds.json"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

_LINE = re.compile(r"^\s*(?P<name>[\w.]+?)\.x_\w+__mutmut_\d+:\s*(?P<status>[\w ]+)$")
_KILLED = {"killed", "timeout"}


def parse_results(text: str) -> dict[str, tuple[int, int]]:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        acc[m["name"]][1] += 1
        if m["status"].strip() in _KILLED:
            acc[m["name"]][0] += 1
    return {k: (v[0], v[1]) for k, v in sorted(acc.items())}


def check(scores: dict[str, tuple[int, int]], thresholds: dict[str, float]) -> list[str]:
    out = []
    for module, floor in sorted(thresholds.items()):
        killed, total = scores.get(module, (0, 0))
        if total == 0:
            out.append(f"{module}: aucun mutant (module non muté ?)")
        elif killed / total < floor:
            out.append(f"{module}: {100 * killed / total:.1f} % < {100 * floor:.1f} %")
    return out


def main(argv: list[str]) -> int:
    scores = parse_results(Path(argv[0]).read_text())
    for module, (k, t) in scores.items():
        print(f"{module}: {k}/{t}")
    bad = check(scores, json.loads(Path(argv[1]).read_text()))
    print("\n".join(bad) or "mutation : aucun module sous son plancher")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

`core/pyproject.toml` :

```toml
[tool.mutmut]
# QDC-21 : modules de sécurité seulement (nocturne, .github/workflows/mutation.yml).
paths_to_mutate = [
    "app/sharing/authorization.py",
    "app/egress_guard.py",
    "app/net_pin.py",
    "app/analytics/sql_sandbox.py",
    "app/quotas/service.py",
]
pytest_add_cli_args_test_selection = [
    "tests/test_sharing_decide.py",
    "tests/test_items_permissions.py",
    "tests/test_egress_guard.py",
    "tests/test_net_pin.py",
    "tests/test_analytics_sql_sandbox.py",
    "tests/test_quotas_service.py",
]
```

(noms d'options = ceux relevés à l'étape 1). `.github/workflows/mutation.yml` : `on: schedule: [{cron: "17 2 * * *"}]` + `workflow_dispatch` ; un job `mutation` (`timeout-minutes: 120`, service postgis identique au job `core-tests` de `ci.yml`, `CORE_TEST_DATABASE_URL` posé, actions épinglées par SHA comme dans `ci.yml`) : `uv sync`, `uv run mutmut run --max-children 2`, `uv run mutmut results --all true > results.txt`, `uv run python scripts/mutation_scores.py results.txt scripts/mutation_thresholds.json`, puis `actions/upload-artifact` de `results.txt`. Échec notifié comme les autres nocturnes (reprendre l'étape de notification du nocturne des parcours de v0.4-E tâche 17, `grep -n notify .github/workflows/*nightly*`).

Premier relevé : lancer une fois en local **un seul module** pour valider la chaîne (`uv run mutmut run "app.egress_guard*"`, RAM bornée), puis `workflow_dispatch` après fusion ; `mutation_thresholds.json` est initialisé au score mesuré **arrondi à l'entier inférieur** par module (doctrine `.coverage-threshold`) — avant le premier run réel, l'initialiser à `0.0` pour chaque module et ouvrir un REV « relever les planchers de mutation au premier run nocturne » en tâche 25.

- [ ] **Step 5 : falsification** — dans `_KILLED`, retirer `"timeout"` : `test_parse_results_groups_by_module_and_counts_timeouts_as_killed` échoue. Restaurer.

- [ ] **Step 6 : tests verts** — `cd core && uv run pytest tests/test_mutation_scores.py -q --basetemp=$SCRATCH/pt-v06l` et `uvx --from actionlint-py actionlint .github/workflows/mutation.yml`. Expected: PASS, 0 avertissement. `uv run python scripts/check_licenses.py` : `mutmut` (BSD) accepté.

- [ ] **Step 7 : commit**

```bash
git add core/pyproject.toml core/uv.lock core/scripts/mutation_scores.py core/scripts/mutation_thresholds.json core/tests/test_mutation_scores.py .github/workflows/mutation.yml
git commit -m "ci(core): tests de mutation nocturnes sur cinq modules de sécurité (QDC-21)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

# Phase L2 — après la fusion de K, dernière vague avant REL

### Task 9 : un seul idiome de mise en file, `enqueue()` (CORE-12, idiome unique)

**Constats :** CORE-12 (idiome unique : `.defer()` brut sur ~18 sites, `defer_resilient` sur 11, `run_after_commit` sur 4 ; la machine d'états partagée des 17 tables de statut reste **post-1.0**, cf. feuille de route § 4).

**Files:**
- Create: `core/app/jobs/enqueue.py`
- Modify (sites relevés le 2026-12-06 ; relancer le `grep` de l'étape 3) : `collections/repository.py:45`, `collections/jobs.py:66`, `quality/routes.py:90`, `quality/jobs.py:72`, `geocoding/routes.py:148`, `geocoding/jobs.py:208`, `compliance/routes.py:103`, `reports/jobs.py:254`, `items/jobs.py:66`, `items/repository.py:74`, `pipelines/jobs.py:203,531,576`, `pipelines/service.py:76`, `mcp/tools/pipelines.py:106`, `alerts/jobs.py:644`, `alerts/service.py:77`, `dataexport/jobs.py:224`, `harvest/jobs.py:69`, et les 11 appels `defer_resilient(...)` + 4 `run_after_commit(..., lambda: x.defer(...))`
- Test: `core/tests/test_enqueue.py` (nouveau)

**Interfaces:**
- Consomme : `app.jobs.defer.defer_resilient(call, *, attempts=3, delay=0.2)` (lève une `HTTPException`/`ApiError` 503 après 3 essais) ; `app.jobs.after_commit.run_after_commit(session, callback)`.
- Produit : `enqueue(task, /, *, best_effort: bool = False, schedule_in: dict[str, int] | None = None, **kwargs) -> bool` ; `enqueue_after_commit(session: Session, task, /, **kwargs) -> None` (toujours `best_effort=True` : après commit, un échec relève du balayage de reprise, jamais d'un 503 sur une écriture déjà faite).

- [ ] **Step 1 : test rouge** — `core/tests/test_enqueue.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-12 : une seule porte vers la file (piège n°14)."""

import ast
import pathlib

import pytest
from fastapi import HTTPException

from app.jobs import enqueue as enq

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


class _Task:
    name = "t"

    def __init__(self, fail: int = 0):
        self.fail, self.calls, self.scheduled = fail, [], None

    def configure(self, *, schedule_in):
        self.scheduled = schedule_in
        return self

    def defer(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) <= self.fail:
            raise RuntimeError("pool down")


def test_enqueue_defers_with_kwargs_and_schedule(monkeypatch):
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    task = _Task()
    assert enq.enqueue(task, schedule_in={"seconds": 5}, run_id="r") is True
    assert task.calls == [{"run_id": "r"}] and task.scheduled == {"seconds": 5}


def test_enqueue_raises_503_unless_best_effort(monkeypatch):
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    with pytest.raises(HTTPException) as exc:
        enq.enqueue(_Task(fail=9), run_id="r")
    assert exc.value.status_code == 503
    assert enq.enqueue(_Task(fail=9), best_effort=True, run_id="r") is False


def test_no_raw_defer_outside_app_jobs():
    offenders = []
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP.parent).as_posix()
        if rel.startswith("app/jobs/"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "defer" or (
                    isinstance(node.func, ast.Attribute) and node.func.attr == "defer_resilient"
                ):
                    offenders.append(f"{rel}:{node.lineno}")
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "defer_resilient":
                offenders.append(f"{rel}:{node.lineno}")
    assert offenders == [], "passer par app.jobs.enqueue.enqueue / enqueue_after_commit"
```

- [ ] **Step 2 : vérifier l'échec** — Run: `cd core && uv run pytest tests/test_enqueue.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (module absent ; puis ~33 sites listés).

- [ ] **Step 3 : implémentation** — `core/app/jobs/enqueue.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Porte unique vers la file procrastinate (CORE-12, piège n°14).

- `enqueue(task, **kw)` : 3 essais ; échec -> 503 (route) ou False si `best_effort`
  (le balayage de reprise du domaine relancera la ligne restée `pending`).
- `enqueue_after_commit(session, task, **kw)` : différé au commit de la session (jamais
  avant : la ligne doit être visible du worker), toujours best effort.
Toute tâche enfilée a un balayage de reprise (piège n°14) ; ce module ne le remplace pas."""

import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.jobs.after_commit import run_after_commit
from app.jobs.defer import defer_resilient

logger = logging.getLogger(__name__)


def enqueue(
    task: Any, /, *, best_effort: bool = False, schedule_in: dict[str, int] | None = None, **kwargs: Any
) -> bool:
    target = task.configure(schedule_in=schedule_in) if schedule_in else task
    try:
        defer_resilient(lambda: target.defer(**kwargs))
    except HTTPException:
        if not best_effort:
            raise
        logger.error("enqueue %s abandonné après 3 essais : reprise par balayage", getattr(task, "name", task))
        return False
    return True


def enqueue_after_commit(session: Session, task: Any, /, **kwargs: Any) -> None:
    run_after_commit(session, lambda: enqueue(task, best_effort=True, **kwargs))
```

Migration des sites (`grep -rnE '\.defer\(|defer_resilient\(' core/app --include=*.py | grep -v '^core/app/jobs/'`), règle par forme :
- `x.defer(...)` brut dans un `try/except` qui journalise (routes `geocoding`, `compliance` via son `deferrer`, jobs de balayage) → `enqueue(x, best_effort=True, ...)` et supprimer le `try/except` devenu redondant ;
- `x.defer(...)` brut sans garde → `enqueue(x, ...)` (lève 503 en route ; dans un job, l'exception remonte comme aujourd'hui) — sauf dans un balayage périodique (`*/jobs.py` qui reprend des lignes) : `best_effort=True` ;
- `defer_resilient(lambda: x.defer(...))` → `enqueue(x, ...)` ;
- `run_after_commit(session, lambda: x.defer(...))` → `enqueue_after_commit(session, x, ...)` ;
- `run_pipeline_task.configure(schedule_in={"seconds": delay}).defer(...)` → `enqueue(run_pipeline_task, best_effort=…, schedule_in={"seconds": delay}, ...)` en gardant la sémantique d'échec du site.
Le `get_purge_task_deferrer` de `compliance/routes.py` reste (point d'injection des tests) mais appelle `enqueue`. Ajouter `app.jobs.enqueue` à la liste `mypy --strict` de `.github/workflows/ci.yml` (job `core`) et de `CLAUDE.md` § Commandes.

- [ ] **Step 4 : falsification** — réintroduire un `embed_item_task.defer(...)` brut dans `items/jobs.py` : `test_no_raw_defer_outside_app_jobs` échoue en citant la ligne. Restaurer.

- [ ] **Step 5 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_enqueue.py tests/test_jobs.py tests/test_geocode_jobs.py tests/test_compliance_routes.py tests/test_quality_routes.py tests/test_alerts_service.py tests/test_pipelines_service.py tests/test_harvest_jobs.py tests/test_items_jobs.py -q --basetemp=$SCRATCH/pt-v06l` (prendre les noms réels : `ls core/tests | grep -E 'geocod|compliance|quality|alert|pipelines_service|harvest_jobs|items_jobs|dataexport|reports_jobs|collections_jobs'`). Puis `uv run mypy --strict app/jobs/enqueue.py` et `uv run lint-imports`. Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add core/app/jobs/enqueue.py core/app core/tests/test_enqueue.py .github/workflows/ci.yml CLAUDE.md
git commit -m "refactor(core): une seule porte vers la file de jobs, enqueue() (CORE-12)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Le `git add core/app` est relu par `git show --stat` : uniquement les fichiers des sites migrés.)

---

### Task 10 : horloge unique, lot 1 — les 34 `models.py` (CORE-20, 1/2)

**Constats :** CORE-20 (44 copies de `_now`/`_utcnow` + `sharing.repository._naive_utc_now`). Relecture du code (piège n°12) : **40 copies rendent un datetime aware** (`datetime.now(UTC)`), 4 seulement un naïf (`apikeys/service.py`, `webhooks/delivery.py`, `copilot/models.py`, `public_submit/service.py`) + `_naive_utc_now`. Le risque de fuseau annoncé ne vaut que pour ces 5 ; le reste est de la duplication. Les colonnes `DateTime` (sans fuseau) reçoivent une valeur aware convertie par la session en UTC (REV-280g) : remplacer `_now` par `utcnow` à l'identique ne change aucune valeur écrite.

**Files:**
- Create: `core/app/clock.py`
- Modify: les 34 `core/app/*/models.py` qui définissent `_now` (liste : `grep -rl 'def _now(' core/app --include=models.py`)
- Modify: `core/pyproject.toml` (contrat `leaf modules import no domain package` : ajouter `app.clock`)
- Test: `core/tests/test_clock.py` (nouveau)

**Interfaces:**
- Produit : `app.clock.utcnow() -> datetime` (aware, UTC) ; `app.clock.naive_utcnow() -> datetime` (naïf, UTC) ; `tests/test_clock.py::REMAINING` (compte exact de copies restantes ; ne peut que baisser).

- [ ] **Step 1 : test rouge** — `core/tests/test_clock.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-20 : une seule horloge. Cliquet : REMAINING est le compte EXACT des copies locales
restantes ; il ne peut que baisser (lot 2 : 0)."""

import pathlib
import re
from datetime import UTC

from app.clock import naive_utcnow, utcnow

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
COPY = re.compile(r"^def (_now|_utcnow|_naive_utc_now)\(", re.M)
REMAINING = 12  # lot 1 (models.py) fait ; à mesurer : 46 - 34 au 2026-12-06


def test_utcnow_is_aware_and_naive_utcnow_is_naive():
    assert utcnow().tzinfo is UTC
    assert naive_utcnow().tzinfo is None


def test_local_clock_copies_only_go_down():
    found = sorted(
        str(p.relative_to(APP)) for p in APP.rglob("*.py") if COPY.search(p.read_text(encoding="utf-8"))
    )
    assert len(found) == REMAINING, found
```

- [ ] **Step 2 : vérifier l'échec** — Run: `cd core && uv run pytest tests/test_clock.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (`ModuleNotFoundError: app.clock`). Noter le compte réel de copies (`grep -rlE '^def (_now|_utcnow|_naive_utc_now)\(' core/app | wc -l`) et en déduire `REMAINING` = total − nombre de `models.py` concernés.

- [ ] **Step 3 : implémentation** — `core/app/clock.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Horloge unique du cœur (CORE-20). Module feuille : aucune dépendance interne."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def naive_utcnow() -> datetime:
    """Pour les seules colonnes/comparaisons historiquement naïves (UTC implicite)."""
    return datetime.now(UTC).replace(tzinfo=None)
```

Codemod (une fois, depuis `core/`) :

```bash
uv run python - <<'EOF'
import pathlib, re
for p in pathlib.Path("app").rglob("models.py"):
    s = p.read_text(encoding="utf-8")
    m = re.search(r"\ndef _now\(\) -> datetime:\n    return (datetime\.now\(UTC\)(\.replace\(tzinfo=None\))?)\n\n?", s)
    if not m:
        continue
    fn = "naive_utcnow" if m.group(2) else "utcnow"
    s = s[: m.start()] + "\n" + s[m.end():]
    s = re.sub(r"\b_now\b", fn, s)
    s = re.sub(r"(\n)(from app|import )", rf"\1from app.clock import {fn}\n\2", s, count=1)
    p.write_text(s, encoding="utf-8")
    print(p, fn)
EOF
uv run ruff check --fix app && uv run ruff format app
```

Relire le diff : imports `datetime`/`UTC` devenus inutiles retirés par ruff, aucune autre ligne modifiée. Ajouter `"app.clock"` à `source_modules` du contrat `leaf modules import no domain package` (`pyproject.toml:598+`) et `app/clock.py` à la liste `mypy --strict` (`ci.yml` job `core`, `CLAUDE.md` § Commandes).

- [ ] **Step 4 : falsification** — remettre un `def _now()` dans `app/items/models.py` : `test_local_clock_copies_only_go_down` échoue (compte + 1). Restaurer.

- [ ] **Step 5 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_clock.py tests/test_model_alembic_parity.py tests/test_items_repository.py tests/test_copilot_usage.py -q --basetemp=$SCRATCH/pt-v06l` (le test de `copilot/models.py`, seul modèle naïf : `ls core/tests | grep copilot`) ; `uv run lint-imports` ; `uv run mypy --strict app/clock.py`. Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add core/app/clock.py core/app/*/models.py core/pyproject.toml core/tests/test_clock.py .github/workflows/ci.yml CLAUDE.md
git commit -m "refactor(core): horloge unique app.clock, lot 1 — les modèles (CORE-20)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : horloge unique, lot 2 — repositories et services, cliquet à zéro (CORE-20, 2/2)

**Constats :** CORE-20.

**Files:**
- Modify : `core/app/{apikeys/service,reports/repository,sharing/repository,pipelines/repository,appexport/repository,harvest/repository,export/repository,webhooks/delivery,items/repository,harvest/service,public_submit/service}.py` (liste = sortie de `test_local_clock_copies_only_go_down` à l'issue du lot 1)
- Modify: `core/tests/test_clock.py` (`REMAINING = 0`)

**Interfaces:**
- Consomme : `app.clock.utcnow`, `app.clock.naive_utcnow` (tâche 10).

- [ ] **Step 1 : test rouge** — dans `core/tests/test_clock.py`, `REMAINING = 0`. Run: `cd core && uv run pytest tests/test_clock.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (12 fichiers listés).

- [ ] **Step 2 : implémentation** — par fichier listé : supprimer la définition locale ; `_now`/`_utcnow` aware → `utcnow` ; naïve (`.replace(tzinfo=None)`, et `sharing.repository._naive_utc_now`) → `naive_utcnow` ; import `from app.clock import …`. Toute référence monkeypatchée par un test (`grep -rn "_now\|_utcnow\|_naive_utc_now" core/tests`) est réécrite vers le nouveau nom au même module (ex. `monkeypatch.setattr("app.public_submit.service.utcnow", …)` si le module importe le nom). `uv run ruff check --fix app && uv run ruff format app`.

- [ ] **Step 3 : falsification** — réintroduire `_naive_utc_now` dans `sharing/repository.py` : le test échoue. Restaurer.

- [ ] **Step 4 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_clock.py tests/test_api_keys.py tests/test_share_links.py tests/test_webhooks_delivery.py tests/test_public_submit.py tests/test_harvest_service.py tests/test_reports_repository.py tests/test_pipelines_repository.py -q --basetemp=$SCRATCH/pt-v06l` (noms réels : `ls core/tests | grep -E 'api_key|share_link|webhook|public_submit|harvest|reports|pipelines_repo|appexport|export_repo|items_repo'`). Expected: PASS.

- [ ] **Step 5 : commit**

```bash
git add core/app/apikeys/service.py core/app/reports/repository.py core/app/sharing/repository.py core/app/pipelines/repository.py core/app/appexport/repository.py core/app/harvest/repository.py core/app/export/repository.py core/app/webhooks/delivery.py core/app/items/repository.py core/app/harvest/service.py core/app/public_submit/service.py core/tests/test_clock.py core/tests
git commit -m "refactor(core): horloge unique, lot 2 — plus aucune copie locale (CORE-20)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : mypy, lot 1 — `connector_runtime.py` (193 erreurs) et cliquet strict (CORE-19, 1/3)

**Constats :** CORE-19 (394 erreurs gelées dans 79 fichiers ; **193 dans `app/pipelines/connector_runtime.py`**, dont 188 `union-attr` sur ~15 lignes : accès à un attribut d'un `SecretPayload` (union de 16 types) sans rétrécissement). Le cliquet actuel (`scripts/mypy_ratchet.py`) refuse une hausse mais tolère une base périmée : une baisse n'oblige pas à abaisser la base.

**Files:**
- Modify: `core/scripts/mypy_ratchet.py` (base périmée = échec), `core/tests/test_mypy_ratchet.py`
- Modify: `core/app/pipelines/connector_runtime.py` (helper `_payload_as` + sites l.309-946 à date)
- Modify: `core/.mypy-baseline.json` (réécrit par `--write`)

**Interfaces:**
- Produit : `mypy_ratchet.stale(current, baseline) -> list[str]` (fichiers dont le compte a baissé sans réécriture de la base) ; `main` sort en 1 si `regressions` **ou** `stale` est non vide.
- Produit : `connector_runtime._payload_as(payload: SecretPayload | None, cls: type[P] | tuple[type[P], ...], op: str) -> P` (lève `ConnectorRuntimeError` si le secret n'est pas du type attendu, message identique à l'actuel contrôle `kind`).

- [ ] **Step 1 : test rouge** — ajouter à `core/tests/test_mypy_ratchet.py` :

```python
from scripts.mypy_ratchet import stale


def test_baseline_must_follow_a_drop():
    assert stale({"app/a.py": 2}, {"app/a.py": 2}) == []
    assert stale({"app/a.py": 1}, {"app/a.py": 2}) == ["app/a.py: 1 erreurs (base : 2) — réécrire la base (--write)"]
    assert stale({}, {"app/gone.py": 3}) == ["app/gone.py: 0 erreurs (base : 3) — réécrire la base (--write)"]
```

Run: `cd core && uv run pytest tests/test_mypy_ratchet.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (`ImportError: stale`).

- [ ] **Step 2 : cliquet** — `scripts/mypy_ratchet.py` :

```python
def stale(current: dict[str, int], baseline: dict[str, int]) -> list[str]:
    return [
        f"{f}: {current.get(f, 0)} erreurs (base : {n}) — réécrire la base (--write)"
        for f, n in sorted(baseline.items())
        if current.get(f, 0) < n
    ]
```

et dans `main`, remplacer `bad = regressions(...)` par `base = json.loads(path.read_text()); bad = regressions(current, base) + stale(current, base)`. Mettre à jour la docstring (« la base suit toute baisse : elle ne peut que descendre »).

- [ ] **Step 3 : mesurer** — `cd core && (uv run mypy app/ || true) | tee $SCRATCH/mypy-before.txt | uv run python scripts/mypy_ratchet.py .mypy-baseline.json` (foreground, une fois) ; noter le total et le compte de `app/pipelines/connector_runtime.py`.

- [ ] **Step 4 : corriger `connector_runtime.py`** — en tête du module :

```python
from typing import TypeVar

P = TypeVar("P")


def _payload_as(payload: SecretPayload | None, cls: type[P] | tuple[type[P], ...], op: str) -> P:
    """Rétrécit le secret résolu au type attendu par l'opération (CORE-19) ; même refus
    qu'avant pour un secret d'un autre type."""
    if not isinstance(payload, cls):
        kind = getattr(payload, "kind", None)
        raise ConnectorRuntimeError(f"{op}: secret of kind {kind!r} cannot be used here")
    return payload
```

Puis, à chaque site signalé par mypy (`grep connector_runtime $SCRATCH/mypy-before.txt | cut -d: -f2 | sort -nu`) : remplacer le couple « contrôle `payload.kind` + accès d'attribut » par `p = _payload_as(payload, PostgresDsnPayload, "reader.connector.postgres")` (classe et nom d'op du site) puis `p.<attribut>`. Pour `_assert_url_within_secret_scope` (l.406-420), où plusieurs genres REST portent `baseUrl` : `_REST_PAYLOADS = (ApiKeyPayload, BearerTokenPayload, BasicAuthPayload, OAuth2ClientCredentialsPayload, OAuth2ClientPayload)` (les classes réelles derrière `_REST_SECRET_KINDS`) et `if not isinstance(payload, _REST_PAYLOADS): return` remplace le test sur `kind`. **Garder les messages d'erreur existants** quand un test les attend (`grep -rn "cannot be used\|kind" core/tests/test_connector*`) : dans ce cas passer le message actuel à `_payload_as` via un paramètre `message: str | None = None`.

- [ ] **Step 5 : réécrire la base** — `cd core && (uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json --write`. Attendu : total ≈ mesure de l'étape 3 − 190, `connector_runtime.py` ≤ 5 ou absent.

- [ ] **Step 6 : falsification** — remettre un `payload.baseUrl` sans rétrécissement : le cliquet signale une régression. Supprimer une erreur ailleurs sans `--write` : le cliquet signale une base périmée. Restaurer.

- [ ] **Step 7 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_mypy_ratchet.py tests/test_connector_runtime.py tests/test_connector_runtime_rest.py tests/test_pipeline_secrets_scope.py -q --basetemp=$SCRATCH/pt-v06l` (noms réels : `ls core/tests | grep -E 'connector|secret_scope|rest_reader'`). Expected: PASS.

- [ ] **Step 8 : commit**

```bash
git add core/scripts/mypy_ratchet.py core/tests/test_mypy_ratchet.py core/app/pipelines/connector_runtime.py core/.mypy-baseline.json
git commit -m "fix(core): secrets de connecteur rétrécis par type, cliquet mypy qui ne fait que baisser (CORE-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : mypy, lot 2 — reste de `app/pipelines` (CORE-19, 2/3)

**Constats :** CORE-19 (≈ 68 erreurs restantes dans `app/pipelines` au 2026-12-06 : `http_call_runtime.py` 13, `runtime.py` 11, `ops/geom2.py` 8, `collection_writer.py` 4, `ops/cloudfiles.py` 4, `ops/raster2.py` 4, `repository.py` 4, `ops/readers2.py` 3, `ops/routing.py` 3, …). Les noms de modules ont pu changer (v0.3-B tâche 16 renomme les modules d'op) : partir de la base courante.

**Files:**
- Modify: tous les fichiers `app/pipelines/**` présents dans `core/.mypy-baseline.json` après la tâche 12
- Modify: `core/.mypy-baseline.json`

**Interfaces:**
- Consomme : le cliquet strict de la tâche 12.
- Produit : aucune entrée `app/pipelines/**` dans `.mypy-baseline.json`.

- [ ] **Step 1 : test rouge** — ajouter à `core/tests/test_mypy_ratchet.py` :

```python
import json
import pathlib

BASELINE = pathlib.Path(__file__).resolve().parents[1] / ".mypy-baseline.json"


def test_pipelines_are_out_of_the_mypy_baseline():
    frozen = [f for f in json.loads(BASELINE.read_text()) if f.startswith("app/pipelines/")]
    assert frozen == []
```

Run: `cd core && uv run pytest tests/test_mypy_ratchet.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (fichiers listés).

- [ ] **Step 2 : corriger** — `cd core && uv run mypy app/pipelines 2>&1 | grep 'error:' | tee $SCRATCH/mypy-pipelines.txt`. Corrections autorisées, par ordre de préférence : annotation exacte, rétrécissement (`isinstance`, `assert x is not None` seulement là où l'invariant est garanti par le code amont et commenté), `TypedDict` pour les dicts de paramètres d'op déjà validés. **Interdit** : `# type: ignore` sans code d'erreur et sans raison en commentaire ; `cast()` qui masque une vraie incohérence (la signaler dans le rapport de tâche et la corriger). Un défaut réel trouvé par mypy (valeur `None` atteignable) est corrigé avec un test ciblé qui le prouve, dans le même commit.

- [ ] **Step 3 : réécrire la base** — `cd core && (uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json --write`.

- [ ] **Step 4 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_mypy_ratchet.py tests/test_pipeline_runtime.py tests/test_http_call.py tests/test_collection_writer.py tests/test_pipelines_repository.py -q --basetemp=$SCRATCH/pt-v06l` + les fichiers de test des modules d'op touchés (`ls core/tests | grep -E 'geom2|cloudfiles|raster2|readers2|routing'`). Expected: PASS.

- [ ] **Step 5 : commit**

```bash
git add core/app/pipelines core/.mypy-baseline.json core/tests/test_mypy_ratchet.py
git commit -m "fix(pipelines): plus aucune erreur mypy gelée dans app/pipelines (CORE-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : mypy, lot 3 — base ≤ 100, `items` et `sharing` au strict (CORE-19, 3/3)

**Constats :** CORE-19 (cible : base ≤ 100 ; le strict ne couvre aucun domaine métier).

**Files:**
- Modify: `app/harvest/**`, `app/features/**`, `app/ows/**`, `app/mcp/**` (fichiers présents dans la base), puis `app/items/**`, `app/sharing/**` pour le strict
- Modify: `core/.mypy-baseline.json`, `.github/workflows/ci.yml:162` (liste strict), `CLAUDE.md` § Commandes (même liste)
- Test: `core/tests/test_mypy_ratchet.py`

**Interfaces:**
- Produit : `sum(.mypy-baseline.json) <= 100` vérifié par test ; `app/items` et `app/sharing` dans `mypy --strict` (CI et `CLAUDE.md`).

- [ ] **Step 1 : test rouge** — ajouter :

```python
def test_mypy_baseline_is_at_most_100_errors():
    assert sum(json.loads(BASELINE.read_text()).values()) <= 100


def test_items_and_sharing_are_strict_in_ci():
    ci = (pathlib.Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text()
    strict = next(line for line in ci.splitlines() if "mypy --strict" in line)
    assert " app/items" in strict and " app/sharing" in strict
```

Run: `cd core && uv run pytest tests/test_mypy_ratchet.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL.

- [ ] **Step 2 : corriger** — mêmes règles qu'en tâche 13, par domaine, dans l'ordre `harvest`, `features`, `ows`, `mcp`, jusqu'à passer sous 100 (mesure : `(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json --write`). Puis `uv run mypy --strict app/items app/sharing` : corriger chaque erreur (au 2026-12-06 : 14 et 24 ; les erreurs signalées dans des modules importés hors de ces deux paquets ne comptent pas, vérifier par le chemin de fichier) et ajouter ` app/items app/sharing` à la ligne `mypy --strict` de `ci.yml` et au bloc « portes de qualité » de `CLAUDE.md`.

- [ ] **Step 3 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_mypy_ratchet.py tests/test_items_routes.py tests/test_items_repository.py tests/test_sharing_decide.py tests/test_share_links.py tests/test_features_routes.py tests/test_harvest_service.py tests/test_ows_wfs.py -q --basetemp=$SCRATCH/pt-v06l` (noms réels par `ls`). Puis la ligne strict complète de `ci.yml`. Expected: PASS, 0 erreur strict.

- [ ] **Step 4 : commit**

```bash
git add core/app/harvest core/app/features core/app/ows core/app/mcp core/app/items core/app/sharing core/.mypy-baseline.json core/tests/test_mypy_ratchet.py .github/workflows/ci.yml CLAUDE.md
git commit -m "fix(core): base mypy sous 100 erreurs, items et sharing au strict (CORE-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : la suite cœur s'exécute sur les défauts livrés (QDC-08)

**Constats :** QDC-08 / AUD-008 (`conftest.py:37-62` : `CORE_ENV=development`, op expérimentales allumées, preuve de travail éteinte, `If-Match: *` injecté ; les défauts livrés ne sont exercés que par quelques fichiers).

**Conception :** les défauts permissifs deviennent **opt-in** par fixture nommée, au lieu d'être globaux. `CORE_ENV=development` reste global (seule voie du mode mock, frontière SP-26) mais un test de démarrage prouve que l'app démarre en production avec les défauts livrés. L'injection `If-Match: *` reste (REV-383, 400+ tests sans objet de concurrence ; marqueur `strict_if_match` existant) — choix consigné.

**Files:**
- Modify: `core/tests/conftest.py` (l.43-49 à date : retrait de `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED` si la variable existe encore après v0.6-J tâche 10, retrait de `CORE_PUBLIC_SUBMIT_POW_DISABLED` ; fixtures `pow_disabled`, `experimental_ops`)
- Modify: les fichiers de tests qui dépendaient de ces défauts (liste = échecs de l'étape 3)
- Create: `core/tests/test_shipped_defaults.py`

**Interfaces:**
- Produit : fixtures `pow_disabled` (`monkeypatch.setenv("CORE_PUBLIC_SUBMIT_POW_DISABLED", "1")`) et, seulement si le flag existe encore, `experimental_ops`.

- [ ] **Step 1 : test rouge** — `core/tests/test_shipped_defaults.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-08 : l'app démarre et se comporte selon les défauts LIVRÉS (production, OIDC,
preuve de travail exigée), pas selon la configuration permissive de la suite."""

import os

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.postgis

PERMISSIVE = ("CORE_PUBLIC_SUBMIT_POW_DISABLED", "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED")


def test_suite_defaults_are_not_permissive():
    assert not any(os.environ.get(k) for k in PERMISSIVE)


def test_app_boots_in_production_with_shipped_defaults(core_db, monkeypatch):
    for key in [k for k in os.environ if k.startswith("CORE_") and k.endswith("_ENABLED")]:
        monkeypatch.delenv(key)
    monkeypatch.setenv("CORE_ENV", "production")
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.test/realms/geostudio")
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "https://s3.test")
    from app.main import create_app

    client = TestClient(create_app())
    assert client.get("/health").status_code == 200
    assert client.get("/v1/items").status_code == 401  # aucun accès anonyme par défaut
    r = client.post("/v1/public/submit/gss_000000000000_x", json={"properties": {}})
    assert r.status_code in (401, 403, 404, 428)  # jamais 2xx sans jeton ni preuve de travail
```

Si `create_app()` exige d'autres valeurs en production (validation `reject_example_values` de v0.3-B, secret admin…), les poser explicitement dans ce test avec une valeur **non** d'exemple, et lister chacune dans un commentaire : c'est précisément la liste qu'un opérateur doit fournir.

- [ ] **Step 2 : vérifier l'échec** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_shipped_defaults.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL sur `test_suite_defaults_are_not_permissive`.

- [ ] **Step 3 : retirer les défauts permissifs** — dans `conftest.py`, supprimer les `setdefault` de `CORE_PUBLIC_SUBMIT_POW_DISABLED` et (s'il existe encore) de `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`, et ajouter :

```python
@pytest.fixture
def pow_disabled(monkeypatch):
    """QDC-08 : la preuve de travail est exigée par défaut (comme en production) ; un test
    qui n'exerce pas la PoW la coupe EXPLICITEMENT."""
    monkeypatch.setenv("CORE_PUBLIC_SUBMIT_POW_DISABLED", "1")
```

Lister les tests qui en dépendaient : `cd core && CORE_TEST_DATABASE_URL=… uv run pytest tests/test_public_submit*.py tests/test_collect*.py tests/test_xlsform*.py tests/test_submission*.py -q --basetemp=$SCRATCH/pt-v06l` ; pour chaque fichier en échec dont l'objet n'est pas la PoW, ajouter `pytestmark = [*existing, pytest.mark.usefixtures("pow_disabled")]` (ou le marqueur par test). Un test qui échoue pour une autre raison qu'une PoW manquante est un **défaut révélé** : le diagnostiquer (le défaut livré était cassé et masqué) et le consigner.

- [ ] **Step 4 : falsification** — remettre le `setdefault` PoW dans `conftest.py` : `test_suite_defaults_are_not_permissive` échoue. Restaurer.

- [ ] **Step 5 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_shipped_defaults.py tests/test_pow.py tests/test_collect_kit.py tests/test_public_submit_routes.py -q --basetemp=$SCRATCH/pt-v06l` + chaque fichier modifié à l'étape 3. Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add core/tests/conftest.py core/tests/test_shipped_defaults.py core/tests
git commit -m "test(core): la suite exerce les défauts livrés, permissivité explicite par fixture (QDC-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : en-têtes SPDX vérifiés en hook, récits périmés du limiteur horaire (QDC-23, CORE-18)

**Constats :** QDC-23 (25 fichiers sans SPDX au 2026-12-06, dont 16 `__init__.py` de `core/app` ; « convention non automatisée » alors que `scripts/add-license-headers.py` existe) ; CORE-18 (`public_submit/service.py:41-43` dit le limiteur horaire « en mémoire de process, pas de partage entre répliques » alors que `bind()` partage via `rate_limit_counters` (REV-396) ; `:106` répète l'affirmation).

**Files:**
- Modify: `scripts/add-license-headers.py` (mode `--check`, fichiers passés en argument), `.pre-commit-config.yaml` (hook `spdx`), `CONTRIBUTING.md` § License headers, `.github/workflows/ci.yml` (job léger existant qui exécute pre-commit, ou job `core` : une ligne)
- Modify: les fichiers sans en-tête (sortie du script)
- Modify: `core/app/public_submit/service.py:41-43,101-106`
- Test: `core/tests/test_license_headers.py` (nouveau)

**Interfaces:**
- Produit : `add-license-headers.py --check [fichiers…]` (code 1 + liste si un en-tête manque ; sans fichier : tous les fichiers cibles).

- [ ] **Step 1 : test rouge** — `core/tests/test_license_headers.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-23 : tout fichier source porte son en-tête SPDX (vérifié, plus seulement conseillé)."""

import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/add-license-headers.py"


def test_every_source_file_has_an_spdx_header():
    r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_check_mode_reports_a_missing_header(tmp_path):
    f = REPO / "core/app/_spdx_probe.py"
    f.write_text("x = 1\n")
    try:
        r = subprocess.run([sys.executable, str(SCRIPT), "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 1 and "_spdx_probe.py" in r.stdout
    finally:
        f.unlink()


def test_hourly_limiter_docstring_states_the_shared_counter():
    from app.public_submit.service import HourlyLimiter

    doc = HourlyLimiter.__doc__ or ""
    assert "rate_limit_counters" in doc and "pas de partage" not in doc
```

- [ ] **Step 2 : vérifier l'échec** — Run: `cd core && uv run pytest tests/test_license_headers.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (25 fichiers ; option `--check` inconnue ; docstring).

- [ ] **Step 3 : implémentation** — `scripts/add-license-headers.py` : remplacer la docstring (« Insère ou vérifie (`--check`) l'en-tête SPDX ; hook pre-commit `spdx` et CI (QDC-23) ») et `main` par :

```python
def _has_header(path: pathlib.Path) -> bool:
    return HEADER_BY_SUFFIX[path.suffix].strip() in path.read_text(encoding="utf-8").splitlines()[:3]


def _targets(args: list[str]) -> list[pathlib.Path]:
    if not args:
        return sorted(iter_target_files())
    every = iter_target_files()
    return sorted(p for p in (pathlib.Path(a).resolve() for a in args) if p in every)


def main(argv: list[str]) -> int:
    check = "--check" in argv
    files = _targets([a for a in argv if not a.startswith("--")])
    if check:
        missing = [str(p.relative_to(REPO_ROOT)) for p in files if not _has_header(p)]
        print("\n".join(missing) or "SPDX : tous les fichiers portent l'en-tête")
        return 1 if missing else 0
    counts = {"updated": 0, "skipped": 0}
    for path in files:
        counts[add_header(path)] += 1
    print(f"{counts['updated']} fichier(s) mis à jour, {counts['skipped']} déjà à jour.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

Lancer `python3 scripts/add-license-headers.py` (ajoute les 25 en-têtes). `.pre-commit-config.yaml`, dans le dépôt `local` :

```yaml
      # QDC-23 : en-tête SPDX vérifié (scripts/add-license-headers.py l'ajoute).
      - id: spdx
        name: en-têtes SPDX
        entry: python3 scripts/add-license-headers.py --check
        language: system
        files: ^(core/app|core/tests|shell/src)/.*\.(py|ts|tsx)$
        exclude: ^shell/src/api/generated/
```

`CONTRIBUTING.md` § License headers : remplacer « should start » par « must start … — checked by the `spdx` pre-commit hook and CI; `python3 scripts/add-license-headers.py` adds missing headers ». `public_submit/service.py` : docstring de `HourlyLimiter` → « Fenêtre d'une heure par clé (IP ou jeton). Partagée entre réplicas par la table `rate_limit_counters` dès que `bind(engine)` reçoit un moteur Postgres (REV-396, fenêtre fixe) ; repli sur un compteur de process (fenêtre glissante) sans moteur ou si la base est injoignable. Dédié : le limiteur du middleware est à fenêtre de 60 s. » ; remplacer le commentaire `# ponytail: compteurs horaires par process ; …` (l.105-106) par `# Compteurs horaires partagés via bind() (REV-396) ; le budget par minute est celui de PgRateLimiter.`

- [ ] **Step 4 : falsification** — couverte par `test_check_mode_reports_a_missing_header` ; vérifier en plus que le hook refuse : `echo 'x = 1' > core/app/_probe.py && pre-commit run spdx --files core/app/_probe.py` → échec ; supprimer `_probe.py`.

- [ ] **Step 5 : tests verts** — Run: `cd core && uv run pytest tests/test_license_headers.py tests/test_public_submit_service.py -q --basetemp=$SCRATCH/pt-v06l` (nom réel par `ls core/tests | grep public_submit`) et `pre-commit run spdx --all-files`. Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add scripts/add-license-headers.py .pre-commit-config.yaml CONTRIBUTING.md core/app core/tests shell/src core/tests/test_license_headers.py
git commit -m "chore: en-têtes SPDX vérifiés par hook, docstring du limiteur horaire alignée sur le code (QDC-23, CORE-18)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git show --stat` : uniquement des ajouts d'une ligne d'en-tête hors des fichiers nommés.)

---

### Task 17 : fabrique de clés React Query (SHELL-15)

**Constats :** SHELL-15 (192 `queryKey: [` littéraux, 87 invalidations ; `["items"…]` ×19 ; une clé mal recopiée = invalidation ratée silencieuse).

**Conception :** `src/api/queryKeys.ts` porte une entrée par **famille de clés invalidée depuis plus d'un fichier** (le vrai risque) ; ces familles migrent toutes dans cette tâche. Un cliquet interdit tout nouveau littéral et fige le reste (clés locales à un seul composant), qui ne peut que baisser.

**Files:**
- Create: `shell/src/api/queryKeys.ts`, `shell/src/api/queryKeys.test.ts`, `shell/src/test/queryKeyGuard.test.ts`, `shell/src/test/queryKeyBaseline.json`
- Modify: les fichiers qui utilisent les familles migrées (liste à l'étape 3)

**Interfaces:**
- Produit : `export const qk` — objet en lecture seule, une fonction par famille, renvoyant un tuple `readonly` dont le **premier élément est identique à la clé littérale actuelle** (aucun changement de comportement de cache) :

```ts
export const qk = {
  items: (params?: unknown) => (params === undefined ? (["items"] as const) : (["items", params] as const)),
  item: (pk: string) => ["item", pk] as const,
  collections: (params?: unknown) =>
    params === undefined ? (["collections"] as const) : (["collections", params] as const),
  collectionSchema: (id: string) => ["collection-schema", id] as const,
  dataset: (id: string) => ["dataset", id] as const,
  notifications: (scope?: string) =>
    scope === undefined ? (["notifications"] as const) : (["notifications", scope] as const),
  // … une entrée par famille relevée à l'étape 3
} as const;
```

- [ ] **Step 1 : relevé** — familles invalidées depuis ≥ 2 fichiers :

```bash
cd shell && grep -rhoE 'queryKey: \["[a-zA-Z-]+"' src --include=*.ts --include=*.tsx | grep -v test | sort | uniq -c | sort -rn
for k in $(grep -rhoE 'invalidateQueries\(\{ queryKey: \["[a-zA-Z-]+"' src | grep -oE '"[a-zA-Z-]+"' | sort -u | tr -d '"'); do
  n=$(grep -rlE "queryKey: \[\"$k\"" src --include=*.ts --include=*.tsx | grep -v test | wc -l); [ "$n" -ge 2 ] && echo "$k $n"
done
```

Chaque famille sortie par la boucle a une entrée dans `qk` (nom camelCase de la clé) dont la forme des arguments reprend **exactement** les formes rencontrées dans le code (lire chaque site).

- [ ] **Step 2 : tests rouges** — `shell/src/api/queryKeys.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { qk } from "./queryKeys";

describe("qk", () => {
  it("garde le préfixe littéral historique (le cache ne change pas)", () => {
    expect(qk.items()).toEqual(["items"]);
    expect(qk.items({ page: 2 })).toEqual(["items", { page: 2 }]);
    expect(qk.item("p1")).toEqual(["item", "p1"]);
    expect(qk.collectionSchema("c")).toEqual(["collection-schema", "c"]);
  });
});
```

`shell/src/test/queryKeyGuard.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-15 : toute clé React Query passe par `qk` (src/api/queryKeys.ts). Cliquet : les
// littéraux restants (clés locales à un composant) ne peuvent que baisser.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f)) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

function counts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("src")) {
    if (f === "src/api/queryKeys.ts") continue;
    const n = (readFileSync(f, "utf8").match(/queryKey: \[/g) ?? []).length;
    if (n > 0) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/queryKeyBaseline.json", "utf8"),
);

test("aucune clé React Query littérale nouvelle : utiliser qk", () => {
  const grown = Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0));
  expect(grown).toEqual([]);
});

test("la baseline suit les migrations (elle ne peut que baisser)", () => {
  const now = counts();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale).toEqual([]);
});
```

Run: `cd shell && npx vitest run src/api/queryKeys.test.ts src/test/queryKeyGuard.test.ts`. Expected: FAIL (modules/baseline absents).

- [ ] **Step 3 : migrer** — écrire `queryKeys.ts` (familles de l'étape 1), puis remplacer dans tout `src/` chaque `queryKey: ["<famille>", …]` d'une famille migrée par `queryKey: qk.<famille>(…)` (lectures **et** invalidations ; `invalidateQueries({ queryKey: ["items"] })` → `invalidateQueries({ queryKey: qk.items() })`). Générer la baseline des littéraux restants :

```bash
cd shell && node -e 'const fs=require("fs"),p=require("path");const o={};(function w(d){for(const e of fs.readdirSync(d)){const f=p.join(d,e);if(fs.statSync(f).isDirectory())w(f);else if(/\.tsx?$/.test(f)&&!/\.test\.tsx?$/.test(f)&&f!=="src/api/queryKeys.ts"){const n=(fs.readFileSync(f,"utf8").match(/queryKey: \[/g)||[]).length;if(n)o[f]=n}}})("src");fs.writeFileSync("src/test/queryKeyBaseline.json",JSON.stringify(Object.fromEntries(Object.entries(o).sort()),null,1)+"\n");console.log(Object.values(o).reduce((a,b)=>a+b,0))'
```

Attendu : le total imprimé ne contient plus aucune famille de l'étape 1 (`grep -c` de chaque famille migrée dans `src/` hors `queryKeys.ts` = 0).

- [ ] **Step 4 : falsification** — ajouter `useQuery({ queryKey: ["items"], … })` dans un composant : `aucune clé … nouvelle` échoue. Restaurer.

- [ ] **Step 5 : tests verts** — Run: `cd shell && npx vitest run src/api/queryKeys.test.ts src/test/queryKeyGuard.test.ts src/api/hooks.test.tsx src/pages/CatalogPage.test.tsx src/shell/NotificationBell.test.tsx` puis `npx tsc --noEmit`. Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add shell/src
git commit -m "refactor(shell): fabrique de clés React Query, cliquet sur les littéraux (SHELL-15)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18 : `form.tsx` découpé, cliquet de taille des fichiers du shell (SHELL-16)

**Constats :** SHELL-16 (`builder/widgets/form.tsx` 1 547 lignes, `FormComponent` 717 lignes et 21 `useState` ; 14 autres fichiers > 630 lignes).

**Files:**
- Create: `shell/src/builder/widgets/form/{formLogic.ts,fieldInputs.tsx,FormPropsPanel.tsx,useFormGeometry.ts,useFormRecord.ts,FormComponent.tsx,index.ts}`
- Modify: `shell/src/builder/widgets/form.tsx` (devient un réexport : `export * from "./form/index";`)
- Create: `shell/src/test/largeFileGuard.test.ts`, `shell/src/test/largeFileBaseline.json`

**Interfaces:**
- Consomme : rien de neuf.
- Produit (inchangé pour les importeurs) : `mediaAttrs`, `localizeField`, `applyDomains`, `isFieldVisible`, `validateField`, `fieldInputCls`, `MultiChoiceInput`, `FieldInput`, `registerFormWidget` (réexportés par `form.tsx`). Nouveaux hooks internes : `useFormGeometry(): { lon, lat, setLon, setLat, accuracy, geoError, locate, geomIssue, setGeomIssue, geomKey, bumpGeomKey, geometryError, setGeometryError, loadedGeometry, setLoadedGeometry }` ; `useFormRecord(): { values, setValues, touched, setTouched, serverErrors, setServerErrors, etag, setEtag, etagLoading, setEtagLoading, editingId, setEditingId, conflict, setConflict, editedRef }`.

- [ ] **Step 1 : test rouge (cliquet)** — `shell/src/test/largeFileGuard.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-16 : aucun fichier source du shell ne dépasse 600 lignes, hors baseline ; une entrée
// de la baseline ne peut que baisser (ou disparaître).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const LIMIT = 600;

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) {
      if (!f.endsWith("generated")) walk(f, out);
    } else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f)) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

function large(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("src")) {
    const n = readFileSync(f, "utf8").split("\n").length;
    if (n > LIMIT) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/largeFileBaseline.json", "utf8"),
);

test("aucun fichier ne franchit 600 lignes ni ne grossit au-delà de sa baseline", () => {
  const grown = Object.entries(large()).filter(([f, n]) => n > (BASELINE[f] ?? LIMIT));
  expect(grown).toEqual([]);
});

test("la baseline suit les découpes (elle ne peut que baisser)", () => {
  const now = large();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale).toEqual([]);
});
```

Baseline initiale = état actuel **sans** `form.tsx` (générer par le même patron de script `node -e` que la tâche 17, seuil 600, puis retirer la clé `src/builder/widgets/form.tsx`). Run: `cd shell && npx vitest run src/test/largeFileGuard.test.ts`. Expected: FAIL (`form.tsx` : 1547 > 600).

- [ ] **Step 2 : découper (déplacement, aucun changement de logique)** —
  - `form/formLogic.ts` : `mediaAttrs`, `localizeField`, `applyDomains`, `schemaKind`, `fieldsFromSchema`, `isFieldVisible`, `validateField` (l.68-150, 344-418 à date) ;
  - `form/fieldInputs.tsx` : `fieldInputCls`, `AttachmentFieldInput`, `MultiChoiceInput`, `FieldInput` (l.419-765) ;
  - `form/FormPropsPanel.tsx` : `FieldOverrides`, `FormPropsPanel` (l.152-343) ;
  - `form/useFormGeometry.ts` : les états `geoError`, `accuracy`, `geomIssue`, `geomKey`, `geometryError`, `lon`, `lat`, `loadedGeometry` et `locate()` (l.821-843) ;
  - `form/useFormRecord.ts` : `values`, `touched`, `serverErrors`, `etag`, `etagLoading`, `editedRef`, `conflict`, `editingId` (l.844-856) ;
  - `form/FormComponent.tsx` : `MyEntries` et `FormComponent` qui consomme les deux hooks (les autres états — `pendingFiles`, `queueNotice`, `genericError`, `attachmentFailed`, `confirmingDelete`, `summaryNames` — restent dans le composant) ;
  - `form/index.ts` : réexporte les symboles publics + `registerFormWidget` (l.1514-1547) ;
  - `form.tsx` : `// SPDX-License-Identifier: Apache-2.0\nexport * from "./form/index";`.
  Chaque nouveau fichier ≤ 600 lignes. Les tests existants (`form.test.tsx` et voisins) **ne changent pas** : ils importent depuis `./form`.

- [ ] **Step 3 : tests verts** — Run: `cd shell && npx vitest run src/test/largeFileGuard.test.ts src/builder/widgets/form.test.tsx src/builder/widgets/formMobile.test.tsx src/builder/widgets/formOutbox.test.tsx` (tous les tests du formulaire : `ls src/builder/widgets | grep -i form`) puis `npx tsc --noEmit` et `npx playwright test e2e/form-widget.spec.ts --project=chromium` (spec réelle : `ls shell/e2e | grep -i form`). Expected: PASS.

- [ ] **Step 4 : falsification** — recoller 50 lignes de commentaire dans `form/FormComponent.tsx` jusqu'à dépasser 600 : le cliquet échoue. Retirer.

- [ ] **Step 5 : commit**

```bash
git add shell/src/builder/widgets/form.tsx shell/src/builder/widgets/form shell/src/test/largeFileGuard.test.ts shell/src/test/largeFileBaseline.json
git commit -m "refactor(shell): widget formulaire découpé en modules, cliquet de taille des fichiers (SHELL-16)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 19 : contrôles natifs → kit, lot 1 — `src/builder/**` (SHELL-17, 1/2)

**Constats :** SHELL-17 / AUD-126 (308 contrôles natifs dans 79 fichiers au 2026-12-06 ; ~170 sous `src/builder/` : `pipeline/SecretParamSelect.tsx` 27, `widgets/form` 18, `widgets/chart.tsx` 16, `DataSourcePanel.tsx` 13…). Le cliquet existe (`src/test/rawControlGuard.test.ts`, baseline qui ne peut que baisser).

**Files:**
- Modify: chaque fichier `src/builder/**` présent dans `shell/src/test/rawControlBaseline.json`
- Modify: `shell/src/test/rawControlBaseline.json`, `shell/src/test/rawControlGuard.test.ts` (test ajouté)

**Interfaces:**
- Consomme : `ui/kit/{Input,Textarea,NativeSelect,Checkbox,Radio,NumberField,ColorField,Slider}` (relire les props de chacun avant de migrer : `forwardRef`, `aria-*`, `className` acceptés).
- Produit : baseline sans aucune entrée `src/builder/` sauf exceptions listées dans `RAW_CONTROL_EXCEPTIONS` (contrôle dont le comportement natif est requis, ex. `<input type="file">` dans un composant d'upload) avec la raison.

- [ ] **Step 1 : test rouge** — ajouter à `rawControlGuard.test.ts` :

```ts
// SHELL-17 : exceptions motivées (le contrôle natif est requis) ; tout le reste passe au kit.
const RAW_CONTROL_EXCEPTIONS: Record<string, string> = {
  // "src/builder/…/X.tsx": "input type=file : sélection de fichier native",
};

test("lot 1 : plus aucun contrôle natif sous src/builder hors exceptions", () => {
  const left = Object.keys(BASELINE).filter(
    (f) => f.startsWith("src/builder/") && !(f in RAW_CONTROL_EXCEPTIONS),
  );
  expect(left).toEqual([]);
});
```

Run: `cd shell && npx vitest run src/test/rawControlGuard.test.ts`. Expected: FAIL (fichiers `src/builder/` listés).

- [ ] **Step 2 : migrer, fichier par fichier** — `<input>` texte/nombre → `Input`/`NumberField` ; `<textarea>` → `Textarea` ; `<select>` → `NativeSelect` ; `<input type="checkbox|radio|color|range">` → `Checkbox`/`Radio`/`ColorField`/`Slider`. Conserver `id`, `name`, `value`, `onChange`, `aria-*`, `required`, `disabled` ; supprimer les classes de style dupliquées que le kit porte déjà (`h-9 rounded-md border …`). Après **chaque** fichier : son test vitest s'il existe (`ls $(dirname f) | grep <nom>.test`). Un contrôle qui ne peut pas migrer va dans `RAW_CONTROL_EXCEPTIONS` avec sa raison (relue en revue).

- [ ] **Step 3 : abaisser la baseline** — régénérer `rawControlBaseline.json` (patron du test `counts()` ; script `node -e` équivalent à celui de la tâche 17 avec la regex `/<(select|input|textarea)(?=[\s>])/g`, hors `src/ui/kit/`).

- [ ] **Step 4 : tests verts** — Run: `cd shell && npx vitest run src/test/rawControlGuard.test.ts src/test/hGuard.test.ts src/builder` (dossier : un seul run vitest ciblé sur `src/builder`, pas la suite complète), `npx tsc --noEmit`, `npm run lint`, puis E2E des écrans touchés : `npx playwright test e2e/pipeline-builder.spec.ts e2e/app-builder.spec.ts e2e/a11y-audit.spec.ts --project=chromium`. Expected: PASS ; `a11y-audit` sans nouvelle violation (le kit porte les libellés).

- [ ] **Step 5 : commit**

```bash
git add shell/src/builder shell/src/test/rawControlBaseline.json shell/src/test/rawControlGuard.test.ts
git commit -m "refactor(shell): contrôles du builder sur le kit, lot 1 (SHELL-17)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 20 : contrôles natifs → kit, lot 2 — `map`, `shell`, `pages` et reste (SHELL-17, 2/2)

**Constats :** SHELL-17.

**Files:**
- Modify: chaque fichier hors `src/builder/` encore présent dans `rawControlBaseline.json` (`map/LayersPanel.tsx` 10, `map/MapSymbologyEditor.tsx` 10, `map/PopupEditor.tsx` 10, `map/FieldClassificationPicker.tsx` 8, `shell/NewItemButton.tsx` 8, `map/LayerPicker.tsx` 7, `shell/ShareForm.tsx` 7, …)
- Modify: `shell/src/test/rawControlBaseline.json`, `shell/src/test/rawControlGuard.test.ts`

**Interfaces:**
- Consomme : tâche 19 (`RAW_CONTROL_EXCEPTIONS`).
- Produit : `rawControlBaseline.json` ne contient plus que les fichiers de `RAW_CONTROL_EXCEPTIONS`.

- [ ] **Step 1 : test rouge** — ajouter à `rawControlGuard.test.ts` :

```ts
test("lot 2 : la baseline ne contient plus que des exceptions motivées", () => {
  expect(Object.keys(BASELINE).filter((f) => !(f in RAW_CONTROL_EXCEPTIONS))).toEqual([]);
});
```

Run: `cd shell && npx vitest run src/test/rawControlGuard.test.ts`. Expected: FAIL.

- [ ] **Step 2 : migrer** — mêmes règles qu'en tâche 19, fichier par fichier, test vitest du fichier après chaque migration.

- [ ] **Step 3 : abaisser la baseline** — même régénération qu'en tâche 19.

- [ ] **Step 4 : tests verts** — Run: `cd shell && npx vitest run src/test/rawControlGuard.test.ts src/map src/shell src/pages`, `npx tsc --noEmit`, `npm run lint`, `npx playwright test e2e/map-editor.spec.ts e2e/sharing.spec.ts e2e/a11y-audit.spec.ts e2e/touch-map.spec.ts --project=chromium` (noms réels par `ls shell/e2e`). Expected: PASS.

- [ ] **Step 5 : commit**

```bash
git add shell/src/map shell/src/shell shell/src/pages shell/src/test/rawControlBaseline.json shell/src/test/rawControlGuard.test.ts
git commit -m "refactor(shell): contrôles de la carte et du chrome sur le kit, lot 2 (SHELL-17)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 21 : upload raster/terrain dédoublonné, vignettes paresseuses, couverture honnête (SHELL-22, SHELL-23, SHELL-24)

**Constats :** SHELL-22 (0/4 `<img>` avec `loading="lazy"`/dimensions : `ui/kit/ItemCard.tsx:28`, `builder/widgets/gallery.tsx:124`, `builder/widgets/index.tsx:137`, `builder/print/PrintOverlays.tsx:52`) ; SHELL-23 (`RasterUploadButton`/`Terrain3DUploadButton` : 188 lignes chacun, ne diffèrent que par 4 méthodes du client, un préfixe i18n et `accept` ; `Tileset3DUploadButton` a un flux différent — multipart, tiroir, progression — et **reste séparé**) ; SHELL-24 (`DesktopItemClient` couvert à 13 % alors que desktop-etl est **gelé** (v0.4-C tâche 19) ; couverture de `MapView` obtenue en jsdom, sans WebGL).

**Files:**
- Create: `shell/src/map/ConvertedUploadButton.tsx`, `shell/src/test/imgLazyGuard.test.ts`
- Modify: `shell/src/map/RasterUploadButton.tsx`, `shell/src/map/Terrain3DUploadButton.tsx` (deviennent des adaptateurs d'une dizaine de lignes)
- Modify: `shell/src/ui/kit/ItemCard.tsx`, `shell/src/builder/widgets/gallery.tsx`, `shell/src/builder/widgets/index.tsx`
- Modify: `shell/vite.config.ts` (`coverage.exclude` : `src/desktop/**`), `shell/.coverage-threshold` (re-mesuré)
- Modify: `shell/e2e/canvas-render.spec.ts` (test de couleur d'une couche de données)

**Interfaces:**
- Produit : `ConvertedUploadButton(props: { onUploaded: (itemId: string) => void; pollIntervalMs?: number; i18nPrefix: "rasterUpload" | "terrain3dUpload"; accept: string; presign: (name: string, type: string, size: number) => Promise<{ uploadUrl: string; key: string }>; create: (b: { key: string; filename: string; title: string }) => Promise<{ jobId: string }>; getJob: (id: string) => Promise<{ status: string; itemId?: string | null; errorMessage?: string | null }> })`. `RasterUploadButton` et `Terrain3DUploadButton` gardent leur signature publique.

- [ ] **Step 1 : tests rouges** — `shell/src/test/imgLazyGuard.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// SHELL-22 : toute image d'écran est paresseuse et dimensionnée ; l'impression charge tout.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const EAGER_OK = new Set(["src/builder/print/PrintOverlays.tsx"]); // impression : tout doit être chargé

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (f.endsWith(".tsx") && !f.endsWith(".test.tsx")) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

test('chaque <img> d\'écran porte loading="lazy", decoding et des dimensions', () => {
  const bad: string[] = [];
  for (const f of walk("src")) {
    if (EAGER_OK.has(f)) continue;
    for (const m of readFileSync(f, "utf8").matchAll(/<img\b[^>]*>/gs)) {
      const tag = m[0];
      if (!/loading="lazy"/.test(tag) || !/decoding="async"/.test(tag) || !/width=/.test(tag) || !/height=/.test(tag)) bad.push(f);
    }
  }
  expect(bad).toEqual([]);
});
```

Dans `shell/src/map/Terrain3DUploadButton.test.tsx` (existant), aucune modification : il doit rester vert après le dédoublonnage (c'est la preuve de non-régression). Ajouter à `shell/e2e/canvas-render.spec.ts` :

```ts
test("une couche de données est réellement dessinée (WebGL, pas jsdom)", async ({ page }) => {
  await mockCore(page);
  await page.goto("/maps/map-geojson-red");
  const canvas = page.locator("canvas.maplibregl-canvas");
  await expect(canvas).toHaveCount(1);
  await expect
    .poll(async () => redPixels(page, await canvas.screenshot()), { timeout: 15_000 })
    .toBeGreaterThan(50);
});
```

avec `redPixels` écrit sur le patron de `distinctColors` (même décodage, compte des pixels `r > 200 && g < 60 && b < 60`), et dans `shell/e2e/mocks.ts` une config `map-geojson-red` : une couche `feature` GeoJSON inline (un polygone couvrant le centre de la vue) avec `paint: { "fill-color": "#ff0000", "fill-opacity": 1 }`, servie par le handler `/configs/by-item/` existant (même mécanisme que `TILED_MAP_CONFIG`).

Run: `cd shell && npx vitest run src/test/imgLazyGuard.test.ts && npx playwright test e2e/canvas-render.spec.ts --project=chromium`. Expected: FAIL (3 fichiers ; config `map-geojson-red` absente).

- [ ] **Step 2 : implémentation** — `ConvertedUploadButton.tsx` = corps actuel de `RasterUploadButton.tsx` (états, `poll`, `submit`, `toggle`, rendu) où `client.getRasterUploadJob` → `props.getJob`, `client.presignRasterUpload` → `props.presign`, `client.createRasterUpload` → `props.create`, chaque `t("rasterUpload.xxx")` → `t(\`${props.i18nPrefix}.xxx\`)`, `accept=".tif,.tiff,image/tiff"` → `accept={props.accept}` ; garder les commentaires de conception (garde de délai, panneau en ligne, I1). `RasterUploadButton.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { useItemClient } from "../api/hooks";
import { ConvertedUploadButton } from "./ConvertedUploadButton";

export function RasterUploadButton(props: { onUploaded: (itemId: string) => void; pollIntervalMs?: number }) {
  const client = useItemClient();
  return (
    <ConvertedUploadButton
      {...props}
      i18nPrefix="rasterUpload"
      accept=".tif,.tiff,image/tiff"
      presign={(n, ty, s) => client.presignRasterUpload(n, ty, s)}
      create={(b) => client.createRasterUpload(b)}
      getJob={(id) => client.getRasterUploadJob(id)}
    />
  );
}
```

`Terrain3DUploadButton.tsx` : idem avec `terrain3dUpload`, `accept=".tif,.tiff"` et les méthodes `…Terrain3D…`. Le typage `t()` des clés dynamiques : si le catalogue typé refuse une clé template, déclarer l'union des clés utilisées (`type Key = "newButton" | "fileLabel" | …`) et construire `t(\`${prefix}.${key}\` as const)` comme les autres usages dynamiques du dépôt (`grep -rn 't(\`' shell/src | head`).

Images : `ItemCard.tsx` → `<img src={item.thumbnailUrl} alt={item.title} loading="lazy" decoding="async" width={320} height={96} className="h-24 w-full rounded object-cover" />` ; `gallery.tsx` → `loading="lazy" decoding="async" width={320} height={128}` ; widget image (`index.tsx:137`) → `loading="lazy" decoding="async" width={640} height={360}` (les classes `w-full h-full object-cover` gardent le rendu ; les dimensions servent au ratio et évitent le décalage de mise en page).

Couverture : `vite.config.ts`, ajouter `"src/desktop/**"` à `coverage.exclude` avec le commentaire `// SHELL-24 : desktop-etl gelé (v0.4-C tâche 19), hors périmètre 1.0 ; dégel = retirer cette ligne`. Re-mesurer la couverture (`rm -rf dist dist-export && npx vitest run --coverage` est **interdit** ici — suite complète) : la re-mesure de `.coverage-threshold` est faite par le contrôleur à la fusion (plan maître § 5 étape 5) ; noter dans le rapport de tâche que le seuil doit être relevé, jamais abaissé.

- [ ] **Step 3 : falsification** — retirer `loading="lazy"` d'`ItemCard` : le garde échoue. Mettre `fill-opacity: 0` dans `map-geojson-red` : le test E2E échoue. Restaurer.

- [ ] **Step 4 : tests verts** — Run: `cd shell && npx vitest run src/test/imgLazyGuard.test.ts src/map/Terrain3DUploadButton.test.tsx src/map/RasterLayerForm.test.tsx src/map/TerrainPanel.test.tsx src/ui/kit/ItemCard.test.tsx src/builder/widgets/gallery.test.tsx`, `npx tsc --noEmit`, `npx playwright test e2e/canvas-render.spec.ts --project=chromium`. Expected: PASS.

- [ ] **Step 5 : commit**

```bash
git add shell/src/map/ConvertedUploadButton.tsx shell/src/map/RasterUploadButton.tsx shell/src/map/Terrain3DUploadButton.tsx shell/src/ui/kit/ItemCard.tsx shell/src/builder/widgets/gallery.tsx shell/src/builder/widgets/index.tsx shell/src/test/imgLazyGuard.test.ts shell/vite.config.ts shell/e2e/canvas-render.spec.ts shell/e2e/mocks.ts
git commit -m "refactor(shell): upload raster/terrain dédoublonné, vignettes paresseuses, rendu WebGL vérifié (SHELL-22, SHELL-23, SHELL-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 22 : E2E typés contre l'OpenAPI, mocks centraux typés, cliquet sur les specs (QDC-06)

**Constats :** QDC-06 (492 `page.route` + `mocks.ts` 1 083 lignes sans lien avec les types générés ; dérive déjà vécue : `pipeline-builder.spec.ts` servait une config `kind: "app"`). Relecture : `shell/tsconfig.json` n'inclut que `src` et `vite.config.ts` — **les fichiers E2E ne sont jamais vérifiés par `tsc`**.

**Files:**
- Create: `shell/e2e/tsconfig.json`, `shell/e2e/typedRoute.ts`, `shell/src/test/e2eTypedMocksGuard.test.ts`, `shell/src/test/e2eUntypedFulfillBaseline.json`
- Modify: `shell/package.json` (script `typecheck:e2e`, ajouté à `lint`), `shell/e2e/mocks.ts` (handlers via `fulfillTyped`), fichiers E2E en erreur de type

**Interfaces:**
- Produit : `fulfillTyped<P extends keyof paths, M extends Method>(route: Route, path: P, method: M, json: JsonResponse<P, M>, status?: number): Promise<void>` ; `type JsonResponse<P, M>` = union des corps `application/json` des réponses de `paths[P][M]`. `npm run typecheck:e2e` = `tsc -p e2e --noEmit`.

- [ ] **Step 1 : test rouge** — `shell/src/test/e2eTypedMocksGuard.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// QDC-06 : une réponse mockée passe par fulfillTyped (vérifiée contre l'OpenAPI). Cliquet :
// les `route.fulfill(` non typés restants ne peuvent que baisser ; mocks.ts n'en a plus.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (f.endsWith(".ts")) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

function counts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("e2e")) {
    if (f === "e2e/typedRoute.ts") continue;
    const n = (readFileSync(f, "utf8").match(/route\.fulfill\(/g) ?? []).length;
    if (n > 0) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/e2eUntypedFulfillBaseline.json", "utf8"),
);

test("mocks.ts ne contient plus aucune réponse non typée", () => {
  expect(counts()["e2e/mocks.ts"] ?? 0).toBe(0);
});

test("aucune réponse E2E non typée nouvelle", () => {
  expect(Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0))).toEqual([]);
});

test("la baseline suit les migrations (elle ne peut que baisser)", () => {
  const now = counts();
  expect(Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n)).toEqual([]);
});
```

Run: `cd shell && npx vitest run src/test/e2eTypedMocksGuard.test.ts`. Expected: FAIL (baseline absente ; `mocks.ts` : 35).

- [ ] **Step 2 : typecheck E2E** — `shell/e2e/tsconfig.json` :

```json
{
  "extends": "../tsconfig.json",
  "compilerOptions": { "noEmit": true, "types": ["node"] },
  "include": ["./**/*.ts", "../src/api/generated/core-schema.d.ts"]
}
```

`package.json` : `"typecheck:e2e": "tsc -p e2e --noEmit"` et ` && npm run typecheck:e2e` à la fin du script `lint`. Lancer `npx tsc -p e2e --noEmit` et corriger **chaque** erreur (annotations de callbacks, fixtures mal formées : une fixture qui ne correspond pas au contrat est un mock périmé, la corriger d'après `core-schema.d.ts`). Si `e2e-oidc/` a sa propre arborescence, lui appliquer le même `tsconfig` dans cette tâche.

- [ ] **Step 3 : helper typé** — `shell/e2e/typedRoute.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// QDC-06 : réponse mockée vérifiée contre le contrat généré (src/api/generated/core-schema.d.ts).
import type { Route } from "@playwright/test";
import type { paths } from "../src/api/generated/core-schema";

type Method = "get" | "post" | "put" | "patch" | "delete";
type Responses<P extends keyof paths, M extends Method> = paths[P][M] extends { responses: infer R } ? R : never;
export type JsonResponse<P extends keyof paths, M extends Method> = {
  [S in keyof Responses<P, M>]: Responses<P, M>[S] extends { content: { "application/json": infer B } } ? B : never;
}[keyof Responses<P, M>];

export function fulfillTyped<P extends keyof paths, M extends Method>(
  route: Route,
  _path: P,
  _method: M,
  json: JsonResponse<P, M>,
  status = 200,
): Promise<void> {
  return route.fulfill({ status, json });
}
```

Dans `mocks.ts`, chaque `route.fulfill({ json: X })` devient `fulfillTyped(route, "/v1/<chemin OpenAPI exact>", "<méthode>", X)` ; les constantes (`ALL`, `DEFAULT_MAP_CONFIG`…) reçoivent `satisfies` le type de leur réponse quand c'est utile à l'inférence. Les réponses d'erreur (`status: 404, json: {}`) passent un corps RFC 7807 conforme au type de la réponse d'erreur déclarée, ou restent un `route.fulfill` **hors** de `mocks.ts`. Générer la baseline des specs (patron `node -e` de la tâche 17, regex `/route\.fulfill\(/g`, dossier `e2e`, hors `e2e/typedRoute.ts` et `e2e/mocks.ts`).

- [ ] **Step 4 : falsification** — dans `mocks.ts`, servir `kind: "app"` sur la route de config d'un pipeline typé `PipelineConfig` (le cas réel de 2026-09) : `npm run typecheck:e2e` échoue. Restaurer.

- [ ] **Step 5 : tests verts** — Run: `cd shell && npx vitest run src/test/e2eTypedMocksGuard.test.ts && npm run typecheck:e2e && npx playwright test e2e/catalog.spec.ts e2e/pipeline-builder.spec.ts e2e/canvas-render.spec.ts --project=chromium` (specs qui consomment le plus `mocks.ts` : `grep -l mockCore shell/e2e/*.spec.ts | head`). Expected: PASS.

- [ ] **Step 6 : commit**

```bash
git add shell/e2e/tsconfig.json shell/e2e/typedRoute.ts shell/e2e/mocks.ts shell/e2e shell/package.json shell/src/test/e2eTypedMocksGuard.test.ts shell/src/test/e2eUntypedFulfillBaseline.json
git commit -m "test(shell): E2E vérifiés par tsc, mocks centraux typés contre l'OpenAPI (QDC-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 23 : documentation de pilotage — `CLAUDE.md` allégé, `docs/superpowers` hors du chemin des contributeurs, domaines du bilan, captures (QDC-16, QDC-17, QDC-18, QDC-19)

**Constats :** QDC-18 (`CLAUDE.md` à 894/900 lignes, dont ~420 de § Livré ; chaque clôture de couloir y ajoute une ligne) ; QDC-17 (`CONTRIBUTING.md` § Where to find context pointe 412 k lignes de specs/plans) ; QDC-19 (69 libellés de `domaine` : « Carte » 28, « Cartes » 4, « Cartographie » 8… ; bilan périmé) ; QDC-16 (aucune capture d'écran ; la démo publique hébergée est une action du propriétaire, cf. Écarts).

**Files:**
- Create: `docs/superpowers/livre.md` (§ Livré déplacé tel quel), `docs/superpowers/README.md`, `shell/e2e/readme-screenshots.spec.ts`, `docs/assets/screenshots/*.png` (4, générées)
- Modify: `CLAUDE.md` (§ Livré → pointeur ; règle de clôture), `.claude-md-size-threshold` (taille mesurée), `scripts/check_claude_md_size.py` (option `--entries <fichier>`), `.pre-commit-config.yaml` et `.github/workflows/ci.yml` (job `claude-md-size` : seconde invocation sur `livre.md`), `docs/superpowers/plans/2026-12-06-v1-00-plan-maitre.md` § 5 étape 7, `CONTRIBUTING.md` § Where to find context, `.gitattributes`, `README.md` et `README.en.md` (captures), `docs/revue/inventaire-fonctionnalites.jsonl` (champ `domaine`)
- Test: `core/tests/test_feature_inventory.py` (test ajouté), `core/tests/test_claude_md_size.py` (nouveau ou existant : `ls core/tests | grep claude`)

**Interfaces:**
- Produit : `DOMAINES: tuple[str, ...]` dans `core/tests/test_feature_inventory.py` — `("Catalogue", "Cartes", "Apps et builder", "Données", "Analytique", "Automatisation", "Fédération et standards", "IA", "Extensions et SDK", "Identité et accès", "Administration", "Navigation et paramètres", "Exploitation")`.
- Produit : `check_claude_md_size.py CLAUDE.md .claude-md-size-threshold [--entries docs/superpowers/livre.md]` (la règle « une entrée ≤ 12 lignes » s'applique au fichier `--entries`).

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_feature_inventory.py` :

```python
DOMAINES = (
    "Catalogue", "Cartes", "Apps et builder", "Données", "Analytique", "Automatisation",
    "Fédération et standards", "IA", "Extensions et SDK", "Identité et accès", "Administration",
    "Navigation et paramètres", "Exploitation",
)


def test_every_feature_uses_a_canonical_domain():
    bad = sorted({f.domain for f in load_inventory(INVENTORY)} - set(DOMAINES))
    assert bad == []
```

et dans le test du garde-fou de `CLAUDE.md` (créer `core/tests/test_claude_md_size.py` s'il n'existe pas) :

```python
# SPDX-License-Identifier: Apache-2.0
"""QDC-18 : CLAUDE.md ne porte plus le récit de livraison ; livre.md garde la règle d'une entrée courte."""

import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_claude_md_points_to_livre_and_stays_small():
    text = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
    assert "docs/superpowers/livre.md" in text
    assert len(text.splitlines()) <= 520


def test_livre_entries_are_checked():
    r = subprocess.run(
        [sys.executable, "scripts/check_claude_md_size.py", "CLAUDE.md", ".claude-md-size-threshold",
         "--entries", "docs/superpowers/livre.md"],
        cwd=REPO, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
```

Run: `cd core && uv run pytest tests/test_feature_inventory.py tests/test_claude_md_size.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL (69 libellés ; pointeur absent).

- [ ] **Step 2 : domaines** — réécrire le seul champ `domaine` (ids **inchangés**) :

```bash
cd /home/lenen/projets/geostudio && python3 - <<'EOF'
import json, pathlib
MAP = {
 "Catalogue": ["Catalogue", "Catalogue/Items", "Catalogue/Métadonnées", "Catalogue/Portails publics", "Recherche"],
 "Cartes": ["Carte", "Cartes", "Cartographie", "Configs/MapConfig", "Configs/Impression"],
 "Apps et builder": ["Apps & sites", "Builder", "Configs/AppConfig", "Configs/Schéma", "Export statique"],
 "Données": ["Données", "Collections", "Features (OGC API)", "Collecte", "Configs/Dataset"],
 "Analytique": ["Analytique", "Configs/Bookmark"],
 "Automatisation": ["Automatisation", "Configs/Pipeline", "Configs/Alerte", "Configs/Rapport", "Tâches"],
 "Fédération et standards": ["Fédération des données"],
 "IA": ["IA", "Plateforme IA"],
 "Extensions et SDK": ["Extensibilité"],
 "Identité et accès": ["auth", "roles", "sharing", "users", "tenants", "Sécurité", "Réseau/Sécurité"],
 "Administration": ["Administration", "instance", "audit", "Supervision", "Conformité", "Gouvernance/Licences"],
 "Navigation et paramètres": ["Navigation", "Paramètres", "i18n"],
 "Exploitation": ["Déploiement", "Provisioning", "Sauvegarde", "Release", "CI/Qualité", "Interne"],
}
inv = {old: new for new, olds in MAP.items() for old in olds}
SPECIAL = {"Builder — SDK & extensions": "Extensions et SDK", "Builder — Copilote IA": "IA",
           "Builder — Analytique globale": "Analytique", "Builder — Cross-filter": "Analytique",
           "Builder — Requete visuelle": "Analytique", "Builder — Automatisation (pipelines)": "Automatisation"}
p = pathlib.Path("docs/revue/inventaire-fonctionnalites.jsonl")
out, unknown = [], set()
for line in p.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    row = json.loads(line)
    d = row["domaine"]
    row["domaine"] = SPECIAL.get(d) or inv.get(d) or ("Apps et builder" if d.startswith("Builder") else None)
    if row["domaine"] is None:
        unknown.add(d); row["domaine"] = d
    out.append(json.dumps(row, ensure_ascii=False))
p.write_text("\n".join(out) + "\n", encoding="utf-8")
print("inconnus :", sorted(unknown))
EOF
```

Tout libellé « inconnu » (ajouté par un couloir depuis le 2026-12-06) est ajouté à `MAP` et le script relancé ; vérifier que la sérialisation (`ensure_ascii=False`, ordre des clés) ne produit **aucun autre** diff (`git diff --word-diff docs/revue/inventaire-fonctionnalites.jsonl | grep -v domaine | grep '\[-' | head` : vide). Ce rangement sert aussi de base à UX-21 (taxonomie produit, hors périmètre de ce plan).

- [ ] **Step 3 : CLAUDE.md** — déplacer **tel quel** le contenu de `### Livré` (de la règle « une ligne par chantier » à la dernière entrée, avant `### Conventions tranchées`) dans `docs/superpowers/livre.md` sous un titre `# Livré (une ligne par chantier)` + la règle. Dans `CLAUDE.md`, `### Livré` ne garde que :

```markdown
### Livré

Une ligne par chantier, **dans [`docs/superpowers/livre.md`](docs/superpowers/livre.md)**
(déplacé par le couloir v0.6-L, QDC-18, ce fichier est chargé à chaque session). Récit d'exécution :
`docs/superpowers/2026-08-27-historique-execution-continu.md`.

**Jalons atteints : M1, M2, M4, M5, M11, M12, M13, M14, M15, M16.**
```

Mettre à jour la règle « À la clôture d'un SP » (§ Comment on travaille) : « une ligne dans `docs/superpowers/livre.md` » au lieu de « une ligne dans `### Livré` ci-dessous » ; même correction au plan maître § 5 étape 7. `scripts/check_claude_md_size.py` : ajouter l'argument facultatif `--entries <fichier>` qui applique `_entry_sizes`/`MAX_ENTRY_LINES` à ce fichier (section entière) au lieu de `### Livré` de `CLAUDE.md` ; quand `CLAUDE.md` n'a plus d'entrées, la vérification d'entrées y est vide (aucune erreur). Mesurer `wc -l CLAUDE.md` et écrire cette valeur dans `.claude-md-size-threshold` (doctrine : mesuré, pas arrondi). Ajouter la seconde invocation au hook `claude-md-size` (`files: ^(CLAUDE\.md|docs/superpowers/livre\.md)$`) et au job CI `claude-md-size`.

- [ ] **Step 4 : docs/superpowers hors du chemin des contributeurs** — `CONTRIBUTING.md` § Where to find context : garder `CLAUDE.md` (« working guide of the agent-driven workflow ») et `docs/vision/`, remplacer la puce `docs/superpowers/specs|plans` par « `docs/guides/` and the documentation site — user and operator documentation » et « `docs/adr/` — architecture decisions » ; une phrase : « `docs/superpowers/` holds the internal history of agent sessions (specs, plans, execution logs); you do not need it to contribute. » `docs/superpowers/README.md` (10 lignes, anglais) : ce que contient le dossier, qu'il n'est pas de la documentation produit, où est la documentation produit. `.gitattributes` : `docs/superpowers/** linguist-documentation=true linguist-generated=true` (repli des diffs et exclusion des statistiques de langage sur GitHub ; **ne pas** ajouter de `.ignore` : la recherche des agents en dépend).

- [ ] **Step 5 : captures** — `shell/e2e/readme-screenshots.spec.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// QDC-16 : captures du README, régénérées à la main (GS_SCREENSHOTS=1), jamais en CI.
import { test } from "@playwright/test";
import { mockCore } from "./mocks";

test.skip(!process.env.GS_SCREENSHOTS, "captures du README : GS_SCREENSHOTS=1");
test.use({ viewport: { width: 1440, height: 900 } });

const SHOTS: Array<[string, string]> = [
  ["catalogue", "/"],
  ["carte", "/maps/map-1"],
  ["app", "/apps/1"],
  ["pipeline", "/pipelines/pipe-1"],
];

for (const [name, url] of SHOTS) {
  test(`capture ${name}`, async ({ page }) => {
    await mockCore(page);
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await page.screenshot({ path: `../docs/assets/screenshots/${name}.png` });
  });
}
```

(URL réelles des écrans après v0.5-F : relire `shell/src/shell/routes.tsx`.) Générer : `cd shell && GS_SCREENSHOTS=1 npx playwright test e2e/readme-screenshots.spec.ts --project=chromium`. Relire chaque image (aucune donnée personnelle, aucun texte de mock absurde). Insérer dans `README.md` et `README.en.md`, sous la présentation, un tableau 2 × 2 de ces images avec `alt` descriptif.

- [ ] **Step 6 : falsification** — remettre une entrée « Carte » dans l'inventaire : `test_every_feature_uses_a_canonical_domain` échoue. Restaurer.

- [ ] **Step 7 : tests verts** — Run: `cd core && uv run pytest tests/test_feature_inventory.py tests/test_claude_md_size.py -q --basetemp=$SCRATCH/pt-v06l` ; `python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold --entries docs/superpowers/livre.md` ; `cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check`. Expected: PASS.

- [ ] **Step 8 : commit**

```bash
git add CLAUDE.md docs/superpowers/livre.md docs/superpowers/README.md .claude-md-size-threshold scripts/check_claude_md_size.py .pre-commit-config.yaml .github/workflows/ci.yml docs/superpowers/plans/2026-12-06-v1-00-plan-maitre.md CONTRIBUTING.md .gitattributes README.md README.en.md docs/assets/screenshots shell/e2e/readme-screenshots.spec.ts docs/revue/inventaire-fonctionnalites.jsonl core/tests/test_feature_inventory.py core/tests/test_claude_md_size.py
git commit -m "docs: CLAUDE.md allégé (livre.md), domaines du bilan canoniques, captures du README (QDC-16, QDC-17, QDC-18, QDC-19)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 24 : `create_app` découpé en `app/bootstrap/`, plafond de corps par défaut, titre OpenAPI (CORE-10, QDC-24)

**Constats :** CORE-10 (`create_app` 559 lignes, `main.py` 821 ; les plafonds de corps sont aiguillés par regex de chemin : chaque nouvelle route sensible doit y penser) ; QDC-24 (titre OpenAPI hérité « GeoStudio Builder Service », `main.py:277`).

**Conception :** déplacement **à l'identique** des blocs de `create_app` vers trois modules, avec une table de routes figée avant/après comme preuve ; un seul changement de comportement : un plafond de corps **par défaut** de 32 Mio sur toute écriture `/v1/*` qui déclare un `Content-Length` (les plafonds spécifiques restent ; pas de 411 pour le défaut, pour ne casser aucun client chunked). Les gros fichiers passent par S3 présigné : aucune route légitime n'approche 32 Mio (soumission publique : 26 Mio, règle dédiée).

**Files:**
- Create: `core/app/bootstrap/__init__.py`, `core/app/bootstrap/errors.py`, `core/app/bootstrap/middleware.py`, `core/app/bootstrap/wiring.py`
- Create: `core/tests/data/route_table.json` (généré **avant** le découpage), `core/tests/test_bootstrap_split.py`
- Modify: `core/app/main.py`, `core/pyproject.toml` (couche `app.bootstrap` sous `app.main` dans le contrat `layered architecture`), `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`

**Interfaces:**
- Produit : `bootstrap.errors.register_exception_handlers(app: FastAPI) -> Callable` (renvoie le handler HTTP à poser sur le montage MCP) ; `bootstrap.middleware.register_inner_middlewares(app: FastAPI, *, rate_limiter) -> None` (lecture seule, corps, débit, CORS d'export) ; `bootstrap.middleware.register_outer_middlewares(app: FastAPI) -> None` (ProxyHeaders, RequestId, CORS de dev) ; `bootstrap.middleware.DEFAULT_MAX_BODY_BYTES = 32 * 1024 * 1024` ; `bootstrap.wiring.include_routers(app: FastAPI) -> None` ; `bootstrap.wiring.override_dependencies(app: FastAPI, session_factory) -> None`. `app.main` réexporte `trusted_proxy_hosts`, `_EXPORT_PATH_RE`, `_core_version` (importés par des tests). `/health` reste dans `main.py` (`app.main.jobs_backlog` est monkeypatché par un test).

- [ ] **Step 1 : figer la table de routes (avant tout changement)** —

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" CORE_ENV=development \
  DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run python - <<'EOF'
import json, pathlib
from app.main import create_app
app = create_app()
rows = sorted({(getattr(r, "path", ""), ",".join(sorted(getattr(r, "methods", None) or []))) for r in app.routes})
mw = [m.cls.__name__ for m in app.user_middleware]
pathlib.Path("tests/data").mkdir(exist_ok=True)
pathlib.Path("tests/data/route_table.json").write_text(json.dumps({"routes": rows, "middleware": mw}, indent=1) + "\n")
print(len(rows), mw)
EOF
```

(Mêmes variables que la suite ; les flags par défaut de l'environnement de test. Si `create_app()` exige d'autres valeurs depuis v0.3-B, reprendre celles du test de démarrage de la tâche 15.)

- [ ] **Step 2 : tests rouges** — `core/tests/test_bootstrap_split.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : create_app découpé sans changer une seule route ni l'ordre des middlewares ;
plafond de corps par défaut ; QDC-24 : titre du contrat."""

import inspect
import json
import pathlib

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.postgis
DATA = pathlib.Path(__file__).parent / "data/route_table.json"


def _app():
    from app.main import create_app

    return create_app()


def test_routes_and_middleware_order_are_unchanged(core_db):
    app = _app()
    rows = sorted({(getattr(r, "path", ""), ",".join(sorted(getattr(r, "methods", None) or []))) for r in app.routes})
    expected = json.loads(DATA.read_text())
    assert [list(r) for r in rows] == expected["routes"]
    assert [m.cls.__name__ for m in app.user_middleware] == expected["middleware"]


def test_create_app_is_short():
    from app import main

    assert len(inspect.getsource(main.create_app).splitlines()) <= 120


def test_default_body_cap_applies_to_any_v1_write(core_db):
    client = TestClient(_app())
    r = client.post(
        "/v1/items", content=b"{}", headers={"Content-Length": str(40 * 1024 * 1024), "Authorization": "Bearer t"}
    )
    assert r.status_code == 413
    assert r.headers["content-type"].startswith("application/problem+json")


def test_openapi_title_is_the_product_name(core_db):
    assert _app().openapi()["info"]["title"] == "GeoStudio API"
```

Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_bootstrap_split.py -q --basetemp=$SCRATCH/pt-v06l`. Expected: FAIL sur la taille, le plafond (pas de 413) et le titre ; PASS sur la table (rien n'a encore bougé — c'est le point fixe).

- [ ] **Step 3 : découper** — déplacer **verbatim** (commentaires compris) :
  - `bootstrap/errors.py` : tous les `@app.exception_handler(...)` de `create_app` (validation, requête, HTTP, `AggregateBusy`, quota, `TableNotFound`, `UnsupportedTable`, non géré) dans `def register_exception_handlers(app: FastAPI) -> Callable:` qui les déclare sur `app` et renvoie `_http_exception_handler` ;
  - `bootstrap/middleware.py` : constantes et regex de tête de `main.py` (`MAX_CONFIG_BODY_BYTES`, `_CONFIG_WRITE_PATH_RE`, `_PUBLIC_SUBMIT_PATH_RE`, `MAX_PUBLIC_SUBMIT_BODY_BYTES`, `_BODY_LIMITS`, `_AGGREGATE_PATH_RE`, `_EXPORT_PATH_RE`, `_EXPORT_READ_PATH_RE`, `_APPEXPORT_CORS_PATH_RE`, `_APPEXPORT_CORS_RULES`, `trusted_proxy_hosts`, `_ListedOriginsCORS`) ; `register_inner_middlewares(app, *, rate_limiter)` reçoit les quatre `@app.middleware("http")` (`read_only_guard`, `body_limit`, `rate_limit_guard`, `appexport_cors` sous sa condition) **dans le même ordre** ; `register_outer_middlewares(app)` reçoit les trois `add_middleware` de fin, dans le même ordre ;
  - `bootstrap/wiring.py` : construction du `v1_router` + inclusions conditionnelles + `app.include_router(v1_router)` → `include_routers(app)` (garder `app.state.ogc_tiles_enabled = …`) ; tous les `app.dependency_overrides[...]` (session exclue) → `override_dependencies(app, session_factory)`.
  `create_app` garde : validations de démarrage, moteur, MCP, `lifespan`, `FastAPI(...)` avec `title="GeoStudio API"`, `_openapi`/swagger, puis les appels `register_exception_handlers`, création du limiteur + `bind` du limiteur horaire, `register_inner_middlewares`, override de session, `include_routers`, `override_dependencies`, `/health`, montage MCP (avec le handler renvoyé), `register_outer_middlewares`. `main.py` réexporte (`from app.bootstrap.middleware import _EXPORT_PATH_RE, trusted_proxy_hosts  # noqa: F401`).

  Plafond par défaut, dans `body_limit` après la boucle des règles spécifiques (le `for … else` : si aucune règle n'a matché) :

```python
DEFAULT_MAX_BODY_BYTES = 32 * 1024 * 1024  # CORE-10 : toute écriture /v1, sauf règle dédiée


def _default_cap_exceeded(request) -> bool:
    length = request.headers.get("content-length")
    return (
        request.url.path.startswith("/v1/")
        and length is not None
        and length.isdigit()
        and int(length) > DEFAULT_MAX_BODY_BYTES
    )
```

  et, dans `body_limit`, si aucune règle de `_BODY_LIMITS` ne correspond et `_default_cap_exceeded(request)` → même réponse 413 RFC 7807 que les règles dédiées (`detail=f"request too large (max {DEFAULT_MAX_BODY_BYTES} bytes)"`, via `problem()` du catalogue d'erreurs si v0.3-B l'y a fait passer). Étendre `body_limit` à `PATCH` (aujourd'hui `{"POST", "PUT"}`) pour le seul plafond par défaut.

  `pyproject.toml` : insérer `"app.bootstrap",` juste sous `"app.main",` dans `layers` du contrat `layered architecture`.

- [ ] **Step 4 : régénérer le contrat** — incantation OpenAPI + types TS (Global Constraints). Attendu : seul `info.title` change dans `openapi.json` ; `core-schema.d.ts` inchangé ou commentaire d'en-tête seul.

- [ ] **Step 5 : falsification** — inverser deux appels `add_middleware` dans `register_outer_middlewares` : `test_routes_and_middleware_order_are_unchanged` échoue. Restaurer.

- [ ] **Step 6 : tests verts** — Run: `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest tests/test_bootstrap_split.py tests/test_body_limit.py tests/test_read_only_mode.py tests/test_rate_limit.py tests/test_appexport_cors.py tests/test_error_handlers.py tests/test_health.py tests/test_trusted_proxies.py -q --basetemp=$SCRATCH/pt-v06l` (noms réels : `grep -l "body_limit\|read_only\|rate_limit\|appexport_cors\|exception_handler\|/health\|trusted_proxy" core/tests/*.py | head -20`), `uv run lint-imports`, `uv run ruff check . && uv run ruff format --check .`. Expected: PASS.

- [ ] **Step 7 : commit**

```bash
git add core/app/bootstrap core/app/main.py core/pyproject.toml core/tests/data/route_table.json core/tests/test_bootstrap_split.py core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "refactor(core): create_app découpé en app/bootstrap, plafond de corps par défaut, titre du contrat (CORE-10, QDC-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 25 : revue de clôture du couloir v0.6-L

**Constats :** clôture (tous les constats du couloir).

**Files:**
- Modify: `CHANGELOG.md` (`## [Unreleased]`), `docs/revue/2026-09-04-backlog.md`, `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` (AUD-008, AUD-126 si cités)

- [ ] **Step 1 : portes de qualité (fichiers et specs touchés seulement)** —

```bash
cd core && uv run ruff check . && uv run ruff format --check .
uv run mypy --strict $(grep -oP '(?<=mypy --strict ).*' ../.github/workflows/ci.yml | head -1)
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt uv run pytest \
  tests/test_jobs_sync_pool.py tests/test_cdc_compaction.py tests/test_lake_vanished_file.py \
  tests/test_ingestion_stream_from_disk.py tests/test_worker_liveness.py tests/test_third_party_images.py \
  tests/test_baseline_schema.py tests/test_upgrade_floor.py tests/test_mutation_scores.py tests/test_enqueue.py \
  tests/test_clock.py tests/test_mypy_ratchet.py tests/test_shipped_defaults.py tests/test_license_headers.py \
  tests/test_feature_inventory.py tests/test_claude_md_size.py tests/test_bootstrap_split.py \
  -q --basetemp=$SCRATCH/pt-v06l
cd ../shell && npm run lint && npm run format:check && npm run typecheck:e2e
npx vitest run src/api/queryKeys.test.ts src/test/queryKeyGuard.test.ts src/test/largeFileGuard.test.ts \
  src/test/rawControlGuard.test.ts src/test/imgLazyGuard.test.ts src/test/e2eTypedMocksGuard.test.ts \
  src/map/Terrain3DUploadButton.test.tsx src/builder/widgets/form.test.tsx
npx playwright test e2e/canvas-render.spec.ts e2e/pipeline-builder.spec.ts e2e/a11y-audit.spec.ts --project=chromium
cd .. && uvx --from actionlint-py actionlint .github/workflows/mutation.yml .github/workflows/ci.yml
pre-commit run --all-files
python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold --entries docs/superpowers/livre.md
```

Expected: tout vert. La suite complète, la couverture (`.coverage-threshold` cœur et shell, relevée jamais abaissée — SHELL-24 exclut `src/desktop/**`), le build et le bundle sont rejoués par le contrôleur à la fusion (plan maître § 5).

- [ ] **Step 2 : CHANGELOG** (anglais, `## [Unreleased]`) —
  - `### Breaking changes` : « **Upgrades are supported from v0.2.0 onwards** (D14, ADR 0036). Migrations 0001–0180 were replaced by a single baseline revision `0180` (the v0.2.0 schema); a database older than v0.2.0 is refused at startup with instructions: upgrade to v0.2.0 first, then to the target version. » ; « Workers now start through `python -m scripts.run_worker` (same options as `procrastinate worker`); custom deployments overriding the worker command must switch to it, or the liveness probe will fail. »
  - `### Changed` : default 32 MiB request-body cap on `/v1` writes ; worker liveness reads a local heartbeat (OPS-14) ; third-party images pinned by digest ; OpenAPI title `GeoStudio API` ; imports streamed from disk (DATA-17) ; lake compaction deletes merged files after a one-hour grace (DATA-10).
  - `### Internal` : mutation testing nightly ; mypy baseline ≤ 100 ; single `enqueue()` ; `app.clock` ; typed E2E mocks.

- [ ] **Step 3 : backlog et AUD** — `docs/revue/2026-09-04-backlog.md` : ouvrir une `REV-nnn` par reliquat réel : (a) relever les planchers de mutation au premier run nocturne (tâche 8) ; (b) littéraux React Query locaux restants (cliquet `queryKeyBaseline.json`) ; (c) 14 fichiers > 600 lignes sous cliquet (`largeFileBaseline.json`) ; (d) `route.fulfill` non typés restants dans les specs (cliquet) ; (e) machine d'états partagée des jobs (CORE-12, post-1.0) ; (f) DuckLake (DATA-10, post-1.0) ; (g) démo publique hébergée et image tout-en-un (QDC-16/OPS-25, décision du propriétaire) ; (h) contrôles natifs restants en `RAW_CONTROL_EXCEPTIONS`. AUD-008 → fermé (tâche 15) ; AUD-126 → fermé ou partiel selon `RAW_CONTROL_EXCEPTIONS`. Un job CI jamais exécuté réellement (mutation nocturne) = `partiel` (piège n°12).

- [ ] **Step 4 : actions du contrôleur (hors agent, à consigner)** — tag local périmé (SEC-25) : `git tag -d v0.1.0 && git fetch origin tag v0.1.0` puis vérifier `git rev-parse v0.1.0^{} = $(git ls-remote origin 'refs/tags/v0.1.0^{}' | cut -f1)` ; régénérer le bilan (`PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write`) après la suite complète ; recréer `gs_v1_debt` et toute base de couloir après la tâche 7 (les bases non trackées par Alembic portent l'ancienne chaîne) ; une ligne dans `docs/superpowers/livre.md` (nouvelle règle, tâche 23).

- [ ] **Step 5 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/revue/audit-2026-10-16/100-reliquats-partiels.md
git commit -m "docs: clôture du couloir v0.6-L dette technique et qualité (changelog, backlog)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

### Constats du périmètre déjà couverts ailleurs (faux négatifs de l'extraction mécanique)

| Constat | Couvert par | Preuve |
|---|---|---|
| OPS-17 (`scripts/upgrade.sh`) | v0.4-C **tâche 13** (`scripts/upgrade.sh`, montée sauvegardée, épinglée, cosign) + tâches 14-15 (empreintes, job N-1 → N) | `2026-12-06-v04-c-installation-exploitation.md:2187` |
| OPS-19 (Trivy informatif) | URG **tâche 17** (porte Trivy bloquante sur CRITICAL corrigeable), fusionnée | commit `194e05f4` |
| OPS-20 (doublon push/PR, desktop à chaque push) | v0.4-C **tâche 19** (REV-400 tranché, `dev-push-verdict`, desktop-etl gelé, spike retiré) ; reliquat Dependabot → tâche 5 de ce plan | `v04-c:3428` |
| DATA-23 (chiffres d'op de `CLAUDE.md`) | URG **tâche 18** (chiffres re-mesurés, commit `865ab793`) ; compteur généré : v0.6-J **tâche 15** (`docs/reference/operations-pipeline.md` généré depuis `OPERATIONS`, porte `--check`) | `v06-j:2989` |
| CORE-25 (index de clés métier de `collection_writer`) | v0.6-I **tâches 12-14** (index d'attribut déclaratifs, spec 0181, onglet « Index ») : l'auteur indexe ses `keyColumns` ; aucun N+1 résiduel prouvé (« nv » dans le rapport) | `v06-i:2707` ; `collection_writer.py:256` (`ponytail:` déjà présent) |
| QDC-20 (couverture de `cdc/main.run()`) | **Déjà vrai dans le code** : `tests/test_cdc_run.py` pilote `run()` avec doublures ; mesuré le 2026-12-06 : `app/cdc/main.py` **98 %** (lignes 172, 190, 304 seules non couvertes : retour sur SIGTERM pendant l'élection, drain vide, `__main__`) | `pytest tests/test_cdc_main.py tests/test_cdc_run.py tests/test_cdc_shutdown.py --cov=app.cdc.main` |
| QDC-09 / QDC-25 | hors de ce périmètre ; couverts par v0.6-H tâche 3 (ADR stabilité) et v0.6-J tâche 18 (DCO, GOVERNANCE) | — |

### Constats reportés ou réduits (décision de ce plan)

- **OPS-25 (image « tout-en-un » `docker run`) : non planifié, recommandation contraire.** v0.4-C livre « essayer en cinq minutes » sur images publiées (tâches 1, 2, 17 : compose sans compilation, mode mini) et v0.5-F des données d'exemple chargeables. Une image unique (Postgres + MinIO + cœur + worker + shell sous un superviseur) serait un second artefact de déploiement à construire, signer, scanner et tester, divergent du compose réel (piège n°2) pour un gain marginal sur `docker compose up`. **À confirmer par le propriétaire** ; REV ouverte en tâche 25 (g).
- **QDC-16 (démo publique hébergée)** : l'hébergement d'une instance publique (mode démo lecture seule SP-9 existant) est une action du propriétaire (domaine, machine, données) ; ce plan livre seulement les captures du README (tâche 23).
- **CORE-12** : seule la partie « idiome unique » (tâche 9). La machine d'états partagée des 17 tables de statut et l'unification des 18 balayages restent **post-1.0** (classement du rapport).
- **CORE-18** : seules les deux affirmations fausses prouvées sont corrigées. Les 1 625 références de tickets du code ne sont pas auditées une à une (coût ≫ valeur) ; la porte durable est la règle de revue « une docstring décrit le comportement, pas l'historique ».
- **CORE-19** : cible ≤ 100 erreurs gelées et deux domaines métier (`items`, `sharing`) au strict ; `collections` (88 erreurs strict) et `features` (149) restent sous le cliquet large, qui ne peut plus que baisser (tâche 12).
- **SHELL-16** : seul `form.tsx` est découpé ; les 14 autres fichiers > 600 lignes sont figés par le cliquet de la tâche 18 (ils ne peuvent que maigrir).
- **SHELL-23** : `Tileset3DUploadButton` (multipart, tiroir, progression) reste séparé : flux différent, pas une duplication.
- **SHELL-24** : la couverture de `DesktopItemClient` n'est pas relevée par des tests (desktop-etl gelé) mais exclue honnêtement de la mesure ; la couverture jsdom de `MapView` est complétée par une preuve de rendu WebGL réelle (pixels d'une couche), pas remplacée.
- **QDC-08** : l'injection `If-Match: *` reste globale (REV-383 ; marqueur `strict_if_match` existant) ; `CORE_ENV=development` reste global (seule voie du mode mock) mais un test de démarrage prouve les défauts de production.
- **QDC-21** : planchers initialisés à 0 jusqu'au premier run nocturne réel (on ne fixe pas un seuil non mesuré).
- **DATA-10** : partie S seulement (corbeille + relecture) ; DuckLake post-1.0 (feuille de route § 4).

### Hypothèses à vérifier en premier (piège n°3)

1. **procrastinate 3.9** : `App.open(pool)` marque le pool externe et rend les appels suivants sans effet (`sync_psycopg_connector.py:100-115`) ; noms des paramètres de `App.run_worker_async` (`queues`, `concurrency`, `shutdown_graceful_timeout`) et installation des gestionnaires de signaux par défaut (tâches 1 et 4).
2. **DuckDB** : `duckdb.HTTPException` est une sous-classe de `duckdb.IOException`, et le message d'un fichier S3 disparu contient « No files found » ou « HTTP 404 » (tâche 2) — reproduire avec un glob sur un préfixe vidé de MinIO de test avant de figer `_VANISHED`.
3. **pg_dump** : même version majeure que le serveur (`docker exec gs-v1-test pg_dump`) ; lignes `\restrict` émises par les versions récentes ; `--data-only` produit des `COPY … FROM stdin` non exécutables par psycopg (utiliser `--inserts`) (tâche 6).
4. **psycopg 3** : `driver_connection.execute(<script multi-instructions>)` sans paramètres passe (protocole simple) ; `scripts/` est présent dans l'image `core` pour l'import de `ROLES_PRELUDE` par la révision de base, sinon fichier SQL dédié (tâche 7).
5. **Alembic** : comportement de `ScriptDirectory.get_revision` sur un id inconnu (renvoie `None` ou lève) dans la version verrouillée (tâche 7).
6. **Instances v0.2.0-rc*** : leur tête peut être < 0180 ; elles sont refusées comme v0.1.x (ADR 0036, conséquence assumée).
7. **mutmut** : noms des options `[tool.mutmut]` et format exact de `mutmut results --all true` dans la version installée ; besoin de la base de test pour `tests/test_quotas_service.py` (tâche 8).
8. **Dependabot** : `groups.<nom>.patterns` accepté pour l'écosystème `uv` (seul `dependency-type` est documenté comme non supporté) ; digest d'**index multi-arch** pour chaque image tierce (tâche 5).
9. **`TMPDIR` du worker** en Helm (`/scratch`, emptyDir) pour le fichier d'import temporaire (tâche 3) ; `/tmp` inscriptible dans les conteneurs worker pour le fichier de battement (tâche 4 : si le système de fichiers racine est en lecture seule, déplacer `HEARTBEAT_FILE` sous `/scratch`).
10. **État réel après les couloirs amont** (piège n°12) : listes de sites `.defer()`, de copies d'horloge, de fichiers mypy, de contrôles natifs et de clés React Query **re-mesurées au démarrage de chaque tâche** ; les chiffres du plan datent du 2026-12-06.

### Dépendances vers les autres couloirs

- Phase L1 démarre après v0.6 (H, I, J) ; phase L2 après la fusion de K. REL (`2026-12-06-v10-sortie.md`, migrations 0300-0309) démarre après L : la tâche 7 change la racine de la chaîne Alembic, REL doit partir de cette chaîne.
- Toute base de test de couloir encore ouverte au moment de la fusion de la tâche 7 est recréée (plan maître § 3).
