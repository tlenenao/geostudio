# SPDX-License-Identifier: Apache-2.0
"""Porte unique vers la file procrastinate (CORE-12, piège n°14).

- `enqueue(task, attempts=3, **kw)` : `attempts` essais ; échec -> 503 (route) ou False
  si `best_effort` (le balayage de reprise du domaine relancera la ligne restée `pending`).
- `enqueue_after_commit(session, task, **kw)` : différé au commit de la session (jamais
  avant : la ligne doit être visible du worker), toujours best effort, un seul essai.
- Contre-pression (Z05) : hors `best_effort`, une file (type de job) qui compte déjà
  `CORE_JOB_QUEUE_MAX_TODO` jobs `todo` (surcharge par file : `CORE_JOB_QUEUE_LIMITS`) refuse
  la mise en file : 503 `job_queue_full` + Retry-After. Les balayages (best effort) relancent
  des lignes déjà acceptées : jamais refusés. Une route dont la ligne `pending` est reprise par
  un balayage appelle `check_backpressure(task)` AVANT de la persister : sinon le 503 ne refuse
  rien (le balayage relance la ligne, le client réessaie, le travail tourne deux fois).
- Balayage de reprise : `if not enqueue(t, best_effort=True, attempts=1, ...): break`.
Toute tâche enfilée a un balayage de reprise (piège n°14) ; ce module ne le remplace pas."""

import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.error_codes import ErrorCode
from app.errors import ApiError
from app.jobs.after_commit import run_after_commit
from app.jobs.defer import defer_resilient
from app.settings import get_settings, job_queue_limits

logger = logging.getLogger(__name__)


QUEUE_FULL_RETRY_AFTER_S = 30


def check_backpressure(task: Any) -> None:
    queue = getattr(task, "queue", None)
    if not isinstance(queue, str):
        return
    settings = get_settings()
    limit = job_queue_limits(settings.core_job_queue_limits).get(
        queue, settings.core_job_queue_max_todo
    )
    if not limit:
        return
    # ponytail: compte puis defer sans verrou, plafond souple (N requêtes simultanées peuvent
    # le dépasser de N-1) ; verrou consultatif par file si un plafond strict devient nécessaire.
    try:
        rows = task.blueprint.job_manager.list_queues(queue=queue, status="todo")
    except Exception:
        logger.warning("contre-pression : comptage de la file %s impossible", queue, exc_info=True)
        return  # base injoignable : le defer qui suit rendra lui-même le 503
    if sum(r["todo"] for r in rows) >= limit:
        logger.warning("contre-pression : file %s pleine (%d jobs todo)", queue, limit)
        raise ApiError(
            503,
            ErrorCode.JOB_QUEUE_FULL,
            f"File de jobs « {queue} » saturée, réessayez plus tard.",
            headers={"Retry-After": str(QUEUE_FULL_RETRY_AFTER_S)},
        )


def enqueue(
    task: Any,
    /,
    *,
    best_effort: bool = False,
    attempts: int = 3,
    schedule_in: dict[str, int] | None = None,
    **kwargs: Any,
) -> bool:
    if not best_effort:
        check_backpressure(task)
    target = task.configure(schedule_in=schedule_in) if schedule_in else task
    try:
        defer_resilient(lambda: target.defer(**kwargs), attempts=attempts)
    except HTTPException:
        if not best_effort:
            raise
        logger.error(
            "enqueue %s abandonné : reprise par balayage",
            getattr(task, "name", task),
        )
        return False
    return True


def enqueue_after_commit(session: Session, task: Any, /, **kwargs: Any) -> None:
    def _fire() -> None:
        # Un seul essai : N écritures au commit (moisson) ne doivent pas coûter N×3 essais ;
        # le balayage de reprise du domaine relance la ligne.
        enqueue(task, best_effort=True, attempts=1, **kwargs)

    run_after_commit(session, _fire)
