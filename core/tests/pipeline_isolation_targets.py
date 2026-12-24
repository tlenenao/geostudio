# SPDX-License-Identifier: Apache-2.0
"""Cibles de `app.pipelines.isolation.run_in_subprocess` pour les tests : fonctions de
module, importables par un enfant `spawn` (une lambda ou une fonction locale ne se
sérialise pas). Aucune fixture pytest ici."""

import os
import signal
import time
from pathlib import Path


def noop() -> None:
    return None


def boom() -> None:
    raise RuntimeError("échec volontaire")


def write_pid_then_block(pid_file: str) -> None:
    """Nœud « bloqué » : ignore SIGTERM (seul SIGKILL l'arrête) puis dort."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    Path(pid_file).write_text(str(os.getpid()))
    time.sleep(3600)


def hog_memory() -> None:
    blocks = []
    while True:
        blocks.append(bytearray(32 * 1024 * 1024))


def sleep_then_mark(marker: str, seconds: float) -> None:
    time.sleep(seconds)
    Path(marker).write_text("done")


def sigkill_self() -> None:
    os.kill(os.getpid(), signal.SIGKILL)


def blocking_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Enfant réel dont `run_pipeline` reste bloqué hors DuckDB (GEOS/GDAL simulé)."""
    from app.pipelines import jobs

    jobs.run_pipeline = lambda *a, **k: time.sleep(3600)
    jobs._run_pipeline_child(run_id, tenant_id)


def hungry_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Enfant réel dont `run_pipeline` alloue sans fin (pandas hors memory_limit simulé)."""
    from app.pipelines import jobs

    def hog(*a, **k):
        blocks = []
        while True:
            blocks.append(bytearray(64 * 1024 * 1024))

    jobs.run_pipeline = hog
    jobs._run_pipeline_child(run_id, tenant_id)


def duckdb_hog() -> None:
    import duckdb

    duckdb.connect().execute("CREATE TABLE t AS SELECT random() AS x FROM range(300000000)")


def checkpoint_then_killed(run_id: str, tenant_id: str) -> None:
    """Enfant réel : un nœud terminé a laissé son point de reprise (manifest), puis le
    processus est tué net (SIGKILL, comme l'OOM killer). Le kill suit TOUJOURS l'écriture
    du manifest ; une échéance du superviseur, elle, court dès le `spawn` et tuait l'enfant
    avant le manifest dès que son démarrage (~2,5 s) dépassait les 3 s d'échéance."""
    from app.pipelines import checkpoints, jobs

    def run_then_killed(*a, **k):
        run_dir = checkpoints._run_dir(tenant_id, run_id)
        os.makedirs(run_dir, exist_ok=True)
        Path(run_dir, "manifest.json").write_text("{}")
        os.kill(os.getpid(), signal.SIGKILL)

    jobs.run_pipeline = run_then_killed
    jobs._run_pipeline_child(run_id, tenant_id)


def sigabrt_self() -> None:
    """std::terminate d'une lib C++ (DuckDB, GEOS) sur échec d'allocation : SIGABRT."""
    os.kill(os.getpid(), signal.SIGABRT)


def sigsegv_self() -> None:
    """Échec d'allocation sous RLIMIT_DATA non converti en MemoryError : déréférencement
    quasi nul dans l'allocation (core analysé : bytearray___init__ -> libc, adresse 0x2910)."""
    os.kill(os.getpid(), signal.SIGSEGV)


def sync_pool_then_oom(marker: str) -> None:
    """Pool SYNC ouvert dans l'enfant (un `defer`) puis OOM : le pool doit être fermé avant
    `os._exit`, qui saute l'atexit."""
    from app import jobs

    class _Pool:
        def close(self) -> None:
            Path(marker).write_text("closed")

    jobs._SYNC_POOLS["fake"] = _Pool()  # type: ignore[assignment]
    raise MemoryError
