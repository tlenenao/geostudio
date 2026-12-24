# SPDX-License-Identifier: Apache-2.0
"""rapports planifiés : XLSX et mise en page (K04)

`report_runs.data_export_job_id` : un rapport XLSX produit un export de collection
(collection_export_jobs) au lieu d'un rendu (export_jobs). `export_jobs.layout_override` :
feuille (format, orientation) d'un rapport planifié, prioritaire sur celle de l'app.
Colonnes nullables, additives : les lignes existantes gardent leur comportement. Pas de
tenant_id/audit nouveaux : colonnes ajoutées à des tables qui les portent déjà.

Revision ID: 0321
Revises: 0320
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0321"
down_revision = "0320"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("report_runs", sa.Column("data_export_job_id", sa.String(), nullable=True))
    op.add_column("export_jobs", sa.Column("layout_override", sa.JSON(), nullable=True))


def downgrade() -> None:
    # Perte assumée : les runs XLSX perdent le lien vers leur fichier (affichés en erreur),
    # les rendus en attente retombent sur la mise en page de l'app.
    op.drop_column("export_jobs", "layout_override")
    op.drop_column("report_runs", "data_export_job_id")
