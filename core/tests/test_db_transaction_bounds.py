# SPDX-License-Identifier: Apache-2.0
"""CORE-14 : les transactions du moteur de l'API sont bornées (SET LOCAL par transaction,
compatible PgBouncer en mode transaction)."""

import time

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import main
from app.db import make_engine


@pytest.mark.postgis
def test_statement_timeout_applies_to_every_transaction(test_db_url):
    engine = make_engine(test_db_url, statement_timeout_ms=150)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SHOW statement_timeout")).scalar_one() == "150ms"
            with pytest.raises(DBAPIError, match="statement timeout"):
                conn.execute(text("SELECT pg_sleep(1)"))
            conn.rollback()
            assert conn.execute(text("SHOW statement_timeout")).scalar_one() == "150ms"
    finally:
        engine.dispose()


@pytest.mark.postgis
def test_idle_in_transaction_timeout_ends_an_abandoned_transaction(test_db_url):
    engine = make_engine(test_db_url, idle_in_transaction_timeout_ms=200)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            time.sleep(0.6)
            with pytest.raises(DBAPIError):
                conn.execute(text("SELECT 1"))
    finally:
        engine.dispose()


@pytest.mark.postgis
def test_both_bounds_apply_together(test_db_url):
    engine = make_engine(
        test_db_url, statement_timeout_ms=150, idle_in_transaction_timeout_ms=200_000
    )
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SHOW statement_timeout")).scalar_one() == "150ms"
            shown = conn.execute(text("SHOW idle_in_transaction_session_timeout")).scalar_one()
            assert shown == "200s"
    finally:
        engine.dispose()


@pytest.mark.postgis
def test_an_unbounded_engine_sets_nothing(test_db_url):
    engine = make_engine(test_db_url)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SHOW statement_timeout")).scalar_one() == "0"
    finally:
        engine.dispose()


def test_create_app_bounds_the_api_engine(monkeypatch):
    calls = []
    real = main.make_engine

    def spy(url, **kwargs):
        calls.append(kwargs)
        return real(url, **kwargs)

    monkeypatch.setattr(main, "make_engine", spy)
    monkeypatch.setenv("CORE_DB_API_STATEMENT_TIMEOUT_MS", "1234")
    monkeypatch.delenv("CORE_DB_API_IDLE_TX_TIMEOUT_MS", raising=False)
    main.create_app()
    assert calls[0] == {"statement_timeout_ms": 1234, "idle_in_transaction_timeout_ms": 300000}
