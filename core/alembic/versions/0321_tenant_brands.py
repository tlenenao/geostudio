# SPDX-License-Identifier: Apache-2.0
"""tenant_brands — marque blanche par tenant (refonte UI, T13).

Table neuve, sans donnée à migrer : une ligne au plus par tenant (`tenant_id` clé primaire),
écritures auditées par la route (`tenant.brand.update` / `tenant.brand.delete`).

Revision ID: 0321
Revises: 0320
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0321"
down_revision = "0320"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_brands",
        sa.Column(
            "tenant_id",
            sa.String(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("document", postgresql.JSONB(), nullable=False),
        sa.Column("updated_by", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("tenant_brands")
