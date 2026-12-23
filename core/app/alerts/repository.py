# SPDX-License-Identifier: Apache-2.0
"""Mirrors app.pipelines.repository (SP-15a/h) exactly: "last evaluation"
is always derived from alert_evaluations (never a duplicated column on the
config), and list_due_rules reuses the same reclaim-by-age discipline as
list_due_pipelines — a "pending" evaluation older than
_PENDING_RECLAIM_MINUTES is presumed stuck and becomes eligible again."""

import uuid
from datetime import UTC, datetime, timedelta

import croniter
from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.alerts.models import AlertEvaluation
from app.clock import utcnow
from app.configs import repository as configs_repo

_PENDING_RECLAIM_MINUTES = 60
# j09b-009 : message posé sur une évaluation `pending` périmée que le balayage clôt avant d'en
# créer une nouvelle. Ignoré par _previous_terminal_evaluation (app.alerts.jobs) : ce n'est pas
# un état réel de la règle.
STALE_EVALUATION_ERROR = "évaluation interrompue (worker arrêté), reprise par le balayage"


def create_evaluation(
    session: Session, *, tenant_id: str, alert_rule_item_id: str
) -> AlertEvaluation:
    evaluation = AlertEvaluation(
        id=uuid.uuid4().hex,
        tenant_id=tenant_id,
        alert_rule_item_id=alert_rule_item_id,
        state="pending",
    )
    session.add(evaluation)
    session.flush()
    session.refresh(evaluation)
    return evaluation


def mark_evaluated(
    session: Session,
    *,
    evaluation_id: str,
    value: float | None,
    state: str,
    transitioned: bool,
    error: str | None = None,
    condition_met: bool | None = None,
) -> None:
    evaluation = session.get(AlertEvaluation, evaluation_id)
    if evaluation is None:
        return
    evaluation.value = value
    evaluation.state = state
    evaluation.transitioned = transitioned
    evaluation.error = error
    evaluation.condition_met = condition_met
    session.flush()


def acknowledge_latest_firing(
    session: Session, *, tenant_id: str, alert_rule_item_id: str, user_id: str
) -> AlertEvaluation | None:
    """K05 : accuse réception de l'épisode en cours — dernière évaluation terminale (les
    `pending` et les reprises périmées sont sautées), si elle est `firing` et pas déjà
    accusée ; sinon None."""
    latest = session.execute(
        select(AlertEvaluation)
        .where(
            AlertEvaluation.tenant_id == tenant_id,
            AlertEvaluation.alert_rule_item_id == alert_rule_item_id,
            AlertEvaluation.state != "pending",
            AlertEvaluation.error.is_distinct_from(STALE_EVALUATION_ERROR),
        )
        .order_by(AlertEvaluation.created_at.desc())
        .limit(1)
        .with_for_update()
    ).scalar_one_or_none()
    if latest is None or latest.state != "firing" or latest.acknowledged_at is not None:
        return None
    latest.acknowledged_by = user_id
    latest.acknowledged_at = utcnow()
    session.flush()
    return latest


def mark_notified(
    session: Session,
    *,
    evaluation_id: str,
    status: str,
    error: str | None = None,
    channels: dict | None = None,
) -> None:
    evaluation = session.get(AlertEvaluation, evaluation_id)
    if evaluation is None:
        return
    evaluation.notify_status = status
    evaluation.notify_error = error
    evaluation.notify_channels = channels
    session.flush()


def get_latest_evaluations_for_items(
    session: Session, *, item_ids: list[str]
) -> dict[str, AlertEvaluation]:
    """Batch de get_latest_evaluation pour une liste d'item_id — remplace
    l'appel par itération de list_due_rules (GAP-64, SP-49), même patron que
    app.pipelines.repository.get_latest_runs_for_items."""
    if not item_ids:
        return {}
    rn = (
        func.row_number()
        .over(
            partition_by=AlertEvaluation.alert_rule_item_id,
            order_by=AlertEvaluation.created_at.desc(),
        )
        .label("rn")
    )
    subq = (
        select(AlertEvaluation, rn)
        .where(AlertEvaluation.alert_rule_item_id.in_(item_ids))
        .subquery()
    )
    ae = aliased(AlertEvaluation, subq)
    rows = session.execute(select(ae).where(subq.c.rn == 1)).scalars().all()
    return {r.alert_rule_item_id: r for r in rows}


def get_evaluation(
    session: Session, *, tenant_id: str, evaluation_id: str
) -> AlertEvaluation | None:
    return session.execute(
        select(AlertEvaluation).where(
            AlertEvaluation.id == evaluation_id,
            AlertEvaluation.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()


def get_latest_evaluation(
    session: Session,
    *,
    tenant_id: str,
    alert_rule_item_id: str,
) -> AlertEvaluation | None:
    return (
        session.execute(
            select(AlertEvaluation)
            .where(
                AlertEvaluation.tenant_id == tenant_id,
                AlertEvaluation.alert_rule_item_id == alert_rule_item_id,
            )
            .order_by(AlertEvaluation.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def list_evaluations(
    session: Session,
    *,
    tenant_id: str,
    alert_rule_item_id: str,
    limit: int = 100,
    offset: int = 0,
) -> list[AlertEvaluation]:
    rows = (
        session.execute(
            select(AlertEvaluation)
            .where(
                AlertEvaluation.tenant_id == tenant_id,
                AlertEvaluation.alert_rule_item_id == alert_rule_item_id,
            )
            .order_by(AlertEvaluation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return list(rows)


def list_due_rules(session: Session) -> list[tuple[str, str]]:
    """Cross-tenant sweep, consumed by sweep_alert_rules_task (app.alerts.jobs,
    Task 9). Never exposed via a route (same discipline as
    list_due_pipelines): the tuple carries tenant_id in clear.
    Clôt en "error" (STALE_EVALUATION_ERROR) l'évaluation pending périmée qu'il reprend ;
    l'appelant commit."""
    now = datetime.now(UTC)
    due: list[tuple[str, str]] = []
    candidates = [
        (item_id, tenant_id, config)
        for item_id, tenant_id, config in configs_repo.list_configs_by_kind(
            session, kind="alert", refresh_enabled_only=True
        )
        if config.alert is not None and config.alert.refreshPolicy.enabled
    ]
    latest_by_item = get_latest_evaluations_for_items(session, item_ids=[c[0] for c in candidates])
    for item_id, tenant_id, config in candidates:
        policy = config.alert.refreshPolicy
        latest = latest_by_item.get(item_id)
        if latest is None:
            due.append((item_id, tenant_id))
            continue
        created_at = latest.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        if latest.state == "pending":
            if (now - created_at) < timedelta(minutes=_PENDING_RECLAIM_MINUTES):
                continue
            latest.state = "error"
            latest.error = STALE_EVALUATION_ERROR
            due.append((item_id, tenant_id))
            continue
        next_tick = croniter.croniter(policy.cron, created_at).get_next(datetime)
        if next_tick <= now:
            due.append((item_id, tenant_id))
    return due
