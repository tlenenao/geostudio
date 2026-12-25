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
    assert "security" not in schema  # ADR 0044 § 1 : dérivé par opération, plus de global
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
PREVIEW_PREFIXES = ("/v1/extensions", "/v1/referentiels", "/v1/routing")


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
    # ADR 0030 : enum EXTENSIBLE (oasdiff ne signale pas l'ajout d'un code) ; un `enum` fermé
    # réintroduirait une rupture à chaque nouveau code.
    assert "enum" not in published
    assert published["x-extensible-enum"] == sorted(code.value for code in ErrorCode)


def test_deprecated_operations_announce_their_sunset(core_db):
    deprecated = [
        (p, m, op) for p, m, op in _operations(_contract_schema()) if op.get("deprecated")
    ]
    assert deprecated, "POST /v1/geocode/batch est dépréciée depuis v0.3 (CORE § 5)"
    for path, method, op in deprecated:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", op.get("x-sunset", "")), (
            f"{method.upper()} {path}"
        )


ANONYMOUS_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "anonymous_operations.txt"


def _security_by_operation(schema: dict) -> dict[str, list]:
    return {f"{m.upper()} {p}": op.get("security") for p, m, op in _operations(schema)}


def test_security_is_derived_per_operation(core_db):
    """ADR 0044 § 1 (#312) : chaque opération dit son exigence réelle, dérivée du graphe de
    dépendances ; aucune n'expose plus l'en-tête `authorization` comme paramètre libre."""
    schema = _contract_schema()
    assert "security" not in schema
    security = _security_by_operation(schema)
    assert None not in security.values(), [k for k, v in security.items() if v is None]
    bearer, anonymous = {"bearerAuth": []}, {}
    assert security["GET /health"] == []
    assert security["GET /v1/me"] == [bearer]
    assert security["GET /v1/schemas/widgets"] == [bearer, anonymous]
    assert security["GET /v1/configs/by-item/{item_id}"] == [
        bearer,
        {"shareLinkToken": []},
        anonymous,
    ]
    assert security["GET /v1/admin-tools/verify"] == [{"adminSession": []}]
    assert security["POST /v1/pipelines/{item_id}/trigger"] == [{"pipelineTriggerToken": []}]
    assert security["GET /v1/share-links/{token}"] == []
    assert security["POST /v1/public/submit/{token}"] == []
    schemes = schema["components"]["securitySchemes"]
    assert schemes["shareLinkToken"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-Share-Link-Token",
    }
    assert schemes["adminSession"] == {
        "type": "apiKey",
        "in": "cookie",
        "name": "__Host-gs_admin_session",
    }
    assert (schemes["pipelineTriggerToken"]["type"], schemes["pipelineTriggerToken"]["scheme"]) == (
        "http",
        "bearer",
    )
    exposed = [
        f"{m.upper()} {p}"
        for p, m, op in _operations(schema)
        for param in op.get("parameters", [])
        if param["in"] == "header" and param["name"].lower() == "authorization"
    ]
    assert exposed == []


def test_anonymous_operations_are_pinned(core_db):
    """ADR 0044 § 1 : tout élargissement de l'accès anonyme casse la CI. N'éditer la fixture
    (`MÉTHODE /chemin`, triée) qu'après revue de l'opération ajoutée."""
    assert _anonymous_operations() == ANONYMOUS_FIXTURE.read_text().splitlines()


def _anonymous_operations() -> list[str]:
    return sorted(
        k for k, v in _security_by_operation(_contract_schema()).items() if v == [] or {} in v
    )


_PROBLEM = {"application/problem+json": {"schema": {"$ref": "#/components/schemas/ProblemDetails"}}}


def test_errors_are_documented_as_rfc7807(core_db):
    """ADR 0044 § 2 (#310) : toute erreur documentée a la forme servie (`problem()`), jamais
    `HTTPValidationError` ; `default` global, 401/403 dérivés de `security`."""
    import json

    from app.errors import problem

    schema = _contract_schema()
    schemas = schema["components"]["schemas"]
    assert "HTTPValidationError" not in schemas and "ValidationError" not in schemas
    assert "HTTPValidationError" not in json.dumps(schema)
    details = schemas["ProblemDetails"]
    assert details["properties"]["code"] == {"$ref": "#/components/schemas/ErrorCode"}
    assert details["properties"]["detail"]["type"] == "string"
    assert set(details["properties"]["errors"]["items"]["properties"]) == {
        "field",
        "code",
        "message",
    }
    assert details["additionalProperties"] is True
    served = json.loads(problem(422, ErrorCode.VALIDATION_FAILED, "x", errors=[]).body)
    assert set(details["required"]) <= set(served)

    wrong = []
    for path, method, op in _operations(schema):
        key, responses, security = f"{method.upper()} {path}", op["responses"], op["security"]
        if responses.get("default", {}).get("content") != _PROBLEM:
            wrong.append(f"{key} default")
        wrong += [
            f"{key} {status}"
            for status, resp in responses.items()
            if status.startswith("4") and resp.get("content") != _PROBLEM
        ]
        if ("401" in responses) != (security != []):
            wrong.append(f"{key} 401")
        if ("403" in responses) != (security != [] and {} not in security):
            wrong.append(f"{key} 403")
    assert wrong == []

    paths = schema["paths"]
    assert {"401", "403"}.isdisjoint(paths["/health"]["get"]["responses"])
    assert {"401", "403"} <= set(paths["/v1/me"]["get"]["responses"])
    widgets = paths["/v1/schemas/widgets"]["get"]["responses"]
    assert "401" in widgets and "403" not in widgets
    items = paths["/v1/collections/{collection_id}/items"]["get"]["responses"]
    assert items["400"]["content"] == _PROBLEM and "422" not in items
