# SPDX-License-Identifier: Apache-2.0
"""REV-280f : retard du lac en octets de WAL, mesuré côté lecture par LSN
(`pg_current_wal_lsn` - `confirmed_flush_lsn` du slot CDC). Complète `asOf`
(fraîcheur en temps), qui reste la mesure de référence."""

import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_CDC_SLOT = (
    "geostudio_cdc_slot"  # dupliqué à dessein comme app/instance/routes.py (= consumer.SLOT_NAME)
)


def _probe(session: Session, sql: str, params: dict[str, Any]) -> Any:
    """Une ligne de mesure sous SAVEPOINT : un échec (droits, base sans WAL logique)
    n'annule que le savepoint, jamais le travail en cours de la session appelante
    (session d'un run, d'une requête)."""
    with session.begin_nested():
        return session.execute(text(sql), params).first()


class LakeWaitRefusedError(RuntimeError):
    """La session porte une écriture en attente : l'attente (qui commite) est refusée.
    Couche la plus basse (`app.analytics`) : l'appelant la traduit dans son canal d'erreur
    (pipelines : `PipelineRuntimeError` avec le nœud, revue finale m4)."""


def lake_lag_bytes(session: Session) -> int | None:
    """Octets de WAL pas encore confirmés par le worker CDC ; None sans slot
    ou si la mesure est impossible (droits, base sans WAL logique)."""
    try:
        row = _probe(
            session,
            "SELECT pg_wal_lsn_diff(pg_current_wal_lsn(), confirmed_flush_lsn)::bigint "
            "FROM pg_replication_slots WHERE slot_name = :n",
            {"n": _CDC_SLOT},
        )
    except Exception as exc:
        logger.warning("lag du lac: mesure LSN impossible (%s)", type(exc).__name__)
        return None
    return None if row is None or row[0] is None else max(0, int(row[0]))


def wait_for_lake(
    session: Session,
    *,
    max_wait_s: float,
    poll_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    check: Callable[[], None] | None = None,
) -> bool:
    """DATA-03 : attend que le worker CDC ait confirmé TOUT le WAL écrit avant l'appel
    (cible = `pg_current_wal_insert_lsn()` figée maintenant : position d'insertion, qui
    couvre aussi un commit `synchronous_commit=off` pas encore écrit — `pg_current_wal_lsn()`
    peut être en deçà et faire répondre « à jour » trop tôt). Le slot est global : une fois la
    cible atteinte, toutes les collections sont à jour au moins jusqu'à cet instant.
    False si le délai expire, sans slot, ou si la mesure est impossible.

    Jamais au-delà de `max_wait_s` (le dernier sommeil est raccourci à l'échéance).
    La transaction de `session` est COMMITÉE avant chaque sommeil (aucune transaction ni
    connexion tenue pendant l'attente) : ne l'appeler que sur une session sans écriture
    à garder atomique avec la suite — garde : `LakeWaitRefusedError` si la session porte des objets
    nouveaux/modifiés/supprimés non flushés (une écriture déjà flushée reste invisible à
    cette garde). `check` (garde d'annulation/durée du run) est appelé à chaque tour, hors
    du `try` : son exception n'est jamais avalée."""
    if session.new or session.dirty or session.deleted:
        raise LakeWaitRefusedError(
            "attente du lac refusée : la session porte une écriture en attente"
        )
    deadline = clock() + max_wait_s
    try:
        target = _probe(session, "SELECT pg_current_wal_insert_lsn()::text", {})[0]
    except Exception as exc:  # droits, base sans WAL logique : même repli que lake_lag_bytes
        logger.warning("attente du lac impossible (%s)", type(exc).__name__)
        return False
    while True:
        if check is not None:
            check()
        try:
            row = _probe(
                session,
                "SELECT confirmed_flush_lsn >= CAST(:t AS pg_lsn) "
                "FROM pg_replication_slots WHERE slot_name = :n",
                {"t": target, "n": _CDC_SLOT},
            )
            session.commit()
        except Exception as exc:
            logger.warning("attente du lac impossible (%s)", type(exc).__name__)
            return False
        if row is None:
            return False
        if row[0]:
            return True
        remaining = deadline - clock()
        if remaining <= 0:
            return False
        sleep(min(poll_s, remaining))
