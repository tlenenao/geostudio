# SPDX-License-Identifier: Apache-2.0
"""QDC-12 : points d'entrée uniques du contributeur, vérifiés sans rien lancer."""

import json
import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]


def _dry(target: str, *args: str) -> str:
    r = subprocess.run(["make", "-n", target, *args], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _changed(files: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO / "scripts/dev/test-changed.sh"), "--dry-run", "--files", files],
        cwd=REPO,
        capture_output=True,
        text=True,
    )


def test_make_targets_exist():
    for target in ("setup", "test-db", "test", "test-shell", "lint", "docs", "stack"):
        _dry(target)
    assert "tests/test_items" in _dry("test-core", "MOD=items")


def test_test_core_requires_a_real_database():
    # sans CORE_REQUIRE_DB les ~185 tests postgis sauteraient en silence
    out = _dry("test-core", "MOD=items")
    assert "CORE_REQUIRE_DB=1" in out and "CORE_TEST_DATABASE_URL=" in out


def test_changed_files_map_to_their_tests():
    out = _changed(
        "core/app/items/routes.py core/tests/test_sharing_routes.py shell/src/ui/kit/Button.tsx"
    )
    assert out.returncode == 0, out.stderr
    assert "tests/test_items" in out.stdout and "tests/test_sharing_routes.py" in out.stdout
    assert "vitest related --run src/ui/kit/Button.tsx" in out.stdout


def test_nothing_changed_is_a_noop():
    out = _changed("README.md")
    assert out.returncode == 0 and "Aucun test" in out.stdout


def test_devcontainer_runs_setup_and_pins_image():
    cfg = json.loads((REPO / ".devcontainer/devcontainer.json").read_text())
    assert "make setup" in cfg["postCreateCommand"]
    assert "@sha256:" in cfg["image"]
