# SPDX-License-Identifier: Apache-2.0
"""Lance le worker procrastinate (mêmes options que `procrastinate worker`) avec un fichier
de battement local (OPS-14) : la liveness lit ce fichier, jamais la base ni les autres
réplicas. Boucle d'événements bloquée = fichier périmé = redémarrage de CE worker.

ponytail: la liveness ne détecte qu'une boucle asyncio gelée depuis plus de 60 s. Elle ne voit
ni un job synchrone bloqué dans son thread, ni des créneaux de concurrence tous occupés : ces
cas restent signalés par la sonde de statut `healthcheck_worker_stalled` (healthcheck compose)
et repris par app.jobs.recovery.

Usage : python -m scripts.run_worker -c 4 --shutdown-graceful-timeout 270 -q ingestion,etl"""

import argparse
import asyncio
import contextlib
import logging
import shutil
import sys
import tempfile
import time
from pathlib import Path

from procrastinate.cli import cast_queues

logger = logging.getLogger(__name__)

HEARTBEAT_FILE = Path("/tmp/geostudio-worker.alive")  # noqa: S108 (fichier local au conteneur)
HEARTBEAT_INTERVAL_S = 10.0
STALE_WORKDIR_S = 24 * 3600


def parse_args(argv: list[str]) -> argparse.Namespace:
    # SUPPRESS comme le CLI : une option absente n'est pas transmise, worker_defaults s'applique.
    p = argparse.ArgumentParser(prog="run_worker", argument_default=argparse.SUPPRESS)
    p.add_argument("-c", "--concurrency", type=int)
    p.add_argument("--shutdown-graceful-timeout", type=float)
    p.add_argument("-q", "--queues", type=cast_queues)
    return p.parse_args(argv)


async def beat(
    path: Path, interval: float = HEARTBEAT_INTERVAL_S, stop: asyncio.Event | None = None
) -> None:
    stop = stop or asyncio.Event()
    failing = False
    while not stop.is_set():
        # Suivi revue t4 : un échec d'écriture ne tue pas le battement en silence ; journalisé
        # à la première occurrence, puis au retour à la normale (pas à chaque battement).
        try:
            path.touch()
        except OSError:
            if not failing:
                logger.exception("battement : %s non écrit, la liveness va échouer", path)
            failing = True
        else:
            if failing:
                logger.warning("battement : %s de nouveau écrit", path)
            failing = False
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)


def sweep_stale_dirs(root: Path, prefix: str, max_age: float, now: float) -> None:
    """Suivi revue t3 : un worker tué laisse ses répertoires de travail (ingest-*).
    ponytail: balayage au démarrage seulement ; un worker qui ne redémarre jamais garde
    ses restes jusqu'au prochain redémarrage (balayage périodique si le disque en souffre)."""
    for d in root.glob(f"{prefix}*"):
        with contextlib.suppress(OSError):
            if d.is_dir() and now - d.stat().st_mtime > max_age:
                shutil.rmtree(d)


async def _main(args: argparse.Namespace) -> None:
    from app.jobs import app

    logging.basicConfig(level=logging.INFO)  # comme le CLI (verbosité 0)
    sweep_stale_dirs(Path(tempfile.gettempdir()), "ingest-", STALE_WORKDIR_S, time.time())
    async with app.open_async():
        heartbeat = asyncio.create_task(beat(HEARTBEAT_FILE))
        try:
            await app.run_worker_async(**vars(args))
        finally:
            heartbeat.cancel()


if __name__ == "__main__":
    asyncio.run(_main(parse_args(sys.argv[1:])))
