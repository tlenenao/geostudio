# SPDX-License-Identifier: Apache-2.0
"""sample_datasets : jeux d'exemple chargés par utilisateur (UX-05, v0.5-F)

Privilèges du rôle applicatif : hérités d'ALTER DEFAULT PRIVILEGES du migrateur
(scripts/db_roles.py), aucun GRANT explicite.

Revision ID: 0250
Revises: 0230
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0250"
down_revision = "0230"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sample_datasets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("sample_id", sa.String(), nullable=False),
        sa.Column(
            "collection_id",
            sa.String(),
            sa.ForeignKey("collections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "map_item_id",
            sa.String(),
            sa.ForeignKey("items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("loaded_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "tenant_id", "sample_id", "loaded_by", name="uq_sample_datasets_tenant_sample_user"
        ),
    )
    op.create_index("ix_sample_datasets_tenant_id", "sample_datasets", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_sample_datasets_tenant_id", table_name="sample_datasets")
    op.drop_table("sample_datasets")
