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


def test_net_budget_blocks_heavy_commands_once_exhausted(tmp_path):
    env = {**os.environ, "GS_LOCK_DIR": str(tmp_path)}
    nb = SCRIPT.with_name("net-budget")
    run = lambda *a: subprocess.run([str(nb), *a], env=env, capture_output=True, text=True)  # noqa: E731
    assert run("reset", "--limit-gb", "10").returncode == 0
    assert run("check").returncode == 0
    assert run("reset", "--limit-gb", "0").returncode == 0
    assert run("check").returncode == 75
    blocked = subprocess.run(
        [sys.executable, str(SCRIPT), "--", "true"], env=env, capture_output=True, text=True
    )
    assert blocked.returncode == 75


def test_heavy_slots_run_in_parallel_and_docker_stays_exclusive(tmp_path):
    env = {**os.environ, "GS_LOCK_DIR": str(tmp_path)}
    # chaque commande consigne son intervalle [début, fin] ; on mesure le recouvrement, pas la durée
    body = (
        "import time,sys;a=time.time();time.sleep(2.5);"
        "open(sys.argv[1],'a').write(f'{a} {time.time()}\\n')"
    )

    def intervals(lock, slots):
        out = tmp_path / f"{lock}.txt"
        argv = [sys.executable, str(SCRIPT), "--lock", lock, "--slots", str(slots)]
        argv += ["--max-load", "9999", "--", sys.executable, "-c", body, str(out)]
        ps = [subprocess.Popen(argv, env=env) for _ in range(2)]
        assert all(p.wait(timeout=30) == 0 for p in ps)
        (a0, a1), (b0, b1) = sorted(
            tuple(map(float, ln.split())) for ln in out.read_text().splitlines()
        )
        return b0 < a1 and a0 < b1  # les deux intervalles se recouvrent

    assert intervals("heavy", 2)
    assert not intervals("docker", 2)


def test_each_slot_gets_its_own_playwright_port(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PW_PORT"} | {"GS_LOCK_DIR": str(tmp_path)}
    argv = [sys.executable, str(SCRIPT), "--slots", "2", "--max-load", "9999", "--"]
    cmd = ["sh", "-c", f"sleep 1; echo $PW_PORT >> {tmp_path / 'ports.txt'}"]
    ps = [subprocess.Popen(argv + cmd, env=env) for _ in range(2)]
    assert all(p.wait(timeout=30) == 0 for p in ps)
    assert sorted((tmp_path / "ports.txt").read_text().split()) == ["4290", "4292"]
