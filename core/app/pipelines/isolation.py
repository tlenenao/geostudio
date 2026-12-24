# SPDX-License-Identifier: Apache-2.0
"""AUD-029/DATA-05 : un run de pipeline dans un sous-processus jetable.

`_RunGuard` (runtime.py) n'interrompt que DuckDB : un code Python bloqué (GEOS, GDAL,
boucle httpCall) ou un DataFrame pandas hors `memory_limit` tenait tout le worker. Ici
le parent ne fait que surveiller : échéance dépassée ou annulation non suivie dans le
délai de grâce → SIGKILL ; plafond `RLIMIT_DATA` (pas `RLIMIT_AS`, qui compterait les
réservations virtuelles de DuckDB) ; `oom_score_adj=1000` pour que l'OOM-killer du
noyau choisisse l'enfant et jamais le worker ; `PR_SET_PDEATHSIG` pour qu'un enfant ne
survive pas à son parent. Mode `spawn` : jamais de fork d'un process multi-thread
(pool psycopg, threads procrastinate)."""

import ctypes
import multiprocessing
import os
import resource
import signal
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import duckdb

from app.settings import get_settings

EXIT_OUT_OF_MEMORY = 86
_PR_SET_PDEATHSIG = 1

Reason = Literal["ok", "error", "timeout", "memory", "aborted"]


@dataclass(frozen=True)
class Outcome:
    reason: Reason
    exitcode: int | None
    elapsed_s: float


def isolation_mode() -> str:
    return get_settings().core_etl_run_isolation.strip().lower() or "subprocess"


def run_memory_mb() -> int:
    return get_settings().core_etl_run_memory_mb


def kill_grace_s() -> float:
    return get_settings().core_etl_kill_grace_s


def _die_with_parent() -> None:
    # ponytail: Linux seul (prctl) ; ailleurs l'enfant orphelin finit par l'échéance.
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(_PR_SET_PDEATHSIG, signal.SIGKILL)
    except OSError:
        pass


def _prefer_oom_kill() -> None:
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000")
    except OSError:
        pass


def _child_main(target: Callable[..., None], args: tuple[Any, ...], memory_mb: int) -> None:
    _die_with_parent()
    _prefer_oom_kill()
    if memory_mb > 0:
        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))
    try:
        target(*args)
    except (MemoryError, duckdb.OutOfMemoryException):
        # sous RLIMIT_DATA, DuckDB lève OutOfMemoryException (OperationalError), pas MemoryError
        _close_sync_pool_quietly()  # os._exit saute l'atexit qui l'aurait fait
        os._exit(EXIT_OUT_OF_MEMORY)
    finally:
        _close_sync_pool_quietly()


def _close_sync_pool_quietly() -> None:
    """Rend à PgBouncer les connexions du pool SYNC ouvert par un `defer` de l'enfant.
    Jamais d'import ici (sous plafond mémoire, après un OOM) : pas de module, pas de pool."""
    jobs = sys.modules.get("app.jobs")
    if jobs is None:
        return
    try:
        jobs.close_sync_pool()
    except Exception:  # noqa: BLE001 — la sortie de l'enfant ne doit jamais en dépendre
        pass


def _safe(probe: Callable[[], bool]) -> bool:
    try:
        return bool(probe())
    except Exception:  # noqa: BLE001 — sonde en panne : l'échéance tient
        return False


def run_in_subprocess(
    target: Callable[..., None],
    args: tuple[Any, ...],
    *,
    timeout_s: float,
    memory_mb: int = 0,
    should_abort: Callable[[], bool] | None = None,
    abort_grace_s: float = 30.0,
    poll_s: float = 1.0,
) -> Outcome:
    proc = multiprocessing.get_context("spawn").Process(
        target=_child_main, args=(target, args, memory_mb)
    )
    started = time.monotonic()
    proc.start()
    abort_since: float | None = None
    killed: Reason | None = None
    try:
        while True:
            proc.join(poll_s)
            if proc.exitcode is not None:
                break
            now = time.monotonic()
            if now - started >= timeout_s:
                killed = "timeout"
                break
            if should_abort is not None and _safe(should_abort):
                abort_since = abort_since if abort_since is not None else now
                if now - abort_since >= abort_grace_s:
                    killed = "aborted"
                    break
    finally:
        if (
            proc.is_alive()
        ):  # sortie anormale du parent (KeyboardInterrupt…) : jamais d'enfant laissé
            proc.kill()
            proc.join()
    if killed is not None:
        proc.kill()
        proc.join()
        return Outcome(killed, proc.exitcode, time.monotonic() - started)
    code = proc.exitcode
    if code == 0:
        reason: Reason = "ok"
    elif code in (EXIT_OUT_OF_MEMORY, -signal.SIGKILL):
        reason = "memory"
    elif code in (-signal.SIGABRT, -signal.SIGSEGV) and memory_mb > 0:
        # Sous RLIMIT_DATA, une allocation refusée ne lève pas toujours MemoryError :
        # std::terminate d'une lib C++ (DuckDB, GEOS) sur bad_alloc (-6), ou déréférencement
        # quasi nul dans l'allocation elle-même (-11 ; core d'un enfant sous charge : faute en
        # 0x2910 dans bytearray___init__ -> libc, au plafond). Le code reste dans `exitcode`.
        reason = "memory"
    else:
        reason = "error"
    return Outcome(reason, code, time.monotonic() - started)
