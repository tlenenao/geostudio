# SPDX-License-Identifier: Apache-2.0
"""Fabrique de sessions des tâches worker, sans autre dépendance que app.db
(importable depuis app.items/app.collections sans violer le contrat de couches)."""

import logging
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.db import make_engine, make_session_factory
from app.settings import get_settings

_engines: dict[str, Engine] = {}


def _engine(url: str) -> Engine:
    """Un Engine par URL et par process worker, créé paresseusement (c02-013) :
    avant, chaque exécution de tâche en créait un (pool compris), jamais libéré.
    SQLite mémoire exclu du cache : chaque appel y est volontairement une base
    neuve (tests)."""
    if "memory" in url:
        return make_engine(url)
    if url not in _engines:
        _engines[url] = make_engine(url)
    return _engines[url]


logger = logging.getLogger(__name__)


def session_factory() -> sessionmaker[Session]:
    """Engine + session factory depuis `DATABASE_URL`. Sans elle : RuntimeError (CORE-04),
    jamais de repli silencieux sur une base en mémoire."""
    url = get_settings().database_url or ""
    if not url:
        raise RuntimeError("DATABASE_URL est requise pour le worker : refus de démarrer sans base")
    return make_session_factory(_engine(url))


def database_reachable() -> bool:
    """`SELECT 1` : /health distingue « base morte » de « file illisible » (REV-364 g)."""
    try:
        with session_factory()() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        logger.debug("base injoignable pour /health", exc_info=True)
        return False
    return True


def jobs_backlog() -> dict[str, Any] | None:
    """Santé de la file procrastinate (t02-013/j09-014) : nombre de jobs `todo` et
    âge du plus ancien, au total et PAR FILE (`queues`) : un worker arrêté se voit à
    un âge qui grandit sur SA file, même si les workers des autres files tournent.
    None si la table est absente ou la base injoignable (la route reste disponible)."""
    try:
        with session_factory()() as session:
            rows = session.execute(
                text(
                    # scheduled_at est NULL pour un defer() immédiat : l'âge se lit alors
                    # sur l'événement « deferred » (un seul par job).
                    "SELECT j.queue_name, COUNT(*), "
                    "EXTRACT(EPOCH FROM now() - MIN(COALESCE(j.scheduled_at, e.at))) "
                    "FROM procrastinate_jobs j LEFT JOIN procrastinate_events e "
                    "ON e.job_id = j.id AND e.type = 'deferred' "
                    "WHERE j.status = 'todo' "
                    "AND (j.scheduled_at IS NULL OR j.scheduled_at <= now()) "
                    "GROUP BY j.queue_name"
                )
            ).all()
    except Exception:
        logger.debug("file de jobs illisible pour /health", exc_info=True)
        return None
    ages = [int(oldest) for _, _, oldest in rows if oldest is not None]
    return {
        "todo": sum(int(n) for _, n, _ in rows),
        "oldestTodoAgeSeconds": max(ages) if ages else None,
        "queues": {
            q: {"todo": int(n), "oldestTodoAgeSeconds": None if o is None else int(o)}
            for q, n, o in rows
        },
    }
