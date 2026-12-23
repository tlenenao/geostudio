# SPDX-License-Identifier: Apache-2.0
"""tile_cache_entries : niveau partagé du cache de tuiles MVT (O06, REV-494)

Table UNLOGGED (un cache : perdue au crash sans dommage, aucune écriture WAL). Partagée entre les
processus et les réplicas `core` ; bornée en octets par CORE_TILE_CACHE_SHARED_BYTES (éviction
des plus anciennes, app.features.tile_cache.trim_shared). Pas d'audit_log : écriture à chaque
tuile manquée, aucune donnée métier (même exception que rate_limit_counters, ADR 0019).
Privilèges du rôle applicatif : hérités d'ALTER DEFAULT PRIVILEGES du migrateur.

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
    op.create_table(
        "tile_cache_entries",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("aggregated", sa.Boolean(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        prefixes=["UNLOGGED"],
    )
    op.create_index("ix_tile_cache_entries_created_at", "tile_cache_entries", ["created_at"])


def downgrade() -> None:
    # Un cache : le perdre ne perd aucune donnée.
    op.drop_table("tile_cache_entries")
