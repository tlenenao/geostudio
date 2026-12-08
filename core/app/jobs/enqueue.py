# SPDX-License-Identifier: Apache-2.0
"""Porte unique vers la file procrastinate (CORE-12, piège n°14).

- `enqueue(task, **kw)` : 3 essais ; échec -> 503 (route) ou False si `best_effort`
  (le balayage de reprise du domaine relancera la ligne restée `pending`).
- `enqueue_after_commit(session, task, **kw)` : différé au commit de la session (jamais
  avant : la ligne doit être visible du worker), toujours best effort.
Toute tâche enfilée a un balayage de reprise (piège n°14) ; ce module ne le remplace pas."""

import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.jobs.after_commit import run_after_commit
from app.jobs.defer import defer_resilient

logger = logging.getLogger(__name__)


def enqueue(
    task: Any,
    /,
    *,
    best_effort: bool = False,
    schedule_in: dict[str, int] | None = None,
    **kwargs: Any,
) -> bool:
    target = task.configure(schedule_in=schedule_in) if schedule_in else task
    try:
        defer_resilient(lambda: target.defer(**kwargs))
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
        enqueue(task, best_effort=True, **kwargs)

    run_after_commit(session, _fire)
