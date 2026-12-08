# SPDX-License-Identifier: Apache-2.0
"""CORE-06 : configuration lue une seule fois dans un objet typé, validée au démarrage."""

import ast
import os
import pathlib
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.settings import (
    Settings,
    env_names,
    get_settings,
    reject_example_values,
    reset_settings,
)

CORE = pathlib.Path(__file__).resolve().parents[1]
APP = CORE / "app"

# Lecteurs légitimes d'os.environ : l'objet lui-même, et le mini-serveur de l'export autoporté
# (image séparée, deploy/appexport-standalone/Dockerfile, qui ne charge pas toute l'app).
ENVIRON_READERS_ALLOWED = frozenset({"app/settings.py", "app/appexport/miniserver/main.py"})


def environ_reads(tree: ast.AST) -> int:
    """Nombre de lectures de configuration dans l'environnement : `getenv(...)`,
    `environ.get/items/keys/values(...)`, `environ[...]`, `"X" in environ`, `for … in environ`,
    sous tous les alias (`import os as o`, `from os import getenv, environ as e`). Les écritures
    (`environ.setdefault`, `environ[k] = v`) et les copies de sous-processus ne comptent pas.
    Cliquet contre l'oubli, pas une barrière : `__import__("os")` le contourne."""
    os_names, from_os = set(), {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            os_names |= {a.asname or a.name for a in n.names if a.name == "os"}
        elif isinstance(n, ast.ImportFrom) and n.module == "os":
            from_os |= {a.asname or a.name: a.name for a in n.names}

    def is_environ(node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return from_os.get(node.id) == "environ"
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "environ"
            and isinstance(node.value, ast.Name)
            and node.value.id in os_names | {"os"}
        )

    def is_getenv(node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return from_os.get(node.id) == "getenv"
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "getenv"
            and isinstance(node.value, ast.Name)
            and node.value.id in os_names | {"os"}
        )

    count = 0
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            count += is_getenv(f) or (
                isinstance(f, ast.Attribute)
                and f.attr in {"get", "items", "keys", "values"}
                and is_environ(f.value)
            )
        elif isinstance(n, ast.Subscript):
            count += isinstance(n.ctx, ast.Load) and is_environ(n.value)
        elif isinstance(n, ast.Compare):
            count += any(
                isinstance(op, ast.In | ast.NotIn) and is_environ(c)
                for op, c in zip(n.ops, n.comparators, strict=True)
            )
        elif isinstance(n, ast.For | ast.comprehension):
            count += is_environ(n.iter)
    return count


def test_env_reads_go_through_settings():
    unexpected = {
        path.relative_to(CORE).as_posix()
        for path in APP.rglob("*.py")
        if environ_reads(ast.parse(path.read_text()))
    } - ENVIRON_READERS_ALLOWED
    assert not unexpected, (
        f"lecture directe d'os.environ hors app/settings.py : {sorted(unexpected)}. "
        "Déclarer la variable dans app.settings.Settings et lire get_settings().<nom>."
    )


@pytest.mark.parametrize(
    "source",
    [
        "import os\nos.getenv('X')",
        "from os import getenv\ngetenv('X')",
        "from os import getenv as g\ng('X')",
        "from os import environ\nenviron.get('X')",
        "from os import environ as e\ne['X']",
        "import os as o\no.getenv('X')",
        "import os as o\no.environ['X']",
        "import os\n'X' in os.environ",
        "import os\n'X' not in os.environ",
        "import os\nfor k, v in os.environ.items(): pass",
        "import os\n[k for k in os.environ]",
    ],
)
def test_environ_guard_catches_every_read_form(source):
    assert environ_reads(ast.parse(source)) >= 1


@pytest.mark.parametrize(
    "source",
    [
        "import os\nos.environ.setdefault('X', '1')",
        "import os\nos.environ['X'] = '1'",
        "import os\nenv = {**os.environ}",
        "environ = {}\nenviron.get('X')",
    ],
)
def test_environ_guard_ignores_writes_and_copies(source):
    assert environ_reads(ast.parse(source)) == 0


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
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "beaucoup")
    with pytest.raises(ValidationError, match="core_upload_max_bytes"):
        Settings()


@pytest.mark.parametrize(
    "origin",
    ["example.com", "http://example.com", "https://example.com/js", "https://example.com:443"],
)
def test_invalid_extension_trusted_origins_are_refused(monkeypatch, origin):
    # Revue T11 : une entrée mal formée ne correspondrait jamais ; refus clair au démarrage.
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", f"https://ok.org,{origin}")
    with pytest.raises(ValidationError, match="core_extensions_trusted_origins"):
        Settings()


def test_extension_trusted_origins_are_normalized(monkeypatch):
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", " https://A.org/ ,, https://b.org:8443")
    assert Settings().core_extensions_trusted_origins == "https://a.org,https://b.org:8443"


def test_destructive_downgrade_flag_accepts_only_one(monkeypatch):
    # Lecture historique `== "1"` : toute autre valeur est fausse, sans erreur.
    for raw, expected in (("1", True), ("true", False), ("peut-etre", False), ("", False)):
        monkeypatch.setenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", raw)
        assert Settings().geostudio_allow_destructive_downgrade is expected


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


def test_create_app_refuses_example_values(core_db, monkeypatch):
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
        pytest.skip("le mini-serveur n'importe pas encore app.settings (tâche 5)")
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
        ("CORE_QUOTAS_ENABLED", "1", "core_quotas_enabled", False),
        ("CORE_QUOTAS_ENABLED", "TRUE", "core_quotas_enabled", True),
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


def test_quota_limits_are_validated_at_startup(monkeypatch):
    monkeypatch.setenv("CORE_QUOTA_MAX_STORAGE_BYTES_PER_TENANT", "10GB")
    with pytest.raises(ValidationError, match="core_quota_max_storage_bytes_per_tenant"):
        get_settings()


def test_quota_limit_comes_from_settings(monkeypatch):
    from app.quotas.service import max_items_per_tenant

    monkeypatch.setenv("CORE_QUOTA_MAX_ITEMS_PER_TENANT", "12")
    assert max_items_per_tenant() == 12


def test_quota_limit_empty_means_unlimited_and_blank_padding_is_tolerated(monkeypatch):
    from app.quotas.service import max_items_per_tenant, max_users_per_tenant

    monkeypatch.setenv("CORE_QUOTA_MAX_ITEMS_PER_TENANT", "")
    monkeypatch.setenv("CORE_QUOTA_MAX_USERS_PER_TENANT", " 7 ")
    assert max_items_per_tenant() is None
    assert max_users_per_tenant() == 7


def test_required_storage_and_url_settings_keep_their_keyerror(monkeypatch):
    for name in ("PUBLIC_BASE_URL", "SHELL_BASE_URL", "APPEXPORT_RUNTIME_DIR", "S3_ENDPOINT_URL"):
        monkeypatch.delenv(name, raising=False)
        with pytest.raises(KeyError, match=name):
            get_settings().required(name.lower())


def test_upload_limit_zero_is_refused_and_empty_is_default(monkeypatch):
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "")
    assert get_settings().core_upload_max_bytes == 512 * 1024 * 1024
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "0")
    with pytest.raises(ValidationError, match="core_upload_max_bytes"):
        get_settings()


def test_audit_retention_comes_from_settings(monkeypatch):
    from app.audit.retention import retention_days
    from app.settings import reset_settings

    monkeypatch.setenv("CORE_AUDIT_RETENTION_DAYS", "-3")
    reset_settings()
    try:
        assert retention_days() == 0  # borne basse conservée
    finally:
        monkeypatch.undo()
        reset_settings()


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


@pytest.mark.parametrize("name", ["CORE_OWS_ENABLED", "CORE_OWS_WMS_ENABLED"])
def test_ows_flags_are_true_only(monkeypatch, name):
    monkeypatch.setenv(name, "yes")
    assert getattr(get_settings(), name.lower()) is False
    reset_settings()
    monkeypatch.setenv(name, "TRUE")
    assert getattr(get_settings(), name.lower()) is True


def test_ogc_read_services_are_on_by_default(monkeypatch):
    """GEO-11 / ADR 0033 : défaut interopérable en lecture ; publication par collection."""
    monkeypatch.delenv("CORE_OWS_ENABLED", raising=False)
    monkeypatch.delenv("CORE_OWS_WMS_ENABLED", raising=False)
    s = get_settings()
    assert s.core_ows_enabled is True
    assert s.core_ows_wms_enabled is True


def test_lake_flags_keep_one_or_true_semantics(monkeypatch):
    monkeypatch.setenv("CORE_LAKE_SNAPSHOT_ENABLED", "yes")
    monkeypatch.setenv("CORE_CDC_COMPACTION_MONTHLY", "1")
    s = get_settings()
    assert s.core_lake_snapshot_enabled is False and s.core_cdc_compaction_monthly is True


def test_empty_geocoding_url_stays_empty(monkeypatch):
    monkeypatch.setenv("CORE_GEOCODING_URL", "")
    assert get_settings().core_geocoding_url == ""


# Variables dont la chaîne vide avait, avant CORE-06, un sens distinct de « absente » (relevé sur
# les lectures `os.environ.get` retirées par CORE-06). Toute entrée ajoutée ou retirée de
# `_KEEP_EMPTY` doit l'être ici aussi, avec sa raison.
KEEP_EMPTY_EXPECTED = {
    "core_trusted_proxies": "vide = aucun proxy de confiance",
    "core_geocoding_url": "vide = géocodage désactivé",
    "core_llm_provider": "vide = non configuré (503 lisible, pas le faux fournisseur)",
    "core_geocoding_egress_allowlist": "vide = seules les plages internes bloquées",
    "core_embedding_provider": "vide = fournisseur inconnu (erreur), pas les embeddings factices",
}


def test_keep_empty_list_is_pinned():
    from app.settings import _KEEP_EMPTY

    assert set(_KEEP_EMPTY) == set(KEEP_EMPTY_EXPECTED)


@pytest.mark.parametrize("field", sorted(KEEP_EMPTY_EXPECTED))
def test_keep_empty_field_stays_empty(monkeypatch, field):
    monkeypatch.setenv(field.upper(), "")
    assert getattr(get_settings(), field) == ""


def test_empty_embedding_provider_is_refused_not_the_fake_provider(monkeypatch):
    from app.search.providers import get_embedding_provider

    monkeypatch.setenv("CORE_EMBEDDING_PROVIDER", "")
    with pytest.raises(ValueError, match="unknown CORE_EMBEDDING_PROVIDER"):
        get_embedding_provider()


def test_empty_llm_provider_is_not_the_fake_provider(monkeypatch):
    from app.copilot.llm_provider import LLMNotConfiguredError, get_llm_provider

    monkeypatch.setenv("CORE_LLM_PROVIDER", "")
    with pytest.raises(LLMNotConfiguredError):
        get_llm_provider()


def test_empty_geocoding_egress_allowlist_drops_the_default(monkeypatch):
    from app.egress_guard import allowlist

    monkeypatch.setenv("CORE_GEOCODING_EGRESS_ALLOWLIST", "")
    assert allowlist("CORE_GEOCODING_EGRESS_ALLOWLIST") == set()
    monkeypatch.delenv("CORE_GEOCODING_EGRESS_ALLOWLIST")
    assert allowlist("CORE_GEOCODING_EGRESS_ALLOWLIST") == {"data.geopf.fr"}
