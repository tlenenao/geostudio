# SPDX-License-Identifier: Apache-2.0
"""GEO-21 / P11 : le SDK est construit et vérifié en CI, jamais publié par un workflow."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
_PUBLISH = re.compile(r"\b(npm|pnpm|yarn)\s+publish\b|NPM_TOKEN")


def test_no_workflow_publishes_to_npm():
    for wf in WORKFLOWS.glob("*.yml"):
        text = wf.read_text()
        assert _PUBLISH.search(text) is None, wf.name


def test_publish_pattern_catches_variants():
    for text in ("npm publish", "pnpm  publish --access public", "yarn publish", "NPM_TOKEN"):
        assert _PUBLISH.search(text), text
    assert _PUBLISH.search("npm pack --dry-run") is None


def test_sdk_package_is_private():
    # P11 : aucune publication ; `private` bloque un `npm publish` manuel par erreur.
    import json

    assert json.loads((ROOT / "sdk/package.json").read_text())["private"] is True


def test_ci_builds_and_packs_the_sdk():
    ci = (WORKFLOWS / "ci.yml").read_text()
    assert "node --test ../sdk/build.test.mjs" in ci
    assert "npm pack --dry-run" in ci


def test_version_gate_covers_the_sdk():
    assert "sdk/package.json" in (ROOT / "scripts/check_versions.py").read_text()
