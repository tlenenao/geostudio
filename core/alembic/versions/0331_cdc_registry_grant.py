# SPDX-License-Identifier: Apache-2.0
"""Moindre privilège Postgres sur installation neuve (REV-460, REV-461)

`scripts/db_roles.py` ne donne plus au CDC de privilège par défaut sur les tables du migrateur :
il ne lit que les collections et leur registre. `db-init` tourne AVANT les migrations : sur une
installation neuve, `collections` n'existe pas encore quand il pose les GRANT, d'où ce GRANT ici
(sans lui, le cdc-worker échouerait jusqu'au redémarrage suivant). Même raison pour le DML du
runtime sur `alembic_version` (accordé par le privilège par défaut du migrateur). Noms de rôles
de production (`RoleNames`) ; absents (tests en superutilisateur, rôles maison) : rien à faire,
`db_roles.transfer_ownership` pose les mêmes privilèges à chaque démarrage.

Revision ID: 0331
Revises: 0330
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0331"
down_revision = "0330"
branch_labels = None
depends_on = None

_CDC = "geostudio_cdc"
_APP = "geostudio_app"


def _exists(role: str) -> bool:
    query = sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r")
    return op.get_bind().execute(query, {"r": role}).first() is not None


def upgrade() -> None:
    if _exists(_CDC):
        op.execute(f'GRANT SELECT ON public.collections TO "{_CDC}"')
    if _exists(_APP):
        op.execute(f'REVOKE INSERT, UPDATE, DELETE ON public.alembic_version FROM "{_APP}"')


def downgrade() -> None:
    # Privilèges plus étroits sans effet sur le schéma : rien à défaire (la version précédente de
    # db_roles les rouvre à son démarrage).
    pass
