# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module, plancher qui ne peut que monter.
Q10 : non bloquant jusqu'à `enforce_from`, rapport Markdown hebdomadaire."""

import json
from pathlib import Path

from scripts.mutation_scores import check, main, parse_results, report

# Format réel de `mutmut results --all true` (mutmut 3.10.0) : `    <nom>: <statut>`.
RESULTS = """\
    app.egress_guard.x_check_url__mutmut_1: killed
    app.egress_guard.x_check_url__mutmut_2: survived
    app.net_pin.x_pin__mutmut_1: killed
    app.net_pin.xǁPinnedǁconnect__mutmut_1: survived
    app.quotas.service.x_enforce__mutmut_3: timeout
    app.quotas.service.x_enforce__mutmut_4: no tests
    gsllm.sanitize.x_defang__mutmut_7: killed
"""


def test_parse_results_groups_by_module_and_counts_timeouts_as_killed():
    assert parse_results(RESULTS) == {
        "app.egress_guard": (1, 2),
        "app.net_pin": (1, 2),
        "app.quotas.service": (1, 2),
        "gsllm.sanitize": (1, 1),
    }


def test_check_flags_modules_under_their_floor_and_missing_ones():
    scores = {"app.egress_guard": (1, 2), "app.net_pin": (1, 1)}
    thresholds = {"app.egress_guard": 0.6, "app.net_pin": 0.9, "app.quotas.service": 0.5}
    assert check(scores, thresholds) == [
        "app.egress_guard: 50.0 % < 60.0 %",
        "app.quotas.service: aucun mutant (module non muté ?)",
    ]


def test_report_is_a_markdown_table_with_scores_and_floors():
    md = report({"app.egress_guard": (1, 2)}, {"app.egress_guard": 0.6}, [])
    assert "| app.egress_guard | 1/2 | 50.0 % | 60.0 % |" in md


def _files(tmp_path, enforce_from):
    res = tmp_path / "results.txt"
    res.write_text(RESULTS, encoding="utf-8")
    thr = tmp_path / "thresholds.json"
    thr.write_text(
        json.dumps({"enforce_from": enforce_from, "floors": {"app.egress_guard": 0.9}}),
        encoding="utf-8",
    )
    return [str(res), str(thr)]


def test_under_floor_only_warns_before_enforce_from(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUTATION_TODAY", "2027-01-19")
    assert main(_files(tmp_path, "2027-01-20")) == 0
    assert "::warning::" in capsys.readouterr().out


def test_under_floor_fails_from_enforce_from(tmp_path, monkeypatch):
    monkeypatch.setenv("MUTATION_TODAY", "2027-01-20")
    assert main(_files(tmp_path, "2027-01-20")) == 1


def test_report_goes_to_step_summary(tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("MUTATION_TODAY", "2027-01-01")
    main(_files(tmp_path, "2027-01-20"))
    assert "| app.egress_guard | 1/2 |" in summary.read_text(encoding="utf-8")


def test_committed_thresholds_cover_the_q10_targets():
    path = Path(__file__).parents[1] / "scripts/mutation_thresholds.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["enforce_from"]
    for module in ("app.sharing.authorization", "app.egress_guard", "gsllm.sanitize"):
        assert module in data["floors"]


def test_workflow_is_weekly_and_mutates_gsllm():
    import configparser

    import yaml

    root = Path(__file__).parents[2]
    wf = yaml.safe_load((root / ".github/workflows/mutation.yml").read_text(encoding="utf-8"))
    (cron,) = (s["cron"] for s in wf[True]["schedule"])  # PyYAML lit `on:` comme True
    assert cron.split()[2:] == ["*", "*", "1"]
    steps = wf["jobs"]["mutation"]["steps"]
    assert any(s.get("working-directory") == "tools/gsllm" for s in steps)
    cfg = configparser.ConfigParser()
    cfg.read(root / "tools/gsllm/setup.cfg", encoding="utf-8")
    assert "gsllm/sanitize.py" in cfg.get("mutmut", "only_mutate")
