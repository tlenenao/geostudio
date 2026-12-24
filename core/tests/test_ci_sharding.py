# SPDX-License-Identifier: Apache-2.0
"""Le découpage CORE_TEST_SHARD couvre exactement la collection (ci.yml)."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import yaml

from tests.conftest import SHARD_DURATIONS, assign_shards

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parent
_spec = importlib.util.spec_from_file_location(
    "core_shard_durations", REPO / "scripts/ci/core_shard_durations.py"
)
assert _spec and _spec.loader
csd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(csd)


def _collect(shard: str | None) -> set[str]:
    import os

    env = {k: v for k, v in os.environ.items() if k != "CORE_TEST_SHARD"}
    if shard:
        env["CORE_TEST_SHARD"] = shard
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--no-cov",
            "tests/test_mcp_tools_create.py",
            "tests/test_ci_sharding.py",
            "tests/test_deployability.py",
        ],
        cwd=CORE,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return {ln for ln in out.splitlines() if "::" in ln}


def test_shards_partition_the_collection():
    full = _collect(None)
    parts = [_collect(f"{i}/3") for i in (1, 2, 3)]
    assert full and set().union(*parts) == full
    assert sum(len(p) for p in parts) == len(full)  # pas de doublon


def test_assign_shards_is_deterministic_and_per_file():
    files = ["tests/b.py", "tests/a.py", "tests/new_unknown.py"]
    one = assign_shards(files, 2, {"tests/a.py": 10.0, "tests/b.py": 3.0})
    assert one == assign_shards(list(reversed(files)), 2, {"tests/a.py": 10.0, "tests/b.py": 3.0})
    assert set(one) == set(files) and set(one.values()) <= {0, 1}


def test_measured_weights_balance_the_ci_shards():
    """M07 (#276) : le hachage par fichier laissait un shard à 1 400 s quand les autres
    finissaient en 500-900 s. Avec les durées mesurées (LPT), aucun shard ne dépasse la moyenne
    de plus de 1 % (un glouton sans tri : 2,3 %)."""
    total = _ci_shard_count()
    loads = [0.0] * total
    for f, i in assign_shards(list(SHARD_DURATIONS), total, SHARD_DURATIONS).items():
        loads[i] += SHARD_DURATIONS[f]
    assert max(loads) <= 1.01 * sum(loads) / total, loads


def _ci_shard_count() -> int:
    job = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]["core-tests"]
    shards = job["strategy"]["matrix"]["shard"]
    assert job["env"]["CORE_TEST_SHARD"] == f"${{{{ matrix.shard }}}}/{len(shards)}"
    return len(shards)


def test_ci_runs_eight_core_shards():
    assert _ci_shard_count() == 8


def test_durations_are_read_from_ci_logs():
    log = "\ufeff" + "\n".join(
        [
            "2026-12-23T12:00:00.0000000Z collected 9 items",
            "2026-12-23T12:00:05.5000000Z tests/test_a.py .....   [ 50%]",
            "2026-12-23T12:00:09.0000000Z tests/test_b.py ......  [ 90%]",
            "2026-12-23T12:00:10.0000000Z ...                     [100%]",
            "2026-12-23T12:00:30.0000000Z ===== 9 passed in 30s =====",
        ]
    )
    assert csd.durations(log.lstrip("\ufeff")) == {"tests/test_a.py": 5.5, "tests/test_b.py": 4.5}
    assert csd.merge([log.lstrip("\ufeff"), log.lstrip("\ufeff")])["tests/test_b.py"] == 4.5
    assert json.loads((CORE / "tests/shard_durations.json").read_text()) == SHARD_DURATIONS
