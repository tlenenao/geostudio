# SPDX-License-Identifier: Apache-2.0
"""Migration 0322 (K05 : persistance de condition et accusé de réception des alertes) rejouée
sur une base NON vide, dans les deux sens (piège n°8). Base jetable dédiée."""

import os
import re
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory

from alembic import command
from tests.test_l8_migrations import _insert

pytestmark = pytest.mark.postgis

CORE_DIR = Path(__file__).resolve().parent.parent


def _cfg():
    cfg = Config()
    cfg.set_main_option("script_location", str(CORE_DIR / "alembic"))
    return cfg


def _previous_head() -> str:
    """Révision parente de 0322."""
    down = ScriptDirectory.from_config(_cfg()).get_revision("0322").down_revision
    assert isinstance(down, str)
    return down


@pytest.fixture()
def migrate(test_db_url):
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    name = f"m0322_test_{uuid.uuid4().hex[:8]}"
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = re.sub(r"/[^/?]+(\?.*)?$", rf"/{name}\1", test_db_url)
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        for ext in ("postgis", "vector", "pg_trgm"):
            conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        yield _cfg(), engine
    finally:
        engine.dispose()
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


def test_0322_backfills_condition_met_and_downgrades_on_a_populated_base(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, _previous_head())
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", slug="t1", name="t1")
        _insert(conn, "roles", id="r1", tenant_id="t1", name="r")
        _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s", username="u", role_id="r1")
        _insert(conn, "items", id="a1", tenant_id="t1", owner_id="u1", resource_type="alert")
        for i, state in enumerate(("ok", "firing", "error", "pending")):
            _insert(
                conn,
                "alert_evaluations",
                id=f"e{i}",
                tenant_id="t1",
                alert_rule_item_id="a1",
                state=state,
            )
    command.upgrade(cfg, "0322")
    with engine.begin() as conn:
        rows = dict(
            conn.execute(sa.text("SELECT state, condition_met FROM alert_evaluations")).all()
        )
        assert rows == {"ok": False, "firing": True, "error": None, "pending": None}
        conn.execute(
            sa.text(
                "UPDATE alert_evaluations SET acknowledged_by = 'u1', acknowledged_at = now() "
                "WHERE state = 'firing'"
            )
        )
    command.downgrade(cfg, _previous_head())
    with engine.connect() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'alert_evaluations'"
                )
            )
        }
        assert not cols & {"condition_met", "acknowledged_by", "acknowledged_at"}
        assert conn.execute(sa.text("SELECT count(*) FROM alert_evaluations")).scalar_one() == 4
