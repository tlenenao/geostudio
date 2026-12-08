#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Feuille de route 2026-12-06 § 5 / QDC-17 : archive la documentation d'exécution v0 sous docs/archive/v0/
et réécrit tout chemin cité dans les fichiers suivis. Garde en place la génération 1.0 des plans et
l'historique continu (journal vivant).

Usage : archive_docs.py            -> liste à blanc des déplacements
        archive_docs.py --apply    -> git mv + réécriture des références"""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = "docs/archive/v0"
KEEP_PLAN_PREFIXES = ("2026-12-", "_")  # génération 1.0 + briefs de rédaction
REVUE_FILES = (
    "2026-09-04-matrice-fonctionnalites.md",
    "2026-09-04-matrice-fonctionnalites.html",
    "2026-10-04-rapport-rejeu-stack-reelle.md",
    "2026-10-04-rejeu-procedures-manuelles.md",
    "2026-10-10-rapport-rejeu-stack-reelle.md",
    "2026-10-11-rapport-rejeu-rev27.md",
    "2026-10-17-rejeu-export-spl0.md",
)


def planned_moves(root: Path) -> list[tuple[str, str]]:
    moves = []
    for sub in ("specs", "plans"):
        folder = root / "docs/superpowers" / sub
        for path in sorted(folder.glob("*")) if folder.exists() else []:
            if path.is_file() and not (sub == "plans" and path.name.startswith(KEEP_PLAN_PREFIXES)):
                rel = f"docs/superpowers/{sub}/{path.name}"
                moves.append((rel, f"{ARCHIVE}/superpowers/{sub}/{path.name}"))
    for name in REVUE_FILES:
        if (root / "docs/revue" / name).exists():
            moves.append((f"docs/revue/{name}", f"{ARCHIVE}/revue/{name}"))
    return moves


def rewrite(text: str, moves: list[tuple[str, str]]) -> str:
    for old, new in sorted(moves, key=lambda m: len(m[0]), reverse=True):
        text = text.replace(old, new)
    return text


def _tracked_text_files(root: Path) -> list[Path]:
    names = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    return [root / n for n in names.decode().split("\0") if n]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archive la documentation d'exécution v0")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    moves = planned_moves(ROOT)
    print(f"{len(moves)} fichier(s) à archiver sous {ARCHIVE}/")
    if not args.apply:
        for old, new in moves:
            print(f"{old} -> {new}")
        return 0
    for old, new in moves:
        (ROOT / new).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(ROOT), "mv", old, new], check=True)
    changed = 0
    for path in _tracked_text_files(ROOT):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        new_text = rewrite(text, moves)
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            changed += 1
    print(f"références réécrites dans {changed} fichier(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
