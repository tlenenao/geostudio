# SPDX-License-Identifier: Apache-2.0
"""P5 : filtre d'`emit` — un événement portant un id d'objet n'est délivré qu'aux
webhooks dont le créateur peut lire cet objet (compte actif, `can()` au moment de l'émission,
réévalué à la livraison par `app.webhooks.delivery`)."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.outbox.models import OutboundWebhook
from app.sharing.authorization import AccessFacts, ObjectKind, can
from app.sharing.geo_limits import resolve_geo_limits
from app.users.models import User


def creator_can_read(
    session: Session,
    facts: AccessFacts | None,
    kind: ObjectKind = "item",
    *,
    table_name: str | None = None,
) -> Callable[[OutboundWebhook], bool]:
    """`facts` None (objet introuvable) : fermé, aucune destination. `table_name` (entité
    d'une collection) : un créateur limité géographiquement sur cette table ne reçoit rien."""

    def check(hook: OutboundWebhook) -> bool:
        if facts is None:
            return False
        creator = session.get(User, hook.created_by)
        if creator is None or not creator.is_active:
            return False
        if not can(
            session,
            user_id=creator.id,
            action="read",
            item=facts,
            kind=kind,
            actor_is_admin=creator.is_admin,
        ):
            return False
        # ponytail: fail-closed comme refuse_if_geo_limited — même une entité DANS la zone
        # du créateur n'est pas notifiée ; test spatial par entité si un besoin réel apparaît.
        if table_name is None:
            return True
        limits = resolve_geo_limits(session, tenant_id=creator.tenant_id, user_id=creator.id)
        return table_name not in limits

    return check
