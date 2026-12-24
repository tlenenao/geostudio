# SPDX-License-Identifier: Apache-2.0
"""users.tokens_valid_after : jetons OIDC refusés après déconnexion (REV-423, ASVS V7.4.1)

Posée par POST /me/sign-out ; un jeton dont `iat` lui est antérieur est refusé (REST et /mcp).
NULL = jamais déconnecté par le shell : comportement historique.

Revision ID: 0329
Revises: 0328
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0329"
down_revision = "0328"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("tokens_valid_after", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "tokens_valid_after")
