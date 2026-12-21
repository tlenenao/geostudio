# SPDX-License-Identifier: Apache-2.0
"""Migration 0250 (sample_datasets) sur base non vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
DOWN = "0230"  # = down_revision réel de 0250


def test_0250_round_trip_on_non_empty_database(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), DOWN)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(
            sa.text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column,"
                " geometry_column, geometry_type, srid, created_at, updated_at) "
                "VALUES ('c1','t1','u1','c1','C','id','geometry','Point',4326,now(),now())"
            )
        )
    eng.dispose()
    command.upgrade(_cfg(), "0250")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO sample_datasets (id, tenant_id, sample_id, collection_id, loaded_by,"
                " created_at) VALUES ('s1','t1','incidents','c1','u1',now())"
            )
        )
        # unicité par (tenant, jeu, utilisateur) : un 2e utilisateur peut charger le même jeu
        conn.execute(
            sa.text(
                "INSERT INTO sample_datasets (id, tenant_id, sample_id, collection_id, loaded_by,"
                " created_at) VALUES ('s2','t1','incidents','c1','u2',now())"
            )
        )
    with pytest.raises(sa.exc.IntegrityError), eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO sample_datasets (id, tenant_id, sample_id, collection_id, loaded_by,"
                " created_at) VALUES ('s3','t1','incidents','c1','u1',now())"
            )
        )
    eng.dispose()
    assert _scalar(url, "SELECT count(*) FROM sample_datasets") == 2
    command.downgrade(_cfg(), DOWN)
    assert _scalar(url, "SELECT to_regclass('sample_datasets') IS NULL") is True
    assert _scalar(url, "SELECT count(*) FROM collections") == 1
    command.upgrade(_cfg(), "0250")
    assert _scalar(url, "SELECT count(*) FROM sample_datasets") == 0
