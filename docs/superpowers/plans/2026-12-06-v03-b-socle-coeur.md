# v0.3-B « Socle du cœur » : config typée, codes d'erreur, tests sur PostGIS — plan d'implémentation

> **Pour les agents d'exécution :** SOUS-SKILL REQUIS : `superpowers:subagent-driven-development`
> (recommandé) ou `superpowers:executing-plans`, tâche par tâche. Les étapes utilisent des cases
> `- [ ]`. Une revue par tâche **et** une revue finale de branche (piège n°4).

**Goal :** le cœur lit sa configuration une seule fois dans un objet typé validé au démarrage, émet
des codes d'erreur issus d'un catalogue énuméré, ne contient plus une ligne de SQLite en production,
et n'embarque plus les pilotes des op expérimentales dans son image par défaut.

**Architecture :** un module racine `app/settings.py` (pydantic-settings, déjà présent dans le
verrou comme transitive de `mcp`) devient l'unique lecteur de l'environnement ; une garde AST à
cliquet (`SETTINGS_PENDING`) migre les 85 fichiers lecteurs par domaine, puis passe à zéro. Les
erreurs passent par `ApiError(status, ErrorCode.X, detail)` et un constructeur unique `problem()`
dans `app/errors.py` ; un codemod jetable réécrit les ~460 `HTTPException` à détail littéral en
gardant **la même valeur de `code`** qu'aujourd'hui. Les tests SQLite basculent par lots sur une
fixture `core_db` (base PostGIS vidée par `TRUNCATE` à chaque test), puis le code SQLite est retiré.

**Tech Stack :** Python 3.12, FastAPI, SQLAlchemy 2, pydantic-settings 2.15, PostGIS (base de test
`gs_v1_core`), import-linter, mypy (cliquet `.mypy-baseline.json`), uv (extras optionnels).

## Global Constraints

- Sources, par ordre d'autorité : `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 6 décisions
  actées), `docs/revue/analyse-v1.0/01-core-architecture.md` (principal), `03-donnees-etl-analytics.md`,
  `08-qualite-docs-communaute.md`, `CLAUDE.md`, puis **le code réel** (piège n°12 : relire chaque
  fichier avant de le modifier).
- Constats fermés par ce plan : **CORE-03, CORE-04 (reliquats), CORE-05, CORE-06, CORE-07, CORE-08
  (décision documentée), CORE-11 (reliquat `jobs/common`), CORE-17, CORE-22, DATA-22**, § 5 de la
  feuille de route (QGIS hors `app/`, renommages, dépréciation du géocodage synchrone).
- **Migrations réservées : 0210-0219. Ce plan n'en utilise aucune** (aucun changement de schéma
  Postgres : `sqlite_where` ne produit aucune DDL Postgres).
- Base de test du couloir : `gs_v1_core` sur le conteneur `postgis-test` (port hôte 5433).
  Dossier temporaire : `export SCRATCH=<scratchpad de la session>` une fois par shell ; toutes les
  commandes pytest utilisent `--basetemp=$SCRATCH/pt-v03b`.
- Commande de test cœur type (jamais la suite complète) :
  `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-v03b`
- Pas de `docker compose up`, pas de build d'image, pas de suite complète (RAM ~12 Go partagée
  entre 3-4 couloirs). Un job CI modifié se vérifie avec `actionlint`.
- Commits conventionnels **en français**, `git add` ciblé (jamais `-A`), chaque message terminé par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Vérifier soi-même `git show --stat`.
- Prose (docs, messages utilisateur, commentaires de décision) en français ; code et identifiants
  en anglais. `CHANGELOG.md` est en anglais (convention du fichier).
- **Fichiers partagés entre couloirs touchés** (petites insertions localisées uniquement) :
  `core/app/main.py` (tâches 1, 2, 3, 7, 8), `docker-compose.yml` (aucune modification prévue),
  `.env.example` (tâche 1 : un bloc commenté en fin de fichier), `CHANGELOG.md` (tâche 18),
  `docs/revue/2026-09-04-backlog.md` (tâche 18), `docs/revue/inventaire-fonctionnalites.jsonl`
  (aucune surface nouvelle), `shell/src/api/itemClient.ts` (non touché). Autres fichiers à risque
  de conflit : `.github/workflows/ci.yml` (tâches 1, 7), `core/pyproject.toml` (tâches 1, 14, 15),
  `core/tests/conftest.py` (tâches 1, 9, 14), `core/tests/test_deployability.py` (tâches 1, 15).
- Toute **nouvelle** lecture de variable d'environnement dans `core/app/` (y compris par les autres
  couloirs v0.3) doit passer par `get_settings()` dès la tâche 1 : la garde la refuse sinon.

---

## Cartographie des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/app/settings.py` (créé) | Objet `Settings` typé, `get_settings()`, `reset_settings()`, `env_names()`, `reject_example_values()` | 1, 6 |
| `core/tests/test_settings.py` (créé) | Unitaires de `Settings` + garde AST à cliquet des lectures d'environnement | 1-6 |
| `core/app/error_codes.py` (créé) | `ErrorCode(StrEnum)` : le catalogue | 7, 8 |
| `core/app/errors.py` | `ApiError`, `problem()`, `code_for_status()` | 7, 8 |
| `core/tests/test_error_codes.py` (créé) + `core/tests/fixtures/error_codes.txt` (créé) | Gardes du catalogue | 7, 8 |
| `core/tests/conftest.py` | `_fresh_settings`, `core_db` | 1, 9, 14 |
| `core/tests/test_postgres_only.py` (créé) | Garde « zéro SQLite » | 14 |
| `core/app/pipelines/ops/contracts.py` | `OPTIONAL_DRIVERS`, `missing_drivers()`, imports des modules renommés | 15, 16 |
| `core/app/pipelines/egress_aio.py` (créé) | `PinnedAioResolver` sorti d'`egress.py` (aiohttp devient optionnel) | 15 |
| `core/scripts/qgis_algorithms.json` (déplacé) | Référentiel FME↔QGIS hors image | 16 |

---

### Task 1 : Socle de la configuration typée (Settings, validation au démarrage, garde de lecture)

**Constats :** CORE-06 (socle), SEC § 5 (valeurs `ChangezMoi…`).

**Files :**
- Create : `core/app/settings.py`
- Create : `core/tests/test_settings.py`
- Modify : `core/pyproject.toml` (dépendance `pydantic-settings` ; contrat « leaf modules » : ajouter `"app.settings"` à `source_modules`)
- Modify : `core/uv.lock` (régénéré par `uv add`)
- Modify : `core/app/main.py:245-252` (`create_app` : `settings = get_settings()` + `reject_example_values(settings)` en tête)
- Modify : `core/app/jobs/__init__.py:39` (après `observability.setup()` : validation du worker)
- Modify : `core/tests/conftest.py` (fixture autouse `_fresh_settings` + `MonkeyPatch.setenv/delenv` qui invalident le cache)
- Modify : `core/tests/test_deployability.py:427-445,506-529` (`ENV_WIRING_EXEMPTIONS`, `core_env_vars()`, nouveau test de documentation)
- Modify : `.env.example` (bloc commenté en fin de fichier)
- Modify : `deploy/appexport-standalone/Dockerfile:36` (`pydantic-settings==2.15.0`)
- Modify : `.github/workflows/ci.yml:162` (`app/settings.py` ajouté au `mypy --strict`)
- Modify : `docs/guides/deploiement.md` (paragraphe « Configuration validée au démarrage »)

**Interfaces :**
- Produit : `class Settings(BaseSettings)` (un champ par variable, nom = variable en minuscules) ;
  `Settings.required(name: str) -> str` (lève `KeyError(NAME)` si vide, même exception qu'`os.environ[...]`) ;
  `get_settings() -> Settings` (cache de processus) ; `reset_settings() -> None` ;
  `env_names() -> frozenset[str]` ; `reject_example_values(settings: Settings) -> None`.
- Produit : `tests/test_settings.py::SETTINGS_PENDING: frozenset[str]` (fichiers encore lecteurs
  directs d'`os.environ`, à vider par les tâches 2 à 6) et `files_reading_environ() -> set[str]`.

- [ ] **Step 0 : Préparer la base du couloir (idempotent)**

```bash
docker start postgis-test
docker exec postgis-test psql -U gis -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='gs_v1_core'" | grep -q 1 \
  || docker exec postgis-test psql -U gis -d postgres -c "CREATE DATABASE gs_v1_core"
docker exec postgis-test psql -U gis -d gs_v1_core -c "CREATE EXTENSION IF NOT EXISTS postgis"
```

- [ ] **Step 1 : Déclarer la dépendance directe**

```bash
cd core && uv add 'pydantic-settings>=2.15,<3'
grep -n '"pydantic-settings' pyproject.toml   # attendu : une ligne dans [project.dependencies]
grep -n '^name = "pydantic-settings"' -A1 uv.lock   # attendu : version = "2.15.0" (inchangée)
```

Si `uv add` a changé la version verrouillée, revenir en arrière (`git checkout uv.lock pyproject.toml`)
et poser la ligne `"pydantic-settings>=2.15,<3",` à la main puis `uv lock`. Ajouter un commentaire
d'une ligne à la dépendance : `# CORE-06 : objet de configuration typé (app/settings.py), MIT`.

- [ ] **Step 2 : Écrire les tests rouges**

`core/tests/test_settings.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-06 : configuration lue une seule fois dans un objet typé, validée au démarrage."""

import ast
import pathlib
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.settings import Settings, env_names, get_settings, reject_example_values

CORE = pathlib.Path(__file__).resolve().parents[1]
APP = CORE / "app"

# Lecteurs légitimes d'os.environ : l'objet lui-même, et le mini-serveur de l'export autoporté
# (image séparée, deploy/appexport-standalone/Dockerfile, qui ne charge pas toute l'app).
ENVIRON_READERS_ALLOWED = frozenset({"app/settings.py", "app/appexport/miniserver/main.py"})

# Cliquet : fichiers qui lisent encore os.environ en direct. Chaque tâche de migration (2 à 6) en
# retire son lot ; la tâche 6 supprime la constante. Ne jamais y AJOUTER un fichier.
SETTINGS_PENDING = frozenset(
    {
        "app/admin_tools/routes.py",
        "app/admin_tools/tokens.py",
        "app/alerts/jobs.py",
        "app/analytics/duckdb_conn.py",
        "app/analytics/export.py",
        "app/appexport/bundler.py",
        "app/appexport/jobs.py",
        "app/appexport/routes.py",
        "app/attachments/routes.py",
        "app/audit/retention.py",
        "app/audit/store.py",
        "app/auth/dependency.py",
        "app/auth/export_tokens.py",
        "app/cdc/jobs.py",
        "app/cdc/main.py",
        "app/collect/pow.py",
        "app/collections/routes.py",
        "app/compliance/jobs.py",
        "app/compliance/journal.py",
        "app/compliance/orphans.py",
        "app/compliance/purge.py",
        "app/compliance/replay.py",
        "app/configs/widget_registry.py",
        "app/copilot/governance.py",
        "app/copilot/llm_provider.py",
        "app/copilot/mcp_loopback.py",
        "app/copilot/mcp_token.py",
        "app/dataexport/jobs.py",
        "app/egress_guard.py",
        "app/export/jobs.py",
        "app/export/routes.py",
        "app/features/rls.py",
        "app/features/routes.py",
        "app/features/tiles.py",
        "app/geocoding/provider.py",
        "app/harvest/egress.py",
        "app/i18n_core.py",
        "app/ingestion/importer.py",
        "app/ingestion/routes.py",
        "app/ingestion/storage.py",
        "app/ingestion/tasks.py",
        "app/instance/routes.py",
        "app/items/routes.py",
        "app/job_timeouts.py",
        "app/jobs/__init__.py",
        "app/jobs/engine.py",
        "app/main.py",
        "app/mapicons/routes.py",
        "app/mcp/auth.py",
        "app/mcp/server.py",
        "app/migration_guard.py",
        "app/observability.py",
        "app/ows/routes.py",
        "app/ows/wms_routes.py",
        "app/pipelines/analysis.py",
        "app/pipelines/analysis_routes.py",
        "app/pipelines/checkpoints.py",
        "app/pipelines/connector_runtime.py",
        "app/pipelines/egress.py",
        "app/pipelines/http_call_runtime.py",
        "app/pipelines/jobs.py",
        "app/pipelines/ops/database.py",
        "app/pipelines/routes.py",
        "app/pipelines/runtime.py",
        "app/public/routes.py",
        "app/public_submit/service.py",
        "app/quotas/service.py",
        "app/raster/jobs.py",
        "app/raster/publish.py",
        "app/raster/routes.py",
        "app/raster/service.py",
        "app/ratelimit/limiter.py",
        "app/reports/jobs.py",
        "app/reports/routes.py",
        "app/routing/client.py",
        "app/search/providers.py",
        "app/secrets/crypto.py",
        "app/security/jobs.py",
        "app/sharing/claim_sync.py",
        "app/sharing/share_links.py",
        "app/terrain3d/jobs.py",
        "app/terrain3d/routes.py",
        "app/tile_proxy.py",
        "app/tileset3d/jobs.py",
        "app/tileset3d/routes.py",
    }
)


def _reads_environ(node: ast.AST) -> bool:
    """`os.getenv(...)`, `os.environ.get(...)`, `os.environ[...]` en lecture. Les écritures
    (`os.environ.setdefault` pour dlt) et les copies pour un sous-processus ne sont pas des
    lectures de configuration."""
    if isinstance(node, ast.Call):
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "getenv"
            and isinstance(func.value, ast.Name)
            and func.value.id == "os"
        ):
            return True
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "get"
            and isinstance(func.value, ast.Attribute)
            and func.value.attr == "environ"
        ):
            return True
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.ctx, ast.Load)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "environ"
    )


def files_reading_environ() -> set[str]:
    found = set()
    for path in APP.rglob("*.py"):
        if any(_reads_environ(n) for n in ast.walk(ast.parse(path.read_text()))):
            found.add(path.relative_to(CORE).as_posix())
    return found


def test_env_reads_go_through_settings():
    unexpected = files_reading_environ() - ENVIRON_READERS_ALLOWED - SETTINGS_PENDING
    assert not unexpected, (
        f"lecture directe d'os.environ hors app/settings.py : {sorted(unexpected)}. "
        "Déclarer la variable dans app.settings.Settings et lire get_settings().<nom>."
    )


def test_pending_list_only_shrinks():
    stale = SETTINGS_PENDING - files_reading_environ()
    assert not stale, f"déjà migrés, à retirer de SETTINGS_PENDING : {sorted(stale)}"


def test_field_names_are_the_lowercase_variable_names():
    assert "CORE_AUTH_MODE" in env_names() and "DATABASE_URL" in env_names()
    assert all(name == name.upper() for name in env_names())


def test_defaults_preserve_previous_behaviour(monkeypatch):
    for name in env_names():
        monkeypatch.delenv(name, raising=False)
    s = Settings()
    assert s.core_auth_mode == "oidc"
    assert s.core_base_url == "http://localhost:8200"
    assert s.core_external_basemaps_enabled is True
    assert s.core_etl_enabled is False
    assert s.s3_exports_bucket == "geostudio-exports"
    assert s.core_geocoding_egress_allowlist == "data.geopf.fr"
    assert s.core_db_statement_timeout_ms == 60000
    assert s.core_pipelines_run_timeout_s == 21600


def test_empty_value_means_default(monkeypatch):
    # Même sémantique que `${VAR:-défaut}` du compose : une valeur vide n'écrase pas le défaut.
    monkeypatch.setenv("CORE_AUTH_MODE", "")
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "")
    s = Settings()
    assert s.core_auth_mode == "oidc"
    assert s.core_upload_max_bytes == 512 * 1024 * 1024


def test_invalid_values_are_refused(monkeypatch):
    monkeypatch.setenv("CORE_ETL_ENABLED", "peut-etre")
    with pytest.raises(ValidationError, match="core_etl_enabled"):
        Settings()


def test_non_positive_limits_are_refused(monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "0")
    with pytest.raises(ValidationError):
        Settings()


def test_required_raises_keyerror_like_os_environ(monkeypatch):
    monkeypatch.delenv("SHELL_BASE_URL", raising=False)
    with pytest.raises(KeyError, match="SHELL_BASE_URL"):
        Settings().required("shell_base_url")
    monkeypatch.setenv("SHELL_BASE_URL", "http://shell:8300")
    assert Settings().required("shell_base_url") == "http://shell:8300"


def test_cache_follows_monkeypatch(monkeypatch):
    monkeypatch.setenv("CORE_CSP_MODE", "enforce")
    assert get_settings().core_csp_mode == "enforce"
    monkeypatch.setenv("CORE_CSP_MODE", "report-only")
    assert get_settings().core_csp_mode == "report-only"


@pytest.mark.parametrize("variable", ["S3_SECRET_KEY", "DATABASE_URL"])
def test_example_values_are_refused_outside_development(monkeypatch, variable):
    monkeypatch.setenv("CORE_ENV", "production")
    monkeypatch.setenv(variable, "postgresql+psycopg://gis:ChangezMoiImmediatement!@db/gis")
    with pytest.raises(RuntimeError, match=variable) as exc:
        reject_example_values(Settings())
    assert "ChangezMoiImmediatement" not in str(exc.value)  # jamais la valeur dans le message


def test_example_values_are_tolerated_in_development(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "development")
    monkeypatch.setenv("S3_SECRET_KEY", "MinioSecret_ChangezMoi123")
    reject_example_values(Settings())


def test_create_app_refuses_example_values(monkeypatch):
    from app.main import create_app

    monkeypatch.setenv("CORE_ENV", "production")
    monkeypatch.setenv("S3_SECRET_KEY", "MinioSecret_ChangezMoi123")
    with pytest.raises(RuntimeError, match="S3_SECRET_KEY"):
        create_app()


def test_standalone_image_installs_pydantic_settings_when_miniserver_needs_it():
    """Jumelle (piège n°14) : l'image de l'export autoporté n'installe que 5 paquets ; dès que le
    mini-serveur importe app.settings (via app.analytics.duckdb_conn), pydantic-settings doit y
    être, à la version du verrou (AUD-181)."""
    probe = subprocess.run(
        [sys.executable, "-c", "import sys, app.appexport.miniserver.main; "
         "print('app.settings' in sys.modules)"],
        cwd=CORE, capture_output=True, text=True, check=True,
    )
    if probe.stdout.strip() != "True":
        return
    dockerfile = (CORE.parent / "deploy/appexport-standalone/Dockerfile").read_text()
    lock = (CORE / "uv.lock").read_text()
    version = lock.split('name = "pydantic-settings"\nversion = "', 1)[1].split('"', 1)[0]
    assert f"pydantic-settings=={version}" in dockerfile
```

- [ ] **Step 3 : Lancer, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : échec de collecte `ModuleNotFoundError: No module named 'app.settings'`.

- [ ] **Step 4 : Écrire `core/app/settings.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-06 : configuration du cœur, lue une seule fois et validée au démarrage.

Un champ par variable d'environnement, nommé comme elle en minuscules (`CORE_AUTH_MODE` ->
`core_auth_mode`). Une valeur vide vaut « non posée » (même sémantique que `${VAR:-défaut}` du
compose). Module racine sans import applicatif : importable par les feuilles du contrat de
couches. La documentation opérateur de chaque variable reste `.env.example` (garde :
tests/test_deployability.py)."""

from functools import cache

from pydantic import NonNegativeInt, PositiveFloat, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

_MIB = 1024 * 1024
_GIB = 1024 * _MIB


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore", frozen=True)

    # --- socle et déploiement ---
    core_env: str | None = None
    database_url: str | None = None
    cdc_database_url: str | None = None
    geostudio_version: str | None = None
    geostudio_allow_destructive_downgrade: bool = False
    core_base_url: str = "http://localhost:8200"
    core_internal_base_url: str | None = None
    public_base_url: str | None = None
    shell_base_url: str | None = None
    export_core_internal_url: str | None = None
    core_trusted_proxies: str = (
        "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7"
    )
    core_cors_allowed_origins: str = ""
    core_default_locale: str | None = None
    core_db_statement_timeout_ms: PositiveInt = 60000
    core_read_only_mode: bool = False
    core_secrets_master_key: str | None = None
    core_csp_mode: str = "report-only"
    core_stalled_job_minutes: int | None = None
    core_minio_console_published: bool = False
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "geostudio-core"
    appexport_runtime_dir: str | None = None

    # --- authentification, partage, débit ---
    core_auth_mode: str = "oidc"
    core_oidc_issuer: str | None = None
    core_oidc_audience: str | None = None
    core_oidc_jwks_url: str | None = None
    core_oidc_groups_claim: str = "groups"
    core_mcp_audience: str = "geostudio-mcp"
    core_mcp_stateless: bool = False
    core_admin_subs: str = ""
    core_analyst_subs: str = ""
    core_admin_tools_enabled: bool = False
    core_admin_tools_token_secret: str | None = None
    core_admin_tools_gateway_url: str = ""
    core_export_token_secret: str | None = None
    core_share_link_token_secret: str | None = None
    core_ratelimit_backend: str = "memory"
    core_ratelimit_share_link_per_min: PositiveInt = 60
    core_public_submit_pow_disabled: bool = False
    core_public_submit_token_hourly_limit: PositiveInt = 1000

    # --- capacités optionnelles ---
    core_etl_enabled: bool = False
    core_pipeline_file_io_enabled: bool = False
    core_pipeline_experimental_ops_enabled: bool = False
    core_export_enabled: bool = False
    core_appexport_enabled: bool = False
    core_tileset3d_enabled: bool = False
    core_raster_enabled: bool = False
    core_terrain3d_enabled: bool = False
    core_quotas_enabled: bool = False
    core_ows_enabled: bool = False
    core_ows_wms_enabled: bool = False
    core_external_basemaps_enabled: bool = True
    core_routing_url: str = ""

    # --- IA (copilote, recherche sémantique) ---
    core_llm_provider: str | None = None
    core_llm_api_url: str | None = None
    core_llm_api_key: str | None = None
    core_llm_model: str = "gpt-4o-mini"
    core_llm_daily_tokens: NonNegativeInt | None = None
    core_llm_egress_allowlist: str = ""
    core_embedding_provider: str = "fake"
    core_embedding_api_url: str | None = None
    core_embedding_api_key: str | None = None
    core_embedding_model: str = "text-embedding-3-small"
    core_embedding_egress_allowlist: str = ""

    # --- géocodage ---
    core_geocoding_provider: str = "ban"
    core_geocoding_url: str | None = None
    core_geocoding_user_agent: str | None = None
    core_geocoding_egress_allowlist: str = "data.geopf.fr"

    # --- stockage objet ---
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_public_endpoint_url: str | None = None
    s3_cdc_bucket_base_uri: str | None = None  # couture de test : lac sur disque local
    s3_appexports_bucket: str = "geostudio-appexports"
    s3_attachments_bucket: str = "geostudio-attachments"
    s3_cdc_bucket: str = "geostudio-cdc"
    s3_compliance_bucket: str = "geostudio-compliance"
    s3_exports_bucket: str = "geostudio-exports"
    s3_mapicons_bucket: str = "geostudio-mapicons"
    s3_raster_bucket: str = "geostudio-raster"
    s3_terrain3d_bucket: str = "geostudio-terrain3d"
    s3_thumbnails_bucket: str = "geostudio-thumbnails"
    s3_tileset3d_bucket: str = "geostudio-tileset3d"
    s3_uploads_bucket: str = "geostudio-uploads"
    titiler_url: str = "http://titiler:8000"

    # --- plafonds : import, export, tuiles, audit, quotas ---
    core_upload_max_bytes: PositiveInt = 512 * _MIB
    core_export_items_max: PositiveInt = 100_000
    core_export_sync_max: PositiveInt = 100_000
    core_export_job_max: PositiveInt | None = None
    core_export_running_timeout_minutes: PositiveInt | None = None
    core_export_trusted_origins: str = ""
    core_export_egress_allowlist: str = ""
    core_audit_retention_days: int = 0
    core_tile_agg_max_zoom: NonNegativeInt = 7
    core_tile_proxy_cache_bytes: PositiveInt = 64 * _MIB
    core_tile_proxy_concurrency: PositiveInt = 16
    core_quota_max_items_per_tenant: int | None = None
    core_quota_max_collections_per_tenant: int | None = None
    core_quota_max_storage_bytes_per_tenant: int | None = None
    core_quota_max_users_per_tenant: int | None = None
    core_quota_max_active_runs_per_tenant: int | None = None

    # --- raster, terrain, tilesets 3D ---
    core_raster_max_upload_bytes: PositiveInt = 2 * _GIB
    core_raster_conversion_timeout_seconds: PositiveInt = 900
    core_terrain3d_max_upload_bytes: PositiveInt = 2 * _GIB
    core_terrain3d_conversion_timeout_seconds: PositiveInt = 900
    core_tileset3d_max_entries: PositiveInt = 20000
    core_tileset3d_max_total_bytes: PositiveInt = 20 * _GIB
    core_tileset3d_max_entry_bytes: PositiveInt = 2 * _GIB
    core_tileset3d_max_proxy_read_bytes: PositiveInt = 128 * _MIB

    # --- pipelines, lac, analytique, moissonnage, alertes ---
    core_duckdb_memory_limit: str = "512MB"
    core_duckdb_max_temp_size: str = "5GB"
    core_duckdb_threads: PositiveInt = 4
    core_duckdb_statement_timeout_s: PositiveFloat = 30
    core_analysis_max_features: PositiveInt = 100_000
    core_sql_executor_timeout_s: PositiveFloat = 60
    core_pipeline_checkpoint_dir: str | None = None
    core_pipeline_checkpoint_retention_hours: PositiveFloat = 24
    core_pipelines_connect_timeout_s: PositiveInt = 10
    core_pipelines_query_timeout_s: PositiveInt = 60
    core_pipelines_connector_max_rows: PositiveInt = 1_000_000
    core_pipelines_connector_max_pages: PositiveInt = 1000
    core_pipelines_blob_max_files: PositiveInt = 100
    core_pipelines_blob_max_bytes: PositiveInt = _GIB
    core_pipelines_blob_timeout_s: PositiveInt = 600
    core_pipelines_preview_timeout_s: PositiveFloat = 30
    core_pipelines_run_timeout_s: PositiveFloat = 21600
    core_pipelines_http_call_max_rows: PositiveInt = 10_000
    core_pipelines_http_call_max_total_bytes: PositiveInt = 256 * _MIB
    core_pipelines_http_call_max_response_bytes: PositiveInt = 5 * _MIB
    core_pipelines_egress_allowlist: str = ""
    core_cdc_compaction_recent_days: PositiveInt = 7
    core_cdc_compaction_monthly: bool = False
    core_lake_snapshot_enabled: bool = True
    core_lake_snapshot_min_delta_files: PositiveInt = 20
    core_lake_snapshot_keep: PositiveInt = 2
    core_lake_snapshot_grace_s: PositiveInt = 300
    core_lake_snapshot_max_age_hours: PositiveInt = 24
    core_harvest_egress_allowlist: str = ""
    core_harvest_max_response_bytes: PositiveInt = 10 * _MIB
    core_alerts_egress_allowlist: str = ""

    def required(self, name: str) -> str:
        """Valeur obligatoire : `KeyError(NOM)` si absente ou vide, l'exception qu'`os.environ[...]`
        levait à chaque site migré (aucun appelant ne change de contrat)."""
        value = getattr(self, name)
        if value is None or value == "":
            raise KeyError(name.upper())
        return str(value)


@cache
def get_settings() -> Settings:
    """Lecture unique par processus. Les tests invalident le cache (tests/conftest.py)."""
    return Settings()


def reset_settings() -> None:
    get_settings.cache_clear()


def env_names() -> frozenset[str]:
    return frozenset(name.upper() for name in Settings.model_fields)


_EXAMPLE_MARKER = "changezmoi"


def reject_example_values(settings: Settings) -> None:
    """Hors développement, refuse les valeurs d'exemple de `.env.example` (`ChangezMoi…`), vues
    par le cœur à travers DATABASE_URL, CDC_DATABASE_URL et S3_SECRET_KEY. Ne cite jamais la
    valeur, seulement le nom de la variable."""
    if settings.core_env == "development":
        return
    offenders = sorted(
        name.upper()
        for name, value in settings.model_dump().items()
        if isinstance(value, str) and _EXAMPLE_MARKER in value.lower()
    )
    if offenders:
        raise RuntimeError(
            "valeurs d'exemple de .env.example (ChangezMoi…) dans : "
            f"{', '.join(offenders)}. Générer de vrais secrets (scripts/bootstrap-env.sh) "
            "avant de démarrer hors CORE_ENV=development."
        )
```

- [ ] **Step 5 : Brancher la validation au démarrage (API et worker)**

`core/app/main.py`, en tête de `create_app()` (juste après `observability.setup()`), ajouter
l'import `from app.settings import get_settings, reject_example_values` et :

```python
    settings = get_settings()  # CORE-06 : lit et valide toute la configuration (échec rapide)
    reject_example_values(settings)
```

`core/app/jobs/__init__.py`, juste après `observability.setup()` (ligne 39) :

```python
# CORE-06 : le worker ne passe jamais par create_app() — même validation à l'import.
reject_example_values(get_settings())
```

avec `from app.settings import get_settings, reject_example_values` dans les imports.

- [ ] **Step 6 : Cache des tests**

`core/tests/conftest.py`, après les `os.environ.setdefault(...)` existants :

```python
from app.settings import reset_settings  # noqa: E402

_original_setenv = pytest.MonkeyPatch.setenv
_original_delenv = pytest.MonkeyPatch.delenv


def _setenv_and_reset(self, name, value, prepend=None):
    _original_setenv(self, name, value, prepend)
    reset_settings()


def _delenv_and_reset(self, name, raising=True):
    _original_delenv(self, name, raising)
    reset_settings()


# CORE-06 : get_settings() est mis en cache par processus ; un monkeypatch.setenv/delenv
# doit être vu immédiatement, comme quand chaque site relisait os.environ.
pytest.MonkeyPatch.setenv = _setenv_and_reset
pytest.MonkeyPatch.delenv = _delenv_and_reset


@pytest.fixture(autouse=True)
def _fresh_settings():
    reset_settings()
    yield
    reset_settings()
```

Vérifier contre la source réelle de pytest installée (piège n°3) que les signatures sont bien
`setenv(self, name, value, prepend=None)` et `delenv(self, name, raising=True)` :
`uv run python -c "import inspect, _pytest.monkeypatch as m; print(inspect.signature(m.MonkeyPatch.setenv), inspect.signature(m.MonkeyPatch.delenv))"`.

- [ ] **Step 7 : `test_deployability` : déclaré dans l'objet ET documenté**

Dans `core/tests/test_deployability.py` :

1. `core_env_vars()` (l. 509) renvoie aussi les noms de l'objet ; remplacer `return found` par :

```python
    from app.settings import env_names

    return found | env_names()
```

2. Ajouter à `ENV_WIRING_EXEMPTIONS` (l. 427) :

```python
    # CORE-06 : lus par app/tile_proxy.py via un nom calculé (invisibles à l'AST jusqu'ici) ;
    # réglages optionnels à défaut sûr, non câblés par défaut.
    "CORE_TILE_PROXY_CACHE_BYTES",
    "CORE_TILE_PROXY_CONCURRENCY",
```

3. Nouveau test, après `test_every_compose_substitution_is_documented` :

```python
# Lues par le seul mini-serveur de l'export autoporté (image séparée, compose généré) : hors de
# app.settings, documentées par build_standalone_bundle_zip.
STANDALONE_ONLY_ENV_VARS = {"APPEXPORT_STANDALONE_DATA_DIR", "APPEXPORT_STANDALONE_RUNTIME_DIR"}


def test_every_env_var_read_is_declared_in_settings_and_documented():
    """CORE-06 : toute variable lue par core/app/ est un champ d'app.settings.Settings, et chaque
    champ apparaît dans .env.example (ligne active ou commentée `#VAR=`)."""
    from app.settings import env_names

    undeclared = core_env_vars() - env_names() - STANDALONE_ONLY_ENV_VARS
    assert not undeclared, f"variables lues mais absentes de Settings : {sorted(undeclared)}"
    undocumented = env_names() - documented_env_vars()
    assert not undocumented, (
        f"champs de Settings absents de .env.example : {sorted(undocumented)} — ajouter une "
        "ligne (commentée `#VAR=valeur` si elle est posée par le compose)."
    )
```

- [ ] **Step 8 : Documenter les 14 variables absentes de `.env.example`**

Ajouter **en fin** de `.env.example` (bloc commenté, donc inerte pour
`test_every_documented_env_var_is_wired_or_declared_inert`) :

```bash
# ─── Cœur : variables posées par le compose ou réservées (CORE-06) ───
# Listées pour être découvrables ; ne pas les régler ici sauf besoin explicite.
# URL de base dérivées de PG_PASSWORD par le compose (cœur/worker, et worker CDC en direct).
#DATABASE_URL=postgresql+psycopg://gis:<PG_PASSWORD>@pgbouncer:6432/gis
#CDC_DATABASE_URL=postgresql://gis:<PG_PASSWORD>@postgis:5432/gis
#OTEL_SERVICE_NAME=geostudio-core
#S3_COMPLIANCE_BUCKET=geostudio-compliance
#S3_RASTER_BUCKET=geostudio-raster
# Couture de test : lac CDC sur disque local au lieu de S3 (jamais en production).
#S3_CDC_BUCKET_BASE_URI=
# Dérogation ponctuelle d'un `alembic downgrade` destructif (AUD-192), jamais en service.
#GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE=0
#CORE_ADMIN_TOOLS_GATEWAY_URL=
#CORE_MINIO_CONSOLE_PUBLISHED=false
#APPEXPORT_RUNTIME_DIR=/app/appexport-runtime
# Plafond SQL par défaut des lectures (ms) et langue par défaut des messages (fr|en).
#CORE_DB_STATEMENT_TIMEOUT_MS=60000
#CORE_DEFAULT_LOCALE=fr
# Cache et concurrence du proxy de tuiles TiTiler.
#CORE_TILE_PROXY_CACHE_BYTES=67108864
#CORE_TILE_PROXY_CONCURRENCY=16
```

Avant d'écrire `APPEXPORT_RUNTIME_DIR`, relire sa valeur réelle dans `docker-compose.yml`
(`grep -n APPEXPORT_RUNTIME_DIR docker-compose.yml`) et la recopier telle quelle.

- [ ] **Step 9 : Contrat « leaf modules », image autoportée, CI mypy, guide**

1. `core/pyproject.toml`, contrat `leaf modules import no domain package` : ajouter
   `"app.settings",` à `source_modules` (après `"app.errors",`).
2. `deploy/appexport-standalone/Dockerfile:36` : ajouter ` pydantic-settings==2.15.0` à la fin de
   la ligne `RUN pip install …` (même version que `core/uv.lock`).
3. `.github/workflows/ci.yml:162` : ajouter ` app/settings.py` à la liste `mypy --strict`.
4. `docs/guides/deploiement.md`, section « Après l'installation », ajouter :

```markdown
- **Configuration validée au démarrage** : le cœur et le worker lisent toutes leurs variables une
  seule fois (`core/app/settings.py`) et refusent de démarrer sur une valeur mal typée (booléen
  inconnu, entier négatif…) ou, hors `CORE_ENV=development`, sur une valeur d'exemple
  `ChangezMoi…` de `.env.example`. Le message nomme la variable, jamais sa valeur.
```

- [ ] **Step 10 : Lancer, constater le vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_deployability.py tests/test_mock_mode_guard.py tests/test_main.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/settings.py
uv run lint-imports
uv run ruff check . && uv run ruff format --check .
actionlint ../.github/workflows/ci.yml
```

Attendu : tout vert. `test_standalone_image_installs_pydantic_settings_when_miniserver_needs_it`
passe trivialement ici (le mini-serveur n'importe pas encore `app.settings`) ; il devient effectif
à la tâche 5.

- [ ] **Step 11 : Falsifier**

1. Retirer `"app/main.py"` de `SETTINGS_PENDING` → `test_env_reads_go_through_settings` échoue en
   citant `app/main.py`. Remettre.
2. Commenter l'appel `reject_example_values(settings)` de `create_app` →
   `test_create_app_refuses_example_values` échoue. Remettre.
3. Retirer la ligne `#CORE_DEFAULT_LOCALE=fr` de `.env.example` →
   `test_every_env_var_read_is_declared_in_settings_and_documented` échoue. Remettre.

Si v0.2.1 a déjà ajouté des fichiers lecteurs d'`os.environ` (ex. `CORE_DEFAULT_ROLE`, rétention
des jobs), `test_env_reads_go_through_settings` les liste : les ajouter à `SETTINGS_PENDING` (seule
exception à la règle « ne jamais ajouter », consignée dans le message de commit) ; la tâche 6 les
migre.

- [ ] **Step 12 : Commit**

```bash
git add core/app/settings.py core/tests/test_settings.py core/pyproject.toml core/uv.lock \
  core/app/main.py core/app/jobs/__init__.py core/tests/conftest.py core/tests/test_deployability.py \
  .env.example deploy/appexport-standalone/Dockerfile .github/workflows/ci.yml docs/guides/deploiement.md
git commit -m "feat(core): objet de configuration typé validé au démarrage (CORE-06)

Settings (pydantic-settings) déclare les 140 variables lues par le cœur ; create_app()
et le worker refusent une valeur mal typée ou une valeur d'exemple ChangezMoi hors
développement. Garde AST à cliquet : plus aucune nouvelle lecture directe d'os.environ.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : Configuration — identité, sécurité, MCP, IA

**Constats :** CORE-06 (lot 1/5).

**Files (Modify, 17 fichiers) :** `core/app/main.py` (l. 169-172, 252, 254, 274, CORS et S3 de
`create_app`), `core/app/auth/dependency.py`, `core/app/auth/export_tokens.py`,
`core/app/admin_tools/routes.py`, `core/app/admin_tools/tokens.py`, `core/app/sharing/share_links.py`,
`core/app/sharing/claim_sync.py`, `core/app/security/jobs.py`, `core/app/ratelimit/limiter.py`,
`core/app/secrets/crypto.py`, `core/app/mcp/auth.py`, `core/app/mcp/server.py`,
`core/app/copilot/governance.py`, `core/app/copilot/llm_provider.py`,
`core/app/copilot/mcp_loopback.py`, `core/app/copilot/mcp_token.py`,
`core/app/configs/widget_registry.py`, `core/app/collect/pow.py`,
`core/app/public_submit/service.py`, `core/app/instance/routes.py` ; Test : `core/tests/test_settings.py`.

**Interfaces :**
- Consomme : `get_settings()`, `Settings.required()` (tâche 1).
- Produit : aucune signature publique modifiée (`is_*_enabled()`, `trusted_proxy_hosts()`,
  `load_master_key()`… gardent leur nom et leur type de retour).

- [ ] **Step 1 : Test rouge (cliquet + comportement)**

Dans `core/tests/test_settings.py`, retirer de `SETTINGS_PENDING` les 20 chemins de la liste
**Files** ci-dessus, et ajouter :

```python
def test_capability_flags_are_read_through_settings(monkeypatch):
    from app.auth.dependency import is_etl_enabled, is_external_basemaps_enabled

    monkeypatch.setenv("CORE_ETL_ENABLED", "1")  # « 1 » valait faux avant CORE-06
    assert is_etl_enabled() is True
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    assert is_external_basemaps_enabled() is False


def test_master_key_still_raises_keyerror_when_absent(monkeypatch):
    from app.secrets.crypto import load_master_key

    monkeypatch.delenv("CORE_SECRETS_MASTER_KEY", raising=False)
    with pytest.raises(KeyError, match="CORE_SECRETS_MASTER_KEY"):
        load_master_key()
```

Vérifier les noms réels des deux fonctions de capacité avec
`grep -n "^def is_" core/app/auth/dependency.py` et corriger le test si un nom diffère.

- [ ] **Step 2 : Constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : `test_env_reads_go_through_settings` FAIL listant les 20 fichiers ;
`test_capability_flags_are_read_through_settings` FAIL (« 1 » lu comme faux).

- [ ] **Step 3 : Migrer — règles communes**

Dans chaque fichier : `from app.settings import get_settings`, puis supprimer `import os` s'il ne
sert plus (`ruff check --fix --select F401`). Règles de réécriture :

| Avant | Après |
|---|---|
| `os.environ.get("X", "défaut")`, `os.environ.get("X") or défaut` (défaut = celui de `Settings`) | `get_settings().x` |
| `os.environ["X"]` | `get_settings().required("x")` |
| `os.environ.get("X", "false").lower() == "true"`, `== "1"`, `!= "false"` | `get_settings().x` (booléen) |
| `int(os.environ.get("X") or n)`, `float(...)` | `get_settings().x` (déjà typé) |
| plusieurs lectures dans une même fonction | `s = get_settings()` une fois, puis `s.x` |

Remplacements propres à ce lot (relire chaque site avant de l'éditer) :

| Fichier | Lecture actuelle | Remplacement |
|---|---|---|
| `main.py` `trusted_proxy_hosts()` | `os.environ.get("CORE_TRUSTED_PROXIES", "127…")` | `return get_settings().core_trusted_proxies` |
| `main.py` `create_app` | `DATABASE_URL` | `settings.database_url` (conserver tel quel le contrôle d'absence posé par v0.2.1, en lui passant cette valeur) |
| `main.py` | `CORE_BASE_URL` | `settings.core_base_url` |
| `main.py` | `os.environ.get("GEOSTUDIO_VERSION", "").removeprefix("v") or "dev"` | `(settings.geostudio_version or "").removeprefix("v") or "dev"` |
| `main.py` | `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/`S3_SECRET_KEY` (`.get`) | `settings.s3_endpoint_url` / `.s3_access_key` / `.s3_secret_key` |
| `main.py` | 7 buckets `S3_*_BUCKET` | `settings.s3_thumbnails_bucket`, `.s3_uploads_bucket`, `.s3_exports_bucket`, `.s3_appexports_bucket`, `.s3_tileset3d_bucket`, `.s3_raster_bucket`, `.s3_terrain3d_bucket` |
| `main.py` | `os.environ.get("CORE_CORS_ALLOWED_ORIGINS", "").split(",")` | `settings.core_cors_allowed_origins.split(",")` |
| `auth/dependency.py` `_mock_mode()` | `== "mock"` sur `CORE_AUTH_MODE` | `return get_settings().core_auth_mode == "mock"` |
| `auth/dependency.py` garde mock | `os.environ.get("CORE_ENV") != "development"` | `get_settings().core_env != "development"` |
| `auth/dependency.py` 11 fonctions `is_*_enabled` / `is_read_only_mode` | `CORE_*_ENABLED` / `CORE_READ_ONLY_MODE` | `get_settings().core_<nom>` |
| `auth/dependency.py` routage | `bool(os.environ.get("CORE_ROUTING_URL", "").strip())` | `bool(get_settings().core_routing_url.strip())` |
| `auth/dependency.py` copilote | `bool(os.environ.get("CORE_LLM_PROVIDER")) and not is_read_only_mode()` | `bool(get_settings().core_llm_provider) and not is_read_only_mode()` |
| `auth/dependency.py` garde admin_tools | `not os.environ.get("CORE_ADMIN_TOOLS_TOKEN_SECRET")` | `not get_settings().core_admin_tools_token_secret` |
| `auth/dependency.py` | `CORE_ADMIN_SUBS` / `CORE_ANALYST_SUBS` | `get_settings().core_admin_subs` / `.core_analyst_subs` |
| `auth/dependency.py` vérificateur OIDC | `os.environ["CORE_OIDC_ISSUER"]`, `["CORE_OIDC_AUDIENCE"]` | `s.required("core_oidc_issuer")`, `s.required("core_oidc_audience")` |
| `auth/dependency.py`, `mcp/auth.py`, `copilot/mcp_token.py` | `os.environ.get("CORE_OIDC_JWKS_URL", f"{issuer}/protocol/openid-connect/certs")` | `s.core_oidc_jwks_url or f"{issuer}/protocol/openid-connect/certs"` |
| `mcp/auth.py`, `copilot/mcp_token.py` | `CORE_MCP_AUDIENCE`, `CORE_AUTH_MODE`, `os.environ["CORE_OIDC_ISSUER"]` | `s.core_mcp_audience`, `s.core_auth_mode`, `s.required("core_oidc_issuer")` |
| `mcp/server.py` | `os.environ.get("CORE_OIDC_ISSUER", "http://localhost:8180/realms/geostudio")` | `get_settings().core_oidc_issuer or "http://localhost:8180/realms/geostudio"` |
| `mcp/server.py`, `copilot/mcp_loopback.py` | `CORE_MCP_STATELESS` (`== "true"` / `!= "true"`) | `get_settings().core_mcp_stateless` / `not get_settings().core_mcp_stateless` |
| `copilot/mcp_loopback.py` | `CORE_INTERNAL_BASE_URL` ; `os.environ["CORE_BASE_URL"]` | `s.core_internal_base_url` ; `s.core_base_url` (le défaut `http://localhost:8200` remplace le `KeyError`, la variable est toujours câblée) |
| `copilot/llm_provider.py` | `CORE_LLM_PROVIDER`, `["CORE_LLM_API_URL"]`, `["CORE_LLM_API_KEY"]`, `CORE_LLM_MODEL` | `s.core_llm_provider`, `s.required("core_llm_api_url")`, `s.required("core_llm_api_key")`, `s.core_llm_model` |
| `copilot/governance.py` | `row.model or os.environ.get("CORE_LLM_MODEL", …)` ; jetons `raw.isdigit()` | `row.model or get_settings().core_llm_model` ; `return get_settings().core_llm_daily_tokens` |
| `configs/widget_registry.py` | `CORE_AUTH_MODE == "mock"` | `get_settings().core_auth_mode == "mock"` |
| `auth/export_tokens.py`, `admin_tools/tokens.py`, `sharing/share_links.py` | secrets `.get` | `get_settings().core_export_token_secret` / `.core_admin_tools_token_secret` / `.core_share_link_token_secret` |
| `admin_tools/routes.py` | `CORE_BASE_URL`, `os.environ.get("CORE_ADMIN_TOOLS_GATEWAY_URL", "").rstrip("/")` | `s.core_base_url`, `s.core_admin_tools_gateway_url.rstrip("/")` |
| `sharing/claim_sync.py` | `os.environ.get("CORE_OIDC_GROUPS_CLAIM", "groups") or "groups"` | `get_settings().core_oidc_groups_claim` |
| `security/jobs.py` | `CORE_CSP_MODE` | `get_settings().core_csp_mode` |
| `ratelimit/limiter.py` | `CORE_RATELIMIT_SHARE_LINK_PER_MIN`, `CORE_RATELIMIT_BACKEND`, `DATABASE_URL` | `s.core_ratelimit_share_link_per_min`, `s.core_ratelimit_backend`, `s.database_url or ""` |
| `secrets/crypto.py` | `raw = os.environ["CORE_SECRETS_MASTER_KEY"]` | `raw = get_settings().required("core_secrets_master_key")` |
| `collect/pow.py` | `== "1"` sur `CORE_PUBLIC_SUBMIT_POW_DISABLED` | `return get_settings().core_public_submit_pow_disabled` |
| `public_submit/service.py` | `int(… or 1000)` | `get_settings().core_public_submit_token_hourly_limit` |
| `instance/routes.py` `_stalled_minutes()` | `int(...)` + `except ValueError` | `value = get_settings().core_stalled_job_minutes` puis `return value if value and value > 0 else _STALLED_DEFAULT_MINUTES` |
| `instance/routes.py` | `CORE_MINIO_CONSOLE_PUBLISHED` | `get_settings().core_minio_console_published` |

Chercher dans ces fichiers un `except KeyError` qui entourait une ancienne lecture
(`grep -n "except KeyError" <fichiers>`) : `required()` lève toujours `KeyError`, le contrat tient.

- [ ] **Step 4 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_auth*.py tests/test_mock_mode_guard.py tests/test_admin_tools*.py tests/test_share_links*.py tests/test_claim_group_sync.py tests/test_security_*.py tests/test_ratelimit*.py tests/test_secrets_crypto.py tests/test_mcp_routes.py tests/test_copilot_*.py tests/test_widget_registry.py tests/test_pow.py tests/test_public_submit*.py tests/test_read_only_mode.py tests/test_dev_cors.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/auth app/secrets app/copilot app/admin_tools app/ratelimit app/settings.py
uv run ruff check . && uv run ruff format --check .
```

Un test qui vérifiait un **repli silencieux** sur valeur invalide (ex. `CORE_STALLED_JOB_MINUTES=abc`
→ 60) est réécrit pour vérifier le **refus** : `with pytest.raises(ValidationError): get_settings()`.
C'est le changement de comportement voulu par CORE-06 ; le noter pour le CHANGELOG (tâche 18).

- [ ] **Step 5 : Falsifier** — dans `auth/dependency.py`, remettre temporairement
`os.environ.get("CORE_ETL_ENABLED", "false").lower() == "true"` : les deux tests de cliquet et de
comportement échouent. Restaurer.

- [ ] **Step 6 : Commit**

```bash
git add core/app/main.py core/app/auth core/app/admin_tools core/app/sharing/share_links.py \
  core/app/sharing/claim_sync.py core/app/security/jobs.py core/app/ratelimit/limiter.py \
  core/app/secrets/crypto.py core/app/mcp/auth.py core/app/mcp/server.py core/app/copilot \
  core/app/configs/widget_registry.py core/app/collect/pow.py core/app/public_submit/service.py \
  core/app/instance/routes.py core/tests/test_settings.py
git commit -m "refactor(core): identité, sécurité, MCP et IA lisent Settings (CORE-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Ajouter au `git add` les fichiers de test réécrits à l'étape 4, nommément.)

---

### Task 3 : Configuration — stockage, ingestion, exports, quotas

**Constats :** CORE-06 (lot 2/5).

**Files (Modify, 18) :** `core/app/ingestion/{importer,routes,storage,tasks}.py`,
`core/app/export/{jobs,routes}.py`, `core/app/appexport/{bundler,jobs,routes}.py`,
`core/app/dataexport/jobs.py`, `core/app/reports/{jobs,routes}.py`, `core/app/items/routes.py`,
`core/app/public/routes.py`, `core/app/collections/routes.py`, `core/app/attachments/routes.py`,
`core/app/mapicons/routes.py`, `core/app/quotas/service.py` ; `core/app/main.py` (retrait de
l'appel `validate_quota_settings()`) ; Test : `core/tests/test_settings.py`, `core/tests/test_quotas_service.py`.

**Interfaces :**
- Consomme : `get_settings()`, `Settings.required()`.
- Supprime : `app.quotas.service.validate_quota_settings()` (devenue redondante : `Settings` valide
  les cinq `CORE_QUOTA_*` au démarrage). Garder `max_*_per_tenant(session=None, tenant_id=None) -> int | None`.

- [ ] **Step 1 : Test rouge** — retirer les 18 chemins de `SETTINGS_PENDING` et ajouter :

```python
def test_quota_limits_are_validated_at_startup(monkeypatch):
    monkeypatch.setenv("CORE_QUOTA_MAX_STORAGE_BYTES_PER_TENANT", "10GB")
    with pytest.raises(ValidationError, match="core_quota_max_storage_bytes_per_tenant"):
        get_settings()


def test_quota_limit_comes_from_settings(monkeypatch):
    from app.quotas.service import max_items_per_tenant

    monkeypatch.setenv("CORE_QUOTA_MAX_ITEMS_PER_TENANT", "12")
    assert max_items_per_tenant() == 12
```

- [ ] **Step 2 : Constater l'échec** (même commande qu'en tâche 2, fichier `tests/test_settings.py`) :
le cliquet liste les 18 fichiers.

- [ ] **Step 3 : Migrer** (règles communes de la tâche 2, rappelées : `.get` → `get_settings().x`,
`[...]` → `get_settings().required("x")`, booléens et entiers déjà typés). Sites propres au lot :

| Fichier | Lecture actuelle | Remplacement |
|---|---|---|
| `ingestion/storage.py` | `os.environ.get("CORE_ENV") != "development" and not os.environ.get("S3_PUBLIC_ENDPOINT_URL")` | `s.core_env != "development" and not s.s3_public_endpoint_url` |
| `ingestion/storage.py` | `S3_PUBLIC_ENDPOINT_URL`, `["S3_ACCESS_KEY"]`, `["S3_SECRET_KEY"]`, `CORE_UPLOAD_MAX_BYTES` | `s.s3_public_endpoint_url`, `s.required("s3_access_key")`, `s.required("s3_secret_key")`, `s.core_upload_max_bytes` |
| `ingestion/tasks.py`, `export/jobs.py`, `appexport/jobs.py`, `dataexport/jobs.py` | `endpoint_url=os.environ["S3_ENDPOINT_URL"]` + clés | `endpoint_url=s.required("s3_endpoint_url")`, `access_key=s.required("s3_access_key")`, `secret_key=s.required("s3_secret_key")` |
| `ingestion/importer.py` | `os.environ.get("CORE_BASE_URL", …) + "/v1"` | `get_settings().core_base_url + "/v1"` |
| `ingestion/routes.py`, `ingestion/tasks.py` | `S3_UPLOADS_BUCKET` | `get_settings().s3_uploads_bucket` |
| `export/jobs.py` | `os.environ.get("EXPORT_CORE_INTERNAL_URL", "").rstrip("/")` | `(s.export_core_internal_url or "").rstrip("/")` |
| `export/jobs.py` | `os.environ.get("S3_PUBLIC_ENDPOINT_URL", "")`, `CORE_EXPORT_TRUSTED_ORIGINS.split(",")` | `s.s3_public_endpoint_url or ""`, `s.core_export_trusted_origins.split(",")` |
| `export/jobs.py` | `os.environ['SHELL_BASE_URL']` (2 sites) | `s.required("shell_base_url")` |
| `export/jobs.py`, `export/routes.py`, `reports/jobs.py`, `reports/routes.py`, `dataexport/jobs.py` | `S3_EXPORTS_BUCKET` | `get_settings().s3_exports_bucket` |
| `appexport/jobs.py` | `CORE_BASE_URL`, `os.environ["APPEXPORT_RUNTIME_DIR"]`, `S3_APPEXPORTS_BUCKET` | `s.core_base_url`, `s.required("appexport_runtime_dir")`, `s.s3_appexports_bucket` |
| `appexport/routes.py` | `S3_APPEXPORTS_BUCKET` | `get_settings().s3_appexports_bucket` |
| `appexport/bundler.py` | `os.environ.get("GEOSTUDIO_VERSION") or "latest"` | `get_settings().geostudio_version or "latest"` |
| `items/routes.py` | `os.environ.get("PUBLIC_BASE_URL", "http://localhost:8300").rstrip("/")` | `(get_settings().public_base_url or "http://localhost:8300").rstrip("/")` |
| `public/routes.py` | `CORE_BASE_URL` ; `os.environ["PUBLIC_BASE_URL"]` (4 sites) | `s.core_base_url.rstrip("/")` ; `get_settings().required("public_base_url")` |
| `collections/routes.py` | `S3_ATTACHMENTS_BUCKET`, `S3_CDC_BUCKET` | `get_settings().s3_attachments_bucket`, `.s3_cdc_bucket` |
| `attachments/routes.py`, `mapicons/routes.py` | bucket | `get_settings().s3_attachments_bucket` / `.s3_mapicons_bucket` |
| `quotas/service.py` | `S3_EXPORTS_BUCKET`, `S3_CDC_BUCKET` | `s.s3_exports_bucket`, `s.s3_cdc_bucket` |
| `quotas/service.py` boucle `_TENANT_PREFIXED_BUCKET_ENV_VARS_AND_DEFAULTS` | `os.environ.get(env_var, default_bucket)` | `getattr(s, env_var.lower())` ; réduire la constante à un tuple de noms (`_TENANT_PREFIXED_BUCKET_ENV_VARS`), les défauts vivent dans `Settings` |
| `quotas/service.py` `_limit(var)` | parse + `RuntimeError` | `return getattr(get_settings(), var.lower())` (supprimer le `try/except`) |
| `quotas/service.py` | `quotas_enabled()` | `return get_settings().core_quotas_enabled` |

Supprimer `validate_quota_settings()` de `quotas/service.py` et son appel dans `create_app()`
(`core/app/main.py`, ligne `validate_quota_settings()  # AUD-132 …`) ; le test qui l'exerçait dans
`tests/test_quotas_service.py` (`grep -n validate_quota_settings tests/`) devient
`test_quota_limits_are_validated_at_startup` (déjà écrit) : supprimer l'ancien.

- [ ] **Step 4 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_ingestion_*.py tests/test_export_*.py tests/test_appexport_*.py tests/test_dataexport_*.py tests/test_report_*.py tests/test_items_routes.py tests/test_public_*.py tests/test_collections_routes.py tests/test_attachments_*.py tests/test_mapicons_routes.py tests/test_quotas_*.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run ruff check . && uv run ruff format --check .
```

(`tests/test_appexport_standalone_e2e.py` exige Docker : il se skippe, c'est attendu.)

- [ ] **Step 5 : Falsifier** — remettre l'ancienne lecture dans `appexport/routes.py` : le cliquet
échoue sur ce seul fichier. Restaurer.

- [ ] **Step 6 : Commit**

```bash
git add core/app/ingestion core/app/export core/app/appexport/bundler.py core/app/appexport/jobs.py \
  core/app/appexport/routes.py core/app/dataexport/jobs.py core/app/reports core/app/items/routes.py \
  core/app/public/routes.py core/app/collections/routes.py core/app/attachments/routes.py \
  core/app/mapicons/routes.py core/app/quotas/service.py core/app/main.py \
  core/tests/test_settings.py core/tests/test_quotas_service.py
git commit -m "refactor(core): stockage, ingestion, exports et quotas lisent Settings (CORE-06)

validate_quota_settings() supprimée : Settings valide les plafonds au démarrage.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : Configuration — raster, 3D, conformité, audit

**Constats :** CORE-06 (lot 3/5).

**Files (Modify, 15) :** `core/app/raster/{jobs,publish,routes,service}.py`,
`core/app/terrain3d/{jobs,routes}.py`, `core/app/tileset3d/{jobs,routes}.py`,
`core/app/compliance/{jobs,journal,orphans,purge,replay}.py`, `core/app/audit/{retention,store}.py` ;
Test : `core/tests/test_settings.py`.

**Interfaces :** Consomme `get_settings()`, `Settings.required()`. Aucune signature modifiée.

- [ ] **Step 1 : Test rouge** — retirer les 15 chemins de `SETTINGS_PENDING` et ajouter :

```python
def test_audit_retention_comes_from_settings(monkeypatch):
    from app.audit.retention import retention_days

    monkeypatch.setenv("CORE_AUDIT_RETENTION_DAYS", "-3")
    assert retention_days() == 0  # borne basse conservée
```

Vérifier le nom réel avec `grep -n "^def " core/app/audit/retention.py` (la fonction qui lit
`CORE_AUDIT_RETENTION_DAYS`) et ajuster l'import.

- [ ] **Step 2 : Constater l'échec** (`tests/test_settings.py`) : le cliquet liste les 15 fichiers.

- [ ] **Step 3 : Migrer** (règles communes : `.get` → `get_settings().x`, `[...]` →
`get_settings().required("x")`, valeurs déjà typées). Sites propres au lot :

| Fichier | Lecture actuelle | Remplacement |
|---|---|---|
| `raster/jobs.py`, `raster/publish.py` (2 sites), `terrain3d/jobs.py`, `tileset3d/jobs.py`, `compliance/jobs.py`, `compliance/journal.py` | `endpoint_url=os.environ["S3_ENDPOINT_URL"]` + clés | `endpoint_url=s.required("s3_endpoint_url")`, `access_key=s.required("s3_access_key")`, `secret_key=s.required("s3_secret_key")` |
| `raster/service.py` | `endpoint = os.environ["S3_ENDPOINT_URL"]`, `AWS_ACCESS_KEY_ID=os.environ["S3_ACCESS_KEY"]`, `AWS_SECRET_ACCESS_KEY=…` | `s.required("s3_endpoint_url")`, `s.required("s3_access_key")`, `s.required("s3_secret_key")` |
| `raster/{jobs,routes,service}.py` | `S3_RASTER_BUCKET` | `get_settings().s3_raster_bucket` |
| `raster/routes.py`, `terrain3d/routes.py` | `TITILER_URL` | `get_settings().titiler_url` |
| `raster/jobs.py` | `CORE_RASTER_MAX_UPLOAD_BYTES`, `CORE_RASTER_CONVERSION_TIMEOUT_SECONDS` | `s.core_raster_max_upload_bytes`, `s.core_raster_conversion_timeout_seconds` |
| `terrain3d/{jobs,routes}.py` | `S3_TERRAIN3D_BUCKET`, plafond, délai | `s.s3_terrain3d_bucket`, `s.core_terrain3d_max_upload_bytes`, `s.core_terrain3d_conversion_timeout_seconds` |
| `tileset3d/jobs.py` | `S3_TILESET3D_BUCKET`, 3 plafonds | `s.s3_tileset3d_bucket`, `s.core_tileset3d_max_entries`, `s.core_tileset3d_max_total_bytes`, `s.core_tileset3d_max_entry_bytes` |
| `tileset3d/routes.py` | bucket, `CORE_TILESET3D_MAX_PROXY_READ_BYTES` | `s.s3_tileset3d_bucket`, `s.core_tileset3d_max_proxy_read_bytes` |
| `compliance/jobs.py` (3 sites), `compliance/journal.py`, `compliance/replay.py` | `if not os.environ.get("S3_ENDPOINT_URL")` | `if not get_settings().s3_endpoint_url` |
| `compliance/orphans.py` | 8 buckets | `s.s3_exports_bucket`, `s.s3_appexports_bucket`, `s.s3_uploads_bucket`, `s.s3_attachments_bucket`, `s.s3_mapicons_bucket`, `s.s3_tileset3d_bucket`, `s.s3_terrain3d_bucket`, `s.s3_raster_bucket` |
| `compliance/purge.py` | `S3_CDC_BUCKET`, `S3_EXPORTS_BUCKET`, `S3_APPEXPORTS_BUCKET` | `s.s3_cdc_bucket`, `s.s3_exports_bucket`, `s.s3_appexports_bucket` |
| `audit/retention.py` | `max(int(os.environ.get("CORE_AUDIT_RETENTION_DAYS", "0")), 0)` | `max(get_settings().core_audit_retention_days, 0)` |
| `audit/store.py` | `S3_COMPLIANCE_BUCKET` | `get_settings().s3_compliance_bucket` |

- [ ] **Step 4 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_raster_*.py tests/test_terrain3d_*.py tests/test_tileset3d_*.py tests/test_compliance_*.py tests/test_audit*.py tests/test_l4_audit.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run ruff check . && uv run ruff format --check .
```

- [ ] **Step 5 : Falsifier** — remettre l'ancienne lecture de `audit/store.py` : le cliquet échoue
sur ce fichier. Restaurer.

- [ ] **Step 6 : Commit**

```bash
git add core/app/raster core/app/terrain3d core/app/tileset3d core/app/compliance \
  core/app/audit/retention.py core/app/audit/store.py core/tests/test_settings.py
git commit -m "refactor(core): raster, 3D, conformité et audit lisent Settings (CORE-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : Configuration — pipelines, lac, analytique, egress, tuiles

**Constats :** CORE-06 (lot 4/5) ; CORE-06 « relue à chaque appel (`rls.py:53`) ».

**Files (Modify, 27) :** `core/app/pipelines/{analysis,analysis_routes,checkpoints,connector_runtime,egress,http_call_runtime,jobs,routes,runtime}.py`,
`core/app/pipelines/ops/database.py`, `core/app/cdc/{jobs,main}.py`,
`core/app/analytics/{duckdb_conn,export}.py`, `core/app/alerts/jobs.py`, `core/app/harvest/egress.py`,
`core/app/features/{rls,routes,tiles}.py`, `core/app/ows/{routes,wms_routes}.py`,
`core/app/search/providers.py`, `core/app/geocoding/provider.py`, `core/app/routing/client.py`,
`core/app/egress_guard.py`, `core/app/tile_proxy.py`, `core/app/job_timeouts.py` ;
Test : `core/tests/test_settings.py`.

**Interfaces :**
- Consomme : `get_settings()`, `Settings.required()`.
- Modifie : `app.pipelines.connector_runtime._env_int(name: str, default: int) -> int` devient
  `_limit(name: str) -> int` (`int(getattr(get_settings(), name.lower()))`) ; ses 3 appelants de
  `http_call_runtime.py` (`cr._env_int(...)`) passent à `cr._limit("CORE_PIPELINES_HTTP_CALL_…")`.
- Modifie : `app.tile_proxy._int_env(name, default)` devient `getattr(get_settings(), name.lower())`
  (fonction supprimée, 2 sites inlinés).
- Garde : `app.egress_guard.allowlist(env: str, default: str = "") -> set[str]` et
  `check_url(..., allowlist_env: str, default_allowlist: str = "", ...)` (signatures inchangées ;
  `allowlist` lit `getattr(get_settings(), env.lower())`, `default` reste un repli si le champ est vide).

- [ ] **Step 1 : Test rouge** — retirer les 27 chemins de `SETTINGS_PENDING` et ajouter :

```python
def test_connector_limits_come_from_settings(monkeypatch):
    from app.pipelines import connector_runtime as cr

    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "42")
    assert cr._limit("CORE_PIPELINES_CONNECTOR_MAX_ROWS") == 42


def test_egress_allowlist_reads_settings(monkeypatch):
    from app.egress_guard import allowlist

    monkeypatch.setenv("CORE_HARVEST_EGRESS_ALLOWLIST", "a.example, b.example")
    assert allowlist("CORE_HARVEST_EGRESS_ALLOWLIST") == {"a.example", "b.example"}


def test_tile_agg_max_zoom_invalid_is_refused(monkeypatch):
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "-1")
    with pytest.raises(ValidationError):
        get_settings()
```

- [ ] **Step 2 : Constater l'échec** (`tests/test_settings.py`) : cliquet (27 fichiers) +
`AttributeError: module … has no attribute '_limit'`.

- [ ] **Step 3 : Migrer** (règles communes). Sites propres au lot :

| Fichier | Lecture actuelle | Remplacement |
|---|---|---|
| `pipelines/connector_runtime.py` | `_env_int(name, default)` (`value if value > 0 else default`) | `def _limit(name: str) -> int: return int(getattr(get_settings(), name.lower()))` (les champs sont `PositiveInt`) ; 7 fonctions `_connect_timeout_s()`… appellent `_limit("CORE_PIPELINES_…")`. **Ne pas toucher** `os.environ.setdefault("RUNTIME__DLTHUB_TELEMETRY", "false")` (écriture pour dlt, pas une lecture) |
| `pipelines/http_call_runtime.py` | `cr._env_int("CORE_PIPELINES_HTTP_CALL_…", n)` (3) ; `CORE_PIPELINES_PREVIEW_TIMEOUT_S` | `cr._limit("CORE_PIPELINES_HTTP_CALL_…")` ; `get_settings().core_pipelines_preview_timeout_s` |
| `pipelines/egress.py` | `CORE_PIPELINES_CONNECT_TIMEOUT_S`, `CORE_PIPELINES_QUERY_TIMEOUT_S` | `get_settings().core_pipelines_connect_timeout_s`, `.core_pipelines_query_timeout_s` |
| `pipelines/runtime.py` | preview et run timeouts | `get_settings().core_pipelines_preview_timeout_s`, `.core_pipelines_run_timeout_s` |
| `pipelines/analysis.py` | `CORE_ANALYSIS_MAX_FEATURES` | `get_settings().core_analysis_max_features` |
| `pipelines/checkpoints.py` | `os.environ.get("CORE_PIPELINE_CHECKPOINT_DIR") or os.path.join(...)` ; `float(… or 24) * 3600` | `get_settings().core_pipeline_checkpoint_dir or os.path.join(...)` ; `get_settings().core_pipeline_checkpoint_retention_hours * 3600` |
| `pipelines/ops/database.py` (niveau module) | `_TIMEOUT_S = float(os.environ.get(...) or 60)` | `_TIMEOUT_S = get_settings().core_sql_executor_timeout_s` (évalué à l'import, comme avant) |
| `pipelines/jobs.py`, `alerts/jobs.py` `_analytics_base_uri()` | `S3_CDC_BUCKET_BASE_URI` puis `S3_CDC_BUCKET` | `s.s3_cdc_bucket_base_uri` puis `s.s3_cdc_bucket` |
| `pipelines/jobs.py`, `pipelines/analysis_routes.py`, `alerts/jobs.py` (2), `features/routes.py`, `cdc/jobs.py`, `cdc/main.py` | `os.environ["S3_ENDPOINT_URL"]` + clés | `s.required("s3_endpoint_url")`, `s.required("s3_access_key")`, `s.required("s3_secret_key")` |
| `pipelines/jobs.py` | `S3_EXPORTS_BUCKET` | `s.s3_exports_bucket` |
| `pipelines/routes.py` | `os.environ.get("S3_ENDPOINT_URL", "")` (+ clés) ; `S3_CDC_BUCKET` | `s.s3_endpoint_url or ""` (+ `s.s3_access_key or ""`, `s.s3_secret_key or ""`) ; `s.s3_cdc_bucket` |
| `cdc/jobs.py` | `CORE_CDC_COMPACTION_RECENT_DAYS`, `CORE_CDC_COMPACTION_MONTHLY` (`not in ("1","true")`), `CORE_LAKE_SNAPSHOT_ENABLED`, 4 réglages d'instantané | `s.core_cdc_compaction_recent_days`, `not s.core_cdc_compaction_monthly`, `not s.core_lake_snapshot_enabled`, `s.core_lake_snapshot_min_delta_files`, `max(2, s.core_lake_snapshot_keep)`, `s.core_lake_snapshot_grace_s`, `s.core_lake_snapshot_max_age_hours` |
| `cdc/main.py` | `os.environ["CDC_DATABASE_URL"]`, `S3_CDC_BUCKET` | `s.required("cdc_database_url")`, `s.s3_cdc_bucket` ; en tête de `main()`, ajouter `reject_example_values(get_settings())` (validation du processus `cdc-worker`) |
| `analytics/duckdb_conn.py` | 3 `SET` + délai | `s.core_duckdb_memory_limit`, `s.core_duckdb_max_temp_size`, `s.core_duckdb_threads`, `s.core_duckdb_statement_timeout_s` |
| `analytics/export.py` | `CORE_EXPORT_SYNC_MAX` ; `int(os.environ.get("CORE_EXPORT_JOB_MAX") or default)` | `get_settings().core_export_sync_max` ; `get_settings().core_export_job_max or int(default)` |
| `harvest/egress.py` `_max_response_bytes()` | parse + défaut 10 Mio | `return get_settings().core_harvest_max_response_bytes` ; supprimer `_MAX_RESPONSE_BYTES_ENV`, `_DEFAULT_MAX_RESPONSE_BYTES` s'ils ne servent plus |
| `features/rls.py` (chaque scope RLS) | `int(os.environ.get("CORE_DB_STATEMENT_TIMEOUT_MS", "60000"))` | `get_settings().core_db_statement_timeout_ms` (plus de relecture d'environnement par requête) |
| `features/routes.py` (niveau module) | `EXPORT_ITEMS_CAP = int(os.environ.get(...))` | `EXPORT_ITEMS_CAP = get_settings().core_export_items_max` ; `S3_CDC_BUCKET` → `s.s3_cdc_bucket` |
| `features/tiles.py` | parse + `logger.warning` + repli 7 | `return get_settings().core_tile_agg_max_zoom` (le refus a lieu au démarrage) |
| `ows/routes.py`, `ows/wms_routes.py` | `CORE_OWS_ENABLED`, `CORE_OWS_WMS_ENABLED` | `get_settings().core_ows_enabled`, `.core_ows_wms_enabled` |
| `search/providers.py` | provider, `["CORE_EMBEDDING_API_URL"]`, `["…_API_KEY"]`, modèle | `s.core_embedding_provider`, `s.required("core_embedding_api_url")`, `s.required("core_embedding_api_key")`, `s.core_embedding_model` |
| `geocoding/provider.py` | user-agent `or "GeoStudio/1 (geocoding)"`, provider `or "ban"`, URL | `s.core_geocoding_user_agent or "GeoStudio/1 (geocoding)"`, `s.core_geocoding_provider`, `s.core_geocoding_url` / `s.core_geocoding_url or DEFAULT_GEOCODING_URL` |
| `routing/client.py` | `CORE_ROUTING_URL.strip().rstrip("/")`, backend, `DATABASE_URL` | `s.core_routing_url.strip().rstrip("/")`, `s.core_ratelimit_backend`, `s.database_url or ""` |
| `egress_guard.py` `allowlist()` | `os.environ.get(env, default)` | `raw = getattr(get_settings(), env.lower()) or default` |
| `tile_proxy.py` | `_int_env("CORE_TILE_PROXY_CONCURRENCY", 16)`, `_int_env("CORE_TILE_PROXY_CACHE_BYTES", …)` | `get_settings().core_tile_proxy_concurrency`, `get_settings().core_tile_proxy_cache_bytes` ; supprimer `_int_env` |
| `job_timeouts.py` | `int(… or DEFAULT_RUNNING_RECLAIM_MINUTES)` | `get_settings().core_export_running_timeout_minutes or DEFAULT_RUNNING_RECLAIM_MINUTES` |

Le mini-serveur de l'export autoporté importe `app.analytics.duckdb_conn` : à partir de cette
tâche il charge `app.settings`, et le test
`test_standalone_image_installs_pydantic_settings_when_miniserver_needs_it` devient effectif
(l'image a reçu `pydantic-settings==2.15.0` en tâche 1).

- [ ] **Step 4 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_pipeline_connector_runtime.py tests/test_pipeline_http_call_runtime.py tests/test_pipeline_egress.py tests/test_pipeline_runtime.py tests/test_pipeline_checkpoints.py tests/test_cdc_*.py tests/test_lake_*.py tests/test_analytics_*.py tests/test_alert_*.py tests/test_harvest_egress*.py tests/test_features_tiles.py tests/test_features_rls.py tests/test_ows_*.py tests/test_search*.py tests/test_geocoding_*.py tests/test_routing.py tests/test_egress_guard*.py tests/test_tile_proxy*.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/analytics app/egress_guard.py app/job_timeouts.py app/settings.py
uv run lint-imports
uv run ruff check . && uv run ruff format --check .
```

Les globs sans correspondance sont ignorés par pytest avec un avertissement « file not found » :
relire la sortie et retirer de la commande un glob qui ne correspond à aucun fichier.
`test_features_rls.py::test_scope_preserves_original_sql_error` est un intermittent documenté
(CLAUDE.md) : le rejouer seul avant de s'imputer une régression.

- [ ] **Step 5 : Falsifier** — remettre `int(os.environ.get("CORE_DB_STATEMENT_TIMEOUT_MS", "60000"))`
dans `features/rls.py` : le cliquet échoue. Restaurer.

- [ ] **Step 6 : Commit**

```bash
git add core/app/pipelines core/app/cdc core/app/analytics core/app/alerts/jobs.py \
  core/app/harvest/egress.py core/app/features/rls.py core/app/features/routes.py core/app/features/tiles.py \
  core/app/ows core/app/search/providers.py core/app/geocoding/provider.py core/app/routing/client.py \
  core/app/egress_guard.py core/app/tile_proxy.py core/app/job_timeouts.py core/tests/test_settings.py
git commit -m "refactor(core): pipelines, lac, analytique et egress lisent Settings (CORE-06)

features/rls.py ne relit plus l'environnement à chaque scope RLS.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : Configuration — fin de migration, reliquats v0.2.1, décision mono-réplica

**Constats :** CORE-06 (lot 5/5, garde définitive), CORE-08 (décision « mono-réplica supporté en
1.0 », HA post-1.0).

**Files :**
- Modify : `core/app/i18n_core.py:63`, `core/app/observability.py:114` et l. 3x (attributs de
  ressource), `core/app/migration_guard.py:15-…`, `core/app/jobs/__init__.py:49`, `core/app/jobs/engine.py:36`
- Modify : les fichiers ajoutés à `SETTINGS_PENDING` en tâche 1 étape 11 (reliquats v0.2.1, s'il y en a)
- Modify : `core/app/settings.py` (champs des variables v0.2.1)
- Modify : `core/tests/test_settings.py` (suppression de `SETTINGS_PENDING`)
- Modify : `deploy/helm/geostudio/values.yaml:158-159`, `core/tests/test_helm_chart.py:346-…`
- Modify : `docs/guides/deploiement.md`, `docs/adr/0019-borne-ha-documentee.md`,
  `docs/runbooks/2026-10-12-haute-disponibilite-bornee.md` (bandeau en tête)

**Interfaces :**
- Consomme : `get_settings()`.
- Produit : plus de constante `SETTINGS_PENDING` ; `test_env_reads_go_through_settings` ne tolère
  que `ENVIRON_READERS_ALLOWED`.

- [ ] **Step 1 : Test rouge**

Dans `core/tests/test_settings.py`, supprimer `SETTINGS_PENDING` et `test_pending_list_only_shrinks`,
et réécrire :

```python
def test_env_reads_go_through_settings():
    unexpected = files_reading_environ() - ENVIRON_READERS_ALLOWED
    assert not unexpected, (
        f"lecture directe d'os.environ hors app/settings.py : {sorted(unexpected)}. "
        "Déclarer la variable dans app.settings.Settings et lire get_settings().<nom>."
    )
```

Dans `core/tests/test_helm_chart.py`, remplacer
`test_core_ha_defaults_two_replicas_with_pdb_and_shared_limiter` par :

```python
def test_core_defaults_to_a_single_replica():
    """CORE-08 (feuille de route v1.0, § 4) : mono-réplica supporté en 1.0 ; l'anti-rejeu de la
    preuve de travail, les baux SSE et les points de reprise de pipeline sont des états de
    processus. N réplicas restent possibles par surcharge explicite, hors support."""
    d = _deployment(render(), "core")
    assert d["spec"]["replicas"] == 1
    assert _deployment(render("core.replicas=2"), "core")["spec"]["replicas"] == 2
```

Relire la fonction d'origine (`sed -n 340,380p core/tests/test_helm_chart.py`) : si elle vérifiait
aussi le PDB et le limiteur partagé à 2 réplicas, garder ces assertions sous `render("core.replicas=2")`.

- [ ] **Step 2 : Constater l'échec**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_helm_chart.py -q --basetemp=$SCRATCH/pt-v03b
```

Attendu : le cliquet liste `app/i18n_core.py`, `app/observability.py`, `app/migration_guard.py`,
`app/jobs/__init__.py`, `app/jobs/engine.py` (+ reliquats v0.2.1) ; le test Helm voit 2 réplicas.
(Si `helm` est absent, les tests Helm se skippent : les lancer dans le job CI `helm-chart`.)

- [ ] **Step 3 : Migrer les 5 derniers fichiers**

| Fichier | Lecture actuelle | Remplacement |
|---|---|---|
| `i18n_core.py` `default_locale()` | `normalize_locale(os.environ.get("CORE_DEFAULT_LOCALE")) or "fr"` | `normalize_locale(get_settings().core_default_locale) or "fr"` |
| `observability.py` `_otlp_endpoint()` | `OTEL_EXPORTER_OTLP_ENDPOINT` | `get_settings().otel_exporter_otlp_endpoint` |
| `observability.py` attributs | `OTEL_SERVICE_NAME` ; `GEOSTUDIO_VERSION or "dev"` ; `CORE_ENV or "production"` | `s.otel_service_name` ; `s.geostudio_version or "dev"` ; `s.core_env or "production"` |
| `migration_guard.py` | `os.environ.get(ALLOW_ENV) == "1"` | `get_settings().geostudio_allow_destructive_downgrade` ; garder `ALLOW_ENV` si un message d'erreur le cite |
| `jobs/__init__.py` `_conninfo()` | `os.environ.get("DATABASE_URL", "postgresql://localhost/geostudio_dev")` | `(get_settings().database_url or "postgresql://localhost/geostudio_dev").replace(...)` (repli retiré en tâche 14) |
| `jobs/__init__.py` `open_sync_defer()` | `os.environ.get("DATABASE_URL", "").startswith("postgresql")` | `(get_settings().database_url or "").startswith("postgresql")` (branche retirée en tâche 14) |
| `jobs/engine.py` `session_factory()` | `os.environ.get("DATABASE_URL", "sqlite+pysqlite:///:memory:")` | `get_settings().database_url or "sqlite+pysqlite:///:memory:"` (repli retiré en tâche 14 ; si v0.2.1 l'a déjà retiré, reprendre sa forme) |

`migration_guard.py` est importé par `alembic/env.py` : vérifier
`cd core && uv run python -c "import alembic.config, app.migration_guard"` (aucune erreur d'import).

- [ ] **Step 4 : Reliquats v0.2.1**

Pour chaque fichier ajouté à `SETTINGS_PENDING` en tâche 1 (variables de v0.2.1, attendues :
`CORE_DEFAULT_ROLE` et la rétention de `procrastinate_jobs`/`events`, éventuellement le plafond
de rechargement JWKS) : relire le nom exact de la variable et son défaut **dans le code livré par
v0.2.1** (`git log --oneline -S CORE_DEFAULT_ROLE -- core/app`), déclarer le champ dans
`Settings` sous la section qui convient, avec le défaut livré, par exemple :

```python
    core_default_role: str = "reader"           # SEC-06 (v0.2.1) : slug du rôle des nouveaux comptes
    core_jobs_retention_days: PositiveInt = 30  # CORE-01 (v0.2.1) : purge procrastinate_jobs/events
```

puis migrer la lecture (règles communes) et vérifier que la variable figure dans `.env.example`
(sinon `test_every_env_var_read_is_declared_in_settings_and_documented` échoue). Si v0.2.1 n'est
pas encore fusionné, ne rien ajouter : la garde refusera toute lecture directe qu'il apportera, et
la fusion devra la migrer (consigné en section « Écarts »).

- [ ] **Step 5 : CORE-08 — mono-réplica supporté**

1. `deploy/helm/geostudio/values.yaml:158-159` :

```yaml
core:
  replicas: 1                      # CORE-08 : mono-réplica supporté en 1.0 ; N > 1 = préversion HA (ARC-32), hors support
  pdb: {minAvailable: 1}            # PodDisruptionBudget (rendu si replicas > 1)
```

2. `docs/guides/deploiement.md`, remplacer la puce « Haute disponibilité » par :

```markdown
- **Un seul réplica du cœur est supporté en 1.0** (décision CORE-08). Plusieurs réplicas
  fonctionnent (limiteur partagé, migrations verrouillées, MCP sans état) mais restent une
  **préversion hors support** : l'anti-rejeu de la preuve de travail, les baux SSE, les points
  de reprise de pipeline et plusieurs caches sont propres à chaque processus. La HA supportée est
  post-1.0 ; état actuel : [runbook HA bornée](../runbooks/2026-10-12-haute-disponibilite-bornee.md).
```

3. `docs/adr/0019-borne-ha-documentee.md` : ajouter en fin de « Décision » :

```markdown
- **2026-12-06 (CORE-08, feuille de route v1.0 § 4)** : la 1.0 supporte **un seul réplica** du cœur
  et du worker. Les mécanismes ARC-32 restent livrés mais la HA multi-réplicas est post-1.0 tant
  que l'état par processus (anti-rejeu `collect/pow.py`, baux `notifications/stream.py`, points de
  reprise `pipelines/checkpoints.py`, caches tuiles/WMS) n'est pas partagé. Le chart Helm passe à
  `core.replicas: 1` par défaut. Aucune garde de démarrage : le nombre de réplicas n'est pas
  observable simplement depuis un processus (YAGNI).
```

4. `docs/runbooks/2026-10-12-haute-disponibilite-bornee.md`, insérer sous le titre :

```markdown
> **Hors support en 1.0 (CORE-08, ADR 0019)** : ce runbook décrit une préversion. La 1.0 supporte
> un seul réplica du cœur.
```

- [ ] **Step 6 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_helm_chart.py tests/test_i18n_core.py tests/test_observability*.py tests/test_migrations_populated.py tests/test_jobs_engine_reuse.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/settings.py app/jobs/engine.py
uv run ruff check . && uv run ruff format --check .
```

- [ ] **Step 7 : Falsifier** — ajouter `x = os.environ.get("CORE_FOO")` dans `app/bbox.py` :
`test_env_reads_go_through_settings` échoue en citant `app/bbox.py`. Retirer.

- [ ] **Step 8 : Commit**

```bash
git add core/app/i18n_core.py core/app/observability.py core/app/migration_guard.py \
  core/app/jobs/__init__.py core/app/jobs/engine.py core/app/settings.py core/tests/test_settings.py \
  deploy/helm/geostudio/values.yaml core/tests/test_helm_chart.py docs/guides/deploiement.md \
  docs/adr/0019-borne-ha-documentee.md docs/runbooks/2026-10-12-haute-disponibilite-bornee.md
git commit -m "feat(core): lecture unique de la configuration, mono-réplica supporté (CORE-06, CORE-08)

Plus aucune lecture directe d'os.environ dans core/app hors app/settings.py (garde AST).
Helm : core.replicas=1 par défaut ; la HA multi-réplicas est une préversion hors support.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Ajouter nommément au `git add` les fichiers des reliquats v0.2.1 migrés à l'étape 4.)

---

### Task 7 : Codes d'erreur — catalogue, `ApiError`, `problem()`, codemod des détails littéraux

**Constats :** CORE-03 (cœur).

**Files :**
- Create : `core/app/error_codes.py`, `core/tests/test_error_codes.py`, `core/tests/fixtures/error_codes.txt`
- Modify : `core/app/errors.py` (`ApiError`, `problem()`, `code_for_status()`)
- Modify : `core/app/main.py:323-450` (7 gestionnaires d'exception via `problem()`)
- Modify : `core/app/i18n_core.py:161-163` (suppression de `error_code()`), `core/tests/test_i18n_core.py:7,40-42`
- Modify : ~69 fichiers de `core/app/` réécrits par le codemod (liste = sortie du codemod)
- Modify : `.github/workflows/ci.yml:162` (`app/error_codes.py` au `mypy --strict`)

**Interfaces :**
- Produit : `class ErrorCode(StrEnum)` ; `class ApiError(HTTPException)` avec
  `__init__(self, status_code: int, code: ErrorCode, detail: str, headers: Mapping[str, str] | None = None)`
  et attribut `code: ErrorCode` ; `code_for_status(status: int) -> ErrorCode` ;
  `problem(status: int, code: ErrorCode, detail: str, *, title: str | None = None, headers: Mapping[str, str] | None = None, type_: str = "about:blank", **extra: Any) -> JSONResponse`.
- Contrat de sortie : `code` du RFC 7807 = `ApiError.code` ; pour une `HTTPException` non
  cataloguée (Starlette, FastAPI), `code_for_status(status)`. **Les ~460 détails littéraux gardent
  la valeur de `code` qu'ils émettent aujourd'hui** (valeur = slug actuel), donc aucun client
  existant ne voit de différence ; seuls changent les codes des f-strings (jusqu'ici instables
  car ils contenaient l'identifiant interpolé).
- Rétrocompatibilité shell vérifiée : le shell ne lit ni `code` ni `detail` pour brancher ; il lit
  `type === "quota-exceeded"` (`shell/src/api/base.ts:94`) et `errors[].code` (422), tous deux
  inchangés.

- [ ] **Step 1 : Tests rouges** — `core/tests/test_error_codes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : codes d'erreur stables, issus d'un catalogue énuméré, indépendants du texte."""

import pathlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.error_codes import ErrorCode
from app.errors import ApiError, code_for_status, problem

CORE = pathlib.Path(__file__).resolve().parents[1]
SNAPSHOT = CORE / "tests/fixtures/error_codes.txt"


def test_catalogue_matches_the_published_snapshot():
    """Le catalogue est un contrat client : toute modification (ajout, renommage, retrait) met à
    jour tests/fixtures/error_codes.txt ET le CHANGELOG. Un retrait n'est pas permis après 1.0."""
    published = set(SNAPSHOT.read_text().split())
    current = {code.value for code in ErrorCode}
    assert current == published, (
        f"ajoutés : {sorted(current - published)} ; retirés : {sorted(published - current)}"
    )


def test_values_are_snake_case_and_unique():
    values = [code.value for code in ErrorCode]
    assert len(values) == len(set(values))
    assert all(v.replace("_", "").isalnum() and v == v.lower() for v in values)


@pytest.mark.parametrize(
    "status,code", [(404, "not_found"), (405, "method_not_allowed"), (418, "http_error")]
)
def test_status_fallback_keeps_previous_framework_codes(status, code):
    assert code_for_status(status).value == code


def test_problem_body_carries_the_catalogued_code():
    response = problem(409, ErrorCode.CONFLICT, "déjà là", headers={"Retry-After": "5"})
    assert response.status_code == 409
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["retry-after"] == "5"
    assert b'"code":"conflict"' in response.body


def test_api_error_code_reaches_the_client():
    from app.main import create_app

    app = create_app()

    @app.get("/v1/__probe")
    def _probe():
        raise ApiError(409, ErrorCode.CONFLICT, "texte libre, reformulable")

    body = TestClient(app).get("/v1/__probe").json()
    assert (body["status"], body["code"], body["type"]) == (409, "conflict", "about:blank")


def test_unknown_route_still_answers_not_found():
    from app.main import create_app

    body = TestClient(create_app()).get("/v1/n-existe-pas").json()
    assert body["code"] == "not_found"
```

`test_api_error_code_reaches_the_client` et `test_unknown_route_still_answers_not_found` appellent
`create_app()` : tant que la tâche 9 n'a pas livré `core_db`, ils tournent sur la configuration de
test existante ; la tâche 9 leur ajoute la fixture `core_db` (fichier du lot A).

- [ ] **Step 2 : Constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_error_codes.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : `ModuleNotFoundError: No module named 'app.error_codes'`.

- [ ] **Step 3 : Catalogue initial** — `core/app/error_codes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : catalogue énuméré des codes d'erreur (membre `code` des réponses RFC 7807).

Contrat client : un code ne change jamais quand le texte `detail` est reformulé ou traduit.
Toute modification met à jour tests/fixtures/error_codes.txt et le CHANGELOG. Les valeurs issues
de la migration (2026-12) reprennent le slug que le cœur émettait déjà, y compris quand il est
disgracieux : la normalisation éventuelle est une décision du gel de contrat (v0.6)."""

from enum import StrEnum


class ErrorCode(StrEnum):
    # Génériques (repli par statut HTTP et réponses construites par le cœur lui-même).
    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_ACCEPTABLE = "not_acceptable"
    CONFLICT = "conflict"
    GONE = "gone"
    LENGTH_REQUIRED = "length_required"
    PRECONDITION_FAILED = "precondition_failed"
    CONTENT_TOO_LARGE = "content_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    UNPROCESSABLE_CONTENT = "unprocessable_content"
    PRECONDITION_REQUIRED = "precondition_required"
    TOO_MANY_REQUESTS = "too_many_requests"
    INTERNAL_SERVER_ERROR = "internal_server_error"
    NOT_IMPLEMENTED = "not_implemented"
    BAD_GATEWAY = "bad_gateway"
    SERVICE_UNAVAILABLE = "service_unavailable"
    GATEWAY_TIMEOUT = "gateway_timeout"
    HTTP_ERROR = "http_error"
    VALIDATION_FAILED = "validation_failed"
    # BEGIN CODES (zone réécrite par le codemod de migration, triée)
    # END CODES
```

`core/tests/fixtures/error_codes.txt` : une valeur par ligne (générée à l'étape 6).

- [ ] **Step 4 : `ApiError`, `problem()`, `code_for_status()`** — ajouter à `core/app/errors.py` :

```python
from collections.abc import Mapping
from http import HTTPStatus

from fastapi.responses import JSONResponse

from app.error_codes import ErrorCode


class ApiError(HTTPException):
    """CORE-03 : HTTPException à code catalogué. Le `code` du RFC 7807 vient d'ici, jamais du
    texte : `detail` peut être reformulé ou traduit sans casser un client."""

    def __init__(
        self,
        status_code: int,
        code: ErrorCode,
        detail: str,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code, detail=detail, headers=dict(headers) if headers else None
        )
        self.code = code


_STATUS_CODES: dict[int, ErrorCode] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    406: ErrorCode.NOT_ACCEPTABLE,
    409: ErrorCode.CONFLICT,
    410: ErrorCode.GONE,
    411: ErrorCode.LENGTH_REQUIRED,
    412: ErrorCode.PRECONDITION_FAILED,
    413: ErrorCode.CONTENT_TOO_LARGE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    422: ErrorCode.UNPROCESSABLE_CONTENT,
    428: ErrorCode.PRECONDITION_REQUIRED,
    429: ErrorCode.TOO_MANY_REQUESTS,
    500: ErrorCode.INTERNAL_SERVER_ERROR,
    501: ErrorCode.NOT_IMPLEMENTED,
    502: ErrorCode.BAD_GATEWAY,
    503: ErrorCode.SERVICE_UNAVAILABLE,
    504: ErrorCode.GATEWAY_TIMEOUT,
}


def code_for_status(status: int) -> ErrorCode:
    """Repli pour une HTTPException non cataloguée (Starlette, FastAPI) : 404 -> `not_found`,
    405 -> `method_not_allowed`, comme le slug de leur texte le donnait déjà."""
    return _STATUS_CODES.get(status, ErrorCode.HTTP_ERROR)


def problem(
    status: int,
    code: ErrorCode,
    detail: str,
    *,
    title: str | None = None,
    headers: Mapping[str, str] | None = None,
    type_: str = "about:blank",
    **extra: Any,
) -> JSONResponse:
    """Unique constructeur d'une réponse RFC 7807 du cœur (garde : tests/test_error_codes.py)."""
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        headers=dict(headers) if headers else None,
        content={
            "type": type_,
            "title": title or HTTPStatus(status).phrase,
            "status": status,
            "detail": detail,
            "code": code.value,
            **extra,
        },
    )
```

Mettre à jour la docstring de module d'`errors.py` (elle reste hors couches, n'importe que
`app.error_codes`, module racine sans import applicatif).

- [ ] **Step 5 : Gestionnaires de `main.py`**

Dans `create_app()`, importer `from app.errors import ApiError, ValidationHTTPException, code_for_status, problem`
et `from app.error_codes import ErrorCode`, puis :

```python
    @app.exception_handler(ValidationHTTPException)
    async def _validation_exception_handler(request: Request, exc: ValidationHTTPException):
        return problem(
            exc.status_code, ErrorCode.VALIDATION_FAILED, str(exc.detail), errors=exc.errors
        )
```

Dans `_request_validation_handler`, remplacer le `JSONResponse(...)` final par :

```python
        return problem(
            422,
            ErrorCode.VALIDATION_FAILED,
            detail or "validation failed",
            errors=jsonable_encoder(errors),
        )
```

`_http_exception_handler` :

```python
    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
        # CORE-03 : code catalogué ; title/detail traduits seulement si Accept-Language le demande.
        source = exc.detail if isinstance(exc.detail, str) else "request failed"
        locale = negotiate_locale(request.headers.get("accept-language"))
        code = exc.code if isinstance(exc, ApiError) else code_for_status(exc.status_code)
        return problem(
            exc.status_code,
            code,
            translate_detail(source, locale),
            title=translate_title(exc.status_code, HTTPStatus(exc.status_code).phrase, locale),
            # AUD-084 : les en-têtes de l'exception (Retry-After, WWW-Authenticate…) survivent.
            headers=getattr(exc, "headers", None),
        )
```

`_unhandled_exception_handler` : remplacer le `JSONResponse` par
`problem(500, ErrorCode.INTERNAL_SERVER_ERROR, "internal server error", headers={"X-Request-ID": request_id} if request_id else None, requestId=request_id)`.
`_table_not_found_handler` et `_unsupported_table_handler` : laisser tels quels ici (le codemod
réécrit leurs `HTTPException` littérales ; `exc.reason` est traité en tâche 8). Le gestionnaire
d'`AggregateBusy` et celui de `QuotaExceededError` sont traités en tâche 8.

Dans `core/app/i18n_core.py`, supprimer `error_code()` et, dans `core/tests/test_i18n_core.py`,
supprimer son import et `test_error_code…` (l. 40-42) : la fonction n'a plus d'appelant (le codemod
embarque sa propre copie).

- [ ] **Step 6 : Codemod jetable (jamais commité)**

Écrire `$SCRATCH/codemod_error_codes.py` :

```python
"""Codemod jetable CORE-03 : HTTPException(status, "texte") -> ApiError(status, ErrorCode.X, "texte").

Usage : python codemod_error_codes.py <core/app> <core/app/error_codes.py>
Code d'une constante = slug actuel (ancien app.i18n_core.error_code) : sortie JSON inchangée.
Code d'une f-string = slug de ses seules parties littérales (stable, sans l'identifiant).
Les détails non littéraux (variable, appel) restent HTTPException et sont listés sur stderr."""

import ast
import re
import sys
from pathlib import Path

SKIP_FILES = {"errors.py", "error_codes.py"}
SKIP_DIRS = {"miniserver"}  # image séparée, son propre gestionnaire d'erreurs


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:64]


def member(code: str) -> str:
    name = code.upper()
    return name if name[0].isalpha() else f"E_{name}"


def is_http_exception(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and (
        (isinstance(node.func, ast.Name) and node.func.id == "HTTPException")
        or (isinstance(node.func, ast.Attribute) and node.func.attr == "HTTPException")
    )


def split_args(call: ast.Call):
    status = call.args[0] if call.args else None
    detail = call.args[1] if len(call.args) > 1 else None
    rest = []
    for kw in call.keywords:
        if kw.arg == "status_code":
            status = kw.value
        elif kw.arg == "detail":
            detail = kw.value
        else:
            rest.append(kw)
    return status, detail, rest


def code_for(detail: ast.AST) -> str | None:
    if isinstance(detail, ast.Constant) and isinstance(detail.value, str):
        return slug(detail.value) or None
    if isinstance(detail, ast.JoinedStr):
        static = " ".join(v.value for v in detail.values if isinstance(v, ast.Constant))
        return slug(static) or None
    return None


def rewrite(path: Path, codes: dict[str, str], manual: list[str]) -> bool:
    src = path.read_text()
    tree = ast.parse(src)
    data = src.encode()
    offsets = [0]
    for line in data.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))

    def pos(lineno: int, col: int) -> int:  # col_offset de l'AST = octets UTF-8
        return offsets[lineno - 1] + col

    edits = []
    for node in ast.walk(tree):
        if not is_http_exception(node):
            continue
        status, detail, rest = split_args(node)
        code = code_for(detail) if detail is not None else None
        if status is None or code is None:
            manual.append(f"{path}:{node.lineno}")
            continue
        name = member(code)
        codes[name] = code
        parts = [ast.get_source_segment(src, status), f"ErrorCode.{name}",
                 ast.get_source_segment(src, detail)]
        parts += [f"{kw.arg}={ast.get_source_segment(src, kw.value)}" for kw in rest]
        edits.append((pos(node.lineno, node.col_offset), pos(node.end_lineno, node.end_col_offset),
                      f"ApiError({', '.join(parts)})"))
    if not edits:
        return False
    for start, end, new in sorted(edits, reverse=True):
        data = data[:start] + new.encode() + data[end:]
    src = data.decode()
    tree = ast.parse(src)
    last_import = max(
        (n.end_lineno for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))), default=0
    )
    lines = src.splitlines(keepends=True)
    lines.insert(last_import, "from app.error_codes import ErrorCode\nfrom app.errors import ApiError\n")
    path.write_text("".join(lines))
    return True


def main(root: str, catalog: str) -> None:
    codes: dict[str, str] = {}
    manual: list[str] = []
    changed = 0
    for path in sorted(Path(root).rglob("*.py")):
        if path.name in SKIP_FILES or SKIP_DIRS & set(path.parts):
            continue
        changed += rewrite(path, codes, manual)
    cat = Path(catalog)
    text = cat.read_text()
    existing = set(re.findall(r'^    (\w+) = "', text, re.M))
    body = "".join(f'    {k} = "{v}"\n' for k, v in sorted(codes.items()) if k not in existing)
    cat.write_text(re.sub(r"(    # BEGIN CODES[^\n]*\n).*?(    # END CODES)",
                          lambda m: m[1] + body + m[2], text, flags=re.S))
    print(f"{changed} fichiers réécrits, {len(codes)} codes ; manuels : {len(manual)}")
    print("\n".join(manual), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
```

Lancer et normaliser :

```bash
cd core
python3 $SCRATCH/codemod_error_codes.py app app/error_codes.py 2> $SCRATCH/codemod-manual.txt
# attendu (mesuré le 2026-12-06 sur 5fdaa877) : ~69 fichiers réécrits, ~270 codes, ~45 manuels
uv run ruff check --fix --select F401,I001 app
uv run ruff format app
uv run python -c "from app.error_codes import ErrorCode; print('\n'.join(sorted(c.value for c in ErrorCode)))" > tests/fixtures/error_codes.txt
git diff --stat | tail -1
```

Contrôles manuels sur le diff (`git diff core/app | less`) : (a) aucun appel `ApiError(` ne garde
`status_code=` ni `detail=` en mot-clé ; (b) les `headers=` sont conservés ; (c) le codemod n'a pas
touché `app/appexport/miniserver/` ; (d) `app/jobs/defer.py` utilise bien `ApiError` (il est
importé par des routes, pas un cycle : `app.errors` est une feuille).

- [ ] **Step 7 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_error_codes.py tests/test_i18n_core.py tests/test_error_format.py tests/test_me_preferences.py tests/test_features_aggregate_routes.py tests/test_p21_api_contracts.py tests/test_geocoding_routes.py tests/test_items_routes.py tests/test_configs_if_match.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/errors.py app/error_codes.py
uv run lint-imports
uv run ruff check . && uv run ruff format --check .
```

Ajouter ` app/error_codes.py` à la ligne `mypy --strict` de `.github/workflows/ci.yml:162`.

Régénérer l'OpenAPI (piège n°1) ; diff **vide** attendu (aucune route ni modèle déclaré ne change) :

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json
git diff --stat openapi.json   # attendu : rien
```

- [ ] **Step 8 : Falsifier** — dans `app/errors.py`, faire renvoyer `code_for_status` toujours
`HTTP_ERROR` : `test_status_fallback_keeps_previous_framework_codes` et
`test_unknown_route_still_answers_not_found` échouent. Restaurer. Puis retirer une ligne de
`tests/fixtures/error_codes.txt` : `test_catalogue_matches_the_published_snapshot` échoue. Restaurer.

- [ ] **Step 9 : Commit**

```bash
git add core/app/error_codes.py core/app/errors.py core/app/main.py core/app/i18n_core.py \
  core/tests/test_i18n_core.py core/tests/test_error_codes.py core/tests/fixtures/error_codes.txt \
  .github/workflows/ci.yml
git add $(git diff --name-only -- core/app)   # fichiers réécrits par le codemod, relus à l'étape 6
git commit -m "feat(core): catalogue énuméré des codes d'erreur, ApiError (CORE-03)

Les ~460 HTTPException à détail littéral deviennent ApiError(status, ErrorCode.X, detail) ;
la valeur de code émise est inchangée. Les f-strings reçoivent un code stable (sans
identifiant interpolé). code_for_status() garde not_found/method_not_allowed pour les
erreurs du framework.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : Codes d'erreur — sites non littéraux, réponses construites à la main, gardes

**Constats :** CORE-03 (clôture : « test qui échoue si une erreur levée n'a pas de code catalogué »).

**Files :**
- Modify : les 45 sites de `$SCRATCH/codemod-manual.txt` (tableau ci-dessous), dans
  `core/app/{collections/geo_limits_routes,collections/routes,compliance/routes,configs/document_validation,configs/routes,configs/service,configs/widget_registry,features/tiles,ingestion/routes,items/service,main,ows/routes,pipelines/config_validation,pipelines/routes,pipelines/service,pipelines/sidecar/app,raster/routes,routing/routes,secrets/routes,webhooks/routes,xlsform/routes}.py`
- Modify : `core/app/main.py` (gestionnaires `AggregateBusy`, `QuotaExceededError`,
  `_unsupported_table_handler`, middlewares `read_only_guard`, `body_limit`, `rate_limit_guard`)
- Modify : `core/app/notifications/routes.py:74-84`, `core/app/features/tiles.py:464-469`
- Modify : `core/app/error_codes.py`, `core/tests/fixtures/error_codes.txt`, `core/tests/test_error_codes.py`

**Interfaces :**
- Consomme : `ApiError`, `problem()`, `ErrorCode` (tâche 7).
- Contrat : plus aucune construction `HTTPException(` dans `core/app/` (hors mini-serveur
  autoporté) ; toute réponse `application/problem+json` passe par `problem()`.

- [ ] **Step 1 : Gardes rouges** — ajouter à `core/tests/test_error_codes.py` :

```python
import ast

APP = CORE / "app"
EXEMPT = {"app/errors.py", "app/appexport/miniserver/main.py"}  # définitions / image séparée


def _modules():
    for path in APP.rglob("*.py"):
        rel = path.relative_to(CORE).as_posix()
        if rel not in EXEMPT:
            yield rel, ast.parse(path.read_text())


def test_no_uncatalogued_http_exception_is_raised():
    offenders = [
        f"{rel}:{node.lineno}"
        for rel, tree in _modules()
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "HTTPException")
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "HTTPException")
        )
    ]
    assert not offenders, f"HTTPException sans code catalogué (utiliser ApiError) : {offenders}"


def test_every_referenced_error_code_exists():
    known = set(ErrorCode.__members__)
    missing = sorted(
        f"{rel}:{node.lineno} ErrorCode.{node.attr}"
        for rel, tree in _modules()
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "ErrorCode"
        and node.attr not in known
    )
    assert not missing, missing


def test_problem_responses_are_built_by_problem_only():
    offenders = []
    for rel, tree in _modules():
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value in (
                "about:blank",
                "application/problem+json",
            ):
                offenders.append(f"{rel}:{node.lineno}")
    assert not offenders, f"réponse RFC 7807 construite à la main (utiliser problem()) : {offenders}"


def test_quota_and_rate_limit_responses_carry_codes():
    from app.main import create_app
    from app.quotas.service import QuotaExceededError

    app = create_app()

    @app.get("/v1/__quota")
    def _quota():
        raise QuotaExceededError("items", 3, 3, "quota atteint")

    body = TestClient(app).get("/v1/__quota").json()
    assert body["type"] == "quota-exceeded"  # consommé par shell/src/api/base.ts:94
    assert body["code"] == "quota_exceeded"
    assert (body["quota"], body["current"], body["limit"]) == ("items", 3, 3)
```

Vérifier la signature réelle de `QuotaExceededError.__init__(quota, current, limit, detail)`
(`core/app/quotas/service.py:251`) avant d'écrire le test.

- [ ] **Step 2 : Constater l'échec** (`tests/test_error_codes.py`) : 45 `HTTPException` listées,
~10 constructions à la main (`main.py`, `notifications/routes.py`, `features/tiles.py`), pas de `code`
sur le quota.

- [ ] **Step 3 : Ajouter les codes du lot** dans la partie générique d'`ErrorCode` (au-dessus de
`# BEGIN CODES`) :

```python
    QUOTA_EXCEEDED = "quota_exceeded"
    TOO_MANY_CONCURRENT_AGGREGATES = "too_many_concurrent_aggregates"
    RATE_LIMITED = "rate_limited"
    READ_ONLY_MODE = "read_only_mode"
    BODY_TOO_LARGE = "body_too_large"
    TOO_MANY_NOTIFICATION_STREAMS = "too_many_notification_streams"
    TILE_AGGREGATION_TIMED_OUT = "tile_aggregation_timed_out"
    IF_MATCH_REQUIRED = "if_match_required"
    INVALID_GEO_LIMIT = "invalid_geo_limit"
    INVALID_FIELD_DOMAINS = "invalid_field_domains"
    INVALID_ATTRIBUTE_RULES = "invalid_attribute_rules"
    UNSUPPORTED_TABLE = "unsupported_table"
    TENANT_COLUMN_MISMATCH = "tenant_column_mismatch"
    REFERENCED_BY_OTHER_ITEMS = "referenced_by_other_items"
    ANONYMIZATION_LOCKOUT = "anonymization_lockout"
    INVALID_CONFIG_DOCUMENT = "invalid_config_document"
    EXTENSION_PERMISSION_DENIED = "extension_permission_denied"
    SLUG_ALREADY_TAKEN = "slug_already_taken"
    INVALID_SLUG = "invalid_slug"
    INVALID_WIDGET_CONFIG = "invalid_widget_config"
    INVALID_TILE_COORDS = "invalid_tile_coords"
    UPLOAD_TOO_LARGE = "upload_too_large"
    INGESTION_PARSE_ERROR = "ingestion_parse_error"
    INGESTION_INVALID_REQUEST = "ingestion_invalid_request"
    OWS_EXCEPTION = "ows_exception"
    EXPERIMENTAL_OP_DISABLED = "experimental_op_disabled"
    INVALID_PIPELINE_NODE = "invalid_pipeline_node"
    PIPELINE_PREVIEW_FAILED = "pipeline_preview_failed"
    INVALID_COLUMN_NAME = "invalid_column_name"
    INVALID_PIPELINE_PARAMS = "invalid_pipeline_params"
    INVALID_RASTER_REQUEST = "invalid_raster_request"
    ZONAL_STATS_BUSY = "zonal_stats_busy"
    ZONAL_STATS_FAILED = "zonal_stats_failed"
    ROUTING_UNAVAILABLE = "routing_unavailable"
    ROUTING_FAILED = "routing_failed"
    SECRET_IN_USE = "secret_in_use"
    INVALID_TRIGGER_CONFIG = "invalid_trigger_config"
    INVALID_XLSFORM = "invalid_xlsform"
```

- [ ] **Step 4 : Réécrire les 45 sites** (le `detail` reste l'expression actuelle ; relire le
contexte : si l'exception porte déjà un code métier stable, le préférer et l'ajouter au catalogue) :

| Site (ligne au 2026-12-06) | Exception capturée / condition | Remplacement |
|---|---|---|
| `collections/geo_limits_routes.py:110` | `geo.InvalidGeoLimit` | `ApiError(422, ErrorCode.INVALID_GEO_LIMIT, str(exc))` |
| `collections/routes.py:886` | `check_domain_config` | `ApiError(422, ErrorCode.INVALID_FIELD_DOMAINS, "; ".join(problems))` |
| `collections/routes.py:895` | `check_rules_config` | `ApiError(422, ErrorCode.INVALID_ATTRIBUTE_RULES, "; ".join(problems))` |
| `collections/routes.py:473`, `:765` ; `main.py:429` (`_unsupported_table_handler`) | `UnsupportedTable` | `ApiError(<statut actuel>, ErrorCode.UNSUPPORTED_TABLE, exc.reason)` |
| `collections/routes.py:477` | `TenantColumnMismatch` | `ApiError(400, ErrorCode.TENANT_COLUMN_MISMATCH, str(exc))` |
| `collections/routes.py:1082`, `configs/routes.py:112` | références existantes | `ApiError(409, ErrorCode.REFERENCED_BY_OTHER_ITEMS, …referencing_message(referencing))` |
| `compliance/routes.py:77` | `AnonymizationLockoutError` | `ApiError(409, ErrorCode.ANONYMIZATION_LOCKOUT, str(exc))` |
| `configs/document_validation.py:201` | `errs` | `ApiError(422, ErrorCode.INVALID_CONFIG_DOCUMENT, "; ".join(errs))` |
| `configs/routes.py:65`, `items/service.py:102` | `If-Match` absent | `ApiError(428, ErrorCode.IF_MATCH_REQUIRED, IF_MATCH_REQUIRED_DETAIL)` |
| `configs/service.py:89` | `ExtensionPermissionError` | `ApiError(400, ErrorCode.EXTENSION_PERMISSION_DENIED, str(err))` |
| `configs/service.py:129`, `items/service.py:155` | `SlugCollisionError` | `ApiError(409, ErrorCode.SLUG_ALREADY_TAKEN, str(err))` |
| `configs/service.py:131`, `items/service.py:157` | `InvalidSlugError` | `ApiError(422, ErrorCode.INVALID_SLUG, str(err))` |
| `configs/widget_registry.py:61` | `errs` | `ApiError(422, ErrorCode.INVALID_WIDGET_CONFIG, "; ".join(errs))` |
| `features/tiles.py:397` | `InvalidTileCoords` | `ApiError(400, ErrorCode.INVALID_TILE_COORDS, str(exc))` |
| `ingestion/routes.py:123` | `ObjectTooLarge` | `ApiError(413, ErrorCode.UPLOAD_TOO_LARGE, str(exc))` |
| `ingestion/routes.py:143,149,157,163,170` | `IngestionParseError` | `ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc))` |
| `ingestion/routes.py:168` | `ValueError` | `ApiError(400, ErrorCode.INGESTION_INVALID_REQUEST, str(exc))` |
| `ows/routes.py:369` | `_OwsError` | `ApiError(e.status, ErrorCode.OWS_EXCEPTION, e.message)` |
| `pipelines/config_validation.py:119` | op expérimentale | `ApiError(422, ErrorCode.EXPERIMENTAL_OP_DISABLED, experimental_refusal(blocked))` |
| `pipelines/config_validation.py:55` | `f'{node.op}: {exc}'` | `ApiError(422, ErrorCode.INVALID_PIPELINE_NODE, f"{node.op}: {exc}")` |
| `pipelines/routes.py:330`, `:392` ; `pipelines/sidecar/app.py:181` | `PipelineRuntimeError`/`SqlSandboxError`/`ValueError` | `ApiError(400, ErrorCode.PIPELINE_PREVIEW_FAILED, str(exc))` |
| `pipelines/routes.py:412` | nom de colonne | `ApiError(400, ErrorCode.INVALID_COLUMN_NAME, str(exc))` |
| `pipelines/service.py:118` | `PipelineParamError` | `ApiError(422, ErrorCode.INVALID_PIPELINE_PARAMS, str(exc))` |
| `raster/routes.py:334` | `ValueError` | `ApiError(422, ErrorCode.INVALID_RASTER_REQUEST, str(exc))` |
| `raster/routes.py:358` | `zonal.ZonalBusy` | `ApiError(503, ErrorCode.ZONAL_STATS_BUSY, str(exc))` (conserver un éventuel `headers=`) |
| `raster/routes.py:360` | `zonal.ZonalError` | `ApiError(422, ErrorCode.ZONAL_STATS_FAILED, str(exc))` |
| `routing/routes.py:111` | `RoutingUnavailable` | `ApiError(503, ErrorCode.ROUTING_UNAVAILABLE, str(exc))` |
| `routing/routes.py:114` | `RoutingError`/`ValueError` | `ApiError(422, ErrorCode.ROUTING_FAILED, str(exc))` |
| `secrets/routes.py:128` | `SecretInUseError` | `ApiError(409, ErrorCode.SECRET_IN_USE, str(exc))` |
| `webhooks/routes.py:353` | `TriggerConfigError`/`EgressBlockedError` | `ApiError(422, ErrorCode.INVALID_TRIGGER_CONFIG, str(exc))` |
| `xlsform/routes.py:62,86,128` | `XlsFormError` / `problems` | `ApiError(422, ErrorCode.INVALID_XLSFORM, …)` |

- [ ] **Step 5 : Réponses construites à la main → `problem()`**

| Site | Remplacement |
|---|---|
| `main.py` gestionnaire `AggregateBusy` | `problem(429, ErrorCode.TOO_MANY_CONCURRENT_AGGREGATES, "too many concurrent aggregates, retry shortly", headers={"Retry-After": "5"})` (code inchangé) |
| `main.py` gestionnaire `QuotaExceededError` | `problem(exc.status_code, ErrorCode.QUOTA_EXCEEDED, str(exc.detail), type_="quota-exceeded", quota=exc.quota, current=exc.current, limit=exc.limit)` |
| `main.py` `read_only_guard` | `problem(403, ErrorCode.READ_ONLY_MODE, "Mode démo : lecture seule, écritures désactivées.")` |
| `main.py` `body_limit` | 411 : `problem(411, ErrorCode.LENGTH_REQUIRED, "Content-Length required")` ; 413 : `problem(413, ErrorCode.BODY_TOO_LARGE, f"{label} too large (max {max_bytes} bytes)")` |
| `main.py` `rate_limit_guard` | `problem(429, ErrorCode.RATE_LIMITED, f"rate limit exceeded for {group}", title="Too Many Requests", headers={"Retry-After": "60"})` |
| `notifications/routes.py:74` | `problem(429, ErrorCode.TOO_MANY_NOTIFICATION_STREAMS, "Trop de flux de notifications ouverts.", title="Too Many Requests", headers={"Retry-After": "10"})` |
| `features/tiles.py:464` | `return problem(503, ErrorCode.TILE_AGGREGATION_TIMED_OUT, "tile aggregation timed out", headers={"Retry-After": "5"})` (le corps gagne `type`/`detail`/`code`, l'en-tête est conservé) |

Puis régénérer l'instantané :
`cd core && uv run python -c "from app.error_codes import ErrorCode; print('\n'.join(sorted(c.value for c in ErrorCode)))" > tests/fixtures/error_codes.txt`.

- [ ] **Step 6 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_error_codes.py tests/test_error_format.py tests/test_read_only_mode.py tests/test_body_limits.py tests/test_ratelimit.py tests/test_notifications_stream.py tests/test_features_tiles.py tests/test_quotas_creation_guard.py tests/test_features_aggregate_routes.py tests/test_ingestion_routes.py tests/test_pipeline_routes.py tests/test_pipeline_config_validation.py tests/test_xlsform_import_postgis.py tests/test_routing.py tests/test_secrets_routes.py tests/test_configs_if_match.py tests/test_collections_routes.py -q --basetemp=$SCRATCH/pt-v03b
uv run mypy --strict app/errors.py app/error_codes.py
uv run ruff check . && uv run ruff format --check .
cd ../shell && npx vitest run src/api/base.test.ts src/api/apiErrorMessage.test.ts
```

(Le dernier vérifie que le shell lit toujours `type: quota-exceeded` ; ajuster le chemin des deux
fichiers de test avec `ls shell/src/api/*.test.ts`.)

- [ ] **Step 7 : Falsifier** — remettre un `raise HTTPException(status_code=422, detail=str(exc))`
dans `routing/routes.py` : `test_no_uncatalogued_http_exception_is_raised` le cite. Écrire
`ErrorCode.N_EXISTE_PAS` dans un site : `test_every_referenced_error_code_exists` le cite. Restaurer.

- [ ] **Step 8 : Commit**

```bash
git add core/app/error_codes.py core/tests/fixtures/error_codes.txt core/tests/test_error_codes.py \
  core/app/main.py core/app/notifications/routes.py core/app/features/tiles.py \
  core/app/collections/geo_limits_routes.py core/app/collections/routes.py core/app/compliance/routes.py \
  core/app/configs/document_validation.py core/app/configs/routes.py core/app/configs/service.py \
  core/app/configs/widget_registry.py core/app/ingestion/routes.py core/app/items/service.py \
  core/app/ows/routes.py core/app/pipelines/config_validation.py core/app/pipelines/routes.py \
  core/app/pipelines/service.py core/app/pipelines/sidecar/app.py core/app/raster/routes.py \
  core/app/routing/routes.py core/app/secrets/routes.py core/app/webhooks/routes.py core/app/xlsform/routes.py
git commit -m "feat(core): toute erreur RFC 7807 porte un code catalogué (CORE-03)

Plus aucune HTTPException brute ni réponse problem+json construite à la main ;
gardes AST dans tests/test_error_codes.py.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : Tests sur PostGIS — fixture `core_db` et lot A (socle, identité, partage)

**Constats :** CORE-05 (lot 1/5).

**Mesure (2026-12-06, `5fdaa877`) :** 280 fichiers de test construisent un moteur SQLite
(`sqlite+pysqlite://…`, 238 fichiers) ou appellent `create_app()` sur la base par défaut ; 17
d'entre eux utilisent déjà aussi `pg_engine`. Découpage en 5 lots (A 67, B 69, C 47, D 43, E 54).

**Files :**
- Modify : `core/tests/conftest.py` (fixtures `_core_schema`, `core_db`)
- Modify (lot A, 67 fichiers) : `tests/audit/test_audit_lot2.py`, `tests/test_admin_bootstrap.py`,
  `tests/test_admin_tools_routes.py`, `tests/test_admin_tools_secret_guard.py`, `tests/test_api_keys.py`,
  `tests/test_arc08_anonymous_reads.py`, `tests/test_audit.py`, `tests/test_auth.py`,
  `tests/test_auth_dependency_roles.py`, `tests/test_auth_export_token.py`, `tests/test_auth_me_capabilities.py`,
  `tests/test_body_limits.py`, `tests/test_claim_group_sync.py`, `tests/test_db.py`, `tests/test_deployability.py`,
  `tests/test_dev_cors.py`, `tests/test_error_format.py`, `tests/test_groups_directory.py`, `tests/test_health.py`,
  `tests/test_health_jobs_backlog.py`, `tests/test_l4_audit.py`, `tests/test_l4_share_expiry.py`,
  `tests/test_l4_tenant_limits.py`, `tests/test_main.py`, `tests/test_me.py`, `tests/test_me_preferences.py`,
  `tests/test_mock_mode_guard.py`, `tests/test_observability_web.py`, `tests/test_openapi_contract.py`,
  `tests/test_p09_write_integrity.py`, `tests/test_p13_read_leaks.py`, `tests/test_p14_sharing_guards.py`,
  `tests/test_p21_api_contracts.py`, `tests/test_p24_scans.py`, `tests/test_patch_slug.py`, `tests/test_ratelimit.py`,
  `tests/test_ratelimit_share_link.py`, `tests/test_ratelimit_shared.py`, `tests/test_read_only_mode.py`,
  `tests/test_repository.py`, `tests/test_request_id.py`, `tests/test_roles_built_in_race.py`,
  `tests/test_roles_guards.py`, `tests/test_roles_migration.py`, `tests/test_roles_repository.py`,
  `tests/test_roles_routes.py`, `tests/test_routes.py`, `tests/test_security_jobs.py`, `tests/test_security_service.py`,
  `tests/test_share_links_repository.py`, `tests/test_share_links_routes.py`, `tests/test_sharing_acceptance.py`,
  `tests/test_sharing_authorization.py`, `tests/test_sharing_decide.py`, `tests/test_sharing_models.py`,
  `tests/test_sharing_roles_batch.py`, `tests/test_sharing_routes.py`, `tests/test_slug_repository.py`,
  `tests/test_sql_ident.py`, `tests/test_tenants.py`, `tests/test_tenants_repository.py`, `tests/test_usage_routes.py`,
  `tests/test_usage_service.py`, `tests/test_users.py`, `tests/test_users_admin_routes.py`,
  `tests/test_users_create_race.py`, `tests/test_users_repository_roles.py` ; plus
  `tests/test_settings.py` et `tests/test_error_codes.py` (appels à `create_app()`).

**Interfaces :**
- Produit : fixture `core_db` (fonction) → `str` (URL de la base de test). Effets : `TRUNCATE` de
  toutes les tables du cœur et de procrastinate **avant** le test ; `DATABASE_URL` posée
  (monkeypatch) ; tout moteur ouvert pendant le test est libéré (`dispose()`) à la fin.
- Produit : fixture de session `_core_schema` → `tuple[Engine, TextClause]` (moteur de session,
  requête `TRUNCATE` précalculée).

- [ ] **Step 1 : Test rouge de la fixture** — ajouter à `core/tests/test_db.py` :

```python
from sqlalchemy import text as _text

from app.db import make_engine, make_session_factory
from app.tenants.repository import get_or_create_default_tenant


def test_core_db_starts_empty_each_time_first(core_db):
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        assert s.execute(_text("SELECT count(*) FROM tenants")).scalar_one() == 0
        get_or_create_default_tenant(s)
        s.commit()


def test_core_db_starts_empty_each_time_second(core_db):
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        assert s.execute(_text("SELECT count(*) FROM tenants")).scalar_one() == 0
```

- [ ] **Step 2 : Constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_db.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : `fixture 'core_db' not found`.

- [ ] **Step 3 : Écrire les fixtures** — `core/tests/conftest.py` :

```python
import weakref

from sqlalchemy import Engine, event

from app.db import Base, core_table_names


@pytest.fixture(scope="session")
def _core_schema(pg_engine_with_procrastinate_schema):
    """CORE-05 : schéma du cœur posé une fois par session (create_all, patron des fixtures pg_*
    existantes ; l'aller-retour des migrations a ses propres tests). Rejouable : create_all ne
    crée que l'absent. Après une migration qui modifie une table existante, recréer la base
    (DROP/CREATE DATABASE gs_v1_core) : create_all n'altère jamais une table (piège SP-42)."""
    engine = pg_engine_with_procrastinate_schema
    core_table_names()  # enregistre tous les modèles sur Base.metadata
    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        procrastinate = conn.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename LIKE 'procrastinate\\_%'"
            )
        ).scalars().all()
    tables = [t.name for t in Base.metadata.sorted_tables] + list(procrastinate)
    truncate = text(
        "TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"
    )
    return engine, truncate


@pytest.fixture()
def core_db(_core_schema, test_db_url, monkeypatch):
    """CORE-05 : base PostGIS vierge pour un test (remplace sqlite+pysqlite:///:memory:)."""
    engine, truncate = _core_schema
    with engine.begin() as conn:
        conn.execute(truncate)
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    opened: weakref.WeakSet[Engine] = weakref.WeakSet()

    def _track(connection):
        opened.add(connection.engine)

    # Chaque create_app()/make_engine() du test ouvre son propre pool : sans dispose(), des
    # centaines de tests épuisent max_connections du conteneur de test.
    event.listen(Engine, "engine_connect", _track)
    try:
        yield test_db_url
    finally:
        event.remove(Engine, "engine_connect", _track)
        for other in list(opened):
            if other is not engine:
                other.dispose()
```

Vérifier contre SQLAlchemy installé (piège n°3) que l'événement `engine_connect` reçoit un seul
argument (`Connection`) en 2.x :
`uv run python -c "from sqlalchemy.events import ConnectionEvents as C; import inspect; print(inspect.signature(C.engine_connect))"`.
Mettre à jour la docstring de module du conftest (« Les fixtures SQLite restent locales… » devient
« les tests du cœur tournent sur PostGIS via `core_db` »).

- [ ] **Step 4 : Vert de la fixture** (même commande qu'à l'étape 2) : les deux tests passent dans
l'ordre et dans l'ordre inverse (`-p no:randomly` n'est pas installé : lancer
`pytest tests/test_db.py::test_core_db_starts_empty_each_time_second tests/test_db.py::test_core_db_starts_empty_each_time_first`).

- [ ] **Step 5 : Falsifier** — commenter `conn.execute(truncate)` : le second test échoue
(`1 != 0`). Restaurer.

- [ ] **Step 6 : Basculer le lot A** — recette (identique pour chaque lot) :

1. Fixture ou test qui fait `make_engine("sqlite+pysqlite:///:memory:")` : ajouter le paramètre
   `core_db` et écrire `make_engine(core_db)`. `init_db(engine)` peut rester (il n'enregistre plus
   que les modèles ; le schéma vient de `_core_schema`).
2. URL SQLite sur fichier (`sqlite+pysqlite:///{tmp_path}/x.db`, deux moteurs partageant une base) :
   `core_db` (les deux moteurs voient naturellement la même base).
3. Fixture qui appelle `create_app()` sans poser `DATABASE_URL` : ajouter le paramètre `core_db`.
4. Test d'un comportement **propre à SQLite** (verrou de curseur, `retry_on_sqlite_row_corruption`,
   `StaticPool`, chemin Python de repli d'une requête Postgres) : le supprimer, en le citant dans le
   message de commit. Dans ce lot : les tests de verrou/`StaticPool`/`retry_on_sqlite_row_corruption`
   de `tests/test_db.py` ; `tests/test_roles_built_in_race.py` et `tests/test_users_create_race.py`
   gardent leur assertion de course (le `SAVEPOINT` + `IntegrityError` est réel sous Postgres) et
   perdent seulement ce qui vise le curseur partagé.
5. Écarts de typage révélés par Postgres (ordre sans `ORDER BY`, comparaison de chaînes
   sensible à la casse, datetimes naïfs/aware, chaîne dans une colonne entière) : rendre l'assertion
   indépendante de l'ordre, ou — si c'est un vrai défaut de production — le corriger dans `app/`
   avec un test dédié, et le consigner.
6. Deux bases mémoire distinctes dans un même test (isolation par base) : distinguer par
   `tenant_id`.

- [ ] **Step 7 : Lancer le lot**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/audit/test_audit_lot2.py tests/test_admin_bootstrap.py tests/test_admin_tools_routes.py tests/test_admin_tools_secret_guard.py tests/test_api_keys.py tests/test_arc08_anonymous_reads.py tests/test_audit.py tests/test_auth.py tests/test_auth_dependency_roles.py tests/test_auth_export_token.py tests/test_auth_me_capabilities.py tests/test_body_limits.py tests/test_claim_group_sync.py tests/test_db.py tests/test_deployability.py tests/test_dev_cors.py tests/test_error_format.py tests/test_groups_directory.py tests/test_health.py tests/test_health_jobs_backlog.py tests/test_l4_audit.py tests/test_l4_share_expiry.py tests/test_l4_tenant_limits.py tests/test_main.py tests/test_me.py tests/test_me_preferences.py tests/test_mock_mode_guard.py tests/test_observability_web.py tests/test_openapi_contract.py tests/test_p09_write_integrity.py tests/test_p13_read_leaks.py tests/test_p14_sharing_guards.py tests/test_p21_api_contracts.py tests/test_p24_scans.py tests/test_patch_slug.py tests/test_ratelimit.py tests/test_ratelimit_share_link.py tests/test_ratelimit_shared.py tests/test_read_only_mode.py tests/test_repository.py tests/test_request_id.py tests/test_roles_built_in_race.py tests/test_roles_guards.py tests/test_roles_migration.py tests/test_roles_repository.py tests/test_roles_routes.py tests/test_routes.py tests/test_security_jobs.py tests/test_security_service.py tests/test_share_links_repository.py tests/test_share_links_routes.py tests/test_sharing_acceptance.py tests/test_sharing_authorization.py tests/test_sharing_decide.py tests/test_sharing_models.py tests/test_sharing_roles_batch.py tests/test_sharing_routes.py tests/test_slug_repository.py tests/test_sql_ident.py tests/test_tenants.py tests/test_tenants_repository.py tests/test_usage_routes.py tests/test_usage_service.py tests/test_users.py tests/test_users_admin_routes.py tests/test_users_create_race.py tests/test_users_repository_roles.py tests/test_settings.py tests/test_error_codes.py -q --basetemp=$SCRATCH/pt-v03b
grep -l "sqlite+pysqlite\|sqlite://" tests/audit/test_audit_lot2.py tests/test_admin_*.py tests/test_api_keys.py tests/test_auth*.py tests/test_db.py tests/test_l4_*.py tests/test_p*.py tests/test_ratelimit*.py tests/test_roles_*.py tests/test_security_*.py tests/test_shar*.py tests/test_tenants*.py tests/test_users*.py tests/test_usage_*.py || echo "lot A sans SQLite"
```

Attendu : vert ; le `grep` affiche « lot A sans SQLite ». Collisions avec une session concurrente
sur `gs_v1_core` (`UniqueViolation`, `DuplicateTable`) : rejouer seul avant de s'imputer une
régression (piège SP-49).

- [ ] **Step 8 : Commit**

```bash
git add core/tests/conftest.py core/tests/test_db.py core/tests/test_settings.py core/tests/test_error_codes.py
git add $(git diff --name-only -- core/tests)   # fichiers du lot A, relus un par un
git commit -m "test(core): fixture core_db et bascule du lot A sur PostGIS (CORE-05)

Supprimés car propres à SQLite : <liste des tests retirés et pourquoi>.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Remplacer `<liste des tests retirés et pourquoi>` par la liste réelle avant de committer (une
ligne par test supprimé).

---

### Task 10 : Tests sur PostGIS — lot B (catalogue, items, collections, entités, standards)

**Constats :** CORE-05 (lot 2/5).

**Files (Modify, 69) :** `tests/test_arc1_review_fixes_postgis.py`, `tests/test_catalog_routes.py`,
`tests/test_collections_authorization.py`, `tests/test_collections_candidates_integration.py`,
`tests/test_collections_empty_route.py`, `tests/test_collections_guest_access_routes.py`,
`tests/test_collections_models.py`, `tests/test_collections_no_nplus1.py`, `tests/test_collections_repository.py`,
`tests/test_collections_routes.py`, `tests/test_collections_sharing_routes.py`, `tests/test_column_masking_owner.py`,
`tests/test_config_read_warnings.py`, `tests/test_configs_delete_reverse_references.py`,
`tests/test_configs_extension_permissions.py`, `tests/test_configs_guest_access.py`,
`tests/test_configs_guest_access_routes.py`, `tests/test_configs_if_match.py`, `tests/test_configs_models.py`,
`tests/test_configs_privilege_guard.py`, `tests/test_configs_rollback_validation.py`, `tests/test_create_bookmark.py`,
`tests/test_create_dataset.py`, `tests/test_create_dataset_arcgis.py`, `tests/test_create_site.py`,
`tests/test_dataset_source_pipeline_validation.py`, `tests/test_dcat_integration.py`, `tests/test_dcat_routes.py`,
`tests/test_feature_health_rest_surface.py`, `tests/test_features_aggregate_routes.py`, `tests/test_features_cql2.py`,
`tests/test_features_export_routes.py`, `tests/test_features_guest_access_routes.py`,
`tests/test_features_idempotency.py`, `tests/test_features_if_match.py`, `tests/test_features_integration.py`,
`tests/test_features_masked_for_user.py`, `tests/test_features_routes_read.py`, `tests/test_features_routes_write.py`,
`tests/test_features_sensitive_fields_integration.py`, `tests/test_features_sortby_datetime_crs.py`,
`tests/test_features_tiles.py`, `tests/test_features_tiles_cache.py`, `tests/test_features_tiles_guest_access_postgis.py`,
`tests/test_features_tiles_postgis.py`, `tests/test_geo_limits_api_postgis.py`, `tests/test_geo_limits_core.py`,
`tests/test_history_postgis.py`, `tests/test_items_models.py`, `tests/test_items_no_nplus1.py`,
`tests/test_items_permissions.py`, `tests/test_items_repository.py`, `tests/test_items_routes.py`,
`tests/test_map_config_timefield_attachmentfield.py`, `tests/test_ogc_discovery.py`, `tests/test_ows_wfs.py`,
`tests/test_public_items_list.py`, `tests/test_public_routes.py`, `tests/test_public_seo.py`, `tests/test_public_sites.py`,
`tests/test_public_submit_postgis.py`, `tests/test_records_routes.py`, `tests/test_relations_postgis.py`,
`tests/test_stac_integration.py`, `tests/test_stac_routes.py`, `tests/test_stac_search.py`,
`tests/test_stac_sensitivity_integration.py`, `tests/test_styles.py`, `tests/test_widget_registry.py`.

**Interfaces :** Consomme `core_db` (tâche 9). Fichiers déjà sur `pg_engine` + `create_app()` :
ajouter `core_db` à la fixture qui appelle `create_app()` (elle pose `DATABASE_URL`), sans toucher
à leur `TRUNCATE` ciblé existant.

- [ ] **Step 1 : Rouge** — `grep -c "sqlite+pysqlite\|sqlite://" <les 69 fichiers>` : noter le total
non nul (état de départ, consigné dans le commit).

- [ ] **Step 2 : Appliquer la recette** (rappel : `make_engine("sqlite+pysqlite:///:memory:")` →
paramètre `core_db` + `make_engine(core_db)` ; SQLite sur fichier → `core_db` ; `create_app()` sans
`DATABASE_URL` → paramètre `core_db` ; test d'un comportement propre à SQLite → supprimé et cité ;
écart de typage → assertion indépendante de l'ordre ou correctif de production testé ; isolation
par base → par `tenant_id`). Points connus de ce lot : `tests/test_items_repository.py` et
`tests/test_collections_repository.py` exercent la recherche ; sous Postgres elle passe par
`hybrid_search_ids` (fournisseur d'embedding `fake`) au lieu du filtre `ILIKE` de repli : adapter
les attentes au classement RRF (vérifier l'ensemble des résultats, pas l'ordre) ; le filtre de
mot-clé (`tag`) passe en `jsonb @>`.

- [ ] **Step 3 : Lancer le lot**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_arc1_review_fixes_postgis.py tests/test_catalog_routes.py tests/test_collections_authorization.py tests/test_collections_candidates_integration.py tests/test_collections_empty_route.py tests/test_collections_guest_access_routes.py tests/test_collections_models.py tests/test_collections_no_nplus1.py tests/test_collections_repository.py tests/test_collections_routes.py tests/test_collections_sharing_routes.py tests/test_column_masking_owner.py tests/test_config_read_warnings.py tests/test_configs_delete_reverse_references.py tests/test_configs_extension_permissions.py tests/test_configs_guest_access.py tests/test_configs_guest_access_routes.py tests/test_configs_if_match.py tests/test_configs_models.py tests/test_configs_privilege_guard.py tests/test_configs_rollback_validation.py tests/test_create_bookmark.py tests/test_create_dataset.py tests/test_create_dataset_arcgis.py tests/test_create_site.py tests/test_dataset_source_pipeline_validation.py tests/test_dcat_integration.py tests/test_dcat_routes.py tests/test_feature_health_rest_surface.py tests/test_features_aggregate_routes.py tests/test_features_cql2.py tests/test_features_export_routes.py tests/test_features_guest_access_routes.py tests/test_features_idempotency.py tests/test_features_if_match.py tests/test_features_integration.py tests/test_features_masked_for_user.py tests/test_features_routes_read.py tests/test_features_routes_write.py tests/test_features_sensitive_fields_integration.py tests/test_features_sortby_datetime_crs.py tests/test_features_tiles.py tests/test_features_tiles_cache.py tests/test_features_tiles_guest_access_postgis.py tests/test_features_tiles_postgis.py tests/test_geo_limits_api_postgis.py tests/test_geo_limits_core.py tests/test_history_postgis.py tests/test_items_models.py tests/test_items_no_nplus1.py tests/test_items_permissions.py tests/test_items_repository.py tests/test_items_routes.py tests/test_map_config_timefield_attachmentfield.py tests/test_ogc_discovery.py tests/test_ows_wfs.py tests/test_public_items_list.py tests/test_public_routes.py tests/test_public_seo.py tests/test_public_sites.py tests/test_public_submit_postgis.py tests/test_records_routes.py tests/test_relations_postgis.py tests/test_stac_integration.py tests/test_stac_routes.py tests/test_stac_search.py tests/test_stac_sensitivity_integration.py tests/test_styles.py tests/test_widget_registry.py -q --basetemp=$SCRATCH/pt-v03b
grep -l "sqlite+pysqlite\|sqlite://" tests/test_arc1_*.py tests/test_catalog_routes.py tests/test_collections_*.py tests/test_column_masking_owner.py tests/test_config*.py tests/test_create_*.py tests/test_dataset_*.py tests/test_dcat_*.py tests/test_feature*.py tests/test_geo_limits_*.py tests/test_history_postgis.py tests/test_items_*.py tests/test_map_config_*.py tests/test_ogc_discovery.py tests/test_ows_wfs.py tests/test_public_*.py tests/test_records_routes.py tests/test_relations_postgis.py tests/test_stac_*.py tests/test_styles.py tests/test_widget_registry.py || echo "lot B sans SQLite"
```

- [ ] **Step 4 : Falsifier** — dans un fichier basculé (ex. `tests/test_items_repository.py`),
retirer `core_db` de la fixture : le test échoue (`DATABASE_URL` absente ou table vide inattendue).
Restaurer.

- [ ] **Step 5 : Commit**

```bash
git add $(git diff --name-only -- core/tests)   # fichiers du lot B (+ correctifs app/ testés s'il y en a)
git commit -m "test(core): lot B (catalogue, collections, entités, standards) sur PostGIS (CORE-05)

État de départ : <N> occurrences SQLite ; supprimés car propres à SQLite : <liste>.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(Renseigner `<N>` et `<liste>` avant de committer ; ajouter nommément tout fichier `core/app/`
corrigé.)

---

### Task 11 : Tests sur PostGIS — lot C (pipelines, analytique, MCP, copilote)

**Constats :** CORE-05 (lot 3/5).

**Files (Modify, 47) :** `tests/test_analysis.py`, `tests/test_analytics_sql_routes.py`,
`tests/test_copilot_enabled_flag.py`, `tests/test_copilot_governance.py`, `tests/test_copilot_mcp_loopback.py`,
`tests/test_copilot_query_generation_integration.py`, `tests/test_copilot_routes.py`, `tests/test_etl_enabled_flag.py`,
`tests/test_lineage.py`, `tests/test_mcp_configs_bbox.py`, `tests/test_mcp_form_app.py`, `tests/test_mcp_read_only_mode.py`,
`tests/test_mcp_routes.py`, `tests/test_mcp_schema.py`, `tests/test_mcp_tools_alert.py`, `tests/test_mcp_tools_attachments.py`,
`tests/test_mcp_tools_configs.py`, `tests/test_mcp_tools_create.py`, `tests/test_mcp_tools_extension_permissions.py`,
`tests/test_mcp_tools_items.py`, `tests/test_mcp_tools_lineage.py`, `tests/test_mcp_tools_pipeline.py`,
`tests/test_mcp_tools_query_features.py`, `tests/test_mcp_tools_report.py`, `tests/test_mcp_tools_sharing.py`,
`tests/test_pipeline_config_validation.py`, `tests/test_pipeline_connector_runtime.py`, `tests/test_pipeline_defer_failure.py`,
`tests/test_pipeline_http_call_runtime.py`, `tests/test_pipeline_node_validation.py`, `tests/test_pipeline_ops_cloudfiles.py`,
`tests/test_pipeline_ops_dbio.py`, `tests/test_pipeline_ops_messaging.py`, `tests/test_pipeline_ops_raster2.py`,
`tests/test_pipeline_ops_routing.py`, `tests/test_pipeline_ops_secretkinds.py`, `tests/test_pipeline_params.py`,
`tests/test_pipeline_reader_collection_scope.py`, `tests/test_pipeline_repository.py`, `tests/test_pipeline_routes.py`,
`tests/test_pipeline_run_tracker.py`, `tests/test_pipeline_runtime.py`, `tests/test_pipeline_schedule_l5.py`,
`tests/test_pipeline_sweep.py`, `tests/test_pipeline_webhook_tokens.py`, `tests/test_quality_batch_pg.py`,
`tests/test_saved_queries_routes.py`.

**Interfaces :** Consomme `core_db`. `tests/test_mcp_tools_create.py` exporte des fixtures
(`app_client`, `call_tool`) importées par d'autres fichiers (ex. `tests/test_geocoding_batch.py`) :
basculer la fixture source suffit, les importateurs suivent.

- [ ] **Step 1 : Rouge** — `grep -c "sqlite+pysqlite\|sqlite://"` sur les 47 fichiers, total noté.

- [ ] **Step 2 : Appliquer la recette** (rappel : `make_engine(sqlite…)` → `core_db` +
`make_engine(core_db)` ; SQLite fichier → `core_db` ; `create_app()` → `core_db` ; comportement
propre à SQLite → supprimé et cité ; écart de typage → assertion robuste ou correctif testé ;
isolation par base → par `tenant_id`). Points connus : `pipelines/repository.py:97` pose un verrou
consultatif sous Postgres (`ponytail: SQLite (tests) sans verrou`) : les tests de création de run
concurrents deviennent réellement concurrents ; `tests/test_pipeline_defer_failure.py` et
`tests/test_pipeline_sweep.py` voient désormais une vraie table `procrastinate_jobs` (le `defer`
réussit là où il échouait silencieusement) : adapter l'attente au statut réellement produit.

- [ ] **Step 3 : Lancer le lot**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_analysis.py tests/test_analytics_sql_routes.py tests/test_copilot_enabled_flag.py tests/test_copilot_governance.py tests/test_copilot_mcp_loopback.py tests/test_copilot_query_generation_integration.py tests/test_copilot_routes.py tests/test_etl_enabled_flag.py tests/test_lineage.py tests/test_mcp_configs_bbox.py tests/test_mcp_form_app.py tests/test_mcp_read_only_mode.py tests/test_mcp_routes.py tests/test_mcp_schema.py tests/test_mcp_tools_alert.py tests/test_mcp_tools_attachments.py tests/test_mcp_tools_configs.py tests/test_mcp_tools_create.py tests/test_mcp_tools_extension_permissions.py tests/test_mcp_tools_items.py tests/test_mcp_tools_lineage.py tests/test_mcp_tools_pipeline.py tests/test_mcp_tools_query_features.py tests/test_mcp_tools_report.py tests/test_mcp_tools_sharing.py tests/test_pipeline_config_validation.py tests/test_pipeline_connector_runtime.py tests/test_pipeline_defer_failure.py tests/test_pipeline_http_call_runtime.py tests/test_pipeline_node_validation.py tests/test_pipeline_ops_cloudfiles.py tests/test_pipeline_ops_dbio.py tests/test_pipeline_ops_messaging.py tests/test_pipeline_ops_raster2.py tests/test_pipeline_ops_routing.py tests/test_pipeline_ops_secretkinds.py tests/test_pipeline_params.py tests/test_pipeline_reader_collection_scope.py tests/test_pipeline_repository.py tests/test_pipeline_routes.py tests/test_pipeline_run_tracker.py tests/test_pipeline_runtime.py tests/test_pipeline_schedule_l5.py tests/test_pipeline_sweep.py tests/test_pipeline_webhook_tokens.py tests/test_quality_batch_pg.py tests/test_saved_queries_routes.py tests/test_geocoding_batch.py -q --basetemp=$SCRATCH/pt-v03b
grep -l "sqlite+pysqlite\|sqlite://" tests/test_analysis.py tests/test_analytics_sql_routes.py tests/test_copilot_*.py tests/test_etl_enabled_flag.py tests/test_lineage.py tests/test_mcp_*.py tests/test_pipeline_*.py tests/test_quality_batch_pg.py tests/test_saved_queries_routes.py || echo "lot C sans SQLite"
```

- [ ] **Step 4 : Falsifier** — retirer `core_db` de la fixture source de
`tests/test_mcp_tools_create.py` : ce fichier et `tests/test_geocoding_batch.py` échouent. Restaurer.

- [ ] **Step 5 : Commit**

```bash
git add $(git diff --name-only -- core/tests)
git commit -m "test(core): lot C (pipelines, analytique, MCP, copilote) sur PostGIS (CORE-05)

État de départ : <N> occurrences SQLite ; supprimés car propres à SQLite : <liste>.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : Tests sur PostGIS — lot D (jobs, ingestion, exports, raster, 3D, rapports)

**Constats :** CORE-05 (lot 4/5).

**Files (Modify, 43) :** `tests/test_appexport_cors.py`, `tests/test_appexport_datasets.py`,
`tests/test_appexport_guard.py`, `tests/test_appexport_jobs.py`, `tests/test_appexport_repository.py`,
`tests/test_appexport_routes.py`, `tests/test_dataexport_jobs.py`, `tests/test_dataexport_jobs_pg.py`,
`tests/test_export_enabled_flag.py`, `tests/test_export_jobs.py`, `tests/test_export_repository.py`,
`tests/test_export_routes.py`, `tests/test_ingestion_repository.py`, `tests/test_ingestion_routes.py`,
`tests/test_ingestion_sweep.py`, `tests/test_job_claim_twins.py`, `tests/test_jobs_api_defer_real.py`,
`tests/test_jobs_common.py`, `tests/test_jobs_engine_reuse.py`, `tests/test_raster_jobs.py`, `tests/test_raster_reader.py`,
`tests/test_raster_routes.py`, `tests/test_reclaim_pending_jobs.py`, `tests/test_report_jobs.py`, `tests/test_report_models.py`,
`tests/test_report_repository.py`, `tests/test_report_retry.py`, `tests/test_report_routes.py`, `tests/test_report_sweep.py`,
`tests/test_report_validation.py`, `tests/test_terrain3d_config_validation.py`, `tests/test_terrain3d_enabled_flag.py`,
`tests/test_terrain3d_jobs.py`, `tests/test_terrain3d_repository.py`, `tests/test_terrain3d_routes.py`,
`tests/test_terrain3d_schema.py`, `tests/test_terrain3d_tile_proxy.py`, `tests/test_tileset3d_config_validation.py`,
`tests/test_tileset3d_enabled_flag.py`, `tests/test_tileset3d_jobs.py`, `tests/test_tileset3d_repository.py`,
`tests/test_tileset3d_routes.py`, `tests/test_tileset3d_schema.py`.

**Interfaces :** Consomme `core_db`. `tests/test_jobs_engine_reuse.py` vérifie le cache d'engine par
URL de `app/jobs/engine.py` : la branche « SQLite mémoire exclu du cache » disparaît en tâche 14 ;
ici, basculer le test sur `core_db` et garder l'assertion « un seul engine par URL ».

- [ ] **Step 1 : Rouge** — `grep -c "sqlite+pysqlite\|sqlite://"` sur les 43 fichiers, total noté.

- [ ] **Step 2 : Appliquer la recette** (rappel : `make_engine(sqlite…)` → `core_db` +
`make_engine(core_db)` ; SQLite fichier → `core_db` ; `create_app()` → `core_db` ; comportement
propre à SQLite → supprimé et cité ; écart de typage → assertion robuste ou correctif testé ;
isolation par base → par `tenant_id`). Point connu : les tâches de worker lisent `DATABASE_URL`
via `app.jobs.engine.session_factory()` ; avec `core_db` elles voient la même base que le test
(c'était le rôle des URL SQLite sur fichier `{tmp_path}/x.db`).

- [ ] **Step 3 : Lancer le lot**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_appexport_cors.py tests/test_appexport_datasets.py tests/test_appexport_guard.py tests/test_appexport_jobs.py tests/test_appexport_repository.py tests/test_appexport_routes.py tests/test_dataexport_jobs.py tests/test_dataexport_jobs_pg.py tests/test_export_enabled_flag.py tests/test_export_jobs.py tests/test_export_repository.py tests/test_export_routes.py tests/test_ingestion_repository.py tests/test_ingestion_routes.py tests/test_ingestion_sweep.py tests/test_job_claim_twins.py tests/test_jobs_api_defer_real.py tests/test_jobs_common.py tests/test_jobs_engine_reuse.py tests/test_raster_jobs.py tests/test_raster_reader.py tests/test_raster_routes.py tests/test_reclaim_pending_jobs.py tests/test_report_jobs.py tests/test_report_models.py tests/test_report_repository.py tests/test_report_retry.py tests/test_report_routes.py tests/test_report_sweep.py tests/test_report_validation.py tests/test_terrain3d_config_validation.py tests/test_terrain3d_enabled_flag.py tests/test_terrain3d_jobs.py tests/test_terrain3d_repository.py tests/test_terrain3d_routes.py tests/test_terrain3d_schema.py tests/test_terrain3d_tile_proxy.py tests/test_tileset3d_config_validation.py tests/test_tileset3d_enabled_flag.py tests/test_tileset3d_jobs.py tests/test_tileset3d_repository.py tests/test_tileset3d_routes.py tests/test_tileset3d_schema.py -q --basetemp=$SCRATCH/pt-v03b
grep -l "sqlite+pysqlite\|sqlite://" tests/test_appexport_*.py tests/test_dataexport_*.py tests/test_export_*.py tests/test_ingestion_*.py tests/test_job*.py tests/test_raster_*.py tests/test_reclaim_pending_jobs.py tests/test_report_*.py tests/test_terrain3d_*.py tests/test_tileset3d_*.py || echo "lot D sans SQLite"
```

- [ ] **Step 4 : Falsifier** — retirer `core_db` d'une fixture de `tests/test_report_jobs.py` : le
fichier échoue. Restaurer.

- [ ] **Step 5 : Commit**

```bash
git add $(git diff --name-only -- core/tests)
git commit -m "test(core): lot D (jobs, ingestion, exports, raster, 3D) sur PostGIS (CORE-05)

État de départ : <N> occurrences SQLite ; supprimés car propres à SQLite : <liste>.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : Tests sur PostGIS — lot E (alertes, moissonnage, pièces jointes, conformité, quotas…)

**Constats :** CORE-05 (lot 5/5).

**Files (Modify, 54) :** `tests/test_alert_models.py`, `tests/test_alert_notify.py`,
`tests/test_alert_repository.py`, `tests/test_alert_routes.py`, `tests/test_alert_sweep.py`, `tests/test_alert_validation.py`,
`tests/test_attachments_guest_access_routes.py`, `tests/test_attachments_idempotency.py`,
`tests/test_attachments_migration.py`, `tests/test_attachments_read_routes.py`, `tests/test_attachments_repository.py`,
`tests/test_attachments_upload_routes.py`, `tests/test_basemaps_routes.py`, `tests/test_collect_client_ops.py`,
`tests/test_compliance_jobs.py`, `tests/test_compliance_models.py`, `tests/test_compliance_orphans.py`,
`tests/test_compliance_purge_routes.py`, `tests/test_compliance_routes.py`, `tests/test_compliance_service.py`,
`tests/test_extensions_models.py`, `tests/test_extensions_repository.py`, `tests/test_extensions_routes.py`,
`tests/test_geocode_jobs.py`, `tests/test_geocoding_routes.py`, `tests/test_harvest_dataset_arcgis_export_routes.py`,
`tests/test_harvest_dataset_arcgis_routes.py`, `tests/test_harvest_feature_layers_endpoint.py`,
`tests/test_harvest_layers_endpoint.py`, `tests/test_harvest_layers_no_nplus1.py`, `tests/test_harvest_models.py`,
`tests/test_harvest_repository.py`, `tests/test_harvest_routes.py`, `tests/test_harvest_service.py`,
`tests/test_mapicons_routes.py`, `tests/test_notifications_migration.py`, `tests/test_notifications_repository.py`,
`tests/test_notifications_routes.py`, `tests/test_notifications_stream.py`, `tests/test_quotas_creation_guard.py`,
`tests/test_quotas_routes.py`, `tests/test_quotas_service.py`, `tests/test_quotas_single_point.py`,
`tests/test_quotas_upload_guard.py`, `tests/test_rotate_secrets_master_key_script.py`, `tests/test_routing.py`,
`tests/test_secrets_models.py`, `tests/test_secrets_repository.py`, `tests/test_secrets_rotation.py`,
`tests/test_secrets_routes.py`, `tests/test_webhooks_delivery_claim.py`, `tests/test_webhooks_outbox.py`,
`tests/test_webhooks_routes.py`, `tests/test_xlsform_import_postgis.py`.

**Interfaces :** Consomme `core_db`. `tests/test_geocoding_routes.py` exporte `app_and_client`,
réutilisée par `tests/test_geocoding_batch.py` (tâche 17).

- [ ] **Step 1 : Rouge** — `grep -c "sqlite+pysqlite\|sqlite://"` sur les 54 fichiers, total noté.

- [ ] **Step 2 : Appliquer la recette** (rappel : `make_engine(sqlite…)` → `core_db` +
`make_engine(core_db)` ; SQLite fichier → `core_db` ; `create_app()` → `core_db` ; comportement
propre à SQLite → supprimé et cité ; écart de typage → assertion robuste ou correctif testé ;
isolation par base → par `tenant_id`). Points connus : `geocoding/jobs.py:103` a un chemin
« SQLite relit puis réécrit » : `tests/test_geocode_jobs.py` passe désormais par l'`UPDATE … jsonb ||`
Postgres ; `quotas/service.py:269` pose un verrou consultatif sous Postgres ;
`tests/test_rotate_secrets_master_key_script.py` lance un script en sous-processus : lui passer
`DATABASE_URL` depuis l'environnement du test (posé par `core_db`).

- [ ] **Step 3 : Lancer le lot**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_alert_models.py tests/test_alert_notify.py tests/test_alert_repository.py tests/test_alert_routes.py tests/test_alert_sweep.py tests/test_alert_validation.py tests/test_attachments_guest_access_routes.py tests/test_attachments_idempotency.py tests/test_attachments_migration.py tests/test_attachments_read_routes.py tests/test_attachments_repository.py tests/test_attachments_upload_routes.py tests/test_basemaps_routes.py tests/test_collect_client_ops.py tests/test_compliance_jobs.py tests/test_compliance_models.py tests/test_compliance_orphans.py tests/test_compliance_purge_routes.py tests/test_compliance_routes.py tests/test_compliance_service.py tests/test_extensions_models.py tests/test_extensions_repository.py tests/test_extensions_routes.py tests/test_geocode_jobs.py tests/test_geocoding_routes.py tests/test_harvest_dataset_arcgis_export_routes.py tests/test_harvest_dataset_arcgis_routes.py tests/test_harvest_feature_layers_endpoint.py tests/test_harvest_layers_endpoint.py tests/test_harvest_layers_no_nplus1.py tests/test_harvest_models.py tests/test_harvest_repository.py tests/test_harvest_routes.py tests/test_harvest_service.py tests/test_mapicons_routes.py tests/test_notifications_migration.py tests/test_notifications_repository.py tests/test_notifications_routes.py tests/test_notifications_stream.py tests/test_quotas_creation_guard.py tests/test_quotas_routes.py tests/test_quotas_service.py tests/test_quotas_single_point.py tests/test_quotas_upload_guard.py tests/test_rotate_secrets_master_key_script.py tests/test_routing.py tests/test_secrets_models.py tests/test_secrets_repository.py tests/test_secrets_rotation.py tests/test_secrets_routes.py tests/test_webhooks_delivery_claim.py tests/test_webhooks_outbox.py tests/test_webhooks_routes.py tests/test_xlsform_import_postgis.py tests/test_geocoding_batch.py -q --basetemp=$SCRATCH/pt-v03b
grep -l "sqlite+pysqlite\|sqlite://" tests/test_alert_*.py tests/test_attachments_*.py tests/test_basemaps_routes.py tests/test_collect_client_ops.py tests/test_compliance_*.py tests/test_extensions_*.py tests/test_geocod*.py tests/test_harvest_*.py tests/test_mapicons_routes.py tests/test_notifications_*.py tests/test_quotas_*.py tests/test_rotate_secrets_master_key_script.py tests/test_routing.py tests/test_secrets_*.py tests/test_webhooks_*.py tests/test_xlsform_import_postgis.py || echo "lot E sans SQLite"
cd core && grep -rln "sqlite+pysqlite\|sqlite://" tests || echo "plus aucun moteur SQLite dans tests/"
```

Si la dernière commande liste encore des fichiers (non mesurés au 2026-12-06, ajoutés depuis ou
oubliés par la mesure), leur appliquer la recette dans cette tâche et les nommer dans le commit.

- [ ] **Step 4 : Falsifier** — retirer `core_db` de la fixture `app_and_client` de
`tests/test_geocoding_routes.py` : ce fichier et `tests/test_geocoding_batch.py` échouent. Restaurer.

- [ ] **Step 5 : Commit**

```bash
git add $(git diff --name-only -- core/tests)
git commit -m "test(core): lot E (alertes, moissonnage, conformité, quotas…) sur PostGIS (CORE-05)

État de départ : <N> occurrences SQLite ; supprimés car propres à SQLite : <liste>.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : Retrait de SQLite du code de production ; `jobs.common` au contrat de couches

**Constats :** CORE-04 (reliquats : repli de `jobs/engine.py`), CORE-05 (clôture), CORE-11
(reliquat L12 : `app.jobs.common` hors contrat).

**Files :**
- Modify : `core/app/db.py:15-120,175-205` (branche `StaticPool`, verrou de curseur, `PRAGMA`,
  `create_all` SQLite, `retry_on_sqlite_row_corruption`)
- Modify : `core/app/tenants/repository.py:6,13-15,40-42`, `core/app/roles/repository.py:9,16-20`,
  `core/app/users/repository.py:10,39-43,88-92,116-117`
- Modify (19 branches `dialect.name`) : `core/app/collections/publication.py:24,35,51`,
  `core/app/quotas/service.py:269`, `core/app/collections/ddl.py:104,168`,
  `core/app/collections/routes.py:240,275`, `core/app/items/repository.py:486,693-…`,
  `core/app/features/routes.py:504`, `core/app/geocoding/jobs.py:103-…`, `core/app/audit/chain.py:26-61`,
  `core/app/pipelines/repository.py:96-100`, `core/app/stac/extent.py:54-…`,
  `core/app/collections/repository.py:160`
- Modify : `core/app/pipelines/models.py:35`, `core/app/public_submit/models.py:64` (`sqlite_where`)
- Modify : `core/app/jobs/engine.py:17-38`, `core/app/jobs/__init__.py:42-50,112-118`, `core/app/jobs/common.py:41-46`
- Modify : `core/pyproject.toml` (contrat `layered architecture` : `"app.jobs.common"` entre
  `"app.ingestion"` et `"app.notifications"` ; commentaire l. 446-448)
- Modify : `core/tests/conftest.py` (supprimer tout `DATABASE_URL` SQLite par défaut posé par v0.2.1, s'il existe)
- Create : `core/tests/test_postgres_only.py`

**Interfaces :**
- Modifie : `make_engine(url: str) -> Engine` lève `ValueError` si `url` ne commence pas par
  `postgresql` ; `init_db(engine) -> None` ne fait plus qu'enregistrer les modèles (`core_table_names()`).
- Supprime : `app.db.retry_on_sqlite_row_corruption`.

- [ ] **Step 1 : Tests rouges** — `core/tests/test_postgres_only.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-05 : le code de production ne connaît que PostgreSQL ; les tests aussi."""

import pathlib
import re

import pytest

from app.db import make_engine

CORE = pathlib.Path(__file__).resolve().parents[1]

# Mentions légitimes de « sqlite » dans app/ : le type MIME GeoPackage, et le refus explicite
# d'un DSN sqlite:// par les connecteurs (AUD-081).
_ALLOWED = re.compile(r"geopackage\+sqlite3|AUD-081 : sqlite://")


def test_no_sqlite_in_production_code():
    offenders = [
        f"{path.relative_to(CORE)}:{n}"
        for path in (CORE / "app").rglob("*.py")
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if "sqlite" in line.lower() and not _ALLOWED.search(line)
    ]
    assert not offenders, offenders


def test_no_dialect_branch_in_production_code():
    offenders = [
        f"{path.relative_to(CORE)}:{n}"
        for path in (CORE / "app").rglob("*.py")
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if "dialect.name" in line or "_is_postgres(" in line
    ]
    assert not offenders, offenders


def test_make_engine_refuses_non_postgres_urls():
    with pytest.raises(ValueError, match="postgresql"):
        make_engine("sqlite+pysqlite:///:memory:")


def test_tests_never_build_a_sqlite_engine():
    offenders = [
        str(path.relative_to(CORE))
        for path in (CORE / "tests").rglob("*.py")
        if path.name != "test_postgres_only.py"
        and re.search(r"sqlite\+pysqlite|sqlite://", path.read_text())
    ]
    assert not offenders, offenders


def test_every_test_calling_create_app_has_a_database():
    markers = ("core_db", "pg_engine", "test_db_url", "DATABASE_URL")
    offenders = [
        str(path.relative_to(CORE))
        for path in (CORE / "tests").rglob("test_*.py")
        if "create_app(" in (text := path.read_text()) and not any(m in text for m in markers)
    ]
    assert not offenders, f"create_app() sans base PostGIS : {offenders}"
```

Avant d'écrire `_ALLOWED`, relire la ligne exacte du refus des connecteurs
(`grep -n "sqlite" core/app/pipelines/connector_runtime.py`) et la recopier dans la regex.

- [ ] **Step 2 : Constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_postgres_only.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : les deux premiers tests listent `db.py`, les 19 branches, les modèles ; `make_engine`
accepte SQLite.

- [ ] **Step 3 : `app/db.py`**

`make_engine` devient :

```python
def make_engine(url: str) -> Engine:
    """CORE-05 : PostgreSQL seulement (tests compris, via la fixture core_db)."""
    if not url.startswith("postgresql"):
        raise ValueError("DATABASE_URL doit être une URL postgresql:// (SQLite n'est plus supporté)")
    # PgBouncer en pool transaction : l'autoprepare de psycopg3 nomme des statements côté
    # serveur qui entrent en collision d'un backend à l'autre (DuplicatePreparedStatement).
    # pre_ping : les Engines en cache survivent à un redémarrage de pgbouncer/postgres.
    engine = create_engine(url, connect_args={"prepare_threshold": None}, pool_pre_ping=True)

    # REV-280g : horodatages et now() en UTC quel que soit le fuseau du client ou du rôle. Pas
    # de `-c timezone=UTC` au démarrage : PgBouncer refuse `options` ; il suit TimeZone
    # (ParameterStatus) et le rejoue sur chaque backend attribué.
    @event.listens_for(engine, "connect")
    def _utc_session(dbapi_connection, connection_record):
        with dbapi_connection.cursor() as cur:
            cur.execute("SET TIME ZONE 'UTC'")
        dbapi_connection.commit()

    return engine
```

`init_db` :

```python
def init_db(engine: Engine) -> None:
    """Enregistre tous les modèles sur Base.metadata. Le schéma réel vient des migrations
    Alembic (et, en test, de la fixture de session `_core_schema`)."""
    core_table_names()
```

Supprimer `retry_on_sqlite_row_corruption`, les imports devenus inutiles (`threading`,
`StaticPool`, `Callable` si plus utilisé). Vérifier : `uv run ruff check app/db.py`.

- [ ] **Step 4 : Appelants de `retry_on_sqlite_row_corruption`** — dans `tenants/repository.py`,
`roles/repository.py`, `users/repository.py`, remplacer chaque `retry_on_sqlite_row_corruption(lambda: X)`
par `X` (garder le `SAVEPOINT` + `except IntegrityError` : la course TOCTOU est réelle sous
Postgres) ; supprimer l'import ; dans `users/repository.py:116`, `session.refresh(user)` direct et
retirer le commentaire « Même artefact de curseur partagé… ».

- [ ] **Step 5 : Les 19 branches `dialect`** — garder le seul chemin Postgres :

| Site | Action |
|---|---|
| `collections/publication.py:24,35,51` | supprimer les 3 `if session.get_bind().dialect.name != "postgresql": return` |
| `quotas/service.py:269` | dé-indenter le `session.execute(... pg_advisory_xact_lock ...)` |
| `collections/ddl.py:104`, `:168` | supprimer les gardes ; mettre à jour les docstrings (« No-op hors Postgres », « Renvoie False hors Postgres ») |
| `collections/routes.py:240`, `:275` | supprimer les `return None` hors Postgres |
| `items/repository.py:486`, `collections/repository.py:160` | `if q:` (recherche hybride toujours) ; supprimer la branche `else` de repli si elle n'existe que pour SQLite (relire) |
| `items/repository.py:693-…` | toujours `query.where(cast(Item.keywords, JSONB).contains([tag]))` ; supprimer le filtrage Python « SQLite seulement » qui suit |
| `features/routes.py:504` | dé-indenter le `set_config('statement_timeout', …)` |
| `geocoding/jobs.py:103-…` | garder l'`UPDATE … jsonb ||` ; supprimer le chemin « relit puis réécrit » et l'adapter dans la docstring |
| `audit/chain.py:26-61` | supprimer `_is_postgres` ; dé-indenter ses 4 usages |
| `pipelines/repository.py:96-100` | dé-indenter le verrou consultatif ; retirer la ligne `# ponytail: SQLite (tests) sans verrou…` de la docstring |
| `stac/extent.py:54-…` | `postgres = True` supprimé : dé-indenter les deux blocs `if postgres:` / `if previous is not None:` en gardant la restauration du délai |
| `pipelines/models.py:35`, `public_submit/models.py:64` | retirer l'argument `sqlite_where=…` (aucune DDL Postgres produite) |

- [ ] **Step 6 : Socle des jobs** —

`app/jobs/engine.py` :

```python
def _engine(url: str) -> Engine:
    """Un Engine par URL et par process worker, créé paresseusement (c02-013)."""
    if url not in _engines:
        _engines[url] = make_engine(url)
    return _engines[url]


def session_factory() -> sessionmaker[Session]:
    """Engine + session factory depuis DATABASE_URL (KeyError si absente : jamais de repli)."""
    return make_session_factory(_engine(get_settings().required("database_url")))
```

`app/jobs/__init__.py` : `_conninfo()` devient
`return (get_settings().database_url or "").replace("postgresql+psycopg://", "postgresql://")`
(chaîne vide = connecteur jamais ouvert ; son commentaire sur « tests SQLite » est supprimé) ;
dans `open_sync_defer()`, supprimer la branche `if not … .startswith("postgresql"): yield; return`.
Vérifier que l'import de `app.jobs` sans `DATABASE_URL` ne lève pas (le module est importé par
`app.main` dans toute la suite) :
`cd core && env -u DATABASE_URL uv run python -c "import app.jobs"`.

`app/jobs/common.py:41-46` : docstring de `session_factory()` sans « repli SQLite mémoire ».

Si v0.2.1 a posé dans `core/tests/conftest.py` un `os.environ.setdefault("DATABASE_URL", "sqlite…")`,
le supprimer (les tests qui en dépendaient ont reçu `core_db` aux tâches 9-13).

- [ ] **Step 7 : `app.jobs.common` au contrat de couches** — dans `core/pyproject.toml`, contrat
`layered architecture` :

```toml
    "app.ingestion",
    "app.jobs.common",
    "app.notifications",
```

et remplacer le commentaire des l. 446-448 par :
`# AUD-125 / CORE-11 : feuilles du socle d'exécution sous contrat ; app.jobs.common (session, propriétaire, notification best-effort) est placé sous ses importeurs (cdc, ingestion et au-dessus) et au-dessus de notifications/items/users qu'il importe.`
Vérifié le 2026-12-06 sur une copie du contrat : `lint-imports` reste « 2 kept, 0 broken » avec
cette seule insertion (le cycle décrit par le reliquat L12 n'existe plus).

- [ ] **Step 8 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_postgres_only.py tests/test_db.py tests/test_tenants*.py tests/test_roles_*.py tests/test_users*.py tests/test_items_repository.py tests/test_collections_repository.py tests/test_collections_routes.py tests/test_geocode_jobs.py tests/test_pipeline_repository.py tests/test_quotas_service.py tests/test_stac_routes.py tests/test_audit*.py tests/test_jobs_*.py tests/test_publication*.py tests/test_ddl*.py -q --basetemp=$SCRATCH/pt-v03b
uv run lint-imports
uv run mypy --strict app/jobs/engine.py app/settings.py
uv run ruff check . && uv run ruff format --check .
```

(Retirer de la commande un glob sans correspondance après lecture de la sortie.)

- [ ] **Step 9 : Falsifier** — réintroduire `if session.get_bind().dialect.name == "postgresql":`
dans `audit/chain.py` : `test_no_dialect_branch_in_production_code` le cite. Placer
`"app.jobs.common"` sous `"app.ratelimit"` dans le contrat : `lint-imports` casse. Restaurer.

- [ ] **Step 10 : Commit**

```bash
git add core/app/db.py core/app/tenants/repository.py core/app/roles/repository.py core/app/users/repository.py \
  core/app/collections/publication.py core/app/quotas/service.py core/app/collections/ddl.py \
  core/app/collections/routes.py core/app/items/repository.py core/app/features/routes.py \
  core/app/geocoding/jobs.py core/app/audit/chain.py core/app/pipelines/repository.py core/app/stac/extent.py \
  core/app/collections/repository.py core/app/pipelines/models.py core/app/public_submit/models.py \
  core/app/jobs/engine.py core/app/jobs/__init__.py core/app/jobs/common.py core/pyproject.toml \
  core/tests/conftest.py core/tests/test_postgres_only.py
git commit -m "refactor(core): plus de SQLite dans le code de production (CORE-04, CORE-05)

19 branches dialect, retry_on_sqlite_row_corruption, verrou de curseur et repli de
jobs/engine supprimés ; make_engine refuse toute URL non postgresql. app.jobs.common
entre au contrat de couches (CORE-11, reliquat L12).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : Pilotes des op expérimentales en extras optionnels

**Constats :** CORE-07.

**Files :**
- Modify : `core/pyproject.toml` (`[project.dependencies]` : retirer 10 pilotes + `playwright` ;
  créer `[project.optional-dependencies]` ; recopier les mêmes lignes dans `[dependency-groups].dev`)
- Modify : `core/uv.lock` (régénéré)
- Modify : `core/Dockerfile:49-50` (argument `CORE_EXTRAS`), `deploy/export-worker/Dockerfile:21` (`--extra export`)
- Create : `core/app/pipelines/egress_aio.py` (classe `PinnedAioResolver` déplacée)
- Modify : `core/app/pipelines/egress.py:15,157-188`, `core/app/pipelines/connector_runtime.py:56,283`
- Modify : `core/tests/test_pipeline_egress.py:15`, `core/tests/test_pipeline_connector_runtime.py:1746`
- Modify : `core/app/pipelines/ops/contracts.py` (`OPTIONAL_DRIVERS`, `missing_drivers()`,
  `missing_drivers_refusal()`), `core/app/pipelines/runtime.py:726-727`
- Create : `core/tests/test_optional_drivers.py`
- Modify : `core/tests/test_deployability.py` (règle « image par défaut sans pilotes »)
- Modify : `docs/guides/deploiement.md`, `docs/revue/2026-10-16-ops-experimentales.md` (section « Pilotes »)

**Interfaces :**
- Produit : `OPTIONAL_DRIVERS: dict[str, tuple[str, ...]]` (op → modules Python requis) ;
  `missing_drivers(ops: Iterable[str]) -> list[str]` (op triées dont un module manque) ;
  `missing_drivers_refusal(missing: list[str]) -> str`.
- Produit : `app.pipelines.egress_aio.PinnedAioResolver` (même classe, nouveau module ; importé
  paresseusement par `connector_runtime` au seul endroit où il sert).
- Mesure (verrou au 2026-12-06) : retirer les 11 paquets enlève **55 distributions** de l'image du
  cœur (177 → 122), dont `aiohttp`, tout `google-cloud-*`, `azure-*`, `snowflake-connector-python`,
  `databricks-sql-connector`, `grpcio`, `playwright`.

- [ ] **Step 1 : Tests rouges** — `core/tests/test_optional_drivers.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""CORE-07 : le cœur démarre sans les pilotes des op expérimentales ; une op dont le pilote
manque échoue avec un message clair, avant toute exécution."""

import pathlib
import subprocess
import sys

import pytest

from app.pipelines.ops import contracts

CORE = pathlib.Path(__file__).resolve().parents[1]

BLOCKED = [
    "snowflake", "sqlalchemy_bigquery", "google.cloud", "google.auth", "pymssql", "oracledb",
    "databricks", "pymongo", "pika", "s3fs", "adlfs", "gcsfs", "aiohttp", "aiobotocore", "azure",
    "playwright",
]

_PROBE = """
import sys
blocked = {blocked!r}
class Block:
    def find_spec(self, name, path=None, target=None):
        if any(name == b or name.startswith(b + ".") for b in blocked):
            raise ModuleNotFoundError(f"absent de l'image par défaut : {{name}}")
        return None
sys.meta_path.insert(0, Block())
import app.main, app.jobs, app.pipelines.registries, app.pipelines.runtime
print("ok")
"""


def test_core_imports_without_optional_drivers():
    result = subprocess.run(
        [sys.executable, "-c", _PROBE.format(blocked=BLOCKED)],
        cwd=CORE, capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin", "CORE_ENV": "development",
             "CORE_SECRETS_MASTER_KEY": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="},
    )
    assert result.returncode == 0 and result.stdout.strip() == "ok", result.stderr


def test_missing_driver_is_reported_per_op(monkeypatch):
    monkeypatch.setattr(contracts, "_importable", lambda module: module != "pymongo")
    assert contracts.missing_drivers(["reader.mongodb", "transform.reproject"]) == ["reader.mongodb"]
    message = contracts.missing_drivers_refusal(["reader.mongodb"])
    assert "reader.mongodb" in message and "connectors" in message


def test_every_optional_driver_op_exists_and_is_experimental():
    assert set(contracts.OPTIONAL_DRIVERS) <= contracts.EXPERIMENTAL_OPS


def test_parent_package_absent_counts_as_missing():
    assert contracts._importable("n_existe_pas_du_tout.sqlalchemy") is False
```

Si le sous-processus ne trouve pas `uv`/le venv avec ce `PATH` minimal, utiliser
`env={**os.environ, ...}` en retirant `DATABASE_URL` : le but est seulement que l'import ne dépende
d'aucun pilote. Vérifier aussi l'invocation exacte de `core_db`-indépendance : ce test n'ouvre
aucune base.

Ajouter à `core/tests/test_deployability.py` :

```python
DRIVER_DISTRIBUTIONS = {
    "snowflake-sqlalchemy", "sqlalchemy-bigquery", "pymssql", "oracledb", "databricks-sqlalchemy",
    "pymongo", "pika", "s3fs", "adlfs", "gcsfs", "playwright",
}


def _dist_names(requirements: list[str]) -> set[str]:
    return {re.split(r"[<>=!~\[; ]", r, maxsplit=1)[0].strip().lower() for r in requirements}


def test_default_core_image_ships_no_optional_driver():
    """CORE-07 : pilotes des op expérimentales hors image par défaut ; extras `connectors`
    (image construite avec CORE_EXTRAS=connectors) et `export` (export-worker)."""
    project = tomllib.loads((REPO / "core/pyproject.toml").read_text())
    assert not _dist_names(project["project"]["dependencies"]) & DRIVER_DISTRIBUTIONS
    extras = project["project"]["optional-dependencies"]
    assert _dist_names(extras["connectors"]) | _dist_names(extras["export"]) == DRIVER_DISTRIBUTIONS
    # Les développeurs et la CI gardent tout (uv sync installe le groupe dev par défaut).
    assert DRIVER_DISTRIBUTIONS <= _dist_names(project["dependency-groups"]["dev"])
    core_dockerfile = (REPO / "core/Dockerfile").read_text()
    assert "--all-extras" not in core_dockerfile and "ARG CORE_EXTRAS" in core_dockerfile
    assert "--extra export" in (REPO / "deploy/export-worker/Dockerfile").read_text()
```

(Vérifier que `tomllib` est déjà importé en tête de `test_deployability.py` ; sinon l'ajouter.)

- [ ] **Step 2 : Constater l'échec**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_optional_drivers.py tests/test_deployability.py::test_default_core_image_ships_no_optional_driver -q --basetemp=$SCRATCH/pt-v03b
```

Attendu : l'import échoue sur `aiohttp` (`app/pipelines/egress.py:15`), `OPTIONAL_DRIVERS` absent,
`optional-dependencies` absent.

- [ ] **Step 3 : Sortir `aiohttp` du chemin d'import** — créer `core/app/pipelines/egress_aio.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Résolveur aiohttp épinglé (REV-273d), séparé d'app.pipelines.egress : aiohttp n'arrive
qu'avec l'extra `connectors` (s3fs/adlfs/gcsfs, CORE-07) ; ce module n'est importé que par le
lecteur blob, au moment de construire sa configuration fsspec."""

import asyncio
import socket

from aiohttp.abc import AbstractResolver, ResolveResult

from app.pipelines.egress import _pin_ip, candidate_ips
```

puis y **déplacer à l'identique** la classe `PinnedAioResolver` (l. 157-188 d'`egress.py`) et la
supprimer d'`egress.py` avec l'import `from aiohttp.abc import …`. Vérifier que `_pin_ip` et
`candidate_ips` sont bien définis ou importés dans `egress.py` (`grep -n "def _pin_ip\|candidate_ips" app/pipelines/egress.py`)
et ajuster l'import. Dans `connector_runtime.py`, retirer `PinnedAioResolver` de l'import de
module (l. 56) et, l. 283 :

```python
            from app.pipelines.egress_aio import PinnedAioResolver  # CORE-07 : aiohttp optionnel

            cfg["connector_args"] = {"resolver": PinnedAioResolver()}
```

Mettre à jour les imports de `tests/test_pipeline_egress.py:15` et
`tests/test_pipeline_connector_runtime.py:1746` vers `app.pipelines.egress_aio`.

- [ ] **Step 4 : Refus clair à l'exécution** — dans `core/app/pipelines/ops/contracts.py`, après
`experimental_refusal()` (ajouter `import importlib.util` en tête) :

```python
# CORE-07 : pilotes absents de l'image par défaut, apportés par l'extra `connectors`
# (image construite avec `--build-arg CORE_EXTRAS=connectors`, ou `uv sync`).
OPTIONAL_DRIVERS: dict[str, tuple[str, ...]] = {
    "reader.connector.snowflake": ("snowflake.sqlalchemy",),
    "reader.connector.bigquery": ("sqlalchemy_bigquery",),
    "reader.connector.mssql": ("pymssql",),
    "reader.connector.oracle": ("oracledb",),
    "reader.connector.databricks": ("databricks.sqlalchemy",),
    "reader.connector.blob": ("s3fs", "adlfs", "gcsfs", "aiohttp"),
    "reader.mongodb": ("pymongo",),
    "writer.rabbitmq": ("pika",),
}


def _importable(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:  # paquet parent absent (snowflake.sqlalchemy sans snowflake)
        return False


def missing_drivers(ops: Iterable[str]) -> list[str]:
    """Op, triées, dont un pilote optionnel manque dans ce processus."""
    return sorted({op for op in ops for m in OPTIONAL_DRIVERS.get(op, ()) if not _importable(m)})


def missing_drivers_refusal(missing: list[str]) -> str:
    return (
        f"Pilote absent de cette image pour : {', '.join(missing)}. L'administrateur doit "
        "utiliser une image construite avec l'extra « connectors » "
        "(--build-arg CORE_EXTRAS=connectors)."
    )
```

Dans `core/app/pipelines/runtime.py`, juste après le refus des op expérimentales (l. 726-727),
importer `missing_drivers, missing_drivers_refusal` depuis `contracts` (même bloc d'import que
`blocked_experimental_ops`) et ajouter :

```python
    if missing := missing_drivers(n.op for n in payload.nodes):
        raise PipelineRuntimeError(missing_drivers_refusal(missing))
```

Vérifier dans `docs/revue/2026-10-16-ops-experimentales.md` et le code des op cloud qu'aucune autre
op n'importe un module retiré (`grep -rn "import pika\|pymongo\|snowflake\|oracledb\|pymssql\|databricks\|bigquery\|s3fs\|adlfs\|gcsfs\|aiohttp" core/app`) ;
toute op trouvée en plus rejoint `OPTIONAL_DRIVERS`.

- [ ] **Step 5 : Extras, groupe dev, Dockerfiles**

`core/pyproject.toml` : **déplacer** (avec leurs commentaires de justification) de
`[project.dependencies]` vers une nouvelle table placée juste après la liste :

```toml
[project.optional-dependencies]
# CORE-07 : pilotes des op expérimentales (lot 9), hors image par défaut. Image « connecteurs » :
# docker build --build-arg CORE_EXTRAS=connectors core/
connectors = [
    "snowflake-sqlalchemy>=1.11,<2",
    "sqlalchemy-bigquery>=1.17,<2",
    "pymssql>=2.3,<3",
    "oracledb>=2.0,<27",
    "databricks-sqlalchemy>=2,<3",
    "pymongo>=4.10",
    "pika>=1.4.4",
    "s3fs>=2024.10,<2027",
    "adlfs>=2024.7,<2027",
    "gcsfs>=2024.10,<2027",
]
# Rendu Chromium de l'export-worker (deploy/export-worker/Dockerfile, --extra export).
export = ["playwright>=1.45"]
```

(Recopier les bornes **exactes** de chaque ligne actuelle de `[project.dependencies]`.) Ajouter
les mêmes 11 lignes à `[dependency-groups].dev`, sous un commentaire
`# CORE-07 : mêmes lignes que [project.optional-dependencies] (garde : test_deployability) — uv sync les installe pour la CI et les développeurs.`
Puis `cd core && uv lock` et vérifier qu'aucune version n'a bougé :
`git diff uv.lock | grep '^[-+]version' | head` (attendu : vide).

`core/Dockerfile`, remplacer les l. 49-50 par :

```dockerfile
# CORE-07 : pilotes des op expérimentales hors image par défaut. Image « connecteurs » :
# docker build --build-arg CORE_EXTRAS=connectors core/
ARG CORE_EXTRAS=""
RUN uv export --frozen --no-dev --no-hashes --no-emit-project ${CORE_EXTRAS:+--extra $CORE_EXTRAS} -o /tmp/requirements.txt \
  && uv pip install --system --no-cache -r /tmp/requirements.txt
```

`deploy/export-worker/Dockerfile:21` : ajouter `--extra export` à la commande `uv export`.

Vérifier sans construire d'image que l'export par défaut ne contient plus les pilotes :

```bash
cd core
uv export --frozen --no-dev --no-hashes --no-emit-project | grep -Ei '^(snowflake|pymssql|oracledb|pika|pymongo|s3fs|gcsfs|adlfs|playwright|aiohttp|databricks)' || echo "image par défaut sans pilotes"
uv export --frozen --no-dev --no-hashes --no-emit-project --extra export | grep -c '^playwright'   # attendu : 1
```

- [ ] **Step 6 : Docs** — `docs/guides/deploiement.md`, section « Après l'installation » :

```markdown
- **Connecteurs propriétaires** (Snowflake, BigQuery, SQL Server, Oracle, Databricks, MongoDB,
  RabbitMQ, stockage blob S3/GCS/Azure) : leurs pilotes ne sont plus dans l'image par défaut
  (CORE-07). Ces op sont expérimentales (`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`) ; pour les
  utiliser, construire l'image avec `--build-arg CORE_EXTRAS=connectors`. Sans pilote, le run
  échoue avant toute exécution avec un message qui nomme l'op.
```

Dans `docs/revue/2026-10-16-ops-experimentales.md`, ajouter une section « Pilotes (CORE-07) »
reprenant le tableau `OPTIONAL_DRIVERS`.

- [ ] **Step 7 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_optional_drivers.py tests/test_pipeline_egress.py tests/test_pipeline_connector_runtime.py tests/test_pipeline_experimental_ops.py tests/test_pipeline_ops_messaging.py tests/test_pipeline_ops_secretkinds.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-v03b
uv run python scripts/check_licenses.py license-exceptions.json
uv run lint-imports
uv run ruff check . && uv run ruff format --check .
```

- [ ] **Step 8 : Falsifier** — remettre `from aiohttp.abc import AbstractResolver, ResolveResult` en
tête d'`egress.py` : `test_core_imports_without_optional_drivers` échoue en citant `aiohttp`.
Retirer `"pika>=1.4.4"` du groupe dev : la règle de déployabilité échoue. Restaurer.

- [ ] **Step 9 : Commit**

```bash
git add core/pyproject.toml core/uv.lock core/Dockerfile deploy/export-worker/Dockerfile \
  core/app/pipelines/egress_aio.py core/app/pipelines/egress.py core/app/pipelines/connector_runtime.py \
  core/app/pipelines/ops/contracts.py core/app/pipelines/runtime.py core/tests/test_optional_drivers.py \
  core/tests/test_pipeline_egress.py core/tests/test_pipeline_connector_runtime.py core/tests/test_deployability.py \
  docs/guides/deploiement.md docs/revue/2026-10-16-ops-experimentales.md
git commit -m "build(core): pilotes des op expérimentales en extra optionnel (CORE-07)

L'image du cœur perd 55 distributions (Snowflake, BigQuery, MSSQL, Oracle, Databricks,
MongoDB, RabbitMQ, fsspec cloud, aiohttp, Playwright). Image « connecteurs » via
--build-arg CORE_EXTRAS=connectors ; un run sans pilote échoue avec un message clair.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : Renommage des modules de pipeline, référentiel QGIS hors de `app/`

**Constats :** CORE-17, DATA-22, § 5 (« renommer avant gel », « déplacer hors de `app/` »).

**Files :**
- Rename : `core/app/pipelines/ops/geom2.py` → `geometry.py` ; `raster2.py` → `raster_processing.py` ;
  `readers2.py` → `gdal_readers.py` ; `dbio2.py` → `mongodb.py` ; `reliquats.py` → `srid_join_topojson.py`
- Rename : `core/tests/test_pipeline_ops_geom2.py` → `test_pipeline_ops_geometry.py` ;
  `test_pipeline_ops_raster2.py` → `test_pipeline_ops_raster_processing.py` ;
  `test_pipeline_ops_readers2.py` → `test_pipeline_ops_gdal_readers.py` ;
  `test_pipeline_ops_reliquats.py` → `test_pipeline_ops_srid_join_topojson.py`
- Modify : `core/app/pipelines/ops/contracts.py:34-45,691-701`, `core/tests/test_pipeline_ops_secretkinds.py:19`,
  `core/.mypy-baseline.json` (clés des fichiers renommés), `docs/revue/matrice-couverture-fme.jsonl`
  (note `ops/dbio2.py`) et son rendu `docs/revue/matrice-couverture-fme.md`
- Move : `core/app/pipelines/ops/qgis_algorithms.json` → `core/scripts/qgis_algorithms.json` ;
  Delete : `core/app/pipelines/ops/qgis_algorithms.py`
- Modify : `core/scripts/fme_coverage_cli.py:15,205-213`, `core/tests/test_fme_coverage_cli.py`

**Interfaces :**
- Produit : modules `app.pipelines.ops.{geometry,raster_processing,gdal_readers,mongodb,srid_join_topojson}`
  (mêmes contenus, mêmes `CONTRACTS`/`READERS`/`WRITERS`) ; `LANE_MODULES` mis à jour.
- Produit : `scripts.fme_coverage_cli.QGIS_ALGORITHMS: dict[str, dict]` (chargé depuis
  `scripts/qgis_algorithms.json`), consommé par `main(["--check"])`.

- [ ] **Step 1 : Tests rouges** — ajouter à `core/tests/test_fme_coverage_cli.py` :

```python
def test_qgis_reference_lives_outside_the_image():
    """CORE-17/DATA-22 : le référentiel QGIS n'est plus livré dans app/ (image) ; seul le CLI
    de matrice le lit."""
    from scripts import fme_coverage_cli

    core = pathlib.Path(__file__).resolve().parents[1]
    assert not list((core / "app").rglob("qgis_algorithms*"))
    assert len(fme_coverage_cli.QGIS_ALGORITHMS) == 50
```

et à `core/tests/test_pipeline_ops_secretkinds.py` (ou un test de `contracts`) :

```python
def test_lane_modules_have_domain_names():
    from app.pipelines.ops.contracts import LANE_MODULES

    names = {m.__name__.rsplit(".", 1)[1] for m in LANE_MODULES}
    assert not names & {"geom2", "raster2", "readers2", "dbio2", "reliquats"}
    assert {"geometry", "raster_processing", "gdal_readers", "mongodb", "srid_join_topojson"} <= names
```

Vérifier le nombre d'entrées réel du JSON avant d'écrire `== 50`
(`uv run python -c "import json; print(len(json.load(open('app/pipelines/ops/qgis_algorithms.json'))))"`).

- [ ] **Step 2 : Constater l'échec**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_fme_coverage_cli.py tests/test_pipeline_ops_secretkinds.py -q --basetemp=$SCRATCH/pt-v03b
```

- [ ] **Step 3 : Renommer**

```bash
cd core
git mv app/pipelines/ops/geom2.py app/pipelines/ops/geometry.py
git mv app/pipelines/ops/raster2.py app/pipelines/ops/raster_processing.py
git mv app/pipelines/ops/readers2.py app/pipelines/ops/gdal_readers.py
git mv app/pipelines/ops/dbio2.py app/pipelines/ops/mongodb.py
git mv app/pipelines/ops/reliquats.py app/pipelines/ops/srid_join_topojson.py
git mv tests/test_pipeline_ops_geom2.py tests/test_pipeline_ops_geometry.py
git mv tests/test_pipeline_ops_raster2.py tests/test_pipeline_ops_raster_processing.py
git mv tests/test_pipeline_ops_readers2.py tests/test_pipeline_ops_gdal_readers.py
git mv tests/test_pipeline_ops_reliquats.py tests/test_pipeline_ops_srid_join_topojson.py
sed -i -E 's/\bops\.geom2\b/ops.geometry/g; s/\bops\.raster2\b/ops.raster_processing/g; s/\bops\.readers2\b/ops.gdal_readers/g; s/\bops\.dbio2\b/ops.mongodb/g; s/\bops\.reliquats\b/ops.srid_join_topojson/g; s/(from app\.pipelines\.ops import )geom2\b/\1geometry as geom2/; s/(from app\.pipelines\.ops import )raster2\b/\1raster_processing as raster2/; s/(from app\.pipelines\.ops import )readers2\b/\1gdal_readers as readers2/; s/(from app\.pipelines\.ops import )dbio2\b/\1mongodb as dbio2/; s/(from app\.pipelines\.ops import )reliquats\b/\1srid_join_topojson as reliquats/' \
  $(grep -rlE "geom2|raster2|readers2|dbio2|reliquats" app tests)
sed -i 's/tests\.test_pipeline_ops_raster2/tests.test_pipeline_ops_raster_processing/g' tests/test_pipeline_ops_srid_join_topojson.py
```

Puis éditer à la main `app/pipelines/ops/contracts.py` : dans l'import groupé (l. 34-45) et dans
`LANE_MODULES` (l. 691-701), remplacer les noms nus `geom2`, `raster2`, `readers2`, `dbio2`,
`reliquats` par `geometry`, `raster_processing`, `gdal_readers`, `mongodb`, `srid_join_topojson`
(et retirer les alias `as …` que le `sed` a pu poser dans `contracts.py`). Dans les modules
renommés, mettre à jour la première ligne de docstring (« Module de voie C — géométrie… » peut
rester ; retirer toute mention du nom de fichier d'origine) et les préfixes de répertoires
temporaires `gs-raster2-` / `gs-readers2-` → `gs-raster-processing-` / `gs-gdal-readers-`.
Les alias `as geom2` dans les tests sont acceptables (lisibilité du diff) ; s'ils gênent la revue,
les remplacer par le nouveau nom.

`.mypy-baseline.json` : renommer les clés `app/pipelines/ops/geom2.py`, `raster2.py`, `readers2.py`
vers leurs nouveaux chemins (valeurs inchangées).

`docs/revue/matrice-couverture-fme.jsonl` : remplacer `ops/dbio2.py` par `ops/mongodb.py` dans la
note de `reader.mongodb`, puis régénérer le rendu :
`cd core && PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --repo .. --write --check`.

- [ ] **Step 4 : Déplacer le référentiel QGIS**

```bash
cd core
git mv app/pipelines/ops/qgis_algorithms.json scripts/qgis_algorithms.json
git rm app/pipelines/ops/qgis_algorithms.py
```

Dans `core/scripts/fme_coverage_cli.py`, au niveau module (après les imports) :

```python
# Allowlist gelée des 50 algorithmes QGIS historiquement exposés par transform.qgis (moteur
# retiré, REV-199 M6) : référentiel FME↔QGIS figé, hors image depuis CORE-17 (ne pas l'éditer).
QGIS_ALGORITHMS: dict[str, dict] = json.loads(
    (pathlib.Path(__file__).parent / "qgis_algorithms.json").read_text()
)
```

et, dans `main()`, supprimer `from app.pipelines.ops.qgis_algorithms import QGIS_ALGORITHMS`
(l. 211). Mettre à jour la docstring de module (l. 15 : « `qgis_algorithms.QGIS_ALGORITHMS` » →
« `scripts/qgis_algorithms.json` »). Vérifier que `json` et `pathlib` sont importés en tête du CLI.

- [ ] **Step 5 : Vert**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_fme_coverage_cli.py tests/test_pipeline_ops_secretkinds.py tests/test_pipeline_ops_geometry.py tests/test_pipeline_ops_raster_processing.py tests/test_pipeline_ops_gdal_readers.py tests/test_pipeline_ops_srid_join_topojson.py tests/test_pipeline_experimental_ops.py tests/test_pipeline_ops_catalog*.py -q --basetemp=$SCRATCH/pt-v03b
PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --repo .. --check
PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check
grep -rnE "\b(geom2|raster2|readers2|dbio2|reliquats)\.py|qgis_algorithms\.py" app scripts tests ../docs/guides || echo "aucune référence résiduelle"
uv run lint-imports
uv run ruff check . && uv run ruff format --check .
```

- [ ] **Step 6 : Falsifier** — remettre `geom2` dans `LANE_MODULES` (import de l'ancien nom) :
import cassé et `test_lane_modules_have_domain_names` rouge. Restaurer.

- [ ] **Step 7 : Commit**

```bash
git add -u core/app/pipelines/ops core/tests core/scripts core/.mypy-baseline.json \
  docs/revue/matrice-couverture-fme.jsonl docs/revue/matrice-couverture-fme.md
git add core/app/pipelines/ops/geometry.py core/app/pipelines/ops/raster_processing.py \
  core/app/pipelines/ops/gdal_readers.py core/app/pipelines/ops/mongodb.py \
  core/app/pipelines/ops/srid_join_topojson.py core/scripts/qgis_algorithms.json \
  core/tests/test_pipeline_ops_geometry.py core/tests/test_pipeline_ops_raster_processing.py \
  core/tests/test_pipeline_ops_gdal_readers.py core/tests/test_pipeline_ops_srid_join_topojson.py
git commit -m "refactor(core): modules de pipeline aux noms de domaine, référentiel QGIS hors image (CORE-17)

geom2/raster2/readers2/dbio2/reliquats -> geometry/raster_processing/gdal_readers/
mongodb/srid_join_topojson. qgis_algorithms.json passe sous scripts/ (seul consommateur :
fme_coverage_cli), qgis_algorithms.py supprimé (DATA-22).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17 : Dépréciation du géocodage par lot synchrone

**Constats :** CORE-22, § 5 (« déprécier au profit de `/v1/geocode/jobs` »).

**Files :**
- Modify : `core/app/geocoding/routes.py:65-…` (`deprecated=True`, en-têtes `Deprecation`/`Sunset`/`Link`)
- Modify : `core/tests/test_geocoding_batch.py`
- Modify : `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts` (régénérés)

**Interfaces :**
- Contrat : `POST /v1/geocode/batch` reste fonctionnel jusqu'à son retrait (prévu avec la 1.0) ;
  réponse 200 avec `Deprecation: @1796515200` (RFC 9745, date du 2026-12-06),
  `Sunset: Thu, 01 Jul 2027 00:00:00 GMT` (RFC 8594), `Link: </v1/geocode/jobs>; rel="successor-version"` ;
  opération marquée `deprecated: true` dans l'OpenAPI. Le shell n'appelle pas cette route
  (vérifié : seul `GET /geocode` dans `shell/src`).

- [ ] **Step 1 : Tests rouges** — ajouter à `core/tests/test_geocoding_batch.py` :

```python
def test_sync_batch_announces_its_deprecation(app_and_client):
    app, client = app_and_client
    app.dependency_overrides[get_geocoder] = lambda: _ban(_handler)
    r = client.post("/v1/geocode/batch", json={"addresses": ["1 rue x"]})
    assert r.status_code == 200
    assert r.headers["Deprecation"] == "@1796515200"
    assert r.headers["Sunset"] == "Thu, 01 Jul 2027 00:00:00 GMT"
    assert r.headers["Link"] == '</v1/geocode/jobs>; rel="successor-version"'


def test_sync_batch_is_deprecated_in_openapi(app_and_client):
    app, _ = app_and_client
    assert app.openapi()["paths"]["/v1/geocode/batch"]["post"]["deprecated"] is True
```

- [ ] **Step 2 : Constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_geocoding_batch.py -q --basetemp=$SCRATCH/pt-v03b`
Attendu : `KeyError: 'deprecation'` et `KeyError: 'deprecated'`.

- [ ] **Step 3 : Implémenter** — `core/app/geocoding/routes.py` (importer `Response` depuis `fastapi`) :

```python
# CORE-22 : la voie synchrone occupe un fil ~15 s pour 500 adresses ; remplacée par le lot
# asynchrone avec reprise (POST /v1/geocode/jobs). Retrait prévu avec la 1.0.
_DEPRECATION_HEADERS = {
    "Deprecation": "@1796515200",  # RFC 9745 : dépréciée depuis le 2026-12-06
    "Sunset": "Thu, 01 Jul 2027 00:00:00 GMT",  # RFC 8594
    "Link": '</v1/geocode/jobs>; rel="successor-version"',
}


@router.post("/batch", response_model=BatchResponse, deprecated=True)
def geocode_many(
    body: BatchRequest,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    geocoder: Geocoder = Depends(get_geocoder),
) -> BatchResponse:
    """Dépréciée (CORE-22) : utiliser POST /v1/geocode/jobs (jusqu'à 5000 adresses, reprise)."""
    response.headers.update(_DEPRECATION_HEADERS)
    ...  # corps actuel inchangé à partir de require_privilege(...)
```

Remplacer `...` par le corps actuel de la fonction, sans le modifier (seul le commentaire
`# ponytail: synchrone … job + reprise = vague 1.` est retiré : la vague est livrée). Mettre à jour
la docstring de `create_geocode_job` (« Le POST /batch synchrone reste pour <= 500 » →
« remplace le POST /batch synchrone, déprécié »).

Les réponses d'erreur (422/429/502) ne portent pas les en-têtes : FastAPI ne fusionne `response`
que sur le succès ; l'annonce dans l'OpenAPI couvre le contrat (limite assumée, une ligne dans le
CHANGELOG).

- [ ] **Step 4 : Vert + contrat**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_geocoding_batch.py tests/test_geocode_jobs.py tests/test_geocoding_routes.py -q --basetemp=$SCRATCH/pt-v03b
PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types && npx tsc --noEmit -p .
git diff --stat ../core/openapi.json src/api/generated/core-schema.d.ts   # attendu : deprecated ajouté
```

- [ ] **Step 5 : Falsifier** — retirer `response.headers.update(...)` : le premier test échoue.
Retirer `deprecated=True` : le second échoue. Restaurer.

- [ ] **Step 6 : Commit**

```bash
git add core/app/geocoding/routes.py core/tests/test_geocoding_batch.py core/openapi.json \
  shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): déprécie le géocodage par lot synchrone (CORE-22)

POST /v1/geocode/batch annonce Deprecation/Sunset (1er juillet 2027) et pointe vers
/v1/geocode/jobs ; deprecated: true dans l'OpenAPI.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18 : Revue de clôture du couloir v0.3-B

**Constats :** aucun nouveau ; consolide les portes et la documentation.

**Files :**
- Modify : `CHANGELOG.md` (section `[Unreleased]`), `docs/revue/2026-09-04-backlog.md` (statut des
  entrées touchées), `core/.mypy-baseline.json` (réécrit seulement à la baisse),
  `docs/runbooks/2026-10-19-environnement-de-test.md` (base PostGIS obligatoire), `CONTRIBUTING.md`
  (une phrase sur `core_db`), `CLAUDE.md` § Commandes (ligne `mypy --strict` : ajouter
  `app/settings.py app/error_codes.py`)
- Aucune ligne dans `CLAUDE.md` § Livré (le contrôleur la pose).

- [ ] **Step 1 : Portes de qualité (mêmes invocations qu'en CI)**

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py app/settings.py app/error_codes.py
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run lint-imports
PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check
PYTHONPATH=. uv run python scripts/fme_coverage_cli.py --repo .. --check
python3 ../scripts/check_claude_md_size.py ../CLAUDE.md ../.claude-md-size-threshold
actionlint ../.github/workflows/ci.yml
cd ../shell && npm run lint && npm run format:check
```

Si `mypy_ratchet.py` annonce une baisse (aucune régression), réécrire la base :
`(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json --write`,
et vérifier `git diff --stat .mypy-baseline.json` (que des baisses ; consigner le total avant/après
dans le commit). Toute régression se corrige dans le fichier concerné, jamais en relevant la base.

- [ ] **Step 2 : Tests des fichiers touchés par le couloir (pas la suite complète)**

```bash
cd core
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_core uv run pytest tests/test_settings.py tests/test_error_codes.py tests/test_postgres_only.py tests/test_optional_drivers.py tests/test_deployability.py tests/test_helm_chart.py tests/test_fme_coverage_cli.py tests/test_geocoding_batch.py tests/test_db.py tests/test_main.py tests/test_error_format.py tests/test_i18n_core.py -q --basetemp=$SCRATCH/pt-v03b
cd ../shell && npx vitest run src/api/base.test.ts
```

(Pas d'E2E : aucune spec shell n'est touchée ; seuls les types générés ont changé, couverts par
`tsc --noEmit` en tâche 17.)

- [ ] **Step 3 : CHANGELOG** — sous `## [Unreleased]` de `CHANGELOG.md` :

```markdown
### Upgrade notes (v0.3 core foundation)

- **Configuration is validated at startup** (CORE-06): `core`, `worker` and `cdc-worker` refuse to
  start on a mistyped value (unknown boolean, negative or zero limit, non-integer quota) instead of
  silently falling back to a default. Booleans now accept `1/0/yes/no/on/off` as well as
  `true/false`. An empty value still means "use the default".
- **Example secrets are refused outside development**: any `ChangezMoi…` value from `.env.example`
  reaching the core (through `DATABASE_URL`, `CDC_DATABASE_URL` or `S3_SECRET_KEY`) aborts startup
  unless `CORE_ENV=development`.
- **Error `code` is now catalogued** (CORE-03): every RFC 7807 response carries a `code` from a
  fixed list (`core/tests/fixtures/error_codes.txt`). Codes previously derived from a literal
  message keep their value; codes derived from messages with an interpolated identifier change to
  a stable value; the rate-limit, read-only, body-size and notification-stream responses gain a
  `code`.
- **Connector drivers are no longer in the default image** (CORE-07): Snowflake, BigQuery,
  SQL Server, Oracle, Databricks, MongoDB, RabbitMQ and cloud-blob drivers move to the
  `connectors` extra (build with `--build-arg CORE_EXTRAS=connectors`); Playwright moves to the
  `export` extra used by the export-worker image.
- **`POST /v1/geocode/batch` is deprecated** (CORE-22), sunset 2027-07-01: use
  `POST /v1/geocode/jobs`. Only successful responses carry the `Deprecation`/`Sunset` headers.
- **Single core replica supported in 1.0** (CORE-08): the Helm chart now defaults to
  `core.replicas: 1`; multi-replica HA remains a preview.
- SQLite support is removed from the core (CORE-05): `DATABASE_URL` must be a `postgresql://` URL.
```

- [ ] **Step 4 : Backlog et environnement de test**

- `docs/revue/2026-09-04-backlog.md` : passer à `fermé` (référence « v0.3-B ») toute entrée `REV-nnn`
  ouverte qui porte sur la config éclatée, le code d'erreur dérivé du texte, le harnais SQLite
  (piège SP-43), les pilotes dans l'image, `jobs/common` hors contrat, ou le géocodage synchrone
  (`grep -n "SQLite\|error_code\|os.environ\|jobs/common\|geocode/batch\|qgis_algorithms" docs/revue/2026-09-04-backlog.md`),
  en relisant chaque entrée contre le code (piège n°12) ; mettre à jour le sommaire des compteurs.
  `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` : ligne L12 `jobs/common.py` → fermée.
- `docs/runbooks/2026-10-19-environnement-de-test.md` : une base PostGIS est désormais **requise**
  pour presque tous les tests du cœur (fixture `core_db`, schéma posé par `create_all` une fois par
  session ; recréer la base après une migration qui modifie une table existante).
- `CONTRIBUTING.md` : une phrase pointant vers ce runbook et la fixture `core_db`.
- `CLAUDE.md` § Commandes : ajouter `app/settings.py app/error_codes.py` à la ligne `mypy --strict`.

- [ ] **Step 5 : Mesure à consigner pour le contrôleur** — durée de la suite cœur en CI après
fusion (4 shards) comparée à la référence (~18 min mur) : ~250 fichiers passent de SQLite mémoire
à PostGIS (`TRUNCATE` par test). Noter la mesure dans l'historique d'exécution, pas ici.

- [ ] **Step 6 : Commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/revue/audit-2026-10-16/100-reliquats-partiels.md \
  docs/runbooks/2026-10-19-environnement-de-test.md CONTRIBUTING.md CLAUDE.md core/.mypy-baseline.json
git commit -m "docs: clôture du couloir v0.3-B (config typée, codes d'erreur, PostGIS)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

### Constats du périmètre déjà corrigés ou démentis par le code

- **Reliquat L12 « `jobs/common.py` hors contrat (cycle items/notifications) »** : le cycle n'existe
  plus. Vérifié le 2026-12-06 sur une copie de `pyproject.toml` : insérer `"app.jobs.common"` entre
  `"app.ingestion"` et `"app.notifications"` laisse `lint-imports` à « 2 kept, 0 broken » (et le
  placer sous `app.ratelimit` casse bien le contrat). Les 18 importeurs sont tous au-dessus de la
  couche `app.ingestion` (le plus bas : `app.cdc`). La refonte par injection prévue par
  `100-reliquats-partiels.md` est donc inutile : une ligne, intégrée à la tâche 14.
- **« 114 variables, 284 lectures » (CORE-06)** : 284 lectures confirmées, mais **140 variables**
  distinctes (dont 22 lues par un nom calculé, invisibles au grep littéral : `CORE_*_EGRESS_ALLOWLIST`,
  `CORE_QUOTA_*`, `CORE_PIPELINES_CONNECTOR_*/BLOB_*/HTTP_CALL_*`, `CORE_TILE_PROXY_*`) et 85
  fichiers. Le plan couvre les 140.
- **pydantic-settings** : pas une dépendance directe, mais déjà installée (transitive de `mcp`,
  2.15.0 dans `uv.lock`) ; la tâche 1 la déclare sans changer le verrou.
- **Rétrocompatibilité des codes côté shell** : le shell ne lit **aucun** `code` de premier niveau
  (`grep "code ==="` ne trouve que des codes locaux de la file hors-ligne). Il lit
  `type === "quota-exceeded"` (`shell/src/api/base.ts:94`) et `errors[].code` : tous deux préservés.
- **Fail-fast `DATABASE_URL` (CORE-04)** : délégué à v0.2.1 (non refait) ; seuls les replis de
  `jobs/engine.py:36` et `jobs/__init__.py` sont retirés en tâche 14.

### Constats reportés

- **Normalisation des codes hérités** : ~270 codes reprennent le slug actuel, parfois disgracieux
  (`le_service_de_g_ocodage_est_indisponible`, slugs tronqués à 64 caractères). Les renommer
  casserait d'éventuels clients externes sans gain pour le shell ; décision à prendre au gel de
  contrat v0.6 (ADR de stabilité, `oasdiff`), l'instantané `error_codes.txt` rendant tout
  changement explicite. `type` reste `about:blank` (seul `quota-exceeded` est typé) : hors périmètre.
- **Garde de démarrage « plusieurs réplicas » (CORE-08)** : non faite (YAGNI) ; aucun signal simple
  n'existe depuis un processus. Décision documentée (guide, ADR 0019, Helm à 1 réplica).
- **Valeur d'exemple de Keycloak** (`KC_PASSWORD=KeycloakAdmin_ChangezMoi!`) : jamais vue par le
  cœur, donc non détectable ici ; relève du durcissement du realm (v0.4, SEC-08).
- **Fabrique S3 dupliquée 14 fois (CORE-09)** : les sites sont touchés par la migration de
  configuration mais pas fusionnés (hors périmètre ; une passe dédiée réduirait encore la surface).
- **Image « connecteurs » publiée** : seul l'argument de build existe ; la publier dans
  `release.yml`/`publish-edge.yml` est une décision de release (taille, matrice, signature).
- **Référence générée des variables d'environnement (V12)** : `Settings` la rend triviale à
  générer, mais elle relève du chantier « Docs 1.0 » (v0.6).

### Hypothèses à vérifier en premier par l'implémenteur

1. **État de v0.2.1 au démarrage du couloir** : présence de `CORE_DEFAULT_ROLE`, de la rétention des
   jobs, de la forme du fail-fast `DATABASE_URL` et d'un éventuel `DATABASE_URL` SQLite par défaut
   dans `core/tests/conftest.py`. La tâche 1 (étape 11) et la tâche 6 (étape 4) s'y adaptent ; la
   tâche 14 (étape 6) retire le défaut SQLite du conftest.
2. **Autres couloirs v0.3** : dès la tâche 1, toute nouvelle lecture directe d'`os.environ` dans
   `core/app/` fait échouer `tests/test_settings.py`, et dès la tâche 14 tout test SQLite fait échouer
   `tests/test_postgres_only.py`. Les couloirs qui fusionnent après doivent utiliser
   `get_settings()` et `core_db` (à annoncer par le contrôleur).
3. **Piège n°3** : signatures de `pytest.MonkeyPatch.setenv/delenv` (tâche 1) et de l'événement
   SQLAlchemy `engine_connect` (tâche 9) à vérifier contre les versions installées ; sémantique de
   `${VAR:+…}` dans un `RUN` Docker (tâche 15, shell POSIX de l'image `python:3.12-slim`).
4. **Coût CI** : ~250 fichiers passent sur PostGIS avec un `TRUNCATE … CASCADE` de ~100 tables par
   test. Mesurer la durée des 4 shards après fusion ; si elle explose, passer `_core_schema` à une
   base clonée par module (`CREATE DATABASE … TEMPLATE`) plutôt que de revenir à SQLite.
5. **Comportements révélés par Postgres** (lots B-E) : recherche hybride au lieu du repli `ILIKE`,
   vrais verrous consultatifs, vraie table `procrastinate_jobs` (les `defer` réussissent), typage
   strict. Un écart peut être un vrai défaut de production : le corriger avec un test, le consigner.
6. **Entrées du codemod** (tâche 7) : les chiffres « ~69 fichiers, ~270 codes, 45 manuels » datent
   de `5fdaa877` ; les tâches 2 à 6 et les autres couloirs les font bouger. Le tableau des 45 sites
   de la tâche 8 est à recouper avec `$SCRATCH/codemod-manual.txt`.
