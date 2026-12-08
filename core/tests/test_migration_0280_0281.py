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


def _version(url, table="mig_pts"):
    return _scalar(
        url, f"SELECT sum(n)::bigint FROM collection_tile_versions WHERE table_name='{table}'"
    )


def test_0280_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), BEFORE)
    _seed(url)
    command.upgrade(_cfg(), "0280")
    v1 = _version(url)
    assert v1 == 1
    assert _scalar(url, "SELECT tenant_id FROM collection_tile_versions") == "t1"
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("UPDATE mig_pts SET n = n + 1"))
        # I3 : la collection disparaît du catalogue, son trigger reste sur la table.
        conn.execute(sa.text("DELETE FROM collections WHERE id = 'mig_pts'"))
    eng.dispose()
    assert _version(url) == v1 + 1
    command.downgrade(_cfg(), BEFORE)  # DROP FUNCTION ... CASCADE emporte le trigger orphelin
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 0
    assert _scalar(url, "SELECT count(*) FROM pg_proc WHERE proname='app_bump_tile_version'") == 0
    assert _scalar(url, "SELECT count(*) FROM mig_pts") == 2
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column, "
                "created_at, updated_at) "
                "VALUES ('mig_pts','t1','u1','mig_pts','Pts','id',now(),now())"
            )
        )
    eng.dispose()
    command.upgrade(_cfg(), "0280")
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 1
    assert _version(url) == 1


def test_0281_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), BEFORE)
    _seed(url)
    command.upgrade(_cfg(), "0281")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO collection_indexes (id, tenant_id, collection_id, field, kind, "
                "index_name, status, created_by, created_at, updated_at) "
                "VALUES ('i1','t1','mig_pts','n','btree','gsx_x','ready','u1',now(),now())"
            )
        )
    eng.dispose()
    command.downgrade(_cfg(), "0280")
    assert _scalar(url, "SELECT to_regclass('public.collection_indexes') IS NULL") is True
    assert _scalar(url, "SELECT count(*) FROM collections") == 1
    command.upgrade(_cfg(), "0281")
