# SPDX-License-Identifier: Apache-2.0
"""AUD-046 : le document OpenAPI est un contrat lisible (version réelle, auth, tags)."""

import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_openapi_contract(core_db):
    schema = TestClient(create_app()).get("/openapi.json").json()
    assert schema["info"]["version"] == tomllib.loads(PYPROJECT.read_text())["project"]["version"]
    assert "Authentification" in schema["info"]["description"]
    bearer = schema["components"]["securitySchemes"]["bearerAuth"]
    assert (bearer["type"], bearer["scheme"]) == ("http", "bearer")
    assert {"bearerAuth": []} in schema["security"]
    untagged = [
        f"{method.upper()} {path}"
        for path, ops in schema["paths"].items()
        for method, op in ops.items()
        if isinstance(op, dict) and not op.get("tags")
    ]
    assert untagged == []


def test_runtime_version_falls_back_to_pyproject_never_dev(core_db, monkeypatch):
    """SHELL-19 : la barre d'état affiche /v1/me.version ; sans GEOSTUDIO_VERSION elle
    affichait « vdev »."""
    from app.main import _core_version, create_app

    monkeypatch.delenv("GEOSTUDIO_VERSION", raising=False)
    assert create_app().version == _core_version() != "dev"
    monkeypatch.setenv("GEOSTUDIO_VERSION", "v9.8.7")
    assert create_app().version == "9.8.7"
