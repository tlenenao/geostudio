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


GUIDE = "docs/superpowers/guide-de-travail.md"
# D09 : ce qui a quitté CLAUDE.md doit survivre dans le guide (aucune perte).
MOVED = [
    "test_scope_preserves_original_sql_error",
    "test_every_compose_substitution_is_documented",
    "PG_DUMP",
    "uv cache prune",
    "--check-snapshot",
    "getPipelineConfig",
    "REV-194",
    "REV-164",
    "libexpat1",
    "dependency-type",
    "0b4733a1",
    "29 worktrees",
    "backlog.md` gardait 8 entrées",
]
# Les règles restent dans CLAUDE.md (forme condensée).
KEPT = [
    "## Pièges récurrents de ce dépôt",
    "`ItemClient`",
    "`dev` uniquement",
    "gh pr create --base main --head dev",
    "docs/revue/2026-09-04-analyse-gaps.md",
    "feature_health_cli.py --repo .. --write",
    "inventaire-fonctionnalites.jsonl",
    "CORE_SECRETS_MASTER_KEY=",
    "CORE_TEST_DATABASE_URL",
    "ALTER TABLE",
    "uv tool install pre-commit",
    "mypy --strict",
    "lint-imports",
    "check_claude_md_size.py",
    "docker compose up -d",
    "tout rouge est",
    "docs/revue/2026-09-04-backlog.md",
    "`scram-sha-256`",
    "14. **Commit puis defer",
]


def test_claude_md_moved_content_lives_in_guide_and_rules_stay():
    text = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
    guide = (REPO / GUIDE).read_text(encoding="utf-8")
    assert GUIDE in text
    assert [m for m in MOVED if m not in guide] == []
    assert [k for k in KEPT if k not in text] == []
