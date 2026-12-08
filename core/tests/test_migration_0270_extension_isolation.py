# SPDX-License-Identifier: Apache-2.0
"""Migration 0270 (isolation des extensions) rejouée sur une base NON vide, dans les deux sens
(piège n°8). Base jetable dédiée, jamais le schéma partagé."""

import json
import os
import re
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.test_l8_migrations import _insert

pytestmark = pytest.mark.postgis

CORE_DIR = Path(__file__).resolve().parent.parent


def _cfg():
    cfg = Config()
    cfg.set_main_option("script_location", str(CORE_DIR / "alembic"))
    return cfg


def _previous_head() -> str:
    """Révision parente de 0270."""
    down = ScriptDirectory.from_config(_cfg()).get_revision("0270").down_revision
    assert isinstance(down, str)
    return down


@pytest.fixture()
def migrate(test_db_url):
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    name = f"m0270_test_{uuid.uuid4().hex[:8]}"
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


def test_0270_upgrade_and_downgrade_on_a_populated_base(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, _previous_head())
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", slug="t1", name="t1")
        _insert(conn, "roles", id="r1", tenant_id="t1", name="r")
        _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s", username="u", role_id="r1")
        _insert(
            conn,
            "extensions",
            id="acme.gauge",
            tenant_id="t1",
            owner_id="u1",
            tag="x-gauge",
            label="Jauge",
            module_url="https://example.com/g.js",
            props=json.dumps([]),
            default_size=json.dumps({"w": 2, "h": 2}),
            permissions=json.dumps({"collections": "all"}),
        )
    command.upgrade(cfg, "0270")
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT isolation FROM extensions")).scalar_one() == "sandbox"
        with pytest.raises(IntegrityError):
            conn.execute(sa.text("UPDATE extensions SET isolation = 'other'"))
    command.downgrade(cfg, _previous_head())
    with engine.connect() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'extensions'"
                )
            )
        }
        assert "isolation" not in cols
        assert conn.execute(sa.text("SELECT count(*) FROM extensions")).scalar_one() == 1
