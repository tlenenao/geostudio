# SPDX-License-Identifier: Apache-2.0
"""Migration 0321 (clés d'idempotence REST, Z04) rejouée sur une base NON vide, dans les deux
sens (piège n°8) ; le downgrade qui détruirait des clés est gardé (AUD-192)."""

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.settings import get_settings
from tests.test_l8_migrations import _insert
from tests.test_migration_0320_extension_composable import migrate  # noqa: F401

pytestmark = pytest.mark.postgis
ALLOW = "GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE"


def test_0321_upgrade_and_downgrade_on_a_populated_base(migrate, monkeypatch):  # noqa: F811
    cfg, engine = migrate
    command.upgrade(cfg, "0320")
    with engine.begin() as conn:
        _insert(conn, "tenants", id="t1", slug="t1", name="t1")
    command.upgrade(cfg, "0321")
    key = dict(tenant_id="t1", actor_id="u1", scope="export", key="k-0000001", fingerprint="f")
    with engine.begin() as conn:
        _insert(conn, "idempotency_keys", id="i1", **key)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        _insert(conn, "idempotency_keys", id="i2", **key)
    monkeypatch.delenv(ALLOW, raising=False)  # conftest l'arme par défaut
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="idempotency_keys"):
        command.downgrade(cfg, "0320")
    monkeypatch.setenv(ALLOW, "1")
    get_settings.cache_clear()
    command.downgrade(cfg, "0320")
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT to_regclass('idempotency_keys')")).scalar() is None
        assert (
            conn.execute(sa.text("SELECT count(*) FROM tenants WHERE id = 't1'")).scalar_one() == 1
        )
