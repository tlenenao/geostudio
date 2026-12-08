# SPDX-License-Identifier: Apache-2.0
"""CORE-02 / GEO-02 : le contrat publié décrit TOUTES les surfaces, flags allumés."""

import ast
import json
import os
import pathlib
import subprocess
import sys

from app.settings import Settings
from scripts.export_openapi import (
    CONTRACT_ENV,
    FLAG_FUNCTIONS,
    NON_ROUTER_FLAGS,
    contract_env,
    main,
)

CORE = pathlib.Path(__file__).resolve().parents[1]

FLAGGED_PREFIXES = (
    "/v1/pipelines",
    "/v1/export",
    "/v1/app-exports",
    "/v1/ows/wfs",
    "/v1/ows/wms",
    "/v1/tileset3d",
    "/v1/terrain3d",
    "/v1/raster",
    "/v1/copilot",
    "/v1/admin-tools",
)


def test_main_writes_valid_openapi_json(tmp_path):
    output = tmp_path / "openapi.json"
    main(str(output))
    schema = json.loads(output.read_text())
    assert schema["openapi"].startswith("3.")
    for path in ("/v1/configs", "/v1/me", "/health"):
        assert path in schema["paths"]


def test_export_publishes_every_flagged_surface(tmp_path):
    output = tmp_path / "openapi.json"
    main(str(output))
    paths = json.loads(output.read_text())["paths"]
    missing = [p for p in FLAGGED_PREFIXES if not any(k.startswith(p) for k in paths)]
    assert missing == []


def test_every_router_guard_of_main_is_turned_on_by_the_export():
    """Un nouveau `if is_x_enabled(): v1_router.include_router(...)` dans le montage des
    routeurs (app/bootstrap/wiring.py, CORE-10) sans entrée dans FLAG_FUNCTIONS ferait
    disparaître sa surface du contrat publié (CORE-02)."""
    tree = ast.parse((CORE / "app/bootstrap/wiring.py").read_text())
    guards: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and any("include_router" in ast.unparse(s) for s in node.body):
            guards |= {ast.unparse(c.func) for c in ast.walk(node.test) if isinstance(c, ast.Call)}
    assert guards == set(FLAG_FUNCTIONS)
    assert set(FLAG_FUNCTIONS.values()) <= set(CONTRACT_ENV)


def test_every_enabled_switch_is_covered_or_explicitly_exempt():
    """Un nouvel interrupteur `CORE_*_ENABLED` de Settings doit être allumé par l'export ou
    exempté avec une raison : sinon sa surface manquerait au contrat sans que personne le voie."""
    switches = {
        name.upper()
        for name, field in Settings.model_fields.items()
        if name.endswith("_enabled") and field.annotation is bool
    }
    assert switches - set(CONTRACT_ENV) - set(NON_ROUTER_FLAGS) == set()
    assert set(NON_ROUTER_FLAGS) <= switches


def test_contract_env_is_restored(monkeypatch):
    monkeypatch.delenv("CORE_ETL_ENABLED", raising=False)
    monkeypatch.setenv("CORE_OWS_ENABLED", "false")
    with contract_env():
        assert os.environ["CORE_ETL_ENABLED"] == "true"
        assert os.environ["CORE_OWS_ENABLED"] == "true"
    assert "CORE_ETL_ENABLED" not in os.environ
    assert os.environ["CORE_OWS_ENABLED"] == "false"


def test_export_runs_without_database_url(tmp_path):
    """Incantation CI api-types-drift : ni DATABASE_URL ni S3_PUBLIC_ENDPOINT_URL."""
    env = {
        k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "S3_PUBLIC_ENDPOINT_URL")
    }
    env["PYTHONPATH"] = "."
    out = tmp_path / "o.json"
    r = subprocess.run(
        [sys.executable, "scripts/export_openapi.py", str(out)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stderr[-800:]
