# SPDX-License-Identifier: Apache-2.0
"""0280 (0281 s'y ajoute) sur base PEUPLÉE, dans les deux sens (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
BEFORE = "0230"


def _seed(url):
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text("INSERT INTO tenants (id, slug, name, created_at) VALUES ('t1','t1','T',now())")
        )
        conn.execute(
            sa.text(
                "INSERT INTO roles (id, tenant_id, name, slug, is_built_in, privileges, "
                "created_at, updated_at) "
                "VALUES ('r1','t1','R','r',false,'[]',now(),now())"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO users (id, tenant_id, oidc_sub, username, role_id, created_at, "
                "updated_at) VALUES ('u1','t1','s','alice','r1',now(),now())"
            )
        )
        conn.execute(sa.text("CREATE TABLE mig_pts (id serial PRIMARY KEY, tenant_id text, n int)"))
        conn.execute(sa.text("INSERT INTO mig_pts (tenant_id, n) VALUES ('t1', 1), ('t1', 2)"))
        conn.execute(
            sa.text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column, "
                "created_at, updated_at) "
                "VALUES ('mig_pts','t1','u1','mig_pts','Pts','id',now(),now())"
            )
        )
    eng.dispose()


def test_0280_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), BEFORE)
    _seed(url)
    command.upgrade(_cfg(), "0280")
    q = "SELECT version FROM collection_tile_versions WHERE table_name='mig_pts'"
    v1 = _scalar(url, q)
    assert v1 is not None
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("UPDATE mig_pts SET n = n + 1"))
    eng.dispose()
    assert _scalar(url, q) > v1
    command.downgrade(_cfg(), BEFORE)
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 0
    assert _scalar(url, "SELECT count(*) FROM mig_pts") == 2
    command.upgrade(_cfg(), "0280")
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 1
