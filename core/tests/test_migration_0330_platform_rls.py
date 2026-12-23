# SPDX-License-Identifier: Apache-2.0
"""Migration 0330 (REV-455) : RLS des tables de plateforme, FORCE sur les collections.

Base jetable NON vide (piège n°8) : une collection enregistrée (policy stricte d'avant 0330, une
ligne par tenant) et des lignes de plateforme ; upgrade puis downgrade, données intactes."""

import os

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migration_0051_collection_geo_limits import throwaway_database_url  # noqa: F401
from tests.test_migrations_p09 import _cfg, _seed_base

pytestmark = pytest.mark.postgis

_STRICT = "(tenant_id = current_setting('app.tenant_id'::text))"


def _state(conn, table: str):
    return conn.execute(
        sa.text(
            "SELECT c.relrowsecurity, c.relforcerowsecurity, "
            "(SELECT pg_get_expr(p.polqual, p.polrelid) FROM pg_policy p "
            " WHERE p.polrelid = c.oid AND p.polname = 'tenant_isolation') "
            "FROM pg_class c WHERE c.relname = :t AND c.relnamespace = 'public'::regnamespace"
        ),
        {"t": table},
    ).one()


def test_0330_on_non_empty_base_both_ways(throwaway_database_url):  # noqa: F811
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = throwaway_database_url
    engine = sa.create_engine(throwaway_database_url)
    try:
        command.upgrade(_cfg(), "0329")
        with engine.begin() as conn:
            _seed_base(conn)
            conn.execute(
                sa.text("CREATE TABLE public.mig_coll (id serial PRIMARY KEY, tenant_id text)")
            )
            conn.execute(sa.text("ALTER TABLE public.mig_coll ENABLE ROW LEVEL SECURITY"))
            conn.execute(
                sa.text(
                    f"CREATE POLICY tenant_isolation ON public.mig_coll USING {_STRICT} "
                    f"WITH CHECK {_STRICT}"
                )
            )
            conn.execute(sa.text("INSERT INTO mig_coll (tenant_id) VALUES ('t1'), ('default')"))
            conn.execute(
                sa.text(
                    "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, "
                    "pk_column, created_at, updated_at) "
                    "VALUES ('mig_coll', 't1', 'u1', 'mig_coll', 'M', 'id', now(), now())"
                )
            )

        command.upgrade(_cfg(), "0330")
        with engine.connect() as conn:
            rls, force, qual = _state(conn, "mig_coll")
            assert (rls, force) == (True, True)
            assert "COALESCE" in qual and "'default'" in qual
            for platform in ("users", "audit_log", "collections"):
                rls, force, qual = _state(conn, platform)
                assert (rls, force) == (True, False), platform
                assert "COALESCE" in qual, platform
            assert not _state(conn, "tenants")[0]  # sans tenant_id : hors périmètre
            assert conn.execute(sa.text("SELECT count(*) FROM mig_coll")).scalar_one() == 2
            assert conn.execute(sa.text("SELECT count(*) FROM users")).scalar_one() == 1

        command.downgrade(_cfg(), "0329")
        with engine.connect() as conn:
            assert _state(conn, "mig_coll") == (True, False, _STRICT)
            for platform in ("users", "audit_log", "collections"):
                assert _state(conn, platform) == (False, False, None), platform
            assert conn.execute(sa.text("SELECT count(*) FROM mig_coll")).scalar_one() == 2
            assert conn.execute(sa.text("SELECT count(*) FROM users")).scalar_one() == 1
    finally:
        engine.dispose()
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
