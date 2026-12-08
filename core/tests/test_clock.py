# SPDX-License-Identifier: Apache-2.0
"""CORE-20 : une seule horloge. Cliquet : REMAINING est le compte EXACT des copies locales
restantes ; il ne peut que baisser (lot 2 : 0)."""

import pathlib
import re
from datetime import UTC

from app.clock import naive_utcnow, utcnow

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
COPY = re.compile(r"^def (_now|_utcnow|_naive_utc_now)\(", re.M)
REMAINING = 12  # lot 1 (models.py) fait : 47 copies mesurées le 2026-12-08, 35 models.py


def test_utcnow_is_aware_and_naive_utcnow_is_naive():
    assert utcnow().tzinfo is UTC
    assert naive_utcnow().tzinfo is None


def test_local_clock_copies_only_go_down():
    found = sorted(
        str(p.relative_to(APP))
        for p in APP.rglob("*.py")
        if COPY.search(p.read_text(encoding="utf-8"))
    )
    assert len(found) == REMAINING, found
