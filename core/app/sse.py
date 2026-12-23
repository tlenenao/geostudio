# SPDX-License-Identifier: Apache-2.0
"""Voie unique du temps réel (ADR 0026) : SSE en lecture seule, par sondage de la base.

Sans état de process côté données (ADR 0019) : chaque tick relit l'état dans une session
éphémère, donc n'importe quel réplica sert n'importe quel client et la reconnexion est gratuite.
Ni LISTEN/NOTIFY (inutilisable derrière PgBouncer en transaction) ni file en mémoire. Le flux se
ferme de lui-même après `lifetime_s` : le client se reconnecte (jeton renouvelé, droits
revérifiés). Utilisée par la cloche de notifications et par les collections en direct.
"""

import asyncio
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import contextmanager
from typing import Any

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app import db

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class Leases:
    """Baux datés par process (garde de ressource, pas un état métier) : ils expirent seuls,
    sans `release` à fuiter si le client part avant le 1er octet.

    ponytail: plafond effectif = N réplicas x limite ; partager via Postgres si ça compte."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._leases: dict[tuple[str, str], list[float]] = {}  # (tenant, user) -> échéances

    def clear(self) -> None:
        with self._lock:
            self._leases.clear()

    def try_acquire(
        self, tenant_id: str, user_id: str, *, per_user: int, per_tenant: int, lifetime_s: float
    ) -> bool:
        now = time.monotonic()
        with self._lock:
            for key in list(self._leases):
                self._leases[key] = [t for t in self._leases[key] if t > now]
                if not self._leases[key]:
                    del self._leases[key]
            mine = self._leases.get((tenant_id, user_id), [])
            tenant_total = sum(len(v) for (t, _), v in self._leases.items() if t == tenant_id)
            if len(mine) >= per_user or tenant_total >= per_tenant:
                return False
            self._leases.setdefault((tenant_id, user_id), []).append(now + lifetime_s + 5)
            return True


async def poll_stream[T](
    request: Request,
    read: Callable[[Session], T],
    render: Callable[[T], str],
    *,
    interval_s: float,
    lifetime_s: float,
) -> AsyncIterator[str]:
    """Émet `render(état)` au premier tick (synchronisation initiale) puis à chaque changement
    de `read(session)` ; un commentaire `: ping` sinon (battement de coeur)."""
    # Session de l'application (surchargeable en test), ouverte le temps d'un tick.
    dep: Callable[..., Any] = request.app.dependency_overrides.get(db.get_session, db.get_session)
    session_scope = contextmanager(dep)

    def tick() -> T:
        with session_scope() as session:
            return read(session)

    loop = asyncio.get_running_loop()
    deadline = loop.time() + lifetime_s
    last: object = object()
    yield "retry: 5000\n\n"
    first = True  # au moins un tick : une base lente ne doit pas produire un flux vide
    while first or (loop.time() < deadline and not await request.is_disconnected()):
        first = False
        state = await run_in_threadpool(tick)
        if state != last:
            last = state
            yield render(state)
        else:
            yield ": ping\n\n"
        await asyncio.sleep(interval_s)
