# SPDX-License-Identifier: Apache-2.0
"""scripts/dev/gs-heavy : verrou équitable — les demandeurs passent dans l'ordre d'arrivée, et
un demandeur mort ne bloque pas la file (flock seul servait dans un ordre quelconque)."""

import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "dev" / "gs-heavy"


def _spawn(tmp_path, tag):
    env = {**os.environ, "GS_LOCK_DIR": str(tmp_path)}
    out = tmp_path / "order.txt"
    return subprocess.Popen(
        [
            sys.executable,
            str(SCRIPT),
            "--max-load",
            "9999",
            "--",
            "sh",
            "-c",
            f"echo {tag} >> {out}",
        ],
        env=env,
    )


def test_waiters_run_in_arrival_order(tmp_path):
    import fcntl

    fd = os.open(tmp_path / "gs-heavy.lock", os.O_CREAT | os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)  # un détenteur « ancien style » bloque le début
    procs = []
    for tag in ("a", "b", "c", "d"):
        procs.append(_spawn(tmp_path, tag))
        time.sleep(0.4)
    fcntl.flock(fd, fcntl.LOCK_UN)
    assert all(p.wait(timeout=30) == 0 for p in procs)
    assert (tmp_path / "order.txt").read_text().split() == ["a", "b", "c", "d"]
    assert not list((tmp_path / "gs-queue-heavy").iterdir())
