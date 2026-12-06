# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : codes d'erreur stables, issus d'un catalogue énuméré, indépendants du texte."""

import pathlib

import pytest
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

    # Le montage MCP sur « / » capte toute route ajoutée après create_app() : la sonde passe devant.
    app.router.routes.insert(0, app.router.routes.pop())

    body = TestClient(app).get("/v1/__probe").json()
    assert (body["status"], body["code"], body["type"]) == (409, "conflict", "about:blank")


def test_unknown_route_still_answers_not_found():
    from app.main import create_app

    body = TestClient(create_app()).get("/v1/n-existe-pas").json()
    assert body["code"] == "not_found"
