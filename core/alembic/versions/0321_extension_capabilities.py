# SPDX-License-Identifier: Apache-2.0
"""extensions : capacités du contrat DOM v2 (P08, ADR 0042 § 8)

Sélection et payloads typés déclarés par une extension `sdkVersion: 2`. NULL pour toute ligne
existante : le contrat v1 gelé reste servi tel quel. Pas de tenant_id/audit nouveaux : colonne
ajoutée à une table qui les porte déjà.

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
    op.add_column("extensions", sa.Column("capabilities", sa.JSON(), nullable=True))


def downgrade() -> None:
    # Sans ses capacités, une extension v2 n'a plus de contrat que la révision sache servir : v1.
    op.execute("UPDATE extensions SET sdk_version = 1 WHERE sdk_version = 2")
    op.drop_column("extensions", "capabilities")
