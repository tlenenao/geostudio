# SPDX-License-Identifier: Apache-2.0
"""AUD-046 : le document OpenAPI est un contrat lisible (version réelle, auth, tags)."""

import re
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from app.api_contract import EXPERIMENTAL_PATH_PREFIXES
from app.error_codes import ErrorCode
from app.main import create_app
from scripts.export_openapi import contract_env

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


_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def _contract_schema() -> dict:
    with contract_env():
        return TestClient(create_app()).get("/openapi.json").json()


def _operations(schema: dict):
    for path, ops in schema["paths"].items():
        for method, op in ops.items():
            if method in _METHODS:
                yield path, method, op


def test_experimental_surfaces_are_flagged_and_only_them(core_db):
    for path, method, op in _operations(_contract_schema()):
        experimental = path.startswith(EXPERIMENTAL_PATH_PREFIXES)
        assert op.get("x-experimental", False) is experimental, f"{method.upper()} {path}"
        assert (op.get("x-stability-level") == "alpha") is experimental, f"{method.upper()} {path}"


def test_every_experimental_prefix_matches_a_published_path(core_db):
    paths = _contract_schema()["paths"]
    assert all(any(p.startswith(prefix) for p in paths) for prefix in EXPERIMENTAL_PATH_PREFIXES)


def test_error_catalogue_is_part_of_the_contract(core_db):
    published = _contract_schema()["components"]["schemas"]["ErrorCode"]
    assert published["type"] == "string"
    assert published["enum"] == sorted(code.value for code in ErrorCode)


def test_deprecated_operations_announce_their_sunset(core_db):
    deprecated = [
        (p, m, op) for p, m, op in _operations(_contract_schema()) if op.get("deprecated")
    ]
    assert deprecated, "POST /v1/geocode/batch est dépréciée depuis v0.3 (CORE § 5)"
    for path, method, op in deprecated:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", op.get("x-sunset", "")), (
            f"{method.upper()} {path}"
        )
