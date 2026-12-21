# SPDX-License-Identifier: Apache-2.0
"""Migration 0230 (état désactivé, SEC-05) sur base NON vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from app.settings import reset_settings
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
PREVIOUS = "0200"


def test_0230_round_trips_on_a_populated_base(throwaway_database_url, monkeypatch):
    url = throwaway_database_url
    monkeypatch.delenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", raising=False)
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
    eng.dispose()
    command.upgrade(_cfg(), "0230")
    assert _scalar(url, "SELECT disabled_at IS NULL FROM users WHERE id='u1'") is True
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text("UPDATE users SET disabled_at = now(), disabled_source = 'admin' WHERE id='u1'")
        )
    eng.dispose()
    reset_settings()
    with pytest.raises(RuntimeError, match="comptes désactivés"):
        command.downgrade(_cfg(), PREVIOUS)
    monkeypatch.setenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", "1")
    reset_settings()
    command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM users") == 1
    command.upgrade(_cfg(), "0230")
    assert _scalar(url, "SELECT disabled_at IS NULL FROM users WHERE id='u1'") is True
