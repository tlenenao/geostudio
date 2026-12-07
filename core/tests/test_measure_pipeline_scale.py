# SPDX-License-Identifier: Apache-2.0
"""DATA-11 : la mesure d'échelle du pipeline type est rejouable (taille réduite ici ;
10^6 via scripts/replay/run.sh measure-pipeline)."""

import importlib
import pathlib
import sys

import pytest

pytestmark = pytest.mark.postgis

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts/replay/measure_pipeline_scale.py"


def _load():
    # Import par nom (pas spec_from_file_location) : l'enfant `spawn` doit pouvoir
    # réimporter `measure_pipeline_scale._child` — sys.path est transmis à l'enfant.
    sys.path.insert(0, str(SCRIPT.parent))
    return importlib.import_module("measure_pipeline_scale")


def _args(pg_engine, tmp_path, *extra):
    return [
        "--database-url", pg_engine.url.render_as_string(hide_password=False),
        "--rows", "2000", "--polygons", "16", "--workdir", str(tmp_path), *extra,
    ]  # fmt: skip


def test_measure_runs_the_typical_pipeline_under_etl_worker_bounds(pg_engine, tmp_path):
    result = _load().main(
        _args(pg_engine, tmp_path, "--run-memory-mb", "2048", "--duckdb-memory-limit", "1GB")
    )
    assert result["outcome"] == "ok"
    assert result["rows"] == 2000
    assert result["written"] == 2000  # filtre pop >= 0 : tout passe ; jointure left, match first
    assert result["child_peak_rss_mb"] > 0
    assert result["memory_limit"] == "1GB"


def test_defaults_match_the_prod_presets(pg_engine, tmp_path):
    result = _load().main(_args(pg_engine, tmp_path, "--preset", "mini"))
    assert (result["memory_limit"], result["run_memory_mb"]) == ("512MB", 0)
    assert result["outcome"] == "ok"
