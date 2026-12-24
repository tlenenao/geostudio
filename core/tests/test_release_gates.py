# SPDX-License-Identifier: Apache-2.0
"""Feuille de route 1.0 § 2 : les 13 portes vérifiées sur preuves réelles (gh simulé ici)."""

import datetime as dt
import json
import runpy
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
G = runpy.run_path(str(REPO / "scripts/release/check_gates.py"))
P = runpy.run_path(str(REPO / "scripts/release/personas.py"))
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
    runs = [run_at(1), run_at(4, "failure"), run_at(8), run_at(12), run_at(16)]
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
    assert [g["id"] for g in report["gates"]] == [f"V{i}" for i in range(1, 14)]
    assert all(g["status"] == "rouge" for g in report["gates"])
    assert "NO-GO" in out.read_text()


def test_main_is_go_when_every_requested_gate_is_green(tmp_path):
    green = {f"V{i}": (lambda ctx, i=i: G["Gate"](f"V{i}", "vert", ["ok"])) for i in range(1, 14)}
    args = ["--tag", "v1.0.0", "--sha", "c" * 40, "--root", str(tmp_path)]
    assert G["main"](args, gh=fake_gh(), now=NOW, gates=green) == 0
    assert G["main"](args + ["--only", "V5,V10"], gh=fake_gh(), now=NOW, gates={}) == 1


V1_FILES = G["V1_FILES"]


def ctx_for(root, *, ci=None, gh=None, tag="v1.0.0"):
    return G["Context"](root=root, tag=tag, sha="c" * 40, now=NOW, gh=gh or fake_gh(), ci=ci)


def touch(root, *paths, text="x"):
    for p in paths:
        (root / p).parent.mkdir(parents=True, exist_ok=True)
        (root / p).write_text(text, encoding="utf-8")


GREEN_CI = G["CiRun"](
    1,
    "success",
    {
        "core-tests (1, 4)": "success",
        "api-breaking": "success",
        "ogc-conformance": "success",
        "stack-smoke": "success",
        "shell": "success",
    },
)


def test_v1_needs_oracle_files_and_green_core_tests(tmp_path):
    touch(tmp_path, *V1_FILES)
    assert G["gate_v1"](ctx_for(tmp_path, ci=GREEN_CI)).status == "vert"
    (tmp_path / V1_FILES[0]).unlink()
    assert G["gate_v1"](ctx_for(tmp_path, ci=GREEN_CI)).status == "rouge"


def _git(root, *args):
    env = ["-c", "user.name=t", "-c", "user.email=t@t", "-C", str(root)]
    return subprocess.run(["git", *env, *args], check=True, capture_output=True, text=True).stdout


def _git_tag(root, *tags):
    """Un commit vide par tag, dans l'ordre : le dernier tag porte HEAD."""
    if not (root / ".git").exists():
        _git(root, "init", "-q")
    for tag in tags:
        _git(root, "commit", "-q", "--allow-empty", "-m", tag)
        _git(root, "tag", tag)


def _v2_tree(root, version="1.0.0", accepted="# entête\n", tags=("v0.6.0",), rc="v0.6.0"):
    if not (root / ".git").exists():
        _git_tag(root, *tags)
    touch(root, "docs/adr/0030-stabilite-et-depreciation-du-contrat.md")
    touch(root, "core/openapi.json", text=json.dumps({"info": {"version": version}}))
    touch(root, "core/api-breaking-accepted.txt", text=accepted)
    touch(root, ".github/release-freeze.json", text=json.dumps({"rc": rc, "since": "2027-02-01"}))


def v2(root, tag="v1.0.0"):
    ctx = ctx_for(root, ci=GREEN_CI, tag=tag)
    ctx.sha = _git(root, "rev-parse", "HEAD").strip()
    return G["gate_v2"](ctx)


def test_v2_green_when_contract_frozen(tmp_path):
    _v2_tree(tmp_path)
    assert v2(tmp_path).status == "vert"


def test_v2_green_on_the_commit_that_already_carries_the_released_tag(tmp_path):
    # release.yml tourne sur le push du tag : HEAD porte déjà v1.0.0 (C1, revue finale REL).
    _v2_tree(tmp_path, tags=("v0.6.0", "v1.0.0"))
    gate = v2(tmp_path)
    assert gate.status == "vert", gate.evidence


def test_v2_accepts_a_patch_release_of_the_rc_during_the_freeze(tmp_path):
    _v2_tree(tmp_path, tags=("v0.6.0", "v0.6.1", "v1.0.0"))
    assert v2(tmp_path).status == "vert"


def test_v2_rc_comes_from_the_freeze_file_not_a_constant(tmp_path):
    _v2_tree(tmp_path, version="2.0.0", tags=("v1.4.0", "v2.0.0"), rc="v1.4.0")
    assert v2(tmp_path, tag="v2.0.0").status == "vert"


def test_v2_red_on_accepted_breaking_change_or_wrong_version(tmp_path):
    _v2_tree(tmp_path, accepted="# entête\nGET /v1/items removed\n")
    gate = v2(tmp_path)
    assert gate.status == "rouge" and any("1 rupture" in e for e in gate.evidence)
    _v2_tree(tmp_path, version="0.6.0")
    assert v2(tmp_path).status == "rouge"


def test_v2_last_tag_must_be_the_rc(tmp_path):
    _v2_tree(tmp_path, tags=("v0.2.0", "v1.0.0"))
    gate = v2(tmp_path)
    assert gate.status == "rouge" and any("v0.2.0" in e for e in gate.evidence)
    # v0.60.0 n'est pas un correctif de v0.6.0
    _git_tag(tmp_path, "v0.60.0")
    assert v2(tmp_path).status == "rouge"


def test_v2_red_without_a_declared_rc(tmp_path):
    _v2_tree(tmp_path)
    (tmp_path / ".github/release-freeze.json").unlink()
    gate = v2(tmp_path)
    assert gate.status == "rouge" and any("rc inconnue" in e for e in gate.evidence)


def test_v2_malformed_openapi_is_red_not_a_crash(tmp_path):
    _v2_tree(tmp_path)
    touch(tmp_path, "core/openapi.json", text="{pas du json")
    gate = v2(tmp_path)
    assert gate.status == "rouge" and any("illisible" in e for e in gate.evidence)


def test_main_survives_a_gh_failure_on_ci_run(tmp_path):
    def gh(args):
        raise G["GhError"]("gh run list a échoué")

    argv = ["--tag", "v1.0.0", "--sha", "c" * 40, "--root", str(tmp_path), "--only", "V8"]
    assert G["main"](argv, gh=gh, now=NOW) == 1


def test_accepted_breaking_ignores_comments_and_blank_lines(tmp_path):
    touch(tmp_path, "core/api-breaking-accepted.txt", text="# a\n\n  \nX\n")
    assert G["accepted_breaking"](tmp_path) == ["X"]
    assert G["accepted_breaking"](tmp_path / "absent") == []


def test_v3_runs_check_versions_with_the_tag(tmp_path):
    touch(
        tmp_path,
        "scripts/check_versions.py",
        text="import sys\nprint(sys.argv[1])\nsys.exit(int(sys.argv[1] != 'v1.0.0'))\n",
    )
    assert G["gate_v3"](ctx_for(tmp_path)).status == "vert"
    assert G["gate_v3"](ctx_for(tmp_path, tag="v1.0.1")).status == "rouge"


def test_v6_and_v8(tmp_path):
    touch(tmp_path, *G["V6_FILES"])
    assert G["gate_v6"](ctx_for(tmp_path, ci=GREEN_CI)).status == "vert"
    assert G["gate_v8"](ctx_for(tmp_path, ci=GREEN_CI)).status == "vert"
    no_ogc = G["CiRun"](1, "success", {"core-tests (1, 4)": "success"})
    assert G["gate_v8"](ctx_for(tmp_path, ci=no_ogc)).status == "rouge"


def test_v12_needs_files_support_statement_and_green_workflows(tmp_path):
    touch(tmp_path, *G["V12_FILES"])
    touch(tmp_path, "SECURITY.md", text="There is no support commitment and no backporting.")
    touch(tmp_path, "SUPPORT.md", text="GeoStudio : pas d'engagement de support.")
    gh = fake_gh(runs={"docs.yml": [run_at(3)], "contributor-cold-start.yml": [run_at(3)]})
    assert G["gate_v12"](ctx_for(tmp_path, gh=gh)).status == "vert"
    touch(tmp_path, "SECURITY.md", text="Best effort support.")
    assert G["gate_v12"](ctx_for(tmp_path, gh=gh)).status == "rouge"
    touch(tmp_path, "SECURITY.md", text="There is no support commitment and no backporting.")
    touch(tmp_path, "SUPPORT.md", text="Support best effort.")
    assert G["gate_v12"](ctx_for(tmp_path, gh=gh)).status == "rouge"
    touch(tmp_path, "SUPPORT.md", text="GeoStudio : pas d'engagement de support.")
    for broken in ("docs.yml", "contributor-cold-start.yml"):
        runs = {"docs.yml": [run_at(3)], "contributor-cold-start.yml": [run_at(3)]}
        runs[broken] = [run_at(3, "failure")]
        assert G["gate_v12"](ctx_for(tmp_path, gh=fake_gh(runs=runs))).status == "rouge"


def test_registry_contains_static_gates():
    assert {"V1", "V2", "V3", "V6", "V8", "V12"} <= set(G["GATES"])


def _main(only, tmp_path):
    ctx_args = ["--tag", "v1.0.0", "--sha", "c" * 40, "--root", str(tmp_path), "--only", only]
    return G["main"](
        ctx_args, gh=fake_gh(), now=NOW, gates={"V1": lambda c: G["Gate"]("V1", "vert")}
    )


def test_only_rejects_unknown_gate_ids(tmp_path):
    for bad in ("V99", "v5", "V1,V99"):
        try:
            _main(bad, tmp_path)
        except SystemExit as exc:
            assert exc.code != 0
        else:
            raise AssertionError(f"--only {bad} aurait dû échouer")


def test_no_gate_evaluated_is_not_go(tmp_path):
    assert (
        G["main"](
            ["--tag", "v1", "--sha", "c" * 40, "--root", str(tmp_path)],
            gh=fake_gh(),
            now=NOW,
            gates={},
        )
        != 0
    )
    assert _main("V1", tmp_path) == 0


def test_a_gh_failure_turns_only_that_gate_red(tmp_path):
    base = fake_gh(runs={"docs.yml": [run_at(1)]})

    def gh(args):
        if "contributor-cold-start.yml" in args:
            raise G["GhError"]("gh run list a échoué : HTTP 404")
        return base(args)

    ok = G["Gate"]("V1", "vert", [])
    gates = {"V1": lambda ctx: ok, "V12": G["gate_v12"]}
    results = G["run_gates"](ctx_for(tmp_path, gh=gh), gates, {"V1", "V12"})
    assert [g.id for g in results] == ["V1", "V12"]
    assert results[0].status == "vert"
    assert results[1].status == "rouge" and "HTTP 404" in results[1].evidence[0]


def test_v4_latest_cold_install_within_eight_days(tmp_path):
    gh = fake_gh(runs={"cold-install.yml": [run_at(3)]})
    assert G["gate_v4"](ctx_for(tmp_path, gh=gh)).status == "vert"
    gh = fake_gh(runs={"cold-install.yml": [run_at(12)]})
    assert G["gate_v4"](ctx_for(tmp_path, gh=gh)).status == "rouge"


def test_v5_drill_waits_until_four_weeks_then_green(tmp_path):
    up = [run_at(2)]
    short = fake_gh(runs={"restore-drill.yml": [run_at(d) for d in (1, 8)], "upgrade-test.yml": up})
    assert G["gate_v5"](ctx_for(tmp_path, gh=short)).status == "attente"
    drill = [run_at(d) for d in (1, 8, 15, 22)]
    full = fake_gh(runs={"restore-drill.yml": drill, "upgrade-test.yml": up})
    assert G["gate_v5"](ctx_for(tmp_path, gh=full)).status == "vert"
    broken = fake_gh(runs={"restore-drill.yml": drill, "upgrade-test.yml": [run_at(2, "failure")]})
    assert G["gate_v5"](ctx_for(tmp_path, gh=broken)).status == "rouge"


def _scale(root, **over):
    result = {
        "rows": 1_000_000,
        "polygons": 1000,
        "outcome": "ok",
        "duration_s": 640.0,
        "child_peak_rss_mb": 1500,
        "written": 1_000_000,
        "memory_limit": "1GB",
        "run_memory_mb": 2048,
    }
    result.update(over)
    doc = {"measured_at": "2027-02-20", "sha": "d" * 40, "result": result}
    touch(root, G["PIPELINE_SCALE"], text=json.dumps(doc))


def test_pipeline_scale_evidence(tmp_path):
    assert G["pipeline_scale_gate"](tmp_path, NOW).status == "proprietaire"
    _scale(tmp_path)
    assert G["pipeline_scale_gate"](tmp_path, NOW).status == "vert"
    for over in ({"duration_s": 901.0}, {"rows": 100_000}, {"outcome": "failed"}):
        _scale(tmp_path, **over)
        assert G["pipeline_scale_gate"](tmp_path, NOW).status == "rouge"
    _scale(tmp_path)
    late = NOW + dt.timedelta(days=60)
    assert G["pipeline_scale_gate"](tmp_path, late).status == "rouge"
    touch(tmp_path, G["PIPELINE_SCALE"], text="{pas du json")
    assert G["pipeline_scale_gate"](tmp_path, NOW).status == "rouge"


def test_nightly_must_list_lcp_and_inp(tmp_path):
    touch(tmp_path, G["NIGHTLY_LIST"], text="# x\ne2e/journeys/t03/lcp-routes.spec.ts\n")
    assert G["nightly_specs_gate"](tmp_path).status == "rouge"
    touch(tmp_path, G["NIGHTLY_LIST"], text="\n".join(G["V9_NIGHTLY_SPECS"]) + "\n")
    # Q15 : sans référence committée, la régression > 10 % n'est pas armée.
    assert G["nightly_specs_gate"](tmp_path).status == "proprietaire"
    touch(tmp_path, G["PERF_BASELINE"], text='{"metrics": {"lcp:/": 900}}\n')
    assert G["nightly_specs_gate"](tmp_path).status == "vert"


def test_v9_combines_bench_nightly_and_scale(tmp_path):
    touch(tmp_path, G["NIGHTLY_LIST"], text="\n".join(G["V9_NIGHTLY_SPECS"]) + "\n")
    touch(tmp_path, G["PERF_BASELINE"], text='{"metrics": {"lcp:/": 900}}\n')
    _scale(tmp_path)
    runs = {"tiles-bench.yml": [run_at(4)], "nightly-journeys.yml": [run_at(0.5)]}
    assert G["gate_v9"](ctx_for(tmp_path, gh=fake_gh(runs=runs))).status == "vert"
    runs["tiles-bench.yml"] = [run_at(4, "failure")]
    assert G["gate_v9"](ctx_for(tmp_path, gh=fake_gh(runs=runs))).status == "rouge"


def test_e2e_hygiene_counts_bug_calls_and_retries(tmp_path):
    touch(tmp_path, "shell/playwright.config.ts", text="export default {\n  retries: 0,\n};\n")
    touch(tmp_path, "shell/playwright.journeys.config.ts", text="  retries: 0,\n")
    touch(tmp_path, "shell/e2e/journeys/_fixtures/verify.ts", text="export const bug = test;\n")
    touch(tmp_path, "shell/e2e/journeys/j01/a.spec.ts", text="test('ok', async () => {});\n")
    assert G["e2e_hygiene_gate"](tmp_path).status == "vert"
    touch(
        tmp_path,
        "shell/e2e/journeys/j01/b.spec.ts",
        text="  bug(\n    'j01-001', async () => {});\n",
    )
    gate = G["e2e_hygiene_gate"](tmp_path)
    assert gate.status == "rouge" and any("j01/b.spec.ts" in e for e in gate.evidence)
    touch(tmp_path, "shell/e2e/journeys/j01/b.spec.ts", text="test('ok', async () => {});\n")
    touch(tmp_path, "shell/playwright.config.ts", text="export default { retries: CI ? 2 : 0 };\n")
    assert G["e2e_hygiene_gate"](tmp_path).status == "rouge"


def test_e2e_hygiene_reads_the_nightly_journeys_config(tmp_path):
    # La nocturne V10 tourne avec playwright.journeys.config.ts (scripts/ci/nightly-journeys.sh).
    touch(tmp_path, "shell/playwright.config.ts", text="retries: 0,\n")
    touch(tmp_path, "shell/playwright.journeys.config.ts", text="retries: 0,\n")
    assert G["e2e_hygiene_gate"](tmp_path).status == "vert"
    touch(tmp_path, "shell/playwright.journeys.config.ts", text="retries: 2,\n")
    gate = G["e2e_hygiene_gate"](tmp_path)
    assert (
        gate.status == "rouge" and "playwright.journeys.config.ts retries: 0 non" in gate.evidence
    )


def test_v10_needs_seven_scheduled_nights(tmp_path):
    touch(
        tmp_path,
        "shell/playwright.config.ts",
        "shell/playwright.journeys.config.ts",
        text="retries: 0,\n",
    )
    nights = [run_at(0.5 + d) for d in range(7)]
    full = fake_gh(runs={"nightly-journeys.yml": nights})
    assert G["gate_v10"](ctx_for(tmp_path, gh=full)).status == "vert"
    short = fake_gh(runs={"nightly-journeys.yml": nights[:4]})
    assert G["gate_v10"](ctx_for(tmp_path, gh=short)).status == "attente"


def test_v10_missed_night_breaks_the_series(tmp_path):
    touch(
        tmp_path,
        "shell/playwright.config.ts",
        "shell/playwright.journeys.config.ts",
        text="retries: 0,\n",
    )
    nights = [run_at(0.5 + d) for d in range(4)] + [run_at(6.5 + d) for d in range(4)]
    gate = G["gate_v10"](ctx_for(tmp_path, gh=fake_gh(runs={"nightly-journeys.yml": nights})))
    assert gate.status == "attente"


def test_alerts_gate_counts_open_alerts_and_reports_permission_errors():
    green = fake_gh(api={"code-scanning": [], "dependabot": [], "secret-scanning": []})
    assert G["alerts_gate"](green).status == "vert"
    one = fake_gh(api={"code-scanning": [{"number": 28}], "dependabot": [], "secret-scanning": []})
    assert G["alerts_gate"](one).status == "rouge"
    denied = fake_gh(
        api={
            "code-scanning": [],
            "dependabot": G["GhError"]("gh api repos/x/dependabot/alerts a échoué : HTTP 403"),
            "secret-scanning": [],
        }
    )
    gate = G["alerts_gate"](denied)
    assert gate.status == "rouge" and any("dependabot" in e and "403" in e for e in gate.evidence)


def test_v7_combines_alerts_history_scan_dast_and_documents(tmp_path):
    touch(tmp_path, *G["V7_FILES"])
    gh = fake_gh(
        runs={"gitleaks.yml": [run_at(1)]},
        api={"code-scanning": [], "dependabot": [], "secret-scanning": []},
    )
    assert G["gate_v7"](ctx_for(tmp_path, ci=GREEN_CI, gh=gh)).status == "vert"
    assert G["gate_v7"](ctx_for(tmp_path, ci=G["CiRun"](1, "success", {}), gh=gh)).status == "rouge"


def _copy_scenarios(root):
    touch(
        root,
        "docs/revue/personas-1.0/scenarios.json",
        text=(REPO / "docs/revue/personas-1.0/scenarios.json").read_text(encoding="utf-8"),
    )
    return P["load"](root / "docs/revue/personas-1.0/scenarios.json")


def _results(root, scenarios, note, role="proprietaire"):
    res = P["template"](scenarios, role)
    res.update(evaluateur="Tanguy", date="2027-02-27", version="v0.6.0")
    for persona in res["personas"].values():
        for step in persona["steps"].values():
            step["note"] = note
    touch(root, G["PERSONAS_RESULTS"], text=json.dumps(res))


def test_personas_gate_states(tmp_path):
    scenarios = _copy_scenarios(tmp_path)
    assert G["personas_gate"](tmp_path).status == "proprietaire"
    unscored = P["template"](scenarios, "proprietaire")
    unscored.update(evaluateur="Tanguy", date="2027-02-27", version="v0.6.0")
    touch(tmp_path, G["PERSONAS_RESULTS"], text=json.dumps(unscored))
    assert G["personas_gate"](tmp_path).status == "proprietaire"
    _results(tmp_path, scenarios, 9, role="agent")
    assert G["personas_gate"](tmp_path).status == "rouge"
    _results(tmp_path, scenarios, 6)
    assert G["personas_gate"](tmp_path).status == "rouge"
    _results(tmp_path, scenarios, 8)
    gate = G["personas_gate"](tmp_path)
    assert gate.status == "vert" and any("decideur" in e for e in gate.evidence)


def test_personas_gate_malformed_files_are_rouge(tmp_path):
    scenarios = _copy_scenarios(tmp_path)
    for garbage in ("{pas du json", "[1, 2]", "null"):
        touch(tmp_path, G["PERSONAS_RESULTS"], text=garbage)
        gate = G["personas_gate"](tmp_path)
        assert gate.status == "rouge" and gate.evidence, garbage
    _results(tmp_path, scenarios, 8)
    touch(tmp_path, "docs/revue/personas-1.0/scenarios.json", text="{cassé")
    assert G["personas_gate"](tmp_path).status == "rouge"
    gates = G["run_gates"](
        ctx_for(tmp_path),
        {
            "V11": lambda c: G["personas_gate"](c.root),
            "V12": lambda c: G["Gate"]("V12", "vert", []),
        },
        only={"V11", "V12"},
    )
    assert [(g.id, g.status) for g in gates] == [("V11", "rouge"), ("V12", "vert")]


def test_v11_combines_specs_ci_and_personas(tmp_path):
    scenarios = _copy_scenarios(tmp_path)
    touch(tmp_path, *G["V11_FILES"])
    _results(tmp_path, scenarios, 8)
    assert G["gate_v11"](ctx_for(tmp_path, ci=GREEN_CI)).status == "vert"


def test_every_gate_is_wired():
    assert set(G["GATES"]) == set(G["GATE_IDS"])


PERSONA_IDS = (
    "decideur",
    "analyste-sig",
    "data-engineer",
    "admin-systeme",
    "dev-tiers",
    "auditeur-securite",
)


def _persona_files(root, *, unlisted=(), missing=()):
    personas = {
        p: {"promise": f"promesse {p}", "journeys": [f"e2e/journeys/{p}/a.spec.ts"]}
        for p in PERSONA_IDS
    }
    touch(root, G["PERSONAS_JSON"], text=json.dumps(personas))
    nightly = [f"e2e/journeys/{p}/a.spec.ts" for p in PERSONA_IDS if p not in unlisted]
    touch(root, G["NIGHTLY_LIST"], text="# commentaire\n" + "\n".join(nightly) + "\n")
    touch(root, *(f"shell/e2e/journeys/{p}/a.spec.ts" for p in PERSONA_IDS if p not in missing))


def test_persona_journeys_gate_mirrors_check_persona_gates(tmp_path):
    _persona_files(tmp_path)
    assert G["persona_journeys_gate"](tmp_path).status == "vert"
    _persona_files(tmp_path, unlisted=("dev-tiers",))
    gate = G["persona_journeys_gate"](tmp_path)
    assert gate.status == "rouge" and any("dev-tiers" in e for e in gate.evidence)
    _persona_files(tmp_path / "m", missing=("auditeur-securite",))
    gate = G["persona_journeys_gate"](tmp_path / "m")
    assert gate.status == "rouge" and any("introuvable" in e for e in gate.evidence)
    touch(tmp_path, G["PERSONAS_JSON"], text=json.dumps({"decideur": {"promise": "x"}}))
    assert G["persona_journeys_gate"](tmp_path).status == "rouge"
    touch(tmp_path, G["PERSONAS_JSON"], text="{cassé")
    assert G["persona_journeys_gate"](tmp_path).status == "rouge"


def test_persona_journeys_gate_accepts_the_real_repository():
    gate = G["persona_journeys_gate"](REPO)
    assert gate.status == "vert", gate.evidence


def test_v13_combines_persona_journeys_nights_and_ratings(tmp_path):
    _persona_files(tmp_path)
    scenarios = _copy_scenarios(tmp_path)
    _results(tmp_path, scenarios, 8)
    nights = [run_at(0.5 + d) for d in range(7)]
    ctx = ctx_for(tmp_path, gh=fake_gh(runs={"nightly-journeys.yml": nights}))
    gate = G["gate_v13"](ctx)
    assert gate.id == "V13" and gate.status == "vert", gate.evidence
    short = ctx_for(tmp_path, gh=fake_gh(runs={"nightly-journeys.yml": nights[:3]}))
    assert G["gate_v13"](short).status == "attente"
    _results(tmp_path, scenarios, 6)
    assert G["gate_v13"](ctx).status == "rouge"


def test_gh_cli_missing_binary_is_a_gh_error_not_a_crash(monkeypatch, tmp_path):
    """REV-596 : sans `gh` dans le PATH, la porte devient rouge (GhError), sans crash."""
    monkeypatch.setenv("PATH", str(tmp_path))
    try:
        G["gh_cli"](["run", "list", "--json"])
    except G["GhError"] as exc:
        assert "impossible" in str(exc)
    else:
        raise AssertionError("GhError attendu")
