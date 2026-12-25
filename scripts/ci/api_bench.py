#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""T2.3 / G6 : latence p95 de 6 routes chaudes contre le cœur de la stack de fumée, comparée aux
budgets versionnés (api-bench-budgets.json). Fermé par défaut : route sans budget, budget sans
mesure, réponse non 2xx ou budget dépassé = code 1.

    api_bench.py --core URL --state smoke.env --budgets budgets.json --out api-bench.json
"""

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request

WARMUP = 3


def p95(samples_ms: list[float]) -> float:
    """Rang le plus proche (nearest-rank) : pas d'interpolation qui masquerait la queue."""
    s = sorted(samples_ms)
    return s[max(math.ceil(0.95 * len(s)) - 1, 0)]


def verdict(results: dict[str, float], budgets: dict[str, dict]) -> list[str]:
    problems = []
    for name in sorted(set(budgets) | set(results)):
        if name not in budgets:
            problems.append(f"{name} : route mesurée sans budget dans api-bench-budgets.json")
        elif name not in results:
            problems.append(f"{name} : budget sans mesure")
        elif results[name] > budgets[name]["p95_ms"]:
            problems.append(
                f"{name} : p95 {results[name]:.0f} ms > budget {budgets[name]['p95_ms']} ms"
            )
    return problems


def routes(coll: str, item: str) -> dict[str, tuple[str, str, dict | None]]:
    gfi = (
        "service=WMS&version=1.1.1&request=GetFeatureInfo&srs=EPSG:4326"
        f"&layers={coll}&query_layers={coll}&bbox=2.30,48.80,2.40,48.90"
        "&width=256&height=256&x=128&y=128&info_format=application/json"
    )
    return {
        "catalogue": ("GET", "/items?limit=20", None),
        "features": ("GET", f"/collections/{coll}/items?limit=10", None),
        "tiles": ("GET", f"/collections/{coll}/tiles/6/32/22.mvt", None),
        "aggregates": (
            "POST",
            f"/collections/{coll}/aggregate",
            {"groupBy": "nom", "agg": "count"},
        ),
        # Latence de SOUMISSION (202) : le rendu est asynchrone, hors de ce budget.
        "export": ("POST", "/export", {"itemId": item, "format": "png"}),
        "getfeatureinfo": ("GET", f"/ows/wms?{gfi}", None),
    }


def call(core: str, method: str, path: str, body: dict | None) -> float:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{core}/v1{path}", data=data, method=method)
    req.add_header("Authorization", "Bearer smoke")
    if data:
        req.add_header("Content-Type", "application/json")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> HTTP {e.code} : {e.read()[:200]!r}") from None
    return (time.perf_counter() - t0) * 1000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", default="http://localhost:8200")
    ap.add_argument("--state", required=True)
    ap.add_argument("--budgets", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    state = dict(line.split("=", 1) for line in open(a.state).read().split())
    budgets = json.load(open(a.budgets))["routes"]
    # GetFeatureInfo ne sert que les collections exposées (owsEnabled, désactivé par défaut).
    req = urllib.request.Request(
        f"{a.core}/v1/collections/{state['COLL']}",
        data=b'{"owsEnabled": true}',
        method="PATCH",
        headers={"Authorization": "Bearer smoke", "Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=30).read()
    results = {}
    for name, (m, path, body) in routes(state["COLL"], state["MAP_ITEM"]).items():
        n = budgets.get(name, {}).get("n", 30)
        if name == "export":
            time.sleep(60)  # quota « jobs » (15/min) : fenêtre neuve, la fumée l'a entamée
        for _ in range(WARMUP):
            call(a.core, m, path, body)
        ms = [call(a.core, m, path, body) for _ in range(n)]
        results[name] = p95(ms)
        median = sorted(ms)[len(ms) // 2]
        print(f"[api-bench] {name}: p95 {results[name]:.0f} ms, médiane {median:.0f} ms (n={n})")
    problems = verdict(results, budgets)
    json.dump({"p95_ms": results, "problems": problems}, open(a.out, "w"), indent=2)
    for p in problems:
        print(f"[api-bench] ÉCHEC: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
