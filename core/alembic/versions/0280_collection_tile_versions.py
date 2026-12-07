# SPDX-License-Identifier: Apache-2.0
"""collection_tile_versions : version de données par table de collection (GEO-06)

Journal append-only : le trigger statement-level `gs_tile_version` INSÈRE une ligne par
instruction d'écriture (jamais d'UPDATE d'une ligne commune : ni verrou partagé entre écrivains,
ni deadlock A/B–B/A). Version d'une table = somme de `n` sur ses lignes visibles (un compteur :
une transaction lente validée après une rapide la fait encore monter, contrairement à un
`max(séquence)`). La compaction (app.collections.tile_versions) replie les lignes en une ligne
de cumul par (table, tenant) dans une seule instruction : la somme vue par un lecteur ne change
pas.

Cette migration est l'UNIQUE source de `app_bump_tile_version()` : elle s'exécute en rôle
migrateur (propriétaire de la fonction et de la table de journal, d'où SECURITY DEFINER) ; le
runtime (`geostudio_app`) ne pose que le trigger sur les tables qu'il possède.

Revision ID: 0280
Revises: 0230
Create Date: 2026-12-07
"""

import sqlalchemy as sa

from alembic import op

revision = "0280"
down_revision = "0230"
branch_labels = None
depends_on = None

# Tenant : celui de l'écrivain (GUC app.tenant_id, posé par rls_scope), sinon celui de la
# dernière ligne de la table (apply_collection_ddl insère toujours une ligne au tenant explicite
# AVANT de poser le trigger, et la compaction en garde une par tenant).
FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION app_bump_tile_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
  INSERT INTO collection_tile_versions (table_name, tenant_id, n, created_at)
  VALUES (TG_TABLE_NAME,
          coalesce(nullif(current_setting('app.tenant_id', true), ''),
                   (SELECT v.tenant_id FROM collection_tile_versions v
                     WHERE v.table_name = TG_TABLE_NAME ORDER BY v.id DESC LIMIT 1)),
          1, now());
  RETURN NULL;
END
$fn$
"""


def _collection_tables(conn) -> list[tuple[str, str]]:
    return [
        (r[0], r[1])
        for r in conn.execute(
            sa.text(
                "SELECT c.table_name, min(c.tenant_id) FROM collections c "
                "JOIN pg_tables p ON p.schemaname = 'public' AND p.tablename = c.table_name "
                "GROUP BY c.table_name"
            )
        )
    ]


def upgrade() -> None:
    op.create_table(
        "collection_tile_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("table_name", sa.String(), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("n", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_collection_tile_versions_table_id", "collection_tile_versions", ["table_name", "id"]
    )
    op.execute(FUNCTION_SQL)
    conn = op.get_bind()
    q = conn.dialect.identifier_preparer.quote
    for table, tenant in _collection_tables(conn):
        conn.execute(
            sa.text(
                "INSERT INTO collection_tile_versions (table_name, tenant_id, n, created_at) "
                "VALUES (:t, :tenant, 1, now())"
            ),
            {"t": table, "tenant": tenant},
        )
        op.execute(
            f"CREATE TRIGGER gs_tile_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE "
            f"ON public.{q(table)} FOR EACH STATEMENT EXECUTE FUNCTION app_bump_tile_version()"
        )


def downgrade() -> None:
    # CASCADE : emporte aussi les triggers des tables qui ne sont plus dans `collections`
    # (collection supprimée d'une table préexistante, table créée hors catalogue).
    op.execute("DROP FUNCTION IF EXISTS app_bump_tile_version() CASCADE")
    op.drop_table("collection_tile_versions")
