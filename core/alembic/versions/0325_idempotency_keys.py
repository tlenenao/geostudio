# SPDX-License-Identifier: Apache-2.0
"""idempotency_keys : clés `Idempotency-Key` des écritures REST sensibles (Z04)

Import (POST /uploads), export (POST /export) et partage (POST /items/{id}/share-links) :
un rejeu avec la même clé retrouve le résultat d'origine. Table neuve, `tenant_id` posé ;
l'écriture métier qu'elle protège porte déjà son audit. Rétention 30 j (cron de maintenance).

Revision ID: 0325
Revises: 0324
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0325"
down_revision = "0324"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "tenant_id", "actor_id", "scope", "key", name="uq_idempotency_keys_key"
        ),
    )
    op.create_index("ix_idempotency_keys_created_at", "idempotency_keys", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_idempotency_keys_created_at", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
