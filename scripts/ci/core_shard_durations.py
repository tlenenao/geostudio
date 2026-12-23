# SPDX-License-Identifier: Apache-2.0
"""Durée mesurée de chaque fichier de tests du cœur, lue dans les journaux CI (M07, #276).

Les shards `core-tests` (ci.yml) se répartissent les fichiers par ces poids
(core/tests/conftest.py). Régénérer quand un shard dérive :

    gh run list --workflow ci.yml --event push --status success --limit 3 \\
      --json databaseId --jq '.[].databaseId' | while read r; do
      gh api "repos/OWNER/REPO/actions/runs/$r/jobs?per_page=100" \\
        --jq '.jobs[] | select(.name|startswith("core-tests")) | .id' |
      while read j; do gh api "repos/OWNER/REPO/actions/jobs/$j/logs" > "log-$r-$j.txt"; done
    done
    python3 scripts/ci/core_shard_durations.py log-*.txt > core/tests/shard_durations.json

GitHub horodate chaque ligne au moment où elle se termine ; pytest termine la
ligne d'un fichier quand ce fichier est fini. Durée d'un fichier = écart avec
la ligne précédente. Moyenne sur les journaux fournis.
"""

import json
import re
import sys
from datetime import datetime

LINE = re.compile(r"^(\S+Z) (\S.*)$")
FILE = re.compile(r"^(tests/\S+\.py) ")


def _ts(raw: str) -> float:
    # 2026-12-23T12:38:04.1905330Z : 7 décimales, fromisoformat en veut 6 au plus.
    return datetime.fromisoformat(raw[:26] + "+00:00").timestamp()


def durations(log: str) -> dict[str, float]:
    out: dict[str, float] = {}
    prev: float | None = None
    current: str | None = None
    for line in log.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        ts, text = _ts(m.group(1)), m.group(2)
        f = FILE.match(text)
        if f:
            current = f.group(1)
        elif current is None or not re.match(r"^[.sxXFE]+ +\[", text):
            # Hors de la sortie de progression (en-tête, résumé) : simple repère de temps.
            if current is None:
                prev = ts
            else:
                current = None
            continue
        # Fichier long : ses lignes de continuation lui sont imputées.
        if prev is not None:
            out[current] = out.get(current, 0.0) + ts - prev
        prev = ts
    return out


def merge(logs: list[str]) -> dict[str, float]:
    seen: dict[str, list[float]] = {}
    for log in logs:
        for name, secs in durations(log).items():
            seen.setdefault(name, []).append(secs)
    return {k: round(sum(v) / len(v), 1) for k, v in sorted(seen.items())}


if __name__ == "__main__":
    texts = [open(p, encoding="utf-8-sig").read() for p in sys.argv[1:]]
    print(json.dumps(merge(texts), indent=0, sort_keys=True))
