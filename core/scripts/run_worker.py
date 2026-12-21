# SPDX-License-Identifier: Apache-2.0
"""Lance le worker procrastinate (mêmes options que `procrastinate worker`) avec un fichier
de battement local (OPS-14) : la liveness lit ce fichier, jamais la base ni les autres
réplicas. Boucle d'événements bloquée = fichier périmé = redémarrage de CE worker.

ponytail: la liveness ne détecte qu'une boucle asyncio gelée depuis plus de 60 s. Aucune sonde
ne voit un job synchrone bloqué dans son fil ni des créneaux de concurrence saturés : la sonde de
statut et app.jobs.recovery lisent aussi le battement de la boucle asyncio (recovery.py:27).

Usage : python -m scripts.run_worker -c 4 --shutdown-graceful-timeout 270 -q ingestion,etl"""

import argparse
import asyncio
import contextlib
import logging
import sys
from pathlib import Path

from procrastinate.cli import cast_queues

logger = logging.getLogger(__name__)

HEARTBEAT_FILE = Path("/tmp/geostudio-worker.alive")  # noqa: S108 (fichier local au conteneur)
HEARTBEAT_INTERVAL_S = 10.0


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


async def _main(args: argparse.Namespace) -> None:
    from app.jobs import app
    from app.tmp_sweep import sweep_orphan_tmp_dirs

    logging.basicConfig(level=logging.INFO)  # comme le CLI (verbosité 0)
    sweep_orphan_tmp_dirs()  # worker et etl-worker : orphelins d'un process tué (t24b)
    async with app.open_async():
        heartbeat = asyncio.create_task(beat(HEARTBEAT_FILE))
        try:
            await app.run_worker_async(**vars(args))
        finally:
            heartbeat.cancel()


if __name__ == "__main__":
    asyncio.run(_main(parse_args(sys.argv[1:])))
