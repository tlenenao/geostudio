# SPDX-License-Identifier: Apache-2.0
"""audit_log : request_id et IP de la requête d'origine (REV-430, ASVS V16.2.1)

Colonnes nullables, sans valeur de remplissage : les lignes existantes (et celles des jobs) n'ont
pas de requête. Le hachage de la chaîne (AUD-092) ne les couvre pas : lignes scellées inchangées.
Le trigger append-only ne porte que sur UPDATE/DELETE, l'ajout de colonnes ne le touche pas.

Revision ID: 0334
Revises: 0333
Create Date: 2026-12-24
"""

import sqlalchemy as sa

from alembic import op

revision = "0334"
down_revision = "0333"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_log", sa.Column("request_id", sa.String(), nullable=True))
    op.add_column("audit_log", sa.Column("ip", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("audit_log", "ip")
    op.drop_column("audit_log", "request_id")
