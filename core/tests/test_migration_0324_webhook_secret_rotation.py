# SPDX-License-Identifier: Apache-2.0
"""Migration 0324 (rotation du secret des webhooks, X04) rejouée sur une base NON vide,
dans les deux sens (piège n°8). Base jetable dédiée, jamais le schéma partagé."""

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
    """Révision parente de 0324."""
    down = ScriptDirectory.from_config(_cfg()).get_revision("0324").down_revision
    assert isinstance(down, str)
    return down


@pytest.fixture()
def migrate(test_db_url):
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    name = f"m0324_test_{uuid.uuid4().hex[:8]}"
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


def test_0324_upgrade_and_downgrade_on_a_populated_base(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, _previous_head())
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", slug="t1", name="t1")
        _insert(conn, "roles", id="r1", tenant_id="t1", name="r")
        _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s", username="u", role_id="r1")
        _insert(
            conn,
            "outbound_webhooks",
            id="h1",
            tenant_id="t1",
            url="https://hook.example.test/in",
            event_types="[]",
            secret_name="sig",
            created_by="u1",
        )
    command.upgrade(cfg, "0324")
    with engine.begin() as conn:
        # Webhook existant : aucune rotation en cours.
        row = conn.execute(
            sa.text(
                "SELECT previous_secret_name, previous_secret_expires_at FROM outbound_webhooks"
            )
        ).one()
        assert tuple(row) == (None, None)
        conn.execute(
            sa.text(
                "UPDATE outbound_webhooks SET previous_secret_name = 'old', "
                "previous_secret_expires_at = now()"
            )
        )
    command.downgrade(cfg, _previous_head())
    with engine.connect() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'outbound_webhooks'"
                )
            )
        }
        assert not cols & {"previous_secret_name", "previous_secret_expires_at"}
        assert (
            conn.execute(sa.text("SELECT secret_name FROM outbound_webhooks")).scalar_one() == "sig"
        )
