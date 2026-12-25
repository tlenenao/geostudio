# SPDX-License-Identifier: Apache-2.0
"""T02 : les budgets p95 du test de charge k6 restent ceux de la porte V9 et des SLO,
et le banc hebdomadaire exécute bien la charge (pas seulement la mesure in-process)."""

import re
from pathlib import Path

import yaml

from scripts import load_v9, measure_tiles

REPO = Path(__file__).resolve().parents[2]
JS = (REPO / "core/scripts/load_v9.js").read_text(encoding="utf-8")


def _threshold(metric: str) -> str:
    m = re.search(rf'^\s*"?{re.escape(metric)}"?: \["([^"]+)"\]', JS, re.M)
    assert m, f"seuil absent pour {metric}"
    return m.group(1)


def _slo_ms(uid: str) -> float:
    rules = (REPO / "deploy/observability/grafana/provisioning/alerting/rules.yaml").read_text()
    block = rules.split(f"uid: {uid}", 1)[1]
    return float(re.search(r"> bool (\d+(?:\.\d+)?)", block).group(1))


def test_tile_budgets_are_the_v9_gate():
    assert _threshold("tile_cold") == f"p(95)<{measure_tiles.COLD_P95_MS:g}"
    assert _threshold("tile_warm") == f"p(95)<{measure_tiles.WARM_P95_MS:g}"
    assert _threshold("tile_503") == "count==0"


def test_api_budget_is_the_features_slo():
    slo = _slo_ms("slo-api-features-latency-p95")
    assert _threshold("http_req_duration{scenario:api}") == f"p(95)<{slo:g}"
    assert _threshold("http_req_failed") == "rate<0.01"
    # Charge non délivrée (VU épuisés) = p95 mesuré sur moins de requêtes que prévu.
    assert _threshold("dropped_iterations") == "count==0"


def test_job_budgets_and_failures_are_gated():
    assert _threshold("job_submit") == "p(95)<500"
    assert _threshold("job_done") == "p(95)<10000"
    assert _threshold("job_failed") == "count==0"


def test_tiles_are_classified_by_the_core_cache_header():
    # Une tuile « froide » servie en hit fausserait le p95 à froid (cf. measure_tiles).
    assert 'cache === "miss") tileCold.add' in JS
    assert 'cache === "hit") tileWarm.add' in JS


def test_k6_image_is_pinned_by_digest():
    cmd = load_v9.k6_command("http://127.0.0.1:1", "5s", None)
    image = next(c for c in cmd if c.startswith("grafana/k6:"))
    assert re.fullmatch(r"grafana/k6:[\d.]+@sha256:[0-9a-f]{64}", image)
    assert cmd[-1] == "/load/load_v9.js"


def test_weekly_bench_runs_the_k6_load_with_its_exit_code():
    wf = yaml.safe_load((REPO / ".github/workflows/tiles-bench.yml").read_text())
    job = wf["jobs"]["load"]
    assert job["timeout-minutes"] and wf["permissions"] == {}
    steps = job["steps"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "scripts/load_v9.py" in runs
    assert "${{" not in runs
    assert not any(s.get("continue-on-error") for s in steps)
    assert job["env"]["CORE_AUTH_MODE"] == "mock"


def test_load_seeds_its_own_table():
    """Le banc de charge appelle `_seed(engine, rows, table)` : la signature perdue par un revert
    l'arrêtait en TypeError avant la première requête."""
    from unittest.mock import MagicMock

    engine = MagicMock()
    measure_tiles._seed(engine, 10, load_v9.JOBS)
    conn = engine.begin.return_value.__enter__.return_value
    sql = " ".join(str(c.args[0]) for c in conn.execute.call_args_list)
    assert f"CREATE TABLE {load_v9.JOBS} " in sql
    assert measure_tiles.TABLE not in sql
