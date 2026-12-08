# SPDX-License-Identifier: Apache-2.0
"""extensions : mode d'isolation (D6, GEO-20, SEC-09)

`sandbox` (iframe d'origine opaque, défaut) ou `trusted` (in-DOM, accordé seulement si l'origine du
module figure dans CORE_EXTENSIONS_TRUSTED_ORIGINS). Les extensions existantes passent en sandbox.
Pas de tenant_id/audit nouveaux : colonne ajoutée à une table qui les porte déjà.

Revision ID: 0282
Revises: 0281
Create Date: 2026-12-08
"""

import sqlalchemy as sa

from alembic import op

revision = "0282"
down_revision = "0281"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "extensions",
        sa.Column("isolation", sa.String(), nullable=False, server_default=sa.text("'sandbox'")),
    )
    op.create_check_constraint(
        "ck_extensions_isolation", "extensions", "isolation IN ('sandbox', 'trusted')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_extensions_isolation", "extensions", type_="check")
    op.drop_column("extensions", "isolation")
