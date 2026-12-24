# SPDX-License-Identifier: Apache-2.0
"""Z08 (REV-405) : sous charge, le pool de l'API et ses bornes de requête rendent un 503
réessayable (`database_busy`, Retry-After), jamais un 500 ; le pool se vide après la rafale et
le SET LOCAL de l'API ne survit pas à sa transaction (PgBouncer partage les backends)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
import sqlalchemy.exc
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app.bootstrap.errors import register_exception_handlers
from app.db import make_engine


def _client(engine: Engine) -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/sleep/{seconds}")
    def _sleep(seconds: float) -> dict[str, bool]:
        with engine.connect() as conn:
            conn.execute(text("SELECT pg_sleep(:s)"), {"s": seconds})
        return {"ok": True}

    return TestClient(app, raise_server_exceptions=False)


def _assert_busy(response) -> None:
    assert response.status_code == 503, response.text
    assert response.json()["code"] == "database_busy"
    assert response.headers["Retry-After"] == "5"


@pytest.mark.postgis
def test_a_statement_over_the_api_bound_is_a_retryable_503(test_db_url):
    engine = make_engine(test_db_url, statement_timeout_ms=150)
    try:
        _assert_busy(_client(engine).get("/sleep/2"))
    finally:
        engine.dispose()


@pytest.mark.postgis
def test_a_burst_beyond_the_pool_gets_503_and_the_pool_drains(test_db_url):
    """Rafale de 8 requêtes sur un pool d'une connexion : celles qui n'obtiennent pas de
    connexion à temps répondent 503, aucune 500, et rien ne reste emprunté ni ouvert en
    transaction après la rafale."""
    engine = make_engine(
        test_db_url, statement_timeout_ms=5000, pool_size=1, max_overflow=0, pool_timeout=0.2
    )
    client = _client(engine)
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(lambda _: client.get("/sleep/0.5"), range(8)))
        statuses = sorted(r.status_code for r in responses)
        assert set(statuses) == {200, 503}, statuses
        for r in responses:
            if r.status_code == 503:
                _assert_busy(r)
        assert engine.pool.checkedout() == 0  # type: ignore[attr-defined]
        with engine.connect() as conn:
            idle_tx = conn.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND state LIKE 'idle in transaction%' AND pid <> pg_backend_pid()"
                )
            ).scalar_one()
        assert idle_tx == 0
    finally:
        engine.dispose()


@pytest.mark.postgis
def test_the_api_bound_does_not_outlive_its_transaction(test_db_url):
    """Le même backend, rendu par PgBouncer à un autre client (worker), retrouve le défaut
    de son rôle : SET LOCAL seulement, jamais SET de session."""
    engine = make_engine(test_db_url, statement_timeout_ms=150, pool_size=1, max_overflow=0)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SHOW statement_timeout")).scalar_one() == "150ms"
            conn.commit()
        raw = engine.raw_connection()  # même connexion physique, hors événement `begin`
        try:
            raw.driver_connection.autocommit = True  # type: ignore[union-attr]
            with raw.driver_connection.cursor() as cur:  # type: ignore[union-attr]
                cur.execute("SHOW statement_timeout")
                assert cur.fetchone()[0] == "0"
        finally:
            raw.close()
    finally:
        engine.dispose()


def test_other_operational_errors_stay_500():
    """Seuls l'attente de connexion et les annulations (57014, 55P03) sont réessayables."""
    engine = create_engine("postgresql+psycopg://x@127.0.0.1:1/x")
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/pool")
    def _pool() -> None:
        raise sqlalchemy.exc.TimeoutError("QueuePool limit reached")

    @app.get("/down")
    def _down() -> None:
        with engine.connect():
            pass

    client = TestClient(app, raise_server_exceptions=False)
    _assert_busy(client.get("/pool"))
    assert client.get("/down").status_code == 500
