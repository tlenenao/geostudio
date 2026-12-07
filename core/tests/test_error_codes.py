# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : codes d'erreur stables, issus d'un catalogue énuméré, indépendants du texte."""

import ast
import pathlib

import pytest
from fastapi.testclient import TestClient

from app.error_codes import ErrorCode
from app.errors import ApiError, code_for_status, problem

CORE = pathlib.Path(__file__).resolve().parents[1]
SNAPSHOT = CORE / "tests/fixtures/error_codes.txt"
APP = CORE / "app"
EXEMPT = {"app/errors.py", "app/appexport/miniserver/main.py"}  # définitions / image séparée


def _modules():
    for path in APP.rglob("*.py"):
        rel = path.relative_to(CORE).as_posix()
        if rel not in EXEMPT:
            yield rel, ast.parse(path.read_text())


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


def test_api_error_code_reaches_the_client(core_db):
    from app.main import create_app

    app = create_app()

    @app.get("/v1/__probe")
    def _probe():
        raise ApiError(409, ErrorCode.CONFLICT, "texte libre, reformulable")

    # Le montage MCP sur « / » capte toute route ajoutée après create_app() : la sonde passe devant.
    app.router.routes.insert(0, app.router.routes.pop())

    body = TestClient(app).get("/v1/__probe").json()
    assert (body["status"], body["code"], body["type"]) == (409, "conflict", "about:blank")


def test_unknown_route_still_answers_not_found(core_db):
    from app.main import create_app

    body = TestClient(create_app()).get("/v1/n-existe-pas").json()
    assert body["code"] == "not_found"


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


def test_no_uncatalogued_http_exception_subclass():
    """Une sous-classe de HTTPException sort sans code (repli sur le statut) : elle doit hériter
    d'ApiError. QuotaExceededError est nommée : son handler dédié pose le code."""
    offenders = [
        f"{rel}:{node.lineno} {node.name}"
        for rel, tree in _modules()
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and node.name != "QuotaExceededError"
        and any(
            (isinstance(b, ast.Name) and b.id == "HTTPException")
            or (isinstance(b, ast.Attribute) and b.attr == "HTTPException")
            for b in node.bases
        )
    ]
    assert not offenders, f"sous-classe de HTTPException sans code catalogué : {offenders}"


def test_geo_limit_errors_carry_their_catalogued_code():
    from app.sharing.geo_limits import GeoLimitRefused, GeoLimitStraddling

    assert GeoLimitRefused().code is ErrorCode.GEO_LIMIT_UNSUPPORTED
    assert GeoLimitStraddling().code is ErrorCode.GEO_LIMIT_STRADDLING
    assert GeoLimitRefused().status_code == GeoLimitStraddling().status_code == 403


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
    offenders = [
        f"{rel}:{node.lineno}"
        for rel, tree in _modules()
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and node.value in ("about:blank", "application/problem+json")
    ]
    assert not offenders, (
        f"réponse RFC 7807 construite à la main (utiliser problem()) : {offenders}"
    )


def test_quota_response_carries_code_and_keeps_its_type(core_db):
    from app.main import create_app
    from app.quotas.service import QuotaExceededError

    app = create_app()

    @app.get("/v1/__quota")
    def _quota():
        raise QuotaExceededError("items", 3, 3, "quota atteint")

    app.router.routes.insert(0, app.router.routes.pop())
    body = TestClient(app).get("/v1/__quota").json()
    assert body["type"] == "quota-exceeded"  # consommé par shell/src/api/base.ts
    assert body["code"] == "quota_exceeded"
    assert (body["quota"], body["current"], body["limit"]) == ("items", 3, 3)
