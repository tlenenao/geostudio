# SPDX-License-Identifier: Apache-2.0
"""T2.3 : comparaison p95/budgets de scripts/ci/api_bench.py (l'exécution réelle est un run CI)."""

import importlib.util
import json
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("api_bench", REPO / "scripts/ci/api_bench.py")
api_bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api_bench)

BUDGETS = json.loads((REPO / "scripts/ci/api-bench-budgets.json").read_text())["routes"]


def test_p95_nearest_rank_keeps_the_tail():
    assert api_bench.p95(list(range(1, 101))) == 95
    assert api_bench.p95([10.0]) == 10.0
    # 20 mesures dont une lente : le p95 (rang 19) l'ignore, 2 lentes le voient.
    assert api_bench.p95([1.0] * 19 + [900.0]) == 1.0
    assert api_bench.p95([1.0] * 18 + [900.0, 900.0]) == 900.0


def test_verdict_green_when_every_route_is_within_budget():
    assert api_bench.verdict({"a": 10}, {"a": {"p95_ms": 10}}) == []


def test_verdict_flags_budget_overrun_missing_measure_and_missing_budget():
    problems = api_bench.verdict({"a": 11, "c": 1}, {"a": {"p95_ms": 10}, "b": {"p95_ms": 5}})
    assert len(problems) == 3
    assert "a : p95 11 ms > budget 10 ms" in problems[0]
    assert "b : budget sans mesure" in problems[1]
    assert "c : route mesurée sans budget" in problems[2]


def test_budgets_file_covers_exactly_the_six_hot_routes():
    measured = api_bench.routes("c", "i")
    assert set(measured) == set(BUDGETS) and len(measured) == 6
