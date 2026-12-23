# SPDX-License-Identifier: Apache-2.0
"""extensions : liste blanche `compose_ui` du tenant (ADR 0043 § 2)

Une extension activée n'est composable par le copilote que si un administrateur du tenant l'a
marquée `composable`. Faux par défaut : les extensions existantes restent hors de portée du LLM.
Pas de tenant_id/audit nouveaux : colonne ajoutée à une table qui les porte déjà.

Revision ID: 0320
Revises: 0312
Create Date: 2026-12-22
"""

import sqlalchemy as sa

from alembic import op

revision = "0320"
down_revision = "0312"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "extensions",
        sa.Column("composable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    # Retirer la colonne vide la liste blanche : retour à l'état fermé, sans perte de données.
    op.drop_column("extensions", "composable")
