# SPDX-License-Identifier: Apache-2.0
"""Migration 0328 (rate_limit_verified_tokens, O07) sur base NON vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis

throwaway_database_url = _throwaway


def test_0328_round_trip_on_non_empty_database(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), "0327")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
    eng.dispose()

    command.upgrade(_cfg(), "0328")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO rate_limit_verified_tokens (token_hash, subject, expires_at) "
                "VALUES ('k', 'user-1', now())"
            )
        )
    eng.dispose()
    assert _scalar(
        url,
        "SELECT relpersistence = 'u' FROM pg_class WHERE relname = 'rate_limit_verified_tokens'",
    )

    command.downgrade(_cfg(), "0327")
    assert _scalar(url, "SELECT count(*) FROM tenants WHERE id = 't1'") == 1
    assert _scalar(url, "SELECT to_regclass('rate_limit_verified_tokens') IS NULL") is True
    command.upgrade(_cfg(), "0328")
