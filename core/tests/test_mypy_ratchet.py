# SPDX-License-Identifier: Apache-2.0
"""AUD-125 : le cliquet mypy refuse toute régression par fichier."""

import json
import pathlib
import re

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


# Q11 : `mypy --strict` étendu par paliers à collections, features et pipelines. Les modules
# de pipelines encore hors du strict sont exclus nommément ; cette liste ne peut que rétrécir.
PIPELINES_NOT_YET_STRICT = {
    "collection_writer",
    "connector_runtime",
    "http_call_runtime",
    "runtime",
    "ops/attrs",
    "ops/cloudfiles",
    "ops/dbio",
    "ops/gdal_readers",
    "ops/geometry",
    "ops/messaging",
    "ops/raster_processing/__init__",
    "ops/raster_processing/bands",
    "ops/raster_processing/base",
    "ops/raster_processing/cells",
    "ops/raster_processing/georef",
    "ops/raster_processing/imagery",
    "ops/raster_processing/overlay",
    "ops/raster_processing/terrain",
    "ops/srid_join_topojson",
}


def _strict_line() -> str:
    ci = (pathlib.Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text()
    return next(line for line in ci.splitlines() if "mypy --strict" in line)


def test_collections_features_pipelines_are_strict_in_ci():
    strict = _strict_line()
    for pkg in ("app/collections", "app/features", "app/pipelines"):
        assert f" {pkg} " in strict + " "


def test_pipelines_strict_exclusions_only_shrink():
    strict = _strict_line()
    m = re.search(r"--exclude '\^app/pipelines/\((.*)\)\\\.py\$'", strict)
    assert m, "exclusion des modules de pipelines hors strict introuvable"
    excluded = _expand(m[1])
    assert excluded <= PIPELINES_NOT_YET_STRICT, excluded - PIPELINES_NOT_YET_STRICT
    root = pathlib.Path(__file__).resolve().parents[1] / "app/pipelines"
    assert all((root / f"{name}.py").is_file() for name in excluded)


def _expand(alternation: str) -> set[str]:
    """`a|b|ops/(c|d)` -> {a, b, ops/c, ops/d} (une seule imbrication, celle de ops/)."""
    out: set[str] = set()
    ops = re.search(r"ops/\(([^)]*)\)", alternation)
    if ops:
        out |= {f"ops/{n}" for n in ops[1].split("|")}
        alternation = alternation.replace(ops[0], "")
    return out | {n for n in alternation.split("|") if n}
