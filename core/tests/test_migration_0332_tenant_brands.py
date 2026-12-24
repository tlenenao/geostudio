# SPDX-License-Identifier: Apache-2.0
"""Migration 0332 (T13 ; 0321 avant la fusion dans dev) : table tenant_brands, sur base NON
vide, dans les deux sens (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from app.settings import reset_settings
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
PREVIOUS = "0331"


def _tables(url: str) -> list[str]:
    eng = sa.create_engine(url)
    try:
        return sa.inspect(eng).get_table_names()
    finally:
        eng.dispose()


def test_0332_round_trips_on_a_populated_base(throwaway_database_url, monkeypatch):
    url = throwaway_database_url
    monkeypatch.delenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", raising=False)
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
    eng.dispose()
    command.upgrade(_cfg(), "0332")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO tenant_brands (tenant_id, document, updated_by, updated_at) "
                """VALUES ('t1', '{"radius": "sharp"}', 'u1', now())"""
            )
        )
    eng.dispose()
    reset_settings()
    with pytest.raises(RuntimeError, match="tenant_brands"):  # garde des downgrades destructifs
        command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM tenant_brands") == 1
    monkeypatch.setenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", "1")
    reset_settings()
    command.downgrade(_cfg(), PREVIOUS)
    assert "tenant_brands" not in _tables(url)
    assert _scalar(url, "SELECT count(*) FROM users") == 1  # la base préexistante est intacte
    command.upgrade(_cfg(), "0332")
    assert "tenant_brands" in _tables(url)
    assert _scalar(url, "SELECT count(*) FROM tenant_brands") == 0
