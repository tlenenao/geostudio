# SPDX-License-Identifier: Apache-2.0
"""Lance le worker procrastinate (mêmes options que `procrastinate worker`) avec un fichier
de battement local (OPS-14) : la liveness lit ce fichier, jamais la base ni les autres
réplicas. Boucle d'événements bloquée = fichier périmé = redémarrage de CE worker.

ponytail: le battement ne voit qu'une boucle d'événements bloquée ; un job synchrone
bloqué dans son thread ne l'arrête pas. Ce cas reste signalé par la sonde de statut
`healthcheck_worker_stalled` (healthcheck compose), et repris par app.jobs.recovery.

Usage : python -m scripts.run_worker -c 4 --shutdown-graceful-timeout 270 -q ingestion,etl"""

import argparse
import asyncio
import contextlib
import logging
import sys
from pathlib import Path

from procrastinate.cli import cast_queues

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
    while not stop.is_set():
        path.touch()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)


async def _main(args: argparse.Namespace) -> None:
    from app.jobs import app

    logging.basicConfig(level=logging.INFO)  # comme le CLI (verbosité 0)
    async with app.open_async():
        heartbeat = asyncio.create_task(beat(HEARTBEAT_FILE))
        try:
            await app.run_worker_async(**vars(args))
        finally:
            heartbeat.cancel()


if __name__ == "__main__":
    asyncio.run(_main(parse_args(sys.argv[1:])))
