# SPDX-License-Identifier: Apache-2.0
"""Feuille de route § 5 / QDC-17 : la documentation d'exécution v0 est archivée et plus aucun
fichier suivi ne cite son ancien chemin."""

import re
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
    # chemins coupés par un retour à la ligne (commentaire, citation Markdown)
    wrapped = []
    for name in subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, text=True
    ).stdout.split("\0"):
        if not name or name.startswith("docs/archive/") or name.startswith("shell/node_modules"):
            continue
        try:
            text = (REPO / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if _wrapped_citations(patterns, text):
            wrapped.append(name)
    assert not wrapped, f"chemins archivés coupés sur deux lignes dans : {wrapped[:20]}"


def _wrapped_citations(old, text):
    """Chemins archivés cités sur plusieurs lignes : on recolle (saut de ligne + préfixe de
    commentaire ou de citation) avant de chercher."""
    joined = re.sub(r"\n[ \t]*(?:(?:#|//|>|\*|-|\|)[ \t]*)?", "", text)
    return [o for o in old if o in joined and o not in text]


def test_wrapped_citation_detector_catches_a_line_broken_path():
    path = SUPER + "specs/2026-09-16-ipc-echange-duckdb-arrow-design.md"
    broken = path.replace("arrow-", "arrow-\n# ")
    assert _wrapped_citations([path], f"voir {broken} ici") == [path]
    assert _wrapped_citations([path], f"voir {path} ici") == []


def test_rewrite_links_follows_the_move_two_levels_deeper(tmp_path):
    _tree(tmp_path, "docs/vision/v.md", SUPER + "specs/a.md", SUPER + "specs/b.md")
    moves = [
        (SUPER + "specs/a.md", "docs/archive/v0/superpowers/specs/a.md"),
        (SUPER + "specs/b.md", "docs/archive/v0/superpowers/specs/b.md"),
    ]
    text = '[v](../../vision/v.md#x) [b](b.md) [code]("x") [http](https://e.org/y)'
    out = A["rewrite_links"](text, moves[0][0], moves[0][1], moves, tmp_path)
    assert out == '[v](../../../../vision/v.md#x) [b](b.md) [code]("x") [http](https://e.org/y)'


def test_no_archived_file_has_a_link_broken_by_the_move():
    archive = REPO / A["ARCHIVE"]
    if not archive.exists():
        return
    link = re.compile(r"\]\(([^)\s#:]+)(?:#[^)]*)?\)")
    broken = []
    for path in archive.rglob("*.md"):
        folder = path.parent
        # dossier d'origine : les mêmes sous-chemins sans archive/v0
        old_folder = REPO / "docs" / folder.relative_to(archive)
        for target in link.findall(path.read_text(encoding="utf-8")):
            if target.startswith("/"):
                continue
            # cassé par le déplacement : résolvait à l'origine, ne résout plus ici
            if (old_folder / target).resolve().exists() and not (
                folder / target
            ).resolve().exists():
                broken.append(f"{path.relative_to(REPO)} -> {target}")
    assert not broken, broken[:20]
