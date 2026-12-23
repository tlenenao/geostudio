# SPDX-License-Identifier: Apache-2.0
"""alertes : persistance de la condition et accusé de réception (K05)

`alert_evaluations.condition_met` : la condition tenait-elle (compte la persistance
`forEvaluations`) ; rempli pour l'historique terminal (`firing` = vrai, `ok` = faux, exact
puisque `forEvaluations` valait implicitement 1). `acknowledged_by`/`acknowledged_at` :
accusé de réception de l'épisode en cours. Colonnes nullables, additives ; table qui porte
déjà tenant_id, accusé audité par la route (`alert.acknowledge`).

Revision ID: 0322
Revises: 0321
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0322"
down_revision = "0321"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_evaluations", sa.Column("condition_met", sa.Boolean(), nullable=True))
    op.add_column("alert_evaluations", sa.Column("acknowledged_by", sa.String(), nullable=True))
    op.add_column("alert_evaluations", sa.Column("acknowledged_at", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE alert_evaluations SET condition_met = (state = 'firing') "
        "WHERE state IN ('ok', 'firing')"
    )


def downgrade() -> None:
    # Perte assumée : persistance et accusés oubliés (retour au déclenchement immédiat).
    op.drop_column("alert_evaluations", "acknowledged_at")
    op.drop_column("alert_evaluations", "acknowledged_by")
    op.drop_column("alert_evaluations", "condition_met")
