# SPDX-License-Identifier: Apache-2.0
"""Tableau de bord 1.0 (T0.3) : portes G1-G10 en ✓ ou ✗ selon la preuve, ? si illisible."""

import datetime as dt
import json
import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
S = runpy.run_path(str(REPO / "scripts/release/one_dot_zero_status.py"))
NOW = dt.datetime(2027, 3, 1, 5, 0, tzinfo=dt.UTC)
GhError = S["GhError"]


def run(days_ago=0, conclusion="success", branch="main", rid=1):
    when = NOW - dt.timedelta(days=days_ago, hours=2)
    return {
        "conclusion": conclusion,
        "createdAt": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "databaseId": rid + days_ago,
        "event": "push",
        "headBranch": branch,
        "headSha": "abc",
        "status": "completed",
    }


class World:
    """gh simulé : tout vert par défaut ; chaque test dégrade une preuve."""

    def __init__(self):
        self.runs: dict[str, list[dict]] = {
            wf: [run()]
            for wf in (
                "release cold-install upgrade-test restore-drill agentic-bench chaos "
                "contributor-cold-start e2e-flaky tiles-bench ci"
            ).split()
        }
        self.runs["nightly-journeys"] = [run(d) for d in range(6)]
        self.jobs = {n: "success" for n in ("verify-published", "github-release", "pitr")}
        self.release = [{"tagName": "v1.0.0"}]
        self.alerts: list = []
        self.pvr = {"enabled": True}
        main = json.loads((REPO / ".github/branch-protection/main.json").read_text())
        self.protection = {
            "required_status_checks": main["required_status_checks"],
            "enforce_admins": {"enabled": True},
        }
        self.error: str | None = None

    def __call__(self, args):
        if self.error and self.error in " ".join(args):
            raise GhError("boom")
        if args[0] == "release":
            return self.release
        if args[0] == "run" and args[1] == "view":
            return {"jobs": [{"name": n, "conclusion": c} for n, c in self.jobs.items()]}
        if args[0] == "run":
            name = args[args.index("--workflow") + 1].removesuffix(".yml")
            runs = self.runs.get(name, [])
            if name in ("ci", "release"):  # mêmes runs quelle que soit la branche demandée
                return runs
            branch = args[args.index("--branch") + 1]
            return [r for r in runs if r["headBranch"] == branch]
        url = args[1]
        if "code-scanning" in url:
            return self.alerts
        if "private-vulnerability" in url:
            return self.pvr
        return self.protection


def tree(tmp_path, **drop):
    """Copie minimale des fichiers que les portes lisent ; `drop` retire un chemin."""
    files = {
        "docs/superpowers/guide-de-travail.md": "rien d'instable",
        "shell/e2e/journeys/t03/perf-baseline.json": (
            REPO / "shell/e2e/journeys/t03/perf-baseline.json"
        ).read_text(),
        "shell/.bundle-size-threshold": "640",
        "shell/dist/.vite/manifest.json": json.dumps(
            {"src/main.tsx": {"isEntry": True, "file": "assets/m.js"}}
        ),
        "shell/dist/assets/m.js": "x" * 1024,
        ".github/branch-protection/main.json": (
            REPO / ".github/branch-protection/main.json"
        ).read_text(),
        "docs/revue/2026-09-04-backlog.md": "### REV-001 t\n- **État :** partiel\nreliquat daté\n",
        "docs/conformite/declaration-accessibilite.md": "d",
        "docs/conformite/audit-rgaa.md": "a",
        **{p: "" for p in S["G10_FILES"]},
    }
    for name in drop:
        files.pop(name.replace("__", "/"), None)
    for rel, text in files.items():
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return tmp_path


def backlog_cmd(ouvert=0):
    def cmd(args):
        if "lists" in args:
            return "partiel: REV-001\n"
        return f"ouvert\t{ouvert}\npartiel\t1\ntotal\t1\n"

    return cmd


def status(gate, world, tmp_path, cmd=None, **drop):
    ctx = S["Ctx"](tree(tmp_path, **drop), world, NOW, cmd or backlog_cmd())
    return S["evaluate"](ctx, [gate])[0]["status"]


def test_everything_green_is_all_ticks(tmp_path):
    ctx = S["Ctx"](tree(tmp_path), World(), NOW, backlog_cmd())
    results = S["evaluate"](ctx, list(S["GATE_IDS"]))
    assert [r["status"] for r in results] == ["✓"] * 10


def test_g1_needs_a_release_with_green_verify_published(tmp_path):
    w = World()
    assert status("G1", w, tmp_path) == "✓"
    w.jobs["verify-published"] = "failure"
    assert status("G1", w, tmp_path) == "✗"
    w = World()
    w.release = []
    assert status("G1", w, tmp_path) == "✗"


def test_g2_both_install_workflows_must_be_green(tmp_path):
    w = World()
    w.runs["upgrade-test"] = [run(conclusion="failure")]
    assert status("G2", w, tmp_path) == "✗"


def test_a_green_run_of_another_branch_or_too_old_proves_nothing(tmp_path):
    """#355 : « même jour, même commit », pas un vert assemblé."""
    for gate, workflow in (("G2", "cold-install"), ("G3", "restore-drill"), ("G5", "chaos")):
        w = World()
        w.runs[workflow] = [run(0, branch="dev"), run(1, "failure")]
        assert status(gate, w, tmp_path) == "✗", gate
        w.runs[workflow] = [run(0, branch="dev")]
        assert status(gate, w, tmp_path) == "✗", gate
        w.runs[workflow] = [run(9)]
        assert status(gate, w, tmp_path) == "✗", gate
        w.runs[workflow] = [run(7)]
        assert status(gate, w, tmp_path) == "✓", gate


def test_g5_a_streak_that_stopped_is_not_a_streak(tmp_path):
    w = World()
    w.runs["nightly-journeys"] = [run(d) for d in range(3, 9)]
    assert status("G5", w, tmp_path) == "✗"


def test_g6_an_empty_or_unmeasured_baseline_fails(tmp_path):
    root = tree(tmp_path)
    base = root / "shell/e2e/journeys/t03/perf-baseline.json"
    good = json.loads(base.read_text())
    for bad in (
        "{}",
        "[]",
        "pas du json",
        json.dumps({**good, "metrics": {"lcp:/": 1}}),
        json.dumps({**good, "metrics": dict.fromkeys(good["metrics"], 0)}),
    ):
        base.write_text(bad)
        ctx = S["Ctx"](root, World(), NOW, backlog_cmd())
        assert S["evaluate"](ctx, ["G6"])[0]["status"] == "✗", bad


def test_g3_requires_the_pitr_job(tmp_path):
    w = World()
    del w.jobs["pitr"]
    assert status("G3", w, tmp_path) == "✗"
    assert status("G3", World(), tmp_path) == "✓"


def test_g4_known_flake_or_red_main_or_no_run(tmp_path):
    w = World()
    w.runs["ci"] = [run(0), run(8, "failure")]  # le rouge a plus de 7 jours : ignoré
    assert status("G4", w, tmp_path) == "✓"
    w.runs["ci"] = [run(0), run(3, "failure")]
    assert status("G4", w, tmp_path) == "✗"
    guide = tree(tmp_path) / "docs/superpowers/guide-de-travail.md"
    guide.write_text("# INTERMITTENT encore documenté", encoding="utf-8")
    ctx = S["Ctx"](tmp_path, World(), NOW)
    assert S["evaluate"](ctx, ["G4"])[0]["status"] == "✗"
    w.runs["ci"] = []
    assert S["evaluate"](S["Ctx"](tmp_path, w, NOW), ["G4"])[0]["status"] == "?"


def test_g5_a_never_run_workflow_or_short_streak_fails(tmp_path):
    w = World()
    w.runs["chaos"] = []
    assert status("G5", w, tmp_path) == "✗"
    w = World()
    w.runs["nightly-journeys"] = [run(d) for d in range(4)]
    assert status("G5", w, tmp_path) == "✗"


def test_g6_baseline_and_bundle_margin(tmp_path):
    assert status("G6", World(), tmp_path) == "✓"
    (tmp_path / "shell/e2e/journeys/t03/perf-baseline.json").unlink()
    assert S["evaluate"](S["Ctx"](tmp_path, World(), NOW), ["G6"])[0]["status"] == "✗"
    tree(tmp_path)
    (tmp_path / "shell/.bundle-size-threshold").write_text("20")  # marge < 32 Ko
    assert S["evaluate"](S["Ctx"](tmp_path, World(), NOW), ["G6"])[0]["status"] == "✗"
    (tmp_path / "shell/dist/.vite/manifest.json").unlink()
    assert S["evaluate"](S["Ctx"](tmp_path, World(), NOW), ["G6"])[0]["status"] == "?"


def test_g7_alerts_pvr_and_protection(tmp_path):
    for attr, bad in (
        ("alerts", [{"number": 1}]),
        ("pvr", {"enabled": False}),
        ("protection", {"required_status_checks": {"contexts": []}}),
    ):
        w = World()
        setattr(w, attr, bad)
        assert status("G7", w, tmp_path) == "✗", attr
    w = World()
    w.protection["enforce_admins"] = {"enabled": False}
    assert status("G7", w, tmp_path) == "✗"


def test_g8_open_entries_and_partial_without_remainder(tmp_path):
    assert status("G8", World(), tmp_path) == "✓"
    ctx = S["Ctx"](tree(tmp_path), World(), NOW, backlog_cmd(ouvert=2))
    assert S["evaluate"](ctx, ["G8"])[0]["status"] == "✗"
    (tmp_path / "docs/revue/2026-09-04-backlog.md").write_text(
        "### REV-001 t\n- **État :** partiel\n"
    )
    ctx = S["Ctx"](tmp_path, World(), NOW, backlog_cmd())
    assert S["evaluate"](ctx, ["G8"])[0]["status"] == "✗"


def test_g9_declaration_and_audit_files(tmp_path):
    assert status("G9", World(), tmp_path) == "✓"
    (tmp_path / "docs/conformite/audit-rgaa.md").unlink()
    assert S["evaluate"](S["Ctx"](tmp_path, World(), NOW), ["G9"])[0]["status"] == "✗"


def test_g7_only_counts_codeql_alerts(tmp_path):
    w = World()
    w.alerts = [{"number": 1, "tool": {"name": "Scorecard"}}]
    assert status("G7", w, tmp_path) == "✓"
    w.alerts.append({"number": 2, "tool": {"name": "CodeQL"}})
    assert status("G7", w, tmp_path) == "✗"


def test_g10_missing_guard_fails(tmp_path):
    tree(tmp_path)
    (tmp_path / "core/tests/test_feature_inventory.py").unlink()
    assert S["evaluate"](S["Ctx"](tmp_path, World(), NOW), ["G10"])[0]["status"] == "✗"


def test_unreadable_proof_is_question_mark_never_tick(tmp_path):
    w = World()
    w.error = "code-scanning"
    assert status("G7", w, tmp_path) == "?"
    w = World()
    w.error = "release"
    assert status("G1", w, tmp_path) == "?"


def test_main_exit_code_and_json(tmp_path, capsys):
    root = tree(tmp_path)
    ok = S["main"](["--json"], gh=World(), now=NOW, root=root, cmd=backlog_cmd())
    out = json.loads(capsys.readouterr().out)
    assert ok == 0 and [r["id"] for r in out] == list(S["GATE_IDS"])
    w = World()
    w.alerts = [{"number": 1}]
    assert S["main"]([], gh=w, now=NOW, root=root, cmd=backlog_cmd()) == 1
    assert "✗ G7" in capsys.readouterr().out
