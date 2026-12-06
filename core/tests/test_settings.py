# SPDX-License-Identifier: Apache-2.0
"""CORE-06 : configuration lue une seule fois dans un objet typé, validée au démarrage."""

import ast
import os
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
        "app/alerts/jobs.py",
        "app/analytics/duckdb_conn.py",
        "app/analytics/export.py",
        "app/appexport/bundler.py",
        "app/appexport/jobs.py",
        "app/appexport/routes.py",
        "app/attachments/routes.py",
        "app/audit/retention.py",
        "app/audit/store.py",
        "app/cdc/jobs.py",
        "app/cdc/main.py",
        "app/collections/routes.py",
        "app/compliance/jobs.py",
        "app/compliance/journal.py",
        "app/compliance/orphans.py",
        "app/compliance/purge.py",
        "app/compliance/replay.py",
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
        "app/items/routes.py",
        "app/job_timeouts.py",
        "app/jobs/__init__.py",
        "app/jobs/engine.py",
        "app/jobs/recovery.py",  # v0.2.1 (CORE_JOBS_RETENTION_DAYS), migré en tâche 6
        "app/mapicons/routes.py",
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
        "app/quotas/service.py",
        "app/raster/jobs.py",
        "app/raster/publish.py",
        "app/raster/routes.py",
        "app/raster/service.py",
        "app/reports/jobs.py",
        "app/reports/routes.py",
        "app/routing/client.py",
        "app/search/providers.py",
        "app/terrain3d/jobs.py",
        "app/terrain3d/routes.py",
        "app/tile_proxy.py",
        "app/tileset3d/jobs.py",
        "app/tileset3d/routes.py",
        "app/users/repository.py",  # v0.2.1 (CORE_DEFAULT_ROLE), migré en tâche 6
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
    # Variables ajoutées par v0.2.1 (URG).
    assert s.core_default_role == ""
    assert s.core_jobs_retention_days == 30
    assert s.core_db_api_statement_timeout_ms == 60000
    assert s.core_db_api_idle_tx_timeout_ms == 300000


def test_empty_value_means_default(monkeypatch):
    # Même sémantique que `${VAR:-défaut}` du compose : une valeur vide n'écrase pas le défaut.
    monkeypatch.setenv("CORE_AUTH_MODE", "")
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "")
    s = Settings()
    assert s.core_auth_mode == "oidc"
    assert s.core_upload_max_bytes == 512 * 1024 * 1024


def test_invalid_values_are_refused(monkeypatch):
    monkeypatch.setenv("CORE_OWS_ENABLED", "peut-etre")
    with pytest.raises(ValidationError, match="core_ows_enabled"):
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


def test_standalone_image_installs_pydantic_settings_when_miniserver_needs_it(tmp_path):
    """Jumelle (piège n°14) : l'image de l'export autoporté n'installe que 5 paquets ; dès que le
    mini-serveur importe app.settings (via app.analytics.duckdb_conn), pydantic-settings doit y
    être, à la version du verrou (AUD-181)."""
    # Le mini-serveur lit son manifeste et monte son runtime à l'import : un dossier
    # contenant un manifeste vide suffit à la sonde.
    (tmp_path / "manifest.json").write_text('{"collections": []}')
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, app.appexport.miniserver.main; print('app.settings' in sys.modules)",
        ],
        cwd=CORE,
        capture_output=True,
        text=True,
        check=True,
        env={
            **os.environ,
            "APPEXPORT_STANDALONE_DATA_DIR": str(tmp_path),
            "APPEXPORT_STANDALONE_RUNTIME_DIR": str(tmp_path),
        },
    )
    if probe.stdout.strip() != "True":
        return
    dockerfile = (CORE.parent / "deploy/appexport-standalone/Dockerfile").read_text()
    lock = (CORE / "uv.lock").read_text()
    version = lock.split('name = "pydantic-settings"\nversion = "', 1)[1].split('"', 1)[0]
    assert f"pydantic-settings=={version}" in dockerfile


def test_worker_import_refuses_example_values():
    """Le worker (`procrastinate --app app.jobs.app`) ne passe jamais par create_app()."""
    probe = subprocess.run(
        [sys.executable, "-c", "import app.jobs"],
        cwd=CORE,
        capture_output=True,
        text=True,
        env={**os.environ, "CORE_ENV": "production", "S3_SECRET_KEY": "MinioSecret_ChangezMoi123"},
    )
    assert probe.returncode != 0
    assert "S3_SECRET_KEY" in probe.stderr and "MinioSecret" not in probe.stderr


def test_capability_flags_are_read_through_settings(monkeypatch):
    from app.auth.dependency import is_etl_enabled, is_external_basemaps_enabled

    monkeypatch.setenv("CORE_ETL_ENABLED", "TRUE")
    assert is_etl_enabled() is True
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    assert is_external_basemaps_enabled() is False


def test_master_key_still_raises_keyerror_when_absent(monkeypatch):
    from app.secrets.crypto import load_master_key

    monkeypatch.delenv("CORE_SECRETS_MASTER_KEY", raising=False)
    with pytest.raises(KeyError, match="CORE_SECRETS_MASTER_KEY"):
        load_master_key()


@pytest.mark.parametrize(
    ("var", "value", "attr", "expected"),
    [
        ("CORE_ETL_ENABLED", "1", "core_etl_enabled", False),  # seul « true » active
        ("CORE_READ_ONLY_MODE", "yes", "core_read_only_mode", False),
        ("CORE_MCP_STATELESS", "on", "core_mcp_stateless", False),
        ("CORE_PUBLIC_SUBMIT_POW_DISABLED", "1", "core_public_submit_pow_disabled", True),
        ("CORE_PUBLIC_SUBMIT_POW_DISABLED", "true", "core_public_submit_pow_disabled", False),
        ("CORE_EXTERNAL_BASEMAPS_ENABLED", " False ", "core_external_basemaps_enabled", False),
        ("CORE_EXTERNAL_BASEMAPS_ENABLED", "0", "core_external_basemaps_enabled", True),
    ],
)
def test_flag_semantics_unchanged(monkeypatch, var, value, attr, expected):
    monkeypatch.setenv(var, value)
    assert getattr(get_settings(), attr) is expected


def test_empty_trusted_proxies_means_none(monkeypatch):
    from app.main import trusted_proxy_hosts

    monkeypatch.setenv("CORE_TRUSTED_PROXIES", "")
    assert trusted_proxy_hosts() == ""
    monkeypatch.delenv("CORE_TRUSTED_PROXIES")
    assert "10.0.0.0/8" in trusted_proxy_hosts()
