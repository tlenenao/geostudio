# SPDX-License-Identifier: Apache-2.0
"""T07 : verdict des tests de chaos (scripts/replay/chaos.sh + chaos_probe.py).

Le rejeu réel tue `worker`, `pgbouncer` ou `minio` en plein import ; ici on garde la
logique de jugement : une panne qui n'a pas frappé en plein job est NON CONCLUANTE
(jamais un faux vert), un job resté non terminal, un job procrastinate orphelin, un
worker qui ne revient pas seul ou un import neuf en échec font échouer le scénario."""

import importlib.util
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/replay/chaos_probe.py"
CHAOS_SH = ROOT / "scripts/replay/chaos.sh"


def _probe():
    spec = importlib.util.spec_from_file_location("chaos_probe", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ok(**over):
    r = {
        "target": "worker",
        "kill_landed_mid_job": True,
        "interrupted_final_status": "error",
        "interrupted_features": None,
        "expected_features": 1000,
        "orphan_doing_jobs": 0,
        "workers_running": True,
        "fresh_import_status": "done",
    }
    r.update(over)
    return r


def test_nominal_result_passes():
    assert _probe().judge(_ok()) == []


@pytest.mark.parametrize(
    ("over", "needle"),
    [
        ({"kill_landed_mid_job": False}, "non concluant"),
        ({"interrupted_final_status": "running"}, "non terminal"),
        ({"interrupted_final_status": None}, "non terminal"),
        ({"orphan_doing_jobs": 2}, "orphelin"),
        ({"workers_running": False}, "worker"),
        ({"fresh_import_status": "error"}, "import neuf"),
        ({"fresh_import_status": None}, "import neuf"),
        # un import « réussi » malgré la panne doit être complet (pas d'import partiel muet)
        ({"interrupted_final_status": "done", "interrupted_features": 999}, "partiel"),
    ],
)
def test_each_broken_invariant_fails(over, needle):
    fails = _probe().judge(_ok(**over))
    assert fails and any(needle in f for f in fails), fails


def test_complete_import_despite_fault_passes():
    assert _probe().judge(_ok(interrupted_final_status="done", interrupted_features=1000)) == []


def test_cancelled_is_terminal():
    assert _probe().judge(_ok(interrupted_final_status="cancelled")) == []


def test_geojson_fixture_has_the_requested_size(tmp_path):
    import json

    p = _probe().write_points(tmp_path / "pts.geojson", 250)
    fc = json.loads(p.read_text())
    assert len(fc["features"]) == 250
    assert fc["features"][0]["geometry"]["type"] == "Point"


def test_chaos_sh_refuses_the_reference_project_and_lists_targets():
    env = {"PATH": "/usr/bin:/bin", "CHAOS_PROJECT": "geostudio"}
    r = subprocess.run(["bash", str(CHAOS_SH)], env=env, capture_output=True, text=True)
    assert r.returncode == 2 and "référence" in r.stderr
    r = subprocess.run(["bash", str(CHAOS_SH), "--list"], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.split() == ["worker", "pgbouncer", "minio"]
