# SPDX-License-Identifier: Apache-2.0
"""AUD-046 : le document OpenAPI est un contrat lisible (version réelle, auth, tags)."""

import re
import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from app.error_codes import ErrorCode
from app.main import create_app
from scripts.export_openapi import FLAG_FUNCTIONS, contract_env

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


# Préversions déclarées (ADR 0030, « à valider par Tanguy ») : toujours montées, hors gel.
PREVIEW_PREFIXES = ("/v1/extensions", "/v1/routing")


def _segment_match(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def _default_paths(monkeypatch) -> set[str]:
    """Chemins montés par un déploiement par défaut : tous les interrupteurs éteints, ETL allumé
    (défaut du compose, D8)."""
    from app.settings import reset_settings

    for name in FLAG_FUNCTIONS.values():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CORE_ETL_ENABLED", "true")
    reset_settings()
    try:
        return set(TestClient(create_app()).get("/openapi.json").json()["paths"])
    finally:
        monkeypatch.undo()
        reset_settings()


def test_experimental_is_exactly_flag_gated_plus_declared_previews(core_db, monkeypatch):
    """Critère de l'ADR 0030 : expérimental = montée seulement par un interrupteur éteint par
    défaut, ou préversion déclarée. Un nouveau routeur sous interrupteur non marqué `experimental()`
    fait échouer ce test."""
    schema = _contract_schema()
    flag_only = set(schema["paths"]) - _default_paths(monkeypatch)
    assert flag_only, "le diff de montage est vide : le test ne prouve plus rien"
    marked = set()
    for path, method, op in _operations(schema):
        is_marked = op.get("x-experimental", False)
        assert (op.get("x-stability-level") == "alpha") is bool(is_marked), f"{method} {path}"
        if is_marked:
            marked.add(path)
    expected = flag_only | {
        p for p in schema["paths"] if any(_segment_match(p, q) for q in PREVIEW_PREFIXES)
    }
    assert marked == expected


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
