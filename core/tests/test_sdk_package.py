# SPDX-License-Identifier: Apache-2.0
"""GEO-21 / P11 : le SDK est construit et vérifié en CI, jamais publié par un workflow."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


def test_no_workflow_publishes_to_npm():
    for wf in WORKFLOWS.glob("*.yml"):
        text = wf.read_text()
        assert "npm publish" not in text, wf.name
        assert "NPM_TOKEN" not in text, wf.name


def test_ci_builds_and_packs_the_sdk():
    ci = (WORKFLOWS / "ci.yml").read_text()
    assert "node --test ../sdk/build.test.mjs" in ci
    assert "npm pack --dry-run" in ci


def test_version_gate_covers_the_sdk():
    assert "sdk/package.json" in (ROOT / "scripts/check_versions.py").read_text()
