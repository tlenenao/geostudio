# SPDX-License-Identifier: Apache-2.0
"""qualité des données : score par rapport (K08)

`quality_reports.score` : % d'entités qui ne violent aucune règle `constraint`/`batch`, calculé
par le worker à la fin du contrôle. Nullable et sans backfill : les rapports antérieurs n'ont
compté que les violations par règle, pas les entités distinctes (score non reconstructible).
Table qui porte déjà tenant_id ; le déclenchement reste audité (`collection.quality_check`).

Revision ID: 0323
Revises: 0322
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0323"
down_revision = "0322"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("quality_reports", sa.Column("score", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("quality_reports", "score")  # perte assumée : scores et tendance oubliés
