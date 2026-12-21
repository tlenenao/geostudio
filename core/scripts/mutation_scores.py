# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module depuis `mutmut results --all true` (mutmut 3.10.0).
Usage : mutmut results --all true > results.txt
        python scripts/mutation_scores.py results.txt scripts/mutation_thresholds.json"""

import json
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


def main(argv: list[str]) -> int:
    scores = parse_results(Path(argv[0]).read_text(encoding="utf-8"))
    for module, (k, t) in scores.items():
        print(f"{module}: {k}/{t}")
    bad = check(scores, json.loads(Path(argv[1]).read_text(encoding="utf-8")))
    print("\n".join(bad) or "mutation : aucun module sous son plancher")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
