# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def test_unhandled_exception_returns_problem_json(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    app = create_app()

    @app.get("/__boom")
    def boom():
        raise ValueError("kaboom")

    # create_app() monte le serveur MCP en Mount("/") avant de retourner ;
    # un Mount à la racine matche tout chemin en Match.FULL (préfixe "/")
    # et intercepte donc toute route ajoutée après lui dans la table de
    # routage — la nouvelle route doit être déplacée avant ce montage pour
    # être effectivement atteinte par TestClient.
    app.router.routes.insert(0, app.router.routes.pop())

    client = TestClient(app, raise_server_exceptions=False)
    # /__boom est ajoutée directement sur app.router (pas sur v1_router) par
    # ce test — elle vit donc à la racine, jamais sous /v1.
    response = client.get("/__boom")
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["status"] == 500
    assert body["title"]
    assert body["detail"] == "internal server error"
    assert "kaboom" not in response.text  # jamais fuiter le message interne


def test_plain_http_exception_returns_problem_json(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    client = TestClient(create_app())
    response = client.get("/v1/collections/does-not-exist/items/does-not-exist")
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["status"] == response.status_code
    assert isinstance(body["detail"], str)
    assert "errors" not in body  # pas de validation structurée sur ce chemin


def test_validation_exception_carries_top_level_errors(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    # get_duckdb_connection_factory (non overridé, pas de dependency_overrides
    # ici) exige ces trois variables ; open_connection() ne fait que poser de
    # la config DuckDB in-process, aucun accès réseau réel n'est déclenché
    # avant que le SQL invalide n'échoue au sandbox.
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "test")
    monkeypatch.setenv("S3_SECRET_KEY", "test")
    client = TestClient(create_app())
    # /analytics/sql exige get_current_user (Bearer requis) ; en mode mock
    # le contenu du jeton n'est pas vérifié, seul le préfixe "Bearer " l'est.
    response = client.post(
        "/v1/analytics/sql",
        json={"sql": "not valid sql at all"},
        headers={"Authorization": "Bearer mock"},
    )
    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert isinstance(body["detail"], str)  # jamais un dict désormais
    assert isinstance(body["errors"], list)
    assert body["errors"][0]["field"] == "sql"


def test_out_of_range_or_nul_query_values_are_422_not_500_sec_12(core_db, monkeypatch):
    # DAST (SEC-12) : un entier au-delà de bigint ou un octet NUL atteignaient Postgres
    # (DataError, classe SQLSTATE 22) et sortaient en 500.
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    client = TestClient(create_app(), raise_server_exceptions=False)
    h = {"Authorization": "Bearer dast"}
    big = client.get("/v1/notifications?page=9223372036854775808&pageSize=20", headers=h)
    assert big.status_code == 422, big.text
    assert big.json()["code"] == "validation_failed"
    nul = client.get("/v1/items/facets", params={"q": "a\x00b"}, headers=h)
    assert nul.status_code == 422, nul.text


@pytest.mark.parametrize(("sqlstate", "status"), [("22012", 500), ("22P02", 422)])
def test_server_side_data_errors_stay_500(monkeypatch, sqlstate, status):
    """Revue finale sec (Minor 2) : seuls les SQLSTATE d'entrée deviennent 422 ; une
    division par zéro produite par le serveur reste un bogue visible (500)."""
    import sqlalchemy

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    app = create_app()

    class _Orig(Exception):
        pass

    orig = _Orig("boom")
    orig.sqlstate = sqlstate

    def _boom():
        raise sqlalchemy.exc.DataError("SELECT 1/0", {}, orig)

    app.add_api_route("/__data_error", _boom)
    app.router.routes.insert(0, app.router.routes.pop())  # avant les montages attrape-tout

    response = TestClient(app, raise_server_exceptions=False).get("/__data_error")
    assert response.status_code == status, response.text
