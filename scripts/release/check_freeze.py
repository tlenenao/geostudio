#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gel de release (feuille de route 2026-12-06 § 3, v1.0.0) : correctifs seulement.

Actif si et seulement si .github/release-freeze.json existe ({"rc", "since", "min_days"}).
Commits jugés (fusions exclues) : ceux atteignables depuis la tête jugée, hors ancêtres des
planchers (cf. floor()), tous calculés depuis cette tête et non depuis le checkout. Le commit
qui a ajouté le fichier et ses ancêtres ne sont jamais jugés ; quand le fichier est entré dans
la lignée de premier parent par une fusion (promotion dev -> main, branche fusionnée dans dev),
on exclut le premier parent de cette fusion et le commit hors fusion qui a ajouté le fichier :
la lignée dev depuis le gel est donc jugée à l'identique sur push dev, PR dev -> main (tête de
la PR ou ref de fusion), push main (y compris la première promotion) et au tag (release.yml).
Règles : chaque sujet est un type de correctif conventionnel sans marqueur de rupture (« ! » ou
pied BREAKING CHANGE) ; aucune migration Alembic ajoutée ; core/api-breaking-accepted.txt existe
et reste vide (ADR 0030 : 0 rupture contre la 1.0-rc). Un commit portant le trailer
« Gel-Exception: <raison> » est exempté des règles de type et de rupture (décision du
propriétaire, visible dans l'historique) ; jamais de la règle des migrations.

Usage : check_freeze.py [head]  (CI : job release-freeze ; head = sha de tête de la PR sur
        pull_request, HEAD sur push ; release.yml : le sha du tag)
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
BREAKING = re.compile(r"^BREAKING[ -]CHANGE:", re.M)
ALLOWED_TYPES = "fix, perf, test, docs, ci, build, revert, chore(deps…), chore(release)"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout


def load_freeze(root: Path) -> dict | None:
    path = root / FREEZE_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def commits(root: Path, exclude: list[str], head: str) -> list[dict]:
    out = _git(
        root, "log", "--no-merges", "--format=%H%x1f%s%x1f%b%x1e", head, *(f"^{e}" for e in exclude)
    )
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
    if not path.exists():  # supprimé pendant le gel : la porte V2 (check_gates) exige sa présence
        return ["fichier absent (il doit exister, vide, pendant le gel)"]
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def violations(commit_list: list[dict], accepted: list[str]) -> list[str]:
    errors = [f"{ACCEPTED_FILE} : rupture acceptée pendant le gel : {line}" for line in accepted]
    for commit in commit_list:
        short = commit["sha"][:10]
        errors += [f"{short} ajoute la migration {m} pendant le gel" for m in commit["migrations"]]
        if EXCEPTION.search(commit["body"]):  # exempte du type et de la rupture, pas des migrations
            continue
        if BREAKING.search(commit["body"]):
            errors.append(f"{short} « {commit['subject']} » : pied BREAKING CHANGE pendant le gel")
        if not ALLOWED.match(commit["subject"]):
            errors.append(
                f"{short} « {commit['subject']} » : type refusé pendant le gel ({ALLOWED_TYPES})"
            )
    return errors


def floor(root: Path, head: str = "HEAD") -> list[str] | None:
    """Planchers de la plage jugée depuis head (eux et leurs ancêtres exclus) ; None si introuvable.

    C = commit par lequel le fichier de gel entre dans la lignée de premier parent de head
    (-m : une fusion qui l'apporte compte). C ordinaire : [C]. C fusion : [C^1, A], A = dernier
    commit hors fusion qui l'a ajouté — sinon la 1re promotion dev -> main (ou la ref de fusion
    d'une PR) serait son propre plancher et la plage vide."""
    entry = _git(
        root,
        "log",
        "--diff-filter=A",
        "-m",
        "--first-parent",
        "-1",
        "--format=%H",
        head,
        "--",
        FREEZE_FILE,
    ).strip()
    if not entry:
        return None
    parents = _git(root, "rev-list", "--parents", "-n", "1", entry).split()[1:]
    if len(parents) < 2:
        return [entry]
    added = _git(root, "log", "--diff-filter=A", "-1", "--format=%H", head, "--", FREEZE_FILE)
    return [parents[0], added.strip()] if added.strip() else None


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
        base = floor(root, args.head)
        if base is None:  # fail closed : jamais de verdict vert sans borne basse
            print(
                f"::error::{FREEZE_FILE} présent mais introuvable dans l'historique de {args.head}"
            )
            return 1
        judged = commits(root, base, args.head)
        errors = violations(judged, accepted_breaking(root))
        print(
            f"gel depuis le {freeze['since']} (rc {freeze['rc']}) ; {len(judged)} commit(s) de "
            f"{args.head} hors {' '.join(base)}"
        )
    for error in errors:
        print(f"::error::{error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
