# SPDX-License-Identifier: Apache-2.0
"""Flux SSE de la cloche de notifications (L13 / D7, AUD-131), sur la voie unique `app.sse`
(ADR 0026). Le sondage de 45 s du shell reste le repli si le flux est coupé (proxy, plafond)."""

import json
from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import sse
from app.notifications.models import Notification
from app.notifications.repository import count_unread_notifications, get_notification_preference

POLL_INTERVAL_S = 5.0
STREAM_LIFETIME_S = 55.0
MAX_STREAMS_PER_USER = 3
MAX_STREAMS_PER_TENANT = 200

_leases = sse.Leases()


def try_acquire(tenant_id: str, user_id: str) -> bool:
    return _leases.try_acquire(
        tenant_id,
        user_id,
        per_user=MAX_STREAMS_PER_USER,
        per_tenant=MAX_STREAMS_PER_TENANT,
        lifetime_s=STREAM_LIFETIME_S,
    )


def _snapshot(session: Session, tenant_id: str, user_id: str) -> tuple[int, str | None]:
    preference = get_notification_preference(session, tenant_id=tenant_id, user_id=user_id)
    unread = count_unread_notifications(
        session, tenant_id=tenant_id, recipient_user_id=user_id, preference=preference
    )
    latest = None
    if preference != "none":
        latest = session.scalar(
            select(func.max(Notification.created_at)).where(
                Notification.tenant_id == tenant_id,
                Notification.recipient_user_id == user_id,
            )
        )
    return unread, latest.isoformat() if latest is not None else None


def event_stream(request: Request, tenant_id: str, user_id: str) -> AsyncIterator[str]:
    return sse.poll_stream(
        request,
        lambda session: _snapshot(session, tenant_id, user_id),
        lambda state: f"event: notifications\ndata: {json.dumps({'unread': state[0]})}\n\n",
        interval_s=POLL_INTERVAL_S,
        lifetime_s=STREAM_LIFETIME_S,
    )
