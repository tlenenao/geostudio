# SPDX-License-Identifier: Apache-2.0
"""share_link.allowed_origins : origines autorisées à encadrer un lien (SEC-17)

Revision ID: 0310
Revises: 0282
Create Date: 2026-12-08
"""

import sqlalchemy as sa

from alembic import op

revision = "0310"
down_revision = "0282"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "share_link",
        sa.Column("allowed_origins", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("share_link", "allowed_origins")
