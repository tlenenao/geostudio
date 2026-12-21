# SPDX-License-Identifier: Apache-2.0
"""V3 / CORE-15 / QDC-01 : toutes les sources de version du dépôt portent la même version."""

import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# run_path : pas de __pycache__ laissé sous scripts/ (hors .gitignore).
mod = runpy.run_path(str(REPO / "scripts/check_versions.py"))


def test_repository_versions_are_aligned_on_env_example():
    found = mod["collect"](REPO)
    assert mod["mismatches"](found, found[".env.example GEOSTUDIO_VERSION"]) == []


def test_every_known_manifest_is_checked():
    found = mod["collect"](REPO)
    for source in (
        "core/pyproject.toml",
        "core/openapi.json info.version",
        "shell/package.json",
        "desktop-etl/src-tauri/tauri.conf.json",
        "desktop-etl/src-tauri/Cargo.lock",
        "deploy/helm/geostudio/Chart.yaml appVersion",
        "deploy/oci/ansible/group_vars/all.yml",
    ):
        assert source in found, source


def test_a_mismatch_names_its_source():
    found = {"a": "0.2.1", "b": "v0.2.1", "c": "0.1.0"}
    assert mod["mismatches"](found, "v0.2.1") == ["c = '0.1.0' (attendu 0.2.1 ou v0.2.1)"]


def test_a_reference_that_is_not_a_semver_tag_is_refused():
    assert mod["main"](["check_versions.py", "latest"]) == 1
