# SPDX-License-Identifier: Apache-2.0
"""collection_tile_versions : version de données par table de collection (GEO-06)

Revision ID: 0280
Revises: 0230
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from sqlalchemy.schema import CreateSequence, DropSequence, Sequence

from alembic import op

revision = "0280"
down_revision = "0230"
branch_labels = None
depends_on = None

_FN = """
CREATE OR REPLACE FUNCTION app_bump_tile_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
  INSERT INTO collection_tile_versions (table_name, tenant_id, version, updated_at)
  VALUES (TG_TABLE_NAME, nullif(current_setting('app.tenant_id', true), ''),
          nextval('collection_tile_version_seq'), now())
  ON CONFLICT (table_name) DO UPDATE
    SET version = EXCLUDED.version, tenant_id = EXCLUDED.tenant_id,
        updated_at = EXCLUDED.updated_at;
  RETURN NULL;
END
$fn$
"""


def _collection_tables(conn) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            sa.text(
                "SELECT DISTINCT c.table_name FROM collections c "
                "JOIN pg_tables p ON p.schemaname = 'public' AND p.tablename = c.table_name"
            )
        )
    ]


def upgrade() -> None:
    op.execute(CreateSequence(Sequence("collection_tile_version_seq")))
    op.create_table(
        "collection_tile_versions",
        sa.Column("table_name", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), nullable=True),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.execute(_FN)
    conn = op.get_bind()
    q = conn.dialect.identifier_preparer.quote
    for t in _collection_tables(conn):
        op.execute(
            f"CREATE TRIGGER gs_tile_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE "
            f"ON public.{q(t)} FOR EACH STATEMENT EXECUTE FUNCTION app_bump_tile_version()"
        )
        conn.execute(
            sa.text(
                "INSERT INTO collection_tile_versions (table_name, version, updated_at) "
                "VALUES (:t, nextval('collection_tile_version_seq'), now())"
            ),
            {"t": t},
        )


def downgrade() -> None:
    conn = op.get_bind()
    q = conn.dialect.identifier_preparer.quote
    for t in _collection_tables(conn):
        op.execute(f"DROP TRIGGER IF EXISTS gs_tile_version ON public.{q(t)}")
    op.execute("DROP FUNCTION IF EXISTS app_bump_tile_version()")
    op.drop_table("collection_tile_versions")
    op.execute(DropSequence(Sequence("collection_tile_version_seq")))
