# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : toute écriture sur une table de collection (tout rôle) change sa version."""

import pytest
from sqlalchemy import text

from app.collections.ddl import apply_collection_ddl
from app.db import Base, make_session_factory

pytestmark = pytest.mark.postgis
T = "tv_demo"


def _version(conn):
    return conn.execute(
        text("SELECT version FROM collection_tile_versions WHERE table_name = :t"), {"t": T}
    ).scalar()


@pytest.fixture()
def table(pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(
            text(f"CREATE TABLE {T} (id serial PRIMARY KEY, n int, geom geometry(Point, 4326))")
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        apply_collection_ddl(s, T, tenant_id="default")
        s.commit()
    yield pg_engine
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": T})


def test_registration_creates_a_version(table):
    with table.begin() as conn:
        assert _version(conn) is not None


@pytest.mark.parametrize(
    "stmt",
    [
        f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)",
        f"UPDATE {T} SET n = 2",
        f"DELETE FROM {T}",
        f"TRUNCATE {T}",
    ],
)
def test_every_write_bumps_the_version(table, stmt):
    with table.begin() as conn:
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 0)"))
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text(stmt))
        assert _version(conn) > before


def test_a_write_under_the_rls_role_bumps_the_version(table):
    with table.begin() as conn:
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        conn.execute(text("SET LOCAL ROLE gis_rls"))
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 5)"))
        conn.execute(text("RESET ROLE"))
        assert _version(conn) > before
        assert (
            conn.execute(
                text("SELECT tenant_id FROM collection_tile_versions WHERE table_name = :t"),
                {"t": T},
            ).scalar()
            == "default"
        )


def test_reapplying_ddl_bumps_the_version(table):
    Session = make_session_factory(table)
    with table.begin() as conn:
        before = _version(conn)
    with Session() as s:
        apply_collection_ddl(s, T, tenant_id="default")
        s.commit()
    with table.begin() as conn:
        assert _version(conn) > before
