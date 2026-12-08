# SPDX-License-Identifier: Apache-2.0
"""AUD-125 : le cliquet mypy refuse toute régression par fichier."""

import json
import pathlib

from scripts.mypy_ratchet import count_errors, regressions, stale

OUT = (
    "app/a.py:3: error: x  [arg-type]\n"
    "app/a.py:9:4: error: y  [misc]\n"
    "app/b.py:1: note: ignoré\n"
    "Found 2 errors in 1 file\n"
)


def test_count_errors_per_file():
    assert count_errors(OUT) == {"app/a.py": 2}


def test_regression_detected_only_above_baseline():
    assert regressions({"app/a.py": 2}, {"app/a.py": 2}) == []
    assert regressions({"app/a.py": 1}, {"app/a.py": 2}) == []
    assert regressions({"app/a.py": 3}, {"app/a.py": 2})
    assert regressions({"app/new.py": 1}, {})  # nouveau fichier fautif


def test_baseline_must_follow_a_drop():
    assert stale({"app/a.py": 2}, {"app/a.py": 2}) == []
    assert stale({"app/a.py": 1}, {"app/a.py": 2}) == [
        "app/a.py: 1 erreurs (base : 2) — réécrire la base (--write)"
    ]
    assert stale({}, {"app/gone.py": 3}) == [
        "app/gone.py: 0 erreurs (base : 3) — réécrire la base (--write)"
    ]


BASELINE = pathlib.Path(__file__).resolve().parents[1] / ".mypy-baseline.json"


def test_pipelines_are_out_of_the_mypy_baseline():
    frozen = [f for f in json.loads(BASELINE.read_text()) if f.startswith("app/pipelines/")]
    assert frozen == []


def test_mypy_baseline_is_at_most_100_errors():
    assert sum(json.loads(BASELINE.read_text()).values()) <= 100


def test_items_and_sharing_are_strict_in_ci():
    ci = (pathlib.Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text()
    strict = next(line for line in ci.splitlines() if "mypy --strict" in line)
    assert " app/items" in strict and " app/sharing" in strict
