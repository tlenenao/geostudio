# SPDX-License-Identifier: Apache-2.0
"""collections.offline_enabled : interdiction de la collecte hors ligne (ADR 0038, option 5)

Faux sur une collection sensible (classe C3 du runbook de collecte hors ligne) : le schéma et les
kits de collecte portent `offline: false`, le shell ne met alors aucune saisie en file locale.
Défaut true : comportement historique inchangé.

Revision ID: 0312
Revises: 0311
Create Date: 2026-12-22
"""

import sqlalchemy as sa

from alembic import op

revision = "0312"
down_revision = "0311"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "collections",
        sa.Column("offline_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("collections", "offline_enabled")
