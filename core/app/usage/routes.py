# SPDX-License-Identifier: Apache-2.0
"""Routes de lecture d'audit_log (GAP-03b + GAP-71/28) — jamais d'écriture,
app.audit.writer reste l'unique point d'écriture. tasks.view restreint à
soi-même ; tasks.view_all lève cette restriction."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.clock import iso_z
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import (
    RequireAnyPrivilege,
    RequirePrivilege,
    has_privilege,
)
from app.roles.privileges import Privilege
from app.usage import service
from app.usage.schemas import (
    UsageActorStatRead,
    UsageResourceStatRead,
    UsageSummaryRead,
    UsageTaskPage,
    UsageTaskRead,
)
from app.users.models import User

router = APIRouter()


def _utc(dt: datetime) -> datetime:
    """Une date sans fuseau est lue en UTC (comparable à `now(UTC)`)."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@router.get(
    "/usage/tasks",
    response_model=UsageTaskPage,
    dependencies=[
        Depends(RequireAnyPrivilege(Privilege.TASKS_VIEW.value, Privilege.TASKS_VIEW_ALL.value))
    ],
)
def list_usage_tasks(
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
    actorId: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> UsageTaskPage:
    sees_all = has_privilege(session, user, Privilege.TASKS_VIEW_ALL.value)
    if not sees_all:
        if actorId is not None and actorId != user.id:
            raise ApiError(
                403,
                ErrorCode.CANNOT_VIEW_ANOTHER_ACTOR_S_TASKS,
                "cannot view another actor's tasks",
            )
        actorId = user.id
    rows, total = service.list_tasks(
        session,
        tenant_id=user.tenant_id,
        actor_id=actorId,
        page=page,
        page_size=pageSize,
    )
    # j08-012 : une seule requête pour les noms d'acteurs de la page.
    actor_ids = {r.actor_id for r in rows if r.actor_id}
    names = (
        dict(
            session.execute(
                select(User.id, User.username).where(
                    User.tenant_id == user.tenant_id, User.id.in_(actor_ids)
                )
            ).all()
        )
        if actor_ids
        else {}
    )
    # REV-285(f) : titres résolus ici en une passe groupée (plus de getItem
    # par ligne côté shell), filtrés par le droit de lecture du demandeur.
    titles = service.readable_item_titles(session, user=user, item_ids=[r.object_id for r in rows])
    return UsageTaskPage(
        tasks=[
            UsageTaskRead(
                id=r.id,
                actorId=r.actor_id,
                actorUsername=names.get(r.actor_id) if r.actor_id else None,
                action=r.action,
                objectType=r.object_type,
                objectId=r.object_id,
                objectTitle=titles.get(r.object_id),
                createdAt=iso_z(r.created_at),
            )
            for r in rows
        ],
        total=total,
        page=page,
        pageSize=pageSize,
    )


@router.get(
    "/usage/summary",
    response_model=UsageSummaryRead,
    dependencies=[Depends(RequirePrivilege(Privilege.TASKS_VIEW_ALL.value))],
)
def get_usage_summary(
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(10, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> UsageSummaryRead:
    until_dt = _utc(until) if until else datetime.now(UTC)
    since_dt = _utc(since) if since else until_dt - timedelta(days=30)
    if since_dt > until_dt:
        raise ApiError(
            400, ErrorCode.SINCE_MUST_NOT_BE_AFTER_UNTIL, "since must not be after until"
        )
    summary = service.summarize(
        session, tenant_id=user.tenant_id, since=since_dt, until=until_dt, limit=limit
    )
    titles = service.readable_item_titles(
        session, user=user, item_ids=[r.object_id for r in summary.by_resource]
    )
    return UsageSummaryRead(
        byActor=[
            UsageActorStatRead(actorId=a.actor_id, actorUsername=a.actor_username, count=a.count)
            for a in summary.by_actor
        ],
        byResource=[
            UsageResourceStatRead(
                objectType=r.object_type,
                objectId=r.object_id,
                count=r.count,
                objectTitle=titles.get(r.object_id),
            )
            for r in summary.by_resource
        ],
        totalActions=summary.total_actions,
        windowStart=iso_z(since_dt),
        windowEnd=iso_z(until_dt),
    )
