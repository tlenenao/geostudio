#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tableau de suivi des nocturnes des parcours (portes V10/V13 : 7 nuits vertes d'affilée).

Mêmes sources et même règle de série que check_gates.py (runs `schedule` de
nightly-journeys.yml sur main, trou > 1,5 j = série rompue). Une ligne par nuit UTC des
--days derniers jours ; une nuit sans exécution est signalée « manquée ».
--current CONCLUSION compte le run en cours (pas encore terminé, donc absent de gh run list) :
le job `board` de nightly-journeys.yml l'écrit dans le résumé du run.

Usage : nightly_board.py [--days 14] [--current success|failure|cancelled] [--out R.md]
"""

import argparse
import datetime as dt
import runpy
import sys
from pathlib import Path

G = runpy.run_path(str(Path(__file__).with_name("check_gates.py")))
WORKFLOW = "nightly-journeys.yml"
NIGHTS_REQUIRED = 7


def render(runs: list[dict], now: dt.datetime, days: int = 14) -> str:
    runs = sorted(runs, key=G["_at"], reverse=True)
    gate = G["streak_gate"](
        "V10",
        WORKFLOW,
        runs,
        min_runs=NIGHTS_REQUIRED,
        min_span_days=6,
        max_gap_days=1.5,
        now=now,
    )
    streak = G["success_streak"](runs, max_gap_days=1.5) if gate.status != "rouge" else []
    lines = [
        f"# Suivi des nocturnes des parcours ({now:%Y-%m-%d %H:%M} UTC)",
        "",
        f"Série en cours : **{len(streak)}/{NIGHTS_REQUIRED}** nuits vertes d'affilée "
        f"(porte V10 : {gate.status}).",
        "",
        *(f"- {e}" for e in gate.evidence),
        "",
        "| Nuit (UTC) | Résultat | Run |",
        "|---|---|---|",
    ]
    for offset in range(days):
        night = (now - dt.timedelta(days=offset)).date()
        same = [r for r in runs if G["_at"](r).date() == night]
        if not same:
            lines.append(f"| {night} | manquée | |")
        for run in same:
            lines.append(f"| {night} | {run['conclusion']} | {run['databaseId'] or 'en cours'} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, *, gh=None, now: dt.datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--current", default="")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    now = now or dt.datetime.now(dt.UTC)
    try:
        runs = G["workflow_runs"](gh or G["gh_cli"], WORKFLOW, branch="main", event="schedule")
    except G["GhError"] as exc:
        # Le board rend compte sans peser sur la porte : V10/V13 lisent la conclusion du run
        # entier, un échec de gh (502, quota) ne doit pas rougir une nuit verte.
        report = f"# Suivi des nocturnes des parcours\n\nHistorique indisponible : {exc}\n"
        sys.stdout.write(report)
        if args.out:
            Path(args.out).write_text(report, encoding="utf-8")
        return 0
    if args.current:
        runs.append(
            {
                "conclusion": args.current,
                "createdAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "databaseId": 0,
            }
        )
    report = render(runs, now, args.days)
    sys.stdout.write(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
