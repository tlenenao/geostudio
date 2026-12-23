# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module depuis `mutmut results --all true` (mutmut 3.10.0).
Q10 : non bloquant (avertissement) avant `enforce_from` du fichier de seuils, bloquant ensuite ;
le tableau Markdown va dans $GITHUB_STEP_SUMMARY (rapport hebdomadaire).
Usage : mutmut results --all true > results.txt
        python scripts/mutation_scores.py results.txt scripts/mutation_thresholds.json"""

import datetime as dt
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# Fonctions : `app.m.x_fn__mutmut_N` ; méthodes de classe : `app.m.xǁClasseǁméthode__mutmut_N`.
_LINE = re.compile(r"^\s*(?P<name>[\w.]+?)\.(?:x_|xǁ)\S*__mutmut_\d+:\s*(?P<status>.+?)\s*$")
# `skipped` (non testé) compte au dénominateur sans être tué : il tire le score vers le bas.
_KILLED = {"killed", "timeout", "segfault"}


def parse_results(text: str) -> dict[str, tuple[int, int]]:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        acc[m["name"]][1] += 1
        if m["status"] in _KILLED:
            acc[m["name"]][0] += 1
    return {k: (v[0], v[1]) for k, v in sorted(acc.items())}


def check(scores: dict[str, tuple[int, int]], thresholds: dict[str, float]) -> list[str]:
    out = []
    for module, floor in sorted(thresholds.items()):
        killed, total = scores.get(module, (0, 0))
        if total == 0:
            out.append(f"{module}: aucun mutant (module non muté ?)")
        elif killed / total < floor:
            out.append(f"{module}: {100 * killed / total:.1f} % < {100 * floor:.1f} %")
    return out


def report(scores: dict[str, tuple[int, int]], floors: dict[str, float], bad: list[str]) -> str:
    rows = ["| Module | Tués/total | Score | Plancher |", "|---|---|---|---|"]
    for module in sorted(scores.keys() | floors.keys()):
        k, t = scores.get(module, (0, 0))
        score = f"{100 * k / t:.1f} %" if t else "-"
        rows.append(f"| {module} | {k}/{t} | {score} | {100 * floors.get(module, 0.0):.1f} % |")
    return "\n".join(["## Mutation", *rows, "", *(f"- {b}" for b in bad)]) + "\n"


def main(argv: list[str]) -> int:
    scores = parse_results(Path(argv[0]).read_text(encoding="utf-8"))
    conf = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    floors: dict[str, float] = conf["floors"]
    bad = check(scores, floors)
    md = report(scores, floors, bad)
    print(md)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(md)
    today = os.environ.get("MUTATION_TODAY") or dt.date.today().isoformat()
    enforced = today >= conf["enforce_from"]
    for b in bad:
        print(f"::{'error' if enforced else 'warning'}::mutation {b}")
    if not bad:
        print("mutation : aucun module sous son plancher")
    return 1 if bad and enforced else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
