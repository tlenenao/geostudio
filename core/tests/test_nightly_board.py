# SPDX-License-Identifier: Apache-2.0
"""R12 (#311) : tableau de suivi des 7 nuits vertes (V10/V13) et alerte sur rouge."""

import datetime as dt
import runpy
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
B = runpy.run_path(str(REPO / "scripts/release/nightly_board.py"))
NOW = dt.datetime(2027, 3, 1, 5, 0, tzinfo=dt.UTC)


def night(days_ago: int, conclusion: str = "success") -> dict:
    when = NOW - dt.timedelta(days=days_ago, hours=2)
    return {
        "conclusion": conclusion,
        "createdAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "databaseId": 1000 + days_ago,
        "status": "completed",
    }


def board(tmp_path, runs, argv=()):
    calls = []

    def gh(args):
        calls.append(args)
        return runs

    out = tmp_path / "board.md"
    assert B["main"]([*argv, "--out", str(out)], gh=gh, now=NOW) == 0
    return out.read_text(encoding="utf-8"), calls


def test_board_counts_the_series_and_reads_scheduled_runs_on_main(tmp_path):
    text, calls = board(tmp_path, [night(d) for d in range(4)])
    assert "**4/7**" in text and "porte V10 : attente" in text
    assert "--branch" in calls[0] and "main" in calls[0] and "schedule" in calls[0]
    assert "| 2027-03-01 | success | 1000 |" in text


def test_seven_green_nights_make_the_gate_green(tmp_path):
    text, _ = board(tmp_path, [night(d) for d in range(7)])
    assert "**7/7**" in text and "porte V10 : vert" in text


def test_a_red_night_resets_the_series_and_shows_up(tmp_path):
    text, _ = board(tmp_path, [night(0, "failure")] + [night(d) for d in range(1, 6)])
    assert "**0/7**" in text and "porte V10 : rouge" in text
    assert "| 2027-03-01 | failure | 1000 |" in text


def test_a_missed_night_is_flagged_and_breaks_the_series(tmp_path):
    text, _ = board(tmp_path, [night(0), night(1), night(3), night(4)])
    assert "| 2027-02-27 | manquée | |" in text
    assert "**2/7**" in text


def test_current_run_counts_before_it_is_listed_by_gh(tmp_path):
    text, _ = board(tmp_path, [night(d) for d in range(1, 7)], ["--current", "success"])
    assert "**7/7**" in text and "en cours" in text
    red, _ = board(tmp_path, [night(d) for d in range(1, 7)], ["--current", "failure"])
    assert "**0/7**" in red


def test_workflow_publishes_the_board_and_alerts_on_red():
    wf = yaml.safe_load((REPO / ".github/workflows/nightly-journeys.yml").read_text())
    job = wf["jobs"]["board"]
    assert job["needs"] == "journeys" and "always()" in job["if"]
    assert job["permissions"] == {
        "contents": "read",
        "actions": "read",
        "security-events": "read",
    }
    run = "\n".join(s.get("run", "") for s in job["steps"])
    assert "scripts/release/nightly_board.py" in run and "GITHUB_STEP_SUMMARY" in run
    assert "scripts/release/one_dot_zero_status.py" in run
    notify = wf["jobs"]["notify"]
    assert "needs.journeys.result != 'success'" in notify["if"]
    assert any("notify-drill-failure.sh" in s.get("run", "") for s in notify["steps"])


def test_gh_failure_degrades_the_board_without_failing_the_run(tmp_path):
    # Le board ne fait que rendre compte : V10/V13 lisent la conclusion du run entier, un échec
    # transitoire de gh ne doit pas transformer une nuit verte en run rouge.
    def gh(args):
        raise B["G"]["GhError"]("gh run list a échoué : HTTP 502")

    out = tmp_path / "board.md"
    assert B["main"](["--current", "success", "--out", str(out)], gh=gh, now=NOW) == 0
    text = out.read_text(encoding="utf-8")
    assert "indisponible" in text and "HTTP 502" in text


def test_board_job_never_fails_the_workflow_run():
    wf = yaml.safe_load((REPO / ".github/workflows/nightly-journeys.yml").read_text())
    assert wf["jobs"]["board"]["continue-on-error"] is True
