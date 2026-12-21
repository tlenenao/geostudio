# SPDX-License-Identifier: Apache-2.0
"""Liveness d'un worker (OPS-14) : 0 si le battement local (scripts.run_worker) a moins de
60 s, sinon 1. Ne touche ni la base ni les autres réplicas."""

import sys
import time
from pathlib import Path

from scripts.run_worker import HEARTBEAT_FILE


def is_alive(path: Path, now: float, max_age: float = 60.0) -> bool:
    try:
        return now - path.stat().st_mtime < max_age
    except FileNotFoundError:
        return False


if __name__ == "__main__":
    sys.exit(0 if is_alive(HEARTBEAT_FILE, time.time()) else 1)
