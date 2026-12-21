# SPDX-License-Identifier: Apache-2.0
"""CORE-04 : plus de repli silencieux sur une base SQLite en mémoire (API vide, perdue au
redémarrage) quand DATABASE_URL manque."""

import pytest

from app.jobs.engine import session_factory
from app.main import create_app


def test_create_app_refuses_to_start_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app()


def test_create_app_refuses_an_empty_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app()


def test_worker_session_factory_refuses_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        session_factory()
