# SPDX-License-Identifier: Apache-2.0
"""AUD-029/DATA-05 : un run de pipeline vit dans un sous-processus jetable — tué net à
l'échéance, borné en mémoire, sans entraîner ses voisins."""

import os
import signal
import threading
import time

import pytest

from app.pipelines import isolation
from tests import pipeline_isolation_targets as targets


def test_child_success_is_ok():
    out = isolation.run_in_subprocess(targets.noop, (), timeout_s=60)
    assert (out.reason, out.exitcode) == ("ok", 0)


def test_child_exception_is_error():
    out = isolation.run_in_subprocess(targets.boom, (), timeout_s=60)
    assert out.reason == "error"
    assert out.exitcode == 1


def test_blocked_child_is_killed_within_timeout_plus_30s(tmp_path):
    pid_file = tmp_path / "pid"
    started = time.monotonic()
    out = isolation.run_in_subprocess(
        targets.write_pid_then_block, (str(pid_file),), timeout_s=2, poll_s=0.2
    )
    assert out.reason == "timeout"
    assert time.monotonic() - started < 2 + 30
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)


def test_memory_hog_fails_alone_while_a_sibling_run_succeeds(tmp_path):
    marker = tmp_path / "sibling"
    results: dict[str, isolation.Outcome] = {}

    def run(name, target, args):
        results[name] = isolation.run_in_subprocess(target, args, timeout_s=60, memory_mb=256)

    threads = [
        threading.Thread(target=run, args=("hog", targets.hog_memory, ())),
        threading.Thread(target=run, args=("sibling", targets.sleep_then_mark, (str(marker), 2.0))),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results["hog"].reason == "memory"
    # MemoryError -> code 86 ; ou SIGSEGV dans l'allocation refusée (cf. test sigsegv ci-dessous)
    assert results["hog"].exitcode in (isolation.EXIT_OUT_OF_MEMORY, -signal.SIGSEGV)
    assert results["sibling"].reason == "ok"
    assert marker.read_text() == "done"


def test_sigkilled_child_is_reported_as_memory():
    """SIGKILL hors échéance = OOM-killer du noyau (oom_score_adj=1000 désigne l'enfant)."""
    out = isolation.run_in_subprocess(targets.sigkill_self, (), timeout_s=60)
    assert out.reason == "memory"


def test_abort_kills_a_child_that_does_not_stop_within_grace(tmp_path):
    out = isolation.run_in_subprocess(
        targets.write_pid_then_block,
        (str(tmp_path / "pid"),),
        timeout_s=60,
        should_abort=lambda: True,
        abort_grace_s=1,
        poll_s=0.2,
    )
    assert out.reason == "aborted"
    assert out.elapsed_s < 15


def test_settings_defaults(monkeypatch):
    for var in ("CORE_ETL_RUN_ISOLATION", "CORE_ETL_RUN_MEMORY_MB", "CORE_ETL_KILL_GRACE_S"):
        monkeypatch.delenv(var, raising=False)
    assert isolation.isolation_mode() == "subprocess"
    assert isolation.run_memory_mb() == 0
    assert isolation.kill_grace_s() == 30.0


def test_duckdb_out_of_memory_is_reported_as_memory():
    """Sous RLIMIT_DATA, DuckDB lève OutOfMemoryException (pas MemoryError)."""
    out = isolation.run_in_subprocess(targets.duckdb_hog, (), timeout_s=120, memory_mb=512)
    assert out.reason == "memory"


def test_sigabrt_is_memory_only_when_a_cap_is_set():
    """Décision contrôleur 2026-12-07 : sous plafond RLIMIT_DATA, un échec d'allocation
    C++ finit en std::terminate (-6) ; sans plafond, -6 reste une erreur ordinaire."""
    capped = isolation.run_in_subprocess(targets.sigabrt_self, (), timeout_s=30, memory_mb=4096)
    assert (capped.reason, capped.exitcode) == ("memory", -6)
    uncapped = isolation.run_in_subprocess(targets.sigabrt_self, (), timeout_s=30)
    assert uncapped.reason == "error"


def test_sigsegv_is_memory_only_when_a_cap_is_set():
    """Sous plafond RLIMIT_DATA, une allocation refusée meurt parfois en SIGSEGV (-11) au lieu
    de MemoryError : core d'un hog sous charge, faute en 0x2910 dans bytearray___init__ ->
    libc, cœur à 267 Mo pour un plafond de 256 Mo. Sans plafond, -11 reste une erreur."""
    capped = isolation.run_in_subprocess(targets.sigsegv_self, (), timeout_s=30, memory_mb=4096)
    assert (capped.reason, capped.exitcode) == ("memory", -11)
    uncapped = isolation.run_in_subprocess(targets.sigsegv_self, (), timeout_s=30)
    assert uncapped.reason == "error"


def test_child_closes_its_sync_pool_even_on_out_of_memory(tmp_path):
    marker = tmp_path / "closed"
    out = isolation.run_in_subprocess(
        targets.sync_pool_then_oom, (str(marker),), timeout_s=60, memory_mb=0
    )
    assert out.reason == "memory"
    assert marker.read_text() == "closed"
