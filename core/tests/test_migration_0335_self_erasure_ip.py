# SPDX-License-Identifier: Apache-2.0
"""Migration 0335 (#358) : base NON vide, deux sens ; seul l'effacement de soi perd son IP."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway

_INSERT = sa.text(
    "INSERT INTO audit_log (tenant_id, actor_id, actor_kind, action, object_type, object_id, "
    "payload, ip, created_at) SELECT t.id, u.id, 'user', :action, 'user', "
    "CASE WHEN :own THEN u.id ELSE 'autre' END, '{}', '203.0.113.7', now() "
    "FROM tenants t JOIN users u ON u.tenant_id = t.id LIMIT 1"
)


def test_0335_clears_only_the_ip_of_self_erasures(throwaway_database_url):
    command.upgrade(_cfg(), "0334")
    eng = sa.create_engine(throwaway_database_url)
    with eng.begin() as conn:
        _seed_base(conn)
        for action, own in (("user.erase", True), ("user.erase", False), ("user.sign_out", True)):
            assert conn.execute(_INSERT, {"action": action, "own": own}).rowcount == 1
    command.upgrade(_cfg(), "0335")
    command.downgrade(_cfg(), "0334")
    command.upgrade(_cfg(), "0335")
    with eng.begin() as conn:
        rows = conn.execute(sa.text("SELECT ip FROM audit_log ORDER BY id")).scalars().all()
    assert rows == [None, "203.0.113.7", "203.0.113.7"]
    with pytest.raises(sa.exc.DBAPIError), eng.begin() as conn:  # la garde est bien refermée
        conn.execute(sa.text("UPDATE audit_log SET ip = NULL"))
    eng.dispose()
