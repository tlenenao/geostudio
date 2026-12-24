# SPDX-License-Identifier: Apache-2.0
"""R13 : les jobs « skipped » d'un push ou d'une PR sont lisibles et gardés (#317)."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from tests.test_ci_workflows import _load, _on

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/ci/skip_audit.py"
_spec = importlib.util.spec_from_file_location("skip_audit", SCRIPT)
sa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sa)


def _run(workflow, event, *jobs):
    return {
        "workflowName": workflow,
        "event": event,
        "jobs": [{"name": n, "status": s, "conclusion": c} for n, s, c in jobs],
    }


def test_whitelisted_skips_are_counted_by_design():
    runs = [
        _run(
            "CI", "push", ("core", "completed", "success"), ("commitlint", "completed", "skipped")
        ),
        _run("dco", "pull_request", ("dco", "completed", "skipped")),
        _run(
            "docs",
            "pull_request",
            ("build", "completed", "success"),
            ("publish", "completed", "skipped"),
        ),
    ]
    r = sa.audit(runs)
    assert r.executed == ["CI/core", "docs/build"]
    assert [label for label, _ in r.by_design] == ["CI/commitlint", "dco/dco", "docs/publish"]
    assert r.unexplained == []
    assert "2 exécutés / 3 ignorés par conception" in sa.summary(r)


def test_an_unlisted_skip_is_unexplained():
    # Le doublon d'avant R13 : un job lourd ignoré sur la PR dev -> main.
    r = sa.audit([_run("CI", "pull_request", ("core", "completed", "skipped"))])
    assert r.unexplained == ["CI/core (pull_request)"]


def test_the_whitelist_is_bound_to_the_event():
    # commitlint ignoré sur une PR serait une porte perdue, pas un choix de conception.
    r = sa.audit([_run("CI", "pull_request", ("commitlint", "completed", "skipped"))])
    assert r.unexplained == ["CI/commitlint (pull_request)"]


def test_pending_jobs_and_other_events_are_not_counted():
    runs = [
        _run("CI", "push", ("skip-audit", "in_progress", ""), ("shell", "completed", "success")),
        _run("mutation", "schedule", ("notify", "completed", "skipped")),
    ]
    r = sa.audit(runs)
    assert r.executed == ["CI/shell"] and r.pending == 1 and r.unexplained == []


def _cli(stdin: str, tmp_path):
    env = {"PATH": "/usr/bin:/bin", "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md")}
    return subprocess.run(
        [sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True, env=env
    )


def test_cli_reads_concatenated_gh_documents_and_fails_on_unexplained(tmp_path):
    ok = json.dumps(_run("CI", "push", ("core", "completed", "success")), indent=2)
    bad = json.dumps(_run("CI", "pull_request", ("shell", "completed", "skipped")))
    green = _cli(ok, tmp_path)
    assert green.returncode == 0, green.stdout + green.stderr
    assert "1 exécutés / 0 ignorés par conception" in (tmp_path / "summary.md").read_text()
    red = _cli(ok + "\n" + bad, tmp_path)
    assert red.returncode == 1 and "::error" in red.stdout and "CI/shell" in red.stdout


def test_cli_fails_closed_without_any_run(tmp_path):
    assert _cli("", tmp_path).returncode == 1


# Gardes statiques : les jobs attendus d'un workflow sont ceux qui n'ont pas de `if:` ; un `if:`
# qui peut ignorer un job sur push/pull_request doit figurer dans la liste blanche du script.
AUDITED = {"ci.yml": "CI", "promotion.yml": "CI promotion"}


def test_skip_audit_needs_every_job_of_its_workflow():
    for name in AUDITED:
        jobs = _load(name)["jobs"]
        audit = jobs["skip-audit"]
        assert audit["if"] == "always()", name
        assert set(audit["needs"]) == set(jobs) - {"skip-audit"}, name
        assert audit["permissions"] == {"actions": "read"}, name
        assert "scripts/ci/skip_audit.py" in str(audit["steps"]), name


def test_only_whitelisted_jobs_carry_a_condition():
    for name, workflow in AUDITED.items():
        for job_id, job in _load(name)["jobs"].items():
            cond = str(job.get("if", ""))
            if not cond or cond.startswith("always()") and "github." not in cond:
                continue
            assert any(w == workflow and j == job_id for w, j, _ in sa.BY_DESIGN), (name, job_id)


def test_pr_dev_skip_is_declared_by_design():
    """R04 : tout workflow dont un job saute sur la PR dev -> main du même dépôt (condition
    `github.head_ref == 'dev'`) doit déclarer ce job dans la liste blanche de skip_audit, sinon
    il est signalé « ignoré sans raison »."""
    workflows = {"helm-chart.yml": "Helm chart", "gsllm-tests.yml": "gsllm tests"}
    for name, workflow in workflows.items():
        jobs = _load(name)["jobs"]
        skipped = {
            j for j, job in jobs.items() if "github.head_ref == 'dev'" in str(job.get("if", ""))
        }
        assert skipped, name
        declared = {j for w, j, ev in sa.BY_DESIGN if w == workflow and ev == "pull_request"}
        assert declared == skipped, name
    # Aucun autre workflow ne porte la condition sans figurer ici.
    carrying = {
        p.name
        for p in (REPO / ".github" / "workflows").glob("*.yml")
        if "github.head_ref == 'dev'" in p.read_text()
    }
    assert carrying == set(workflows)


def test_dev_pr_to_main_has_no_duplicate_run():
    """#317 : la PR dev -> main ne déclenche plus ci.yml (19 doublons ignorés) ; promotion.yml
    reprend le verdict du run push du même SHA et rejoue seulement commitlint et le gel."""
    ci, promo = _load("ci.yml"), _load("promotion.yml")
    assert _on(ci)["pull_request"] == {"branches-ignore": ["main"]}
    assert _on(promo) == {"pull_request": {"branches": ["main"]}}
    assert "dev-push-verdict" not in ci["jobs"]
    assert set(promo["jobs"]) == {"dev-push-verdict", "commitlint", "release-freeze", "skip-audit"}
    # Mêmes contextes requis que ci.yml : étapes identiques, aucune dérive entre les deux copies.
    for job in ("commitlint", "release-freeze"):
        assert promo["jobs"][job]["steps"] == ci["jobs"][job]["steps"], job
