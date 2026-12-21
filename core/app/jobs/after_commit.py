# SPDX-License-Identifier: Apache-2.0
"""Exécute un callback (typiquement un `.defer()` procrastinate) APRÈS le commit de
la session, jamais avant : un job déféré avant le commit peut démarrer alors que la
ligne n'est pas encore visible, et reste orphelin si la transaction échoue
(piège n°14, REV-346). Un rollback abandonne les callbacks en attente.

Module sans dépendance interne : importable depuis les repositories sans cycle."""

from collections.abc import Callable

from sqlalchemy import event
from sqlalchemy.orm import Session, SessionTransaction

_KEY = "after_commit_callbacks"


def run_after_commit(session: Session, callback: Callable[[], None]) -> None:
    """Entrée = (callback, transaction courante, savepoint compris) : un savepoint annulé ne jette
    que ses propres callbacks ; un savepoint libéré garde les siens jusqu'au commit externe."""
    txn = session.get_nested_transaction() or session.get_transaction()
    session.info.setdefault(_KEY, []).append((callback, txn))


@event.listens_for(Session, "after_commit")
def _fire(session: Session) -> None:
    if session.in_nested_transaction():  # RELEASE SAVEPOINT : le commit externe n'a pas eu lieu
        return
    for callback, _ in session.info.pop(_KEY, []):
        callback()


def _within(txn: SessionTransaction | None, rolled_back: SessionTransaction) -> bool:
    while txn is not None:
        if txn is rolled_back:
            return True
        txn = txn.parent
    return False


@event.listens_for(Session, "after_soft_rollback")
def _discard_savepoint(session: Session, previous_transaction: SessionTransaction) -> None:
    if previous_transaction.nested and _KEY in session.info:
        session.info[_KEY] = [
            e for e in session.info[_KEY] if not _within(e[1], previous_transaction)
        ]


@event.listens_for(Session, "after_rollback")
def _discard(session: Session) -> None:
    if not session.in_nested_transaction():  # rollback externe seulement
        session.info.pop(_KEY, None)
