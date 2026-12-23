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


def test_core_lockfile_version_is_checked():
    """#294 : uv.lock porte aussi la version du paquet geostudio-core."""
    assert mod["collect"](REPO)["core/uv.lock geostudio-core"]


def test_node_version_is_aligned_with_engines():
    """#294 : CI, images, `engines` du shell et prérequis documentés = même Node majeur."""
    assert mod["node_mismatches"](REPO) == []


def test_a_node_mismatch_names_its_source(tmp_path):
    (tmp_path / "shell").mkdir()
    (tmp_path / "shell/package.json").write_text('{"engines": {"node": ">=26"}}')
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / ".github/workflows/x.yml").write_text("with: { node-version: 22 }\n")
    for doc in ("README.md", "README.en.md", "CONTRIBUTING.md"):
        (tmp_path / doc).write_text("Node 26")
    assert mod["node_mismatches"](tmp_path) == [
        ".github/workflows/x.yml node-version = '22' (attendu 26, engines shell)"
    ]
