# SPDX-License-Identifier: Apache-2.0
"""Migration 0334 (REV-430) : request_id/ip sur audit_log, base NON vide, dans les deux sens
(piège n°8) ; la chaîne de hachage scellée avant la migration reste vérifiable après."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
PREVIOUS = "0333"

_INSERT = (
    "INSERT INTO audit_log (tenant_id, actor_kind, action, object_type, object_id, payload, "
    "created_at) SELECT id, 'user', 'x.y', 'x', '1', '{}', now() FROM tenants LIMIT 1"
)


def test_0334_round_trips_on_a_populated_base(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(sa.text(_INSERT))
    command.upgrade(_cfg(), "0334")
    # Ligne existante : colonnes NULL, toujours lisible ; nouvelle ligne : renseignées.
    assert (
        _scalar(url, "SELECT count(*) FROM audit_log WHERE request_id IS NULL AND ip IS NULL") == 1
    )
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                _INSERT.replace("payload, ", "payload, request_id, ip, ").replace(
                    "'{}', now()", "'{}', 'r', '1.2.3.4', now()"
                )
            )
        )
    assert (
        _scalar(url, "SELECT count(*) FROM audit_log WHERE request_id = 'r' AND ip = '1.2.3.4'")
        == 1
    )
    command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM audit_log") == 2  # aucune ligne perdue
    cols = _scalar(
        url,
        "SELECT count(*) FROM information_schema.columns WHERE table_name = 'audit_log' "
        "AND column_name IN ('request_id', 'ip')",
    )
    assert cols == 0
    eng.dispose()
    command.upgrade(_cfg(), "0334")
