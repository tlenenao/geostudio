# SPDX-License-Identifier: Apache-2.0
"""Z02 : rétention des historiques d'exécution (runs de pipeline, runs de rapport,
évaluations d'alerte) au-delà de `CORE_RUNS_RETENTION_DAYS` (0 = illimitée, défaut).

Jamais supprimés : la ligne la plus récente de chaque item (cadence des planifications,
état courant d'une alerte), un run de pipeline non terminal ou racine de reprise, un run
de rapport dont la notification est encore due."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, exists, select
from sqlalchemy.orm import Session, aliased

from app.alerts.models import AlertEvaluation
from app.pipelines.models import PipelineRun
from app.reports.models import ReportRun

_PIPELINE_TERMINAL = ("succeeded", "succeeded_with_rejects", "failed", "cancelled")


def _purge(session: Session, model, parent: str, cutoff: datetime, *extra) -> int:
    newer = aliased(model)
    stmt = delete(model).where(
        model.created_at < cutoff,
        # Une ligne plus récente existe pour le même item : celle-ci n'est pas la dernière.
        exists(
            select(1).where(
                getattr(newer, parent) == getattr(model, parent),
                newer.created_at > model.created_at,
            )
        ),
        *extra,
    )
    res = session.execute(stmt.execution_options(synchronize_session=False))
    return int(getattr(res, "rowcount", 0) or 0)


def purge_expired_runs(session: Session, *, days: int, now: datetime | None = None) -> int:
    """Supprime les historiques plus vieux que `days` jours. Retourne le nombre supprimé.
    ponytail: un DELETE par table sans lots ; à découper si un premier passage sur un
    historique de plusieurs millions de lignes tient la transaction trop longtemps."""
    if days <= 0:
        return 0
    cutoff = ((now or datetime.now(UTC)) - timedelta(days=days)).replace(tzinfo=None)
    return (
        _purge(
            session,
            PipelineRun,
            "pipeline_item_id",
            cutoff,
            and_(PipelineRun.status.in_(_PIPELINE_TERMINAL), PipelineRun.resumable.is_(False)),
        )
        + _purge(session, ReportRun, "report_item_id", cutoff, ReportRun.notified_at.is_not(None))
        + _purge(session, AlertEvaluation, "alert_rule_item_id", cutoff)
    )
