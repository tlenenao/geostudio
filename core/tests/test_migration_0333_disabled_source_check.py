# SPDX-License-Identifier: Apache-2.0
"""Migration 0333 (REV-597) : CHECK sur users.disabled_source, sur base NON vide, dans les deux
sens (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
PREVIOUS = "0332"

_DISABLE = "UPDATE users SET disabled_at = now(), disabled_source = :s WHERE id = 'u1'"


def test_0333_round_trips_on_a_populated_base(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(sa.text(_DISABLE), {"s": "admin"})
    command.upgrade(_cfg(), "0333")
    assert _scalar(url, "SELECT disabled_source FROM users WHERE id = 'u1'") == "admin"
    for ok in ("idp", "idp_deleted"):
        with eng.begin() as conn:
            conn.execute(sa.text(_DISABLE), {"s": ok})
    with pytest.raises(sa.exc.IntegrityError, match="ck_users_disabled_source_values"):
        with eng.begin() as conn:
            conn.execute(sa.text(_DISABLE), {"s": "bogus"})
    command.downgrade(_cfg(), PREVIOUS)
    with eng.begin() as conn:  # la contrainte a disparu, la donnée est intacte
        conn.execute(sa.text(_DISABLE), {"s": "bogus"})
    assert _scalar(url, "SELECT count(*) FROM users") == 1
    with eng.begin() as conn:
        conn.execute(sa.text(_DISABLE), {"s": "idp"})
    eng.dispose()
    command.upgrade(_cfg(), "0333")
