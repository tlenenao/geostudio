# SPDX-License-Identifier: Apache-2.0
"""0311 sur base PEUPLÉE, dans les deux sens (piège n°8) : le trigger existant continue de
journaliser avec la fonction remplacée."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migration_0280_0281 import _seed, _version
from tests.test_migrations_p09 import _cfg, _scalar
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
_CONFIG = (
    "SELECT array_to_string(proconfig, ',') FROM pg_proc WHERE proname='app_bump_tile_version'"
)


def _bump(url):
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("UPDATE mig_pts SET n = n + 1"))
    eng.dispose()


def test_0311_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), "0251")
    _seed(url)
    command.upgrade(_cfg(), "0310")
    v0 = _version(url)
    command.upgrade(_cfg(), "0311")
    assert _scalar(url, _CONFIG) == "search_path=pg_catalog, pg_temp"
    _bump(url)
    assert _version(url) == v0 + 1
    command.downgrade(_cfg(), "0310")
    assert _scalar(url, _CONFIG) == "search_path=public, pg_temp"
    _bump(url)
    assert _version(url) == v0 + 2
    assert _scalar(url, "SELECT count(*) FROM mig_pts") == 2
