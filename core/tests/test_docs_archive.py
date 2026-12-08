# SPDX-License-Identifier: Apache-2.0
"""Feuille de route § 5 / QDC-17 : la documentation d'exécution v0 est archivée et plus aucun
fichier suivi ne cite son ancien chemin."""

import runpy
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
A = runpy.run_path(str(REPO / "scripts/release/archive_docs.py"))


# Chemins réels construits par concaténation : --apply réécrit tout fichier suivi qui les cite
# littéralement, y compris ce test.
REVUE = "docs/" + "revue/"
SUPER = "docs/" + "superpowers/"


def _tree(root, *paths):
    for p in paths:
        (root / p).parent.mkdir(parents=True, exist_ok=True)
        (root / p).write_text("x", encoding="utf-8")


def test_planned_moves_keep_the_1_0_generation_and_the_live_log(tmp_path):
    _tree(
        tmp_path,
        SUPER + "specs/2026-07-01-sp1-design.md",
        SUPER + "plans/2026-07-02-sp1.md",
        SUPER + "plans/2026-12-06-v10-sortie.md",
        SUPER + "plans/_v1-plan-writer-brief.md",
        SUPER + "2026-08-27-historique-execution-continu.md",
        REVUE + "2026-09-04-matrice-fonctionnalites.md",
        REVUE + "2026-10-10-rapport-rejeu-stack-reelle.md",
        REVUE + "2026-09-04-backlog.md",
    )
    moves = dict(A["planned_moves"](tmp_path))
    a = "docs/archive/v0/"
    assert moves == {
        SUPER + "specs/2026-07-01-sp1-design.md": a + "superpowers/specs/2026-07-01-sp1-design.md",
        SUPER + "plans/2026-07-02-sp1.md": a + "superpowers/plans/2026-07-02-sp1.md",
        REVUE + "2026-09-04-matrice-fonctionnalites.md": a
        + "revue/2026-09-04-matrice-fonctionnalites.md",
        REVUE + "2026-10-10-rapport-rejeu-stack-reelle.md": a
        + "revue/2026-10-10-rapport-rejeu-stack-reelle.md",
    }


def test_rewrite_replaces_old_paths_only():
    moves = [
        (SUPER + "plans/2026-07-02-sp1.md", "docs/archive/v0/superpowers/plans/2026-07-02-sp1.md")
    ]
    text = f"voir {SUPER}plans/2026-07-02-sp1.md et {SUPER}plans/2026-12-06-v10-sortie.md"
    assert A["rewrite"](text, moves) == (
        f"voir docs/archive/v0/superpowers/plans/2026-07-02-sp1.md "
        f"et {SUPER}plans/2026-12-06-v10-sortie.md"
    )


def test_no_tracked_file_cites_an_archived_path():
    archive = REPO / A["ARCHIVE"]
    if not archive.exists():
        return  # avant --apply : rien d'archivé, rien à vérifier
    old = [
        str(p.relative_to(archive))
        for p in archive.rglob("*")
        if p.is_file() and p.name.endswith((".md", ".html"))
    ]
    patterns = [
        "docs/" + rel for rel in old if rel != "README.md" and not rel.startswith("claude-md")
    ]
    if not patterns:
        return
    args = [a for p in patterns for a in ("-e", p)]
    found = subprocess.run(
        ["git", "-C", str(REPO), "grep", "-l", "-F", *args], capture_output=True, text=True
    ).stdout.split()
    assert not found, f"chemins archivés encore cités dans : {found[:20]}"
