#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gel de release (feuille de route 2026-12-06 § 3, v1.0.0) : correctifs seulement.

Actif si et seulement si .github/release-freeze.json existe ({"rc", "since", "min_days"}).
Sur la plage <base>..<head> (fusions exclues) : chaque sujet est un type de correctif
conventionnel sans marqueur de rupture « ! » ; aucune migration Alembic ajoutée ;
core/api-breaking-accepted.txt reste vide (ADR 0030 : 0 rupture contre la 1.0-rc). Un commit
portant le trailer « Gel-Exception: <raison> » est exempté des deux premières règles
(décision du propriétaire, visible dans l'historique).

Usage : check_freeze.py <base> <head>                     (CI : job release-freeze)
        check_freeze.py --require-elapsed [--today DATE]  (release.yml : min_days jours de gel)"""

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FREEZE_FILE = ".github/release-freeze.json"
ACCEPTED_FILE = "core/api-breaking-accepted.txt"
MIGRATIONS_DIR = "core/alembic/versions/"
ALLOWED = re.compile(
    r"^(?:(?:fix|perf|test|docs|ci|build|revert)(?:\([^)]*\))?|chore\((?:deps[^)]*|release)\)): "
    r'|^Revert "'
)
EXCEPTION = re.compile(r"^Gel-Exception:\s*\S", re.M)
ZERO_SHA = "0" * 40
ALLOWED_TYPES = "fix, perf, test, docs, ci, build, revert, chore(deps…), chore(release)"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout


def load_freeze(root: Path) -> dict | None:
    path = root / FREEZE_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def commits(root: Path, base: str, head: str) -> list[dict]:
    out = _git(root, "log", "--no-merges", "--format=%H%x1f%s%x1f%b%x1e", f"{base}..{head}")
    result = []
    for record in out.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, subject, body = record.split("\x1f")
        added = _git(root, "show", "--name-only", "--diff-filter=A", "--format=", sha).splitlines()
        migrations = [p for p in added if p.startswith(MIGRATIONS_DIR) and p.endswith(".py")]
        result.append({"sha": sha, "subject": subject, "body": body, "migrations": migrations})
    return result


def accepted_breaking(root: Path) -> list[str]:
    path = root / ACCEPTED_FILE
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def violations(commit_list: list[dict], accepted: list[str]) -> list[str]:
    errors = [f"{ACCEPTED_FILE} : rupture acceptée pendant le gel : {line}" for line in accepted]
    for commit in commit_list:
        if EXCEPTION.search(commit["body"]):
            continue
        short = commit["sha"][:10]
        if not ALLOWED.match(commit["subject"]):
            errors.append(
                f"{short} « {commit['subject']} » : type refusé pendant le gel ({ALLOWED_TYPES})"
            )
        errors += [f"{short} ajoute la migration {m} pendant le gel" for m in commit["migrations"]]
    return errors


def resolve_base(root: Path, base: str, head: str) -> str:
    """Premier push (before = 0…0) ou base disparue (push forcé) : seul le dernier commit."""
    if (
        base == ZERO_SHA
        or subprocess.run(
            ["git", "-C", str(root), "cat-file", "-e", f"{base}^{{commit}}"], capture_output=True
        ).returncode
        != 0
    ):
        return f"{head}~1"
    return base


def elapsed_errors(freeze: dict | None, today: dt.date) -> list[str]:
    if freeze is None:
        return [f"aucun gel déclaré ({FREEZE_FILE}) : une version majeure exige un gel préalable"]
    since = dt.date.fromisoformat(freeze["since"])
    days = (today - since).days
    if days < int(freeze["min_days"]):
        return [
            f"gel actif depuis {days} jour(s), minimum {freeze['min_days']} (depuis le {since})"
        ]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gel de release : correctifs seulement")
    parser.add_argument("base", nargs="?")
    parser.add_argument("head", nargs="?", default="HEAD")
    parser.add_argument("--require-elapsed", action="store_true")
    parser.add_argument("--today")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    freeze = load_freeze(root)
    if args.require_elapsed:
        errors = elapsed_errors(
            freeze, dt.date.fromisoformat(args.today) if args.today else dt.date.today()
        )
    elif freeze is None:
        print("pas de gel en cours")
        return 0
    else:
        base = resolve_base(root, args.base or "", args.head)
        errors = violations(commits(root, base, args.head), accepted_breaking(root))
        print(f"gel depuis le {freeze['since']} (rc {freeze['rc']}) ; plage {base}..{args.head}")
    for error in errors:
        print(f"::error::{error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
