# SPDX-License-Identifier: Apache-2.0
"""Migration 0310 (SEC-17) sur base NON vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis

throwaway_database_url = _throwaway
# Tête de v1/prod au démarrage de la tâche (0281_collection_indexes.py) ; à rechaîner si H (0270)
# ou DEPS fusionne avant.
PREVIOUS = "0281"


def test_0310_existing_link_gets_empty_origins_and_round_trips(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(
            sa.text(
                "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords, "
                "created_at, updated_at) "
                "VALUES ('i1', 't1', 'u1', 'app', 'App 1', '[]', now(), now())"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO share_link "
                "(id, tenant_id, item_id, created_by, expires_at, created_at) "
                "VALUES ('l1', 't1', 'i1', 'u1', now() + interval '1 day', now())"
            )
        )
    eng.dispose()
    command.upgrade(_cfg(), "0310")
    assert _scalar(url, "SELECT allowed_origins::text FROM share_link WHERE id='l1'") == "[]"
    command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM share_link") == 1
    command.upgrade(_cfg(), "0310")
    assert _scalar(url, "SELECT allowed_origins::text FROM share_link WHERE id='l1'") == "[]"
