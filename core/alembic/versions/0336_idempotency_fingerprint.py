"""empreinte de la demande sur les rejeux de collecte et de soumission publique (#398)

Colonnes nullables : une ligne antérieure (NULL) reste rejouable comme avant.

Revision ID: 0336
Revises: 0335
Create Date: 2027-01-01
"""

import sqlalchemy as sa

from alembic import op

revision = "0336"
down_revision = "0335"
branch_labels = None
depends_on = None

TABLES = ("collect_client_ops", "submissions")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("fingerprint", sa.String(64), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "fingerprint")
