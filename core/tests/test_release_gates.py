# SPDX-License-Identifier: Apache-2.0
"""Feuille de route 1.0 § 2 : les 12 portes vérifiées sur preuves réelles (gh simulé ici)."""

import datetime as dt
import json
import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
G = runpy.run_path(str(REPO / "scripts/release/check_gates.py"))
NOW = dt.datetime(2027, 3, 1, 12, 0, tzinfo=dt.UTC)


def run_at(days_ago: float, conclusion: str = "success", run_id: int | None = None) -> dict:
    when = NOW - dt.timedelta(days=days_ago)
    return {
        "conclusion": conclusion,
        "createdAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "databaseId": run_id if run_id is not None else int(days_ago * 100) + 1,
        "event": "schedule",
        "headBranch": "main",
        "headSha": "a" * 40,
        "status": "completed",
    }


def fake_gh(runs=None, ci_runs=None, jobs=None, api=None):
    """gh simulé : runs[workflow], ci_runs (ci.yml), jobs (du run), api[kind] (alertes)."""
    runs, api = runs or {}, api or {}

    def gh(args):
        if args[:2] == ["run", "list"]:
            workflow = args[args.index("--workflow") + 1]
            return (ci_runs or []) if workflow == "ci.yml" else runs.get(workflow, [])
        if args[:2] == ["run", "view"]:
            return {"jobs": jobs or []}
        if args[0] == "api":
            kind = args[1].split("/")[3]
            value = api.get(kind, [])
            if isinstance(value, Exception):
                raise value
            return value
        raise AssertionError(f"appel gh inattendu : {args}")

    return gh


def streak(runs, **kw):
    return G["streak_gate"]("V5", "restore-drill.yml", runs, now=NOW, **kw)


WEEKLY = {"min_runs": 4, "min_span_days": 21, "max_gap_days": 8}
NIGHTLY = {"min_runs": 7, "min_span_days": 6, "max_gap_days": 1.5}


def test_four_weekly_successes_are_green():
    assert streak([run_at(d) for d in (1, 8, 15, 22)], **WEEKLY).status == "vert"


def test_three_weekly_successes_wait():
    gate = streak([run_at(d) for d in (1, 8, 15)], **WEEKLY)
    assert gate.status == "attente"
    assert "3 succès consécutifs" in gate.evidence[0]


def test_a_failure_breaks_the_streak():
    runs = [run_at(1), run_at(8, "failure"), run_at(15), run_at(22), run_at(29)]
    gate = streak(runs, **WEEKLY)
    assert gate.status == "attente" and "1 succès consécutifs" in gate.evidence[0]


def test_a_missing_week_breaks_the_streak():
    runs = [run_at(d) for d in (1, 8, 30, 37, 44)]
    assert "2 succès consécutifs" in streak(runs, **WEEKLY).evidence[0]


def test_a_stale_last_run_is_red():
    assert streak([run_at(d) for d in (10, 17, 24, 31)], **WEEKLY).status == "rouge"


def test_a_failed_last_run_is_red():
    assert streak([run_at(1, "failure"), run_at(8), run_at(15)], **WEEKLY).status == "rouge"


def test_no_run_is_red():
    assert streak([], **WEEKLY).status == "rouge"


def test_seven_nights_are_green_six_wait():
    nights = [run_at(0.5 + d) for d in range(7)]
    assert streak(nights, **NIGHTLY).status == "vert"
    assert streak(nights[:6], **NIGHTLY).status == "attente"


def test_latest_gate():
    assert (
        G["latest_gate"]("V4", "cold-install.yml", [run_at(2)], max_age_days=8, now=NOW).status
        == "vert"
    )
    assert (
        G["latest_gate"]("V4", "cold-install.yml", [run_at(9)], max_age_days=8, now=NOW).status
        == "rouge"
    )
    assert (
        G["latest_gate"]("V4", "x", [run_at(2, "failure")], max_age_days=None, now=NOW).status
        == "rouge"
    )
    assert G["latest_gate"]("V4", "x", [], max_age_days=None, now=NOW).status == "rouge"


def test_workflow_runs_drops_unfinished_and_sorts_newest_first():
    pending = run_at(0.1) | {"status": "in_progress", "conclusion": ""}
    gh = fake_gh(runs={"w.yml": [run_at(5), pending, run_at(1)]})
    got = G["workflow_runs"](gh, "w.yml")
    assert [r["databaseId"] for r in got] == [101, 501]


def test_ci_gate_matches_matrix_jobs_by_prefix():
    ci = G["CiRun"](7, "success", {"core-tests (1, 4)": "success", "core-tests (2, 4)": "failure"})
    assert G["ci_gate"]("V1", ci, ["core-tests"]).status == "rouge"
    ok = G["CiRun"](7, "success", {"core-tests (1, 4)": "success", "shell": "success"})
    assert G["ci_gate"]("V1", ok, ["core-tests", "shell"]).status == "vert"
    assert G["ci_gate"]("V1", ok, ["api-breaking"]).status == "rouge"
    assert G["ci_gate"]("V1", None, ["shell"]).status == "rouge"
    assert G["ci_gate"]("V1", G["CiRun"](7, "failure", {}), []).status == "rouge"


def test_ci_run_reads_the_push_run_of_the_commit():
    gh = fake_gh(
        ci_runs=[
            {
                "databaseId": 9,
                "conclusion": "success",
                "status": "completed",
                "createdAt": "2027-02-28T10:00:00Z",
            }
        ],
        jobs=[{"name": "shell", "conclusion": "success"}],
    )
    ci = G["ci_run"](gh, "b" * 40)
    assert (ci.id, ci.conclusion, ci.jobs) == (9, "success", {"shell": "success"})
    assert G["ci_run"](fake_gh(), "b" * 40) is None


def test_combine_keeps_the_worst_status():
    parts = [
        G["Gate"]("V5", "vert", ["a"]),
        G["Gate"]("V5", "attente", ["b"]),
        G["Gate"]("V5", "proprietaire", ["c"]),
    ]
    assert G["combine"]("V5", parts).status == "proprietaire"
    assert G["combine"]("V5", parts + [G["Gate"]("V5", "rouge", ["d"])]).evidence == [
        "a",
        "b",
        "c",
        "d",
    ]


def test_files_gate(tmp_path):
    (tmp_path / "a.md").write_text("x")
    assert G["files_gate"]("V1", tmp_path, ["a.md"]).status == "vert"
    assert G["files_gate"]("V1", tmp_path, ["a.md", "b.md"]).evidence == ["preuve absente : b.md"]


def test_unwired_gates_are_red_and_main_is_no_go(tmp_path):
    out, js = tmp_path / "r.md", tmp_path / "r.json"
    code = G["main"](
        [
            "--tag",
            "v1.0.0",
            "--sha",
            "c" * 40,
            "--root",
            str(tmp_path),
            "--out",
            str(out),
            "--json",
            str(js),
        ],
        gh=fake_gh(),
        now=NOW,
        gates={},
    )
    assert code == 1
    report = json.loads(js.read_text())
    assert [g["id"] for g in report["gates"]] == [f"V{i}" for i in range(1, 13)]
    assert all(g["status"] == "rouge" for g in report["gates"])
    assert "NO-GO" in out.read_text()


def test_main_is_go_when_every_requested_gate_is_green(tmp_path):
    green = {f"V{i}": (lambda ctx, i=i: G["Gate"](f"V{i}", "vert", ["ok"])) for i in range(1, 13)}
    args = ["--tag", "v1.0.0", "--sha", "c" * 40, "--root", str(tmp_path)]
    assert G["main"](args, gh=fake_gh(), now=NOW, gates=green) == 0
    assert G["main"](args + ["--only", "V5,V10"], gh=fake_gh(), now=NOW, gates={}) == 1
