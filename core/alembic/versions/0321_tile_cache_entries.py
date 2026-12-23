# SPDX-License-Identifier: Apache-2.0
"""tile_cache_entries : cache de tuiles MVT partagé entre process et réplicas (REV-494)

UNLOGGED : contenu reconstructible, perdu au crash sans conséquence. tenant_id porté ; pas
d'audit_log (écriture technique à chaque tuile calculée, comme collection_tile_versions).

Revision ID: 0321
Revises: 0320
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0321"
down_revision = "0320"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tile_cache_entries",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("aggregated", sa.Boolean(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=False),
        prefixes=["UNLOGGED"],
    )


def downgrade() -> None:
    op.drop_table("tile_cache_entries")
