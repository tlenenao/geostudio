# SPDX-License-Identifier: Apache-2.0
"""tenant_brands — marque blanche par tenant (refonte UI, T13).

Table neuve, sans donnée à migrer : une ligne au plus par tenant (`tenant_id` clé primaire),
écritures auditées par la route (`tenant.brand.update` / `tenant.brand.delete`). Table de
plateforme portant `tenant_id` : RLS et policy `tenant_isolation`, même motif que 0330.

Revision ID: 0332
Revises: 0331
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0332"
down_revision = "0331"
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
    # Même prédicat que 0330 (repli sur le tenant de l'instance, ADR 0037).
    predicate = (
        "tenant_id = coalesce(nullif(current_setting('app.tenant_id', true), ''), 'default')"
    )
    op.execute("ALTER TABLE public.tenant_brands ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON public.tenant_brands "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def downgrade() -> None:
    op.drop_table("tenant_brands")
