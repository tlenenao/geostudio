# SPDX-License-Identifier: Apache-2.0
"""QDC-18 : CLAUDE.md sans récit de livraison ; livre.md garde la règle d'une entrée courte."""

import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_claude_md_points_to_livre_and_stays_small():
    text = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
    assert "docs/superpowers/livre.md" in text
    assert len(text.splitlines()) <= 520


def test_livre_entries_are_checked():
    r = subprocess.run(
        [
            sys.executable,
            "scripts/check_claude_md_size.py",
            "CLAUDE.md",
            ".claude-md-size-threshold",
            "--entries",
            "docs/superpowers/livre.md",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
