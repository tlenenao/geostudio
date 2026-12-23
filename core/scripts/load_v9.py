# SPDX-License-Identifier: Apache-2.0
"""T02 / porte V9 : test de charge k6 (API Features, tuiles MVT, jobs) sur un cœur réel.

Amorce deux tables de points (measure_tiles._seed, graine fixe), lance le cœur (uvicorn,
CORE_AUTH_MODE=mock) et un worker procrastinate (file maintenance), puis exécute
scripts/load_v9.js (k6, image Docker épinglée) ; budgets p95 dans le .js. Nettoie toujours.
Code de sortie = celui de k6 (99 = budget franchi). Base migrée attendue (alembic upgrade head).

    cd core && CORE_AUTH_MODE=mock CORE_ENV=development \\
      DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5432/gis_bench \\
      uv run python scripts/load_v9.py --rows 1000000 --json load-v9.json
"""

import argparse
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

K6_IMAGE = (
    "grafana/k6:1.4.2@sha256:3656673de3f30424e8ebcfa46acd9558d83b6a43612d0f668ffeac953950c6c7"
)
PTS, JOBS = "bench_load_pts", "bench_load_jobs"
CORE = Path(__file__).resolve().parents[1]


def k6_command(base_url: str, duration: str, summary: str | None) -> list[str]:
    env = ["-e", f"BASE_URL={base_url}", "-e", f"DURATION={duration}"]
    if os.environ.get("K6_BIN"):
        # Binaire k6 local : seul moyen de joindre un cœur en 127.0.0.1 sous Docker Desktop
        # (WSL2, macOS), où `--network host` vise la VM et non l'hôte.
        if summary:
            env += ["-e", f"SUMMARY_JSON={Path(summary).resolve()}"]
        return [os.environ["K6_BIN"], "run", *env, str(CORE / "scripts/load_v9.js")]
    mounts = ["-v", f"{CORE / 'scripts'}:/load:ro"]
    if summary:
        out = Path(summary).resolve()
        mounts += ["-v", f"{out.parent}:/out"]
        env += ["-e", f"SUMMARY_JSON=/out/{out.name}"]
    # --user : le résumé écrit dans /out appartient à l'utilisateur courant, pas à l'uid de l'image.
    return [
        "docker", "run", "--rm", "--network", "host", "--user", f"{os.getuid()}:{os.getgid()}",
        *mounts, K6_IMAGE, "run", *env, "/load/load_v9.js",
    ]  # fmt: skip


def cleanup(engine) -> None:
    from sqlalchemy import text

    # Comme measure_tiles._cleanup : purge SQL (quality_reports suit en ON DELETE CASCADE).
    with engine.begin() as conn:
        for t in (PTS, JOBS):
            conn.execute(text("DELETE FROM collections WHERE table_name = :t"), {"t": t})
            conn.execute(
                text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": t}
            )
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))


def _wait_health(url: str, timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as r:  # noqa: S310 (loopback)
                if r.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"cœur injoignable sur {url}/health après {timeout_s:.0f} s")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=1_000_000)
    p.add_argument("--duration", default="60s")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--json", help="résumé k6 (JSON)")
    a = p.parse_args(argv)

    from app.db import make_engine
    from scripts.measure_tiles import _seed

    engine = make_engine(os.environ["DATABASE_URL"])
    url = f"http://127.0.0.1:{a.port}"
    procs: list[subprocess.Popen] = []
    try:
        cleanup(engine)  # reliquat d'une exécution interrompue
        _seed(engine, a.rows, PTS)
        _seed(engine, 1_000, JOBS)  # job court : mesure la file, pas le contrôle qualité
        subprocess.run(  # noqa: S603
            [sys.executable, "-m", "scripts.ensure_procrastinate_schema"], cwd=CORE, check=True
        )
        for cmd in (
            ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(a.port)],
            ["scripts.run_worker", "-c", "2", "-q", "maintenance"],
        ):
            procs.append(subprocess.Popen([sys.executable, "-m", *cmd], cwd=CORE))  # noqa: S603
        _wait_health(url)
        return subprocess.run(k6_command(url, a.duration, a.json), check=False).returncode  # noqa: S603
    finally:
        # kill, pas terminate : un cœur saturé attend ses requêtes pendantes (> 30 s vu à 10^6)
        # et le nettoyage ne doit jamais en dépendre.
        for proc in procs:
            proc.kill()
            proc.wait()
        cleanup(engine)


if __name__ == "__main__":
    sys.exit(main())
