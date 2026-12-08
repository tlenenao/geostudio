# SPDX-License-Identifier: Apache-2.0
"""Porte unique vers la file procrastinate (CORE-12, piège n°14).

- `enqueue(task, attempts=3, **kw)` : `attempts` essais ; échec -> 503 (route) ou False
  si `best_effort` (le balayage de reprise du domaine relancera la ligne restée `pending`).
- `enqueue_after_commit(session, task, **kw)` : différé au commit de la session (jamais
  avant : la ligne doit être visible du worker), toujours best effort, un seul essai.
- Balayage de reprise : `if not enqueue(t, best_effort=True, attempts=1, ...): break`.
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
    attempts: int = 3,
    schedule_in: dict[str, int] | None = None,
    **kwargs: Any,
) -> bool:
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
