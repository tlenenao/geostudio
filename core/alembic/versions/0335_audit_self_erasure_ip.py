# SPDX-License-Identifier: Apache-2.0
"""audit_log : IP retirée des lignes d'effacement de son propre compte (#358)

`user.erase` écrite après le nettoyage portait l'IP de la personne effacée. L'IP est hors du
hachage de la chaîne : les lignes scellées restent vérifiables. Donnée personnelle effacée, donc
rien à restaurer au retour arrière.

Revision ID: 0335
Revises: 0334
Create Date: 2026-12-26
"""

from alembic import op

revision = "0335"
down_revision = "0334"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Le trigger append-only n'admet une mise à jour qu'en maintenance (transaction en cours seule).
    op.execute("SELECT set_config('app.audit_maintenance', 'on', true)")
    op.execute(
        "UPDATE audit_log SET ip = NULL "
        "WHERE action = 'user.erase' AND actor_id = object_id AND ip IS NOT NULL"
    )
    op.execute("SELECT set_config('app.audit_maintenance', 'off', true)")


def downgrade() -> None:
    pass
