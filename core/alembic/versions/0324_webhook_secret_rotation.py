# SPDX-License-Identifier: Apache-2.0
"""outbound_webhooks : rotation du secret de signature (X04)

L'ancien secret continue de signer (en-têtes `X-GeoStudio-Signature*-Previous`) jusqu'à
`previous_secret_expires_at`. Colonnes nullables ajoutées à une table qui porte déjà
tenant_id ; la rotation est auditée (`webhook.rotate_secret`).

Revision ID: 0324
Revises: 0323
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0324"
down_revision = "0323"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "outbound_webhooks", sa.Column("previous_secret_name", sa.String(), nullable=True)
    )
    op.add_column(
        "outbound_webhooks", sa.Column("previous_secret_expires_at", sa.DateTime(), nullable=True)
    )


def downgrade() -> None:
    # Perte assumée : une rotation en cours se termine immédiatement (seul le nouveau signe).
    op.drop_column("outbound_webhooks", "previous_secret_expires_at")
    op.drop_column("outbound_webhooks", "previous_secret_name")
