# SPDX-License-Identifier: Apache-2.0
"""P5 : filtre d'`emit` — un événement portant un id d'objet n'est délivré qu'aux
webhooks dont le créateur peut lire cet objet (compte actif, `can()` au moment de l'émission)."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.outbox.models import OutboundWebhook
from app.sharing.authorization import AccessFacts, ObjectKind, can
from app.users.models import User


def creator_can_read(
    session: Session, facts: AccessFacts, kind: ObjectKind = "item"
) -> Callable[[OutboundWebhook], bool]:
    def check(hook: OutboundWebhook) -> bool:
        creator = session.get(User, hook.created_by)
        return (
            creator is not None
            and creator.is_active
            and can(
                session,
                user_id=creator.id,
                action="read",
                item=facts,
                kind=kind,
                actor_is_admin=creator.is_admin,
            )
        )

    return check
