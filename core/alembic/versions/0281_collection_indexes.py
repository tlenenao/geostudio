# SPDX-License-Identifier: Apache-2.0
"""collection_indexes : index d'attribut déclaratifs (spec 0181, GEO-08)

Revision ID: 0281
Revises: 0280
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0281"
down_revision = "0280"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "collection_indexes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "collection_id",
            sa.String(),
            sa.ForeignKey("collections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("index_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_by", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "tenant_id", "collection_id", "field", "kind", name="uq_collection_indexes_field_kind"
        ),
    )
    op.create_index(
        "ix_collection_indexes_tenant_collection",
        "collection_indexes",
        ["tenant_id", "collection_id"],
    )


def downgrade() -> None:
    # Les index physiques `gsx_*` survivent au downgrade (ils accélèrent toujours les lectures) ;
    # seules les déclarations disparaissent.
    op.drop_index("ix_collection_indexes_tenant_collection", table_name="collection_indexes")
    op.drop_table("collection_indexes")
