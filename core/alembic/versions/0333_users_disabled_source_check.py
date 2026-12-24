# SPDX-License-Identifier: Apache-2.0
"""CHECK sur les valeurs de users.disabled_source (REV-597)

0230 ne garantissait que la cohérence `disabled_at`/`disabled_source` ; une valeur hors
admin | idp | idp_deleted (jamais réactivée, jamais lue) passait. Le CHECK ferme la porte.
Échoue à l'upgrade si une ligne existante porte une autre valeur (à corriger à la main :
aucun chemin applicatif n'en écrit).

Revision ID: 0333
Revises: 0332
Create Date: 2026-12-24
"""

from alembic import op

revision = "0333"
down_revision = "0332"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_users_disabled_source_values",
        "users",
        "disabled_source IN ('admin', 'idp', 'idp_deleted')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_disabled_source_values", "users", type_="check")
