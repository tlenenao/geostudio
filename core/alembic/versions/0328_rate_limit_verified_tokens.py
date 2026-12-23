# SPDX-License-Identifier: Apache-2.0
"""rate_limit_verified_tokens : registre des jetons vérifiés du limiteur, partagé (O07, REV-404)

Table UNLOGGED (TTL 300 s : perdue au crash sans dommage, le jeton est recompté sur l'IP jusqu'à
sa prochaine validation). Même exception d'infrastructure que rate_limit_counters (ADR 0019) :
pas de tenant_id ni d'audit_log, clé = SHA-256 de l'en-tête Authorization.

Revision ID: 0328
Revises: 0327
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0328"
down_revision = "0327"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_verified_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("subject", sa.String(), nullable=False),
        # Z06 : tenant (plafond agrégé) et créateur d'une clé d'API, relus par un autre réplica.
        sa.Column("tenant", sa.String(), nullable=True),
        sa.Column("owner", sa.String(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        prefixes=["UNLOGGED"],
    )


def downgrade() -> None:
    # Un cache de 300 s : le perdre ne perd aucune donnée.
    op.drop_table("rate_limit_verified_tokens")
