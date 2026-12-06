# SPDX-License-Identifier: Apache-2.0
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.notifications import stream
from app.notifications.models import Notification
from app.notifications.repository import (
    count_unread_notifications,
    get_notification_preference,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    set_notification_preference,
)
from app.notifications.schemas import (
    NotificationPage,
    NotificationPreferencePatch,
    NotificationPreferenceRead,
    NotificationRead,
    UnreadCount,
)
from app.users.models import User

router = APIRouter()

_VALID_PREFERENCE_VALUES = {"all", "failures_only", "none"}


def _notification_json(notification: Notification) -> NotificationRead:
    return NotificationRead(
        id=notification.id,
        kind=notification.kind,
        status=notification.status,
        itemId=notification.item_id,
        itemResourceType=notification.item_resource_type,
        itemTitle=notification.item_title,
        errorMessage=notification.error_message,
        createdAt=notification.created_at.isoformat(),
        readAt=notification.read_at.isoformat() if notification.read_at is not None else None,
    )


@router.get("/notifications", response_model=NotificationPage)
def get_notifications(
    page: int = Query(1, ge=1),
    pageSize: int = Query(20, ge=1, le=200),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> NotificationPage:
    preference = get_notification_preference(session, tenant_id=user.tenant_id, user_id=user.id)
    notifications, total = list_notifications(
        session,
        tenant_id=user.tenant_id,
        recipient_user_id=user.id,
        preference=preference,
        page=page,
        page_size=pageSize,
    )
    return NotificationPage(
        notifications=[_notification_json(n) for n in notifications],
        total=total,
        page=page,
        pageSize=pageSize,
    )


@router.get("/notifications/stream")
def get_notifications_stream(request: Request, user: User = Depends(get_current_user)) -> Response:
    """SSE : pousse le compte de non-lues à chaque changement (repli : sondage)."""
    if not stream.try_acquire(user.tenant_id, user.id):
        return JSONResponse(
            status_code=429,
            media_type="application/problem+json",
            headers={"Retry-After": "10"},
            content={
                "type": "about:blank",
                "title": "Too Many Requests",
                "status": 429,
                "detail": "Trop de flux de notifications ouverts.",
            },
        )
    return StreamingResponse(
        stream.event_stream(request, user.tenant_id, user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/notifications/unread-count", response_model=UnreadCount)
def get_unread_count(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> UnreadCount:
    preference = get_notification_preference(session, tenant_id=user.tenant_id, user_id=user.id)
    count = count_unread_notifications(
        session, tenant_id=user.tenant_id, recipient_user_id=user.id, preference=preference
    )
    return UnreadCount(count=count)


@router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
def post_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> NotificationRead:
    notification = mark_notification_read(
        session,
        tenant_id=user.tenant_id,
        recipient_user_id=user.id,
        notification_id=notification_id,
    )
    if notification is None:
        raise ApiError(404, ErrorCode.NOTIFICATION_NOT_FOUND, "notification not found")
    return _notification_json(notification)


@router.post("/notifications/read-all", status_code=204)
def post_notifications_read_all(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    preference = get_notification_preference(session, tenant_id=user.tenant_id, user_id=user.id)
    mark_all_notifications_read(
        session, tenant_id=user.tenant_id, recipient_user_id=user.id, preference=preference
    )


@router.get("/notifications/preference", response_model=NotificationPreferenceRead)
def get_preference(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> NotificationPreferenceRead:
    value = get_notification_preference(session, tenant_id=user.tenant_id, user_id=user.id)
    return NotificationPreferenceRead(value=value)


@router.patch("/notifications/preference", response_model=NotificationPreferenceRead)
def patch_preference(
    body: NotificationPreferencePatch,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> NotificationPreferenceRead:
    if body.value not in _VALID_PREFERENCE_VALUES:
        raise ApiError(
            400, ErrorCode.UNKNOWN_PREFERENCE_VALUE, f"unknown preference value: {body.value}"
        )
    value = set_notification_preference(
        session, tenant_id=user.tenant_id, user_id=user.id, value=body.value
    )
    # P20.15 (c03-010) : règle « audit_log sur toute écriture » pour le choix
    # persistant de l'utilisateur. Exemption assumée : les accusés de lecture
    # (read / read-all) sont un état d'affichage jetable, pas une décision.
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="notification.preference.update",
        object_type="user",
        object_id=user.id,
        payload={"value": value},
    )
    return NotificationPreferenceRead(value=value)
