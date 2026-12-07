# SPDX-License-Identifier: Apache-2.0
"""État « désactivé » d'un compte (SEC-05)

`disabled_at` posé par app.compliance.accounts.disable_user (route admin ou synchro Keycloak) ;
`disabled_source` : admin | idp | idp_deleted (seul `idp` est réactivé automatiquement).

Revision ID: 0230
Revises: 0200
Create Date: 2026-12-07
"""

import sqlalchemy as sa

from alembic import op

revision = "0230"
down_revision = "0200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("disabled_source", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "disabled_source")
    op.drop_column("users", "disabled_at")
