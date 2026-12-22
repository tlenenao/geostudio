# SPDX-License-Identifier: Apache-2.0
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gsllm.cli import main
from gsllm.findings import Evidence, Finding, fingerprint
from gsllm.publish import verdict_to_record
from gsllm.panel import Verdict
from gsllm.runtime import Repo, merge_findings
from gsllm.state import load_state, save_state
from tests.fake_provider import FakeProvider, Response

SECRET = "sk-TOPSECRET-0123456789abcdef"
NOW = 10 * 86400 + 6 * 3600
CHAT_OK = {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}


def manifest(d: Path, pid, base_url="http://127.0.0.1:9", *, family=None, enabled=True, data_use="none",
             gates=(), models=None, extra=""):
    models = models if models is not None else [f"{pid}/m"]
    gates_toml = "[" + ", ".join(f'"{g}"' for g in gates) + "]"
    body = (f'id = "{pid}"\nenabled = {str(enabled).lower()}\nprotocol = "openai-chat"\nbase_url = "{base_url}"\n'
            f'key_env = "{pid.upper()}_KEY"\ndata_use = "{data_use}"\nrequires_env_true = {gates_toml}\n{extra}\n')
    for mid in models:
        body += (f'[[models]]\nid = "{mid}"\nfamily = "{family or pid}"\ncontext = 32000\nmax_output = 2048\n'
                 'limits = { rpd = 100, tpd = 200000 }\n')
    (d / f"{pid}.toml").write_text(body)


def tree(d: Path) -> dict:
    return {str(p.relative_to(d)): (p.read_bytes() if p.is_file() else None) for p in sorted(d.rglob("*"))}


class FakeRunner:
    """subprocess.run stand-in: answers by argv prefix, records every call."""

    def __init__(self, answers=None):
        self.answers, self.calls = answers or {}, []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        for prefix, (code, out) in self.answers.items():
            if tuple(argv[:len(prefix)]) == prefix:
                return subprocess.CompletedProcess(argv, code, out.encode() if isinstance(out, str) else out, b"")
        return subprocess.CompletedProcess(argv, 0, b"", b"")


class CliCase(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.prov, self.state = self.root / "providers", self.root / "state"
        self.prov.mkdir()
        self.state.mkdir()

    def make_repo(self):
        repo = self.root / "repo"
        (repo / "core").mkdir(parents=True)
        (repo / "core" / "a.py").write_text("value = compute(1, 2)\n")
        git(repo, "init", "-q")
        git(repo, "add", "core")
        git(repo, "commit", "-q", "-m", "init")
        return repo

    def run_cli(self, *argv, env=None, runner=None):
        out, err = io.StringIO(), io.StringIO()
        base = ["--providers", str(self.prov), "--state", str(self.state)]
        code = main(base + list(argv), env=env if env is not None else {}, runner=runner or FakeRunner(),
                    stdout=out, stderr=err, clock=lambda: NOW)
        return code, out.getvalue(), err.getvalue()

    def fake(self, script=()):
        fp = FakeProvider(list(script))
        self.addCleanup(fp.close)
        return fp


class StatusTests(CliCase):
    def setUp(self):
        super().setUp()
        manifest(self.prov, "disabled", enabled=False)
        manifest(self.prov, "nokey")
        manifest(self.prov, "consent", data_use="may_train")
        manifest(self.prov, "gate", gates=["GATE_OK"])
        manifest(self.prov, "blocked")
        manifest(self.prov, "spent")
        manifest(self.prov, "ready")
        self.env = {f"{p.upper()}_KEY": SECRET for p in ("disabled", "consent", "gate", "blocked", "spent", "ready")}
        self.env.update({"GATE_OK": SECRET, "GSLLM_DATA_USE_ACCEPTED": "", "UNRELATED": SECRET})
        day = (NOW // 86400) * 86400
        save_state(self.state, {
            "ledger.json": {"usage": {"spent/spent/m": {"rpd": {"start": day, "used": 100}}}, "obs": {},
                            "blocks": {"blocked/blocked/m": {"until": NOW + 600, "reason": "rate_limit"}}},
            "perf.json": {"ready/ready/m": {"ok": 3, "fail": 1, "accepted": 1, "rejected": 1}},
            "queue.json": {"jobs": [], "dropped": []}})

    def test_status_explains_every_unroutable_provider_without_any_env_value(self):
        code, out, err = self.run_cli("status", env=self.env)
        self.assertEqual(code, 0, err)
        for needle in ("désactivé", "clé absente (NOKEY_KEY)", "GSLLM_DATA_USE_ACCEPTED", "GATE_OK != true",
                       "bloqué (rate_limit)", "budget épuisé", "prêt", "100/100", "50%"):
            self.assertIn(needle, out)
        self.assertNotIn(SECRET, out + err)

    def test_status_json_never_contains_an_env_value(self):
        code, out, err = self.run_cli("status", "--json", env=self.env)
        self.assertEqual(code, 0, err)
        doc = json.loads(out)
        self.assertIn("routes", doc)
        self.assertNotIn(SECRET, out + err)

    def test_no_command_writes_an_env_value_anywhere(self):
        for argv in (["status"], ["providers", "check"], ["findings", "list"], ["pause"], ["resume"]):
            code, out, err = self.run_cli(*argv, env=self.env)
            self.assertNotIn(SECRET, out + err, argv)
        for p in self.state.iterdir():
            self.assertNotIn(SECRET, p.read_text())


class ProvidersTests(CliCase):
    def test_check_without_live_makes_no_request(self):
        fp = self.fake()
        manifest(self.prov, "a", fp.base_url)
        code, out, err = self.run_cli("providers", "check", env={"A_KEY": SECRET})
        self.assertEqual(code, 0, err)
        self.assertEqual(fp.requests, [])
        self.assertIn("a", out)

    def test_invalid_manifest_is_exit_2(self):
        (self.prov / "bad.toml").write_text('id = "bad"\n')
        code, _, err = self.run_cli("providers", "check")
        self.assertEqual(code, 2)
        self.assertIn("bad.toml", err)

    def test_live_makes_one_call_per_routable_route_and_records_quota(self):
        hdr = {"x-ratelimit-remaining-requests": "42", "x-ratelimit-reset-requests": "60"}
        fp = self.fake([Response(200, CHAT_OK, hdr), Response(200, CHAT_OK, hdr)])
        manifest(self.prov, "a", fp.base_url, models=["a/m1", "a/m2"])
        manifest(self.prov, "off", fp.base_url, enabled=False)
        code, out, err = self.run_cli("providers", "check", "--live", env={"A_KEY": SECRET, "OFF_KEY": SECRET})
        self.assertEqual(code, 0, err)
        self.assertEqual(len(fp.requests), 2)
        ledger = load_state(self.state)["ledger.json"]
        self.assertEqual(ledger["obs"]["a/a/m1"]["rpd"]["remaining"], 42)
        self.assertNotIn(SECRET, out + err)

    def test_live_without_consent_makes_no_call(self):
        fp = self.fake([Response(200, CHAT_OK)])
        manifest(self.prov, "a", fp.base_url, data_use="may_train")
        code, out, err = self.run_cli("providers", "check", "--live", env={"A_KEY": SECRET})
        self.assertEqual(code, 0, err)
        self.assertEqual(fp.requests, [])
        self.assertIn("consentement", out)

    def test_sync_proposes_without_writing_anything(self):
        catalog = {"data": [{"id": "x/new:free"}, {"id": "x/paid"}, {"id": "a/m"},
                            {"id": "x/zero", "pricing": {"prompt": "0", "completion": "0"}},
                            {"id": "x/cheap", "pricing": {"prompt": "0.1", "completion": "0"}}]}
        fp = self.fake([Response(200, catalog)])
        manifest(self.prov, "a", fp.base_url, models=["a/m", "a/gone"])
        save_state(self.state, {"perf.json": {}})
        before = tree(self.root)
        code, out, err = self.run_cli("providers", "sync", "a", env={"A_KEY": SECRET})
        self.assertEqual(code, 0, err)
        self.assertEqual(tree(self.root), before)
        self.assertEqual(fp.requests[0].path, "/models")
        new, gone = out.split("absents du catalogue")
        self.assertIn("x/new:free", new)
        self.assertIn("x/zero", new)
        self.assertNotIn("x/paid", out)
        self.assertNotIn("x/cheap", out)
        self.assertIn("a/gone", gone)
        self.assertNotIn(SECRET, out + err)

    def test_sync_unrecognised_catalog_says_so(self):
        fp = self.fake([Response(200, {"weird": 1})])
        manifest(self.prov, "a", fp.base_url)
        code, out, err = self.run_cli("providers", "sync", "a", env={"A_KEY": SECRET})
        self.assertEqual(code, 1)
        self.assertIn("non reconnu", out + err)

    def test_sync_unknown_provider_is_exit_2(self):
        self.assertEqual(self.run_cli("providers", "sync", "nope")[0], 2)


class QueueCommandTests(CliCase):
    def queue(self):
        return load_state(self.state).get("queue.json", {}).get("jobs", [])

    def test_enqueue_unknown_type_is_exit_2_and_writes_nothing(self):
        code, _, err = self.run_cli("enqueue", "rm_rf")
        self.assertEqual(code, 2)
        self.assertIn("inconnu", err)
        self.assertEqual(list(self.state.iterdir()), [])

    def test_enqueue_bad_param_is_exit_2(self):
        for params in (["--param", "module=../etc", "--param", "theme=security"], ["--param", "module"]):
            code, _, err = self.run_cli("enqueue", "audit_module", *params)
            self.assertEqual(code, 2, params)
        self.assertEqual(self.queue(), [])

    def test_enqueue_valid_job(self):
        code, out, err = self.run_cli("enqueue", "audit_module", "--param", "module=core",
                                      "--param", "theme=security", "--priority", "70")
        self.assertEqual(code, 0, err)
        (job,) = self.queue()
        self.assertEqual((job["type"], job["priority"], job["params"]), ("audit_module", 70, {"module": "core", "theme": "security"}))

    def test_challenge_range_is_priority_90_and_resolved_with_git(self):
        runner = FakeRunner()
        code, _, err = self.run_cli("challenge", "--range", "abc123..def456", runner=runner)
        self.assertEqual(code, 0, err)
        (job,) = self.queue()
        self.assertEqual((job["type"], job["priority"], job["params"]), ("challenge_change", 90, {"range": "abc123..def456"}))
        revparse = [a for a, _ in runner.calls if "rev-parse" in a and "--verify" in a]
        self.assertEqual(len(revparse), 2)
        self.assertTrue(all("--end-of-options" in a for a in revparse))

    def test_challenge_unresolvable_range_is_exit_2(self):
        runner = FakeRunner({("git", "-C"): (1, "")})
        self.assertEqual(self.run_cli("challenge", "--range", "dead..beef", runner=runner)[0], 2)
        self.assertEqual(self.queue(), [])

    def test_pause_resume_only_print_the_command(self):
        runner = FakeRunner()
        for cmd, value in (("pause", "false"), ("resume", "true")):
            code, out, _ = self.run_cli(cmd, runner=runner)
            self.assertEqual(code, 0)
            self.assertIn(f"gh variable set GSLLM_ENABLED --body {value}", out)
        self.assertEqual(runner.calls, [])


def finding(claim="claim", path="core/a.py"):
    return Finding("bug", "high", claim, (Evidence(path, 1, 1, "value = compute(1, 2)"),), "repro", 0.9)


class FindingsTests(CliCase):
    def setUp(self):
        super().setUp()
        self.f = finding()
        self.fp = fingerprint(self.f)
        rec = verdict_to_record(Verdict(self.f, self.fp, "confirmed", ("p/x", "c/y"), ("note\x1b[31m‮",)))
        self.store = {self.fp: {"status": "confirmed", "models": ["p/x", "c/y"], "notes": rec["notes"],
                                "first_seen": 1.0, "human": None, "reason": "", "finding": rec["finding"]},
                      "0" * 16: {"status": "refuted", "models": ["p/x"], "notes": [], "first_seen": 2.0,
                                 "human": None, "reason": "", "finding": rec["finding"]}}
        save_state(self.state, {"findings.json": self.store, "perf.json": {}})

    def test_reject_requires_reason(self):
        self.assertEqual(self.run_cli("findings", "reject", self.fp)[0], 2)

    def test_reject_updates_perf_of_every_model_and_records_the_human(self):
        code, _, err = self.run_cli("findings", "reject", self.fp, "--reason", "faux positif")
        self.assertEqual(code, 0, err)
        st = load_state(self.state)
        self.assertEqual(st["perf.json"]["p/x"]["rejected"], 1)
        self.assertEqual(st["perf.json"]["c/y"]["rejected"], 1)
        self.assertEqual((st["findings.json"][self.fp]["human"], st["findings.json"][self.fp]["reason"]),
                         ("rejected", "faux positif"))

    def test_accept_twice_is_refused(self):
        self.assertEqual(self.run_cli("findings", "accept", self.fp)[0], 0)
        self.assertEqual(self.run_cli("findings", "accept", self.fp)[0], 2)
        self.assertEqual(load_state(self.state)["perf.json"]["p/x"]["accepted"], 1)

    def test_unknown_fingerprint_is_exit_2(self):
        self.assertEqual(self.run_cli("findings", "accept", "f" * 16)[0], 2)
        self.assertEqual(self.run_cli("findings", "show", "../x")[0], 2)

    def test_list_filters_by_status(self):
        code, out, _ = self.run_cli("findings", "list", "--status", "refuted")
        self.assertEqual(code, 0)
        self.assertIn("0" * 16, out)
        self.assertNotIn(self.fp, out)
        doc = json.loads(self.run_cli("findings", "list", "--json")[1])
        self.assertEqual({d["fingerprint"] for d in doc}, {self.fp, "0" * 16})

    def test_show_strips_control_characters(self):
        code, out, _ = self.run_cli("findings", "show", self.fp)
        self.assertEqual(code, 0)
        self.assertIn("value = compute(1, 2)", out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("‮", out)


class MergeFindingsTests(unittest.TestCase):
    def test_merge_keeps_first_seen_and_human_decision(self):
        f = finding()
        fp = fingerprint(f)
        store = {fp: {"status": "confirmed", "models": ["a"], "notes": [], "first_seen": 1.0,
                      "human": "accepted", "reason": "ok"}, "bogus": "not a dict"}
        merge_findings(store, [Verdict(f, fp, "refuted", ("b",), ("n",))], now=50.0)
        e = store[fp]
        self.assertEqual((e["status"], e["models"], e["first_seen"], e["human"], e["reason"]),
                         ("refuted", ["b"], 1.0, "accepted", "ok"))
        self.assertEqual(e["finding"]["claim"], "claim")
        merge_findings(store, [Verdict(f, "1" * 16, "unverified", (), ())], now=60.0)
        self.assertEqual((store["1" * 16]["first_seen"], store["1" * 16]["human"]), (60.0, None))


def git(repo: Path, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                    *args], check=True, capture_output=True)


class RepoTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name)
        self.repo, self.outside = base / "repo", base / "outside.txt"
        self.repo.mkdir()
        self.outside.write_text("SECRET OUTSIDE")
        (self.repo / "core").mkdir()
        (self.repo / "core" / "a.py").write_text("value = compute(1, 2)\n")
        (self.repo / "untracked.env").write_text("TOKEN=x")
        os.symlink(self.outside, self.repo / "core" / "link.py")
        git(self.repo, "init", "-q")
        git(self.repo, "add", "core")
        git(self.repo, "commit", "-q", "-m", "init")

    def test_read_file_is_limited_to_tracked_regular_files(self):
        r = Repo(self.repo / "core")  # any dir of the checkout: paths are relative to the top level
        self.assertEqual(r.read_file("core/a.py"), "value = compute(1, 2)\n")
        for bad in ("untracked.env", "core/link.py", "../outside.txt", ".git/config", "/etc/passwd", "core/../core/a.py"):
            self.assertIsNone(r.read_file(bad), bad)
        self.assertEqual(r.module_files("core"), ["core/a.py", "core/link.py"])

    def test_parent_directory_symlink_is_refused(self):
        r = Repo(self.repo)
        tracked = r.tracked()
        shutil.rmtree(self.repo / "core")
        evil = self.outside.parent / "evil"
        evil.mkdir()
        (evil / "a.py").write_text("SECRET OUTSIDE")
        os.symlink(evil, self.repo / "core")
        self.assertIn("core/a.py", tracked)
        self.assertIsNone(r.read_file("core/a.py"))

    def test_git_diff_and_log_use_argv_and_end_of_options(self):
        runner = FakeRunner({("git", "-C"): (0, "out")})
        r = Repo(self.repo, run=runner, root=self.repo)
        self.assertEqual(r.git_diff("a..b"), "out")
        self.assertEqual(r.git_log("a..b"), "out")
        self.assertEqual(r.git_diff("--output=/tmp/x"), "")
        for argv, kw in runner.calls:
            self.assertIs(kw["shell"], False)
            self.assertIn("timeout", kw)
            self.assertIn("--end-of-options", argv)
            self.assertEqual(argv[-1], "--")


class CollectTests(CliCase):
    def test_collect_writes_capped_inputs_without_llm(self):
        issues = [{"number": 7, "title": "t" * 5000, "body": "b" * 100000, "labels": [{"name": "bug"}],
                   "author": {"login": "u"}, "createdAt": "2026-12-01T00:00:00Z",
                   "comments": [{"body": "c" * 50000, "author": {"login": "v"}}]}, "garbage"]
        runner = FakeRunner({("gh", "issue", "list"): (0, json.dumps(issues)), ("gh", "pr", "list"): (0, "[]")})
        out_dir = self.root / "in"
        code, out, err = self.run_cli("collect", "--out", str(out_dir), "--limit", "20", runner=runner,
                                      env={"GROQ_API_KEY": SECRET})
        self.assertEqual(code, 0, err)
        doc = json.loads((out_dir / "inputs.json").read_text())
        (issue,) = doc["issues"]
        self.assertEqual(issue["number"], 7)
        self.assertLessEqual(len(issue["body"]), 20100)
        self.assertLessEqual(len(issue["title"]), 600)
        self.assertEqual(issue["labels"], ["bug"])
        self.assertIsInstance(issue["comments"][0], str)
        self.assertEqual(doc["pulls"], [])
        self.assertTrue(all(a[0] == "gh" for a, _ in runner.calls))
        for a, kw in runner.calls:
            self.assertIn("--state", a)
            self.assertEqual(a[a.index("--limit") + 1], "20")
            self.assertIs(kw["shell"], False)
        self.assertNotIn(SECRET, out + err)

    def test_collect_gh_failure_is_exit_1(self):
        runner = FakeRunner({("gh",): (1, "")})
        self.assertEqual(self.run_cli("collect", "--out", str(self.root / "in"), runner=runner)[0], 1)


def record(claim="un vrai défaut", status="confirmed"):
    f = finding(claim)
    return verdict_to_record(Verdict(f, fingerprint(f), status, ("p/x", "c/y"), ("voir https://evil.test",)))


class PublishTests(CliCase):
    def setUp(self):
        super().setUp()
        self.verdicts = self.root / "verdicts.json"
        self.verdicts.write_text(json.dumps([record(), record("refusé", "refuted")]))

    def publish(self, mode, runner, env=None, limit="200"):
        return self.run_cli("publish", "--verdicts", str(self.verdicts), "--mode", mode, "--repo", "o/r",
                            "--bot-login", "github-actions[bot]", "--limit", limit, runner=runner, env=env or {})

    def test_dry_run_creates_nothing(self):
        runner = FakeRunner({("gh", "issue", "list"): (0, "[]")})
        code, out, err = self.publish("dry-run", runner)
        self.assertEqual(code, 0, err)
        self.assertIn("[llm] un vrai défaut", out)
        self.assertIn("refuted", out)
        self.assertFalse(any("create" in a for a, _ in runner.calls))
        (lst,) = [a for a, _ in runner.calls]
        self.assertEqual(lst[lst.index("--limit") + 1], "200")
        self.assertIn("--state", lst)

    def test_on_creates_with_body_on_stdin_and_writes_step_summary(self):
        summary = self.root / "summary.md"
        runner = FakeRunner({("gh", "issue", "list"): (0, "[]"),
                             ("gh", "issue", "create"): (0, "https://github.com/o/r/issues/9\n")})
        code, out, err = self.publish("on", runner, env={"GITHUB_STEP_SUMMARY": str(summary)})
        self.assertEqual(code, 0, err)
        (create,) = [(a, kw) for a, kw in runner.calls if a[1:3] == ["issue", "create"]]
        self.assertIn("gsllm:fp=", create[1]["input"].decode())
        text = summary.read_text()
        self.assertIn("un vrai défaut", text)
        self.assertNotIn("https://", text)

    def test_existing_fingerprint_is_skipped(self):
        fp = record()["fingerprint"]
        existing = [{"body": f"x\n<!-- gsllm:fp={fp} -->\n", "labels": [{"name": "llm-finding"}],
                     "author": {"login": "github-actions[bot]"}, "createdAt": "2020-01-01T00:00:00Z"}]
        runner = FakeRunner({("gh", "issue", "list"): (0, json.dumps(existing))})
        code, out, _ = self.publish("on", runner)
        self.assertEqual(code, 0)
        self.assertIn("déjà publié", out)
        self.assertFalse(any(a[1:3] == ["issue", "create"] for a, _ in runner.calls))

    def test_possible_truncation_fails_closed(self):
        runner = FakeRunner({("gh", "issue", "list"): (0, json.dumps([{}, {}]))})
        code, _, err = self.publish("on", runner, limit="2")
        self.assertEqual(code, 1)
        self.assertIn("limit", err)
        self.assertFalse(any(a[1:3] == ["issue", "create"] for a, _ in runner.calls))

    def test_mode_must_be_explicit_value(self):
        self.assertEqual(self.publish("yes", FakeRunner())[0], 2)


class TickTests(CliCase):
    def test_first_run_with_nothing_routable_is_exit_0(self):
        manifest(self.prov, "a")
        out_dir, repo = self.root / "out", self.make_repo()
        shutil.rmtree(self.state)  # first run: no state directory at all
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(out_dir), "--max-jobs", "2",
                                      env={"UNRELATED": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        self.assertIn("no-route", out)
        self.assertEqual(json.loads((out_dir / "verdicts.json").read_text()), [])
        self.assertEqual(set(load_state(out_dir)), {"ledger.json", "queue.json", "perf.json", "coverage.json", "findings.json"})
        self.assertNotIn(SECRET, out + err)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_refuted_verdict_never_reaches_verdicts_json(self):
        repo = self.make_repo()
        content = json.dumps({"findings": [{"kind": "bug", "severity": "high", "claim": "claim",
                                            "reproduction": "repro", "confidence": 0.9,
                                            "evidence": [{"path": "core/a.py", "line_start": 1, "line_end": 1,
                                                          "quote": "value = compute(1, 2)"}]}]})
        usage = {"prompt_tokens": 10, "completion_tokens": 10}
        a = self.fake([Response(200, {"choices": [{"message": {"content": content}}], "usage": usage})] * 2)
        b = self.fake([Response(200, {"choices": [{"message": {"content": '{"verdict": "refuted", "reason": "faux"}'}}],
                                      "usage": usage})] * 2)
        manifest(self.prov, "a", a.base_url)
        manifest(self.prov, "b", b.base_url)
        out_dir = self.root / "out"
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(out_dir), "--max-jobs", "1",
                                      env={"A_KEY": SECRET, "B_KEY": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(a.requests) + len(b.requests), 2)
        self.assertEqual(json.loads((out_dir / "verdicts.json").read_text()), [])
        (entry,) = load_state(out_dir)["findings.json"].values()
        self.assertEqual(entry["status"], "refuted")

    def test_non_git_checkout_is_exit_2(self):
        code, _, err = self.run_cli("--checkout", str(self.root), "tick", runner=subprocess.run)
        self.assertEqual(code, 2, err)

    def test_tick_end_to_end_with_a_checkout_and_a_fake_provider(self):
        repo = self.make_repo()
        f = finding()
        content = json.dumps({"findings": [{"kind": "bug", "severity": "high", "claim": "claim",
                                            "reproduction": "repro", "confidence": 0.9,
                                            "evidence": [{"path": "core/a.py", "line_start": 1, "line_end": 1,
                                                          "quote": "value = compute(1, 2)"}]}]})
        fp_server = self.fake([Response(200, {"choices": [{"message": {"content": content}}],
                                              "usage": {"prompt_tokens": 10, "completion_tokens": 10}})])
        manifest(self.prov, "a", fp_server.base_url)
        fp = fingerprint(f)
        save_state(self.state, {"findings.json": {fp: {"status": "unverified", "models": [], "notes": [],
                                                      "first_seen": 5.0, "human": "rejected", "reason": "non"}}})
        out_dir = self.root / "out"
        inputs = self.root / "inputs.json"
        inputs.write_text(json.dumps({"issues": [], "pulls": []}))
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--inputs", str(inputs), "--out", str(out_dir),
                                      "--max-jobs", "1", env={"A_KEY": SECRET},
                                      runner=subprocess.run)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(fp_server.requests), 1)
        (rec,) = json.loads((out_dir / "verdicts.json").read_text())
        self.assertEqual((rec["fingerprint"], rec["status"]), (fp, "single-family"))
        st = load_state(out_dir)
        self.assertEqual((st["findings.json"][fp]["human"], st["findings.json"][fp]["first_seen"]), ("rejected", 5.0))
        self.assertEqual(st["findings.json"][fp]["status"], "single-family")
        self.assertIn("core|correctness", st["coverage.json"])
        self.assertNotIn(SECRET, out + err + json.dumps(st))


if __name__ == "__main__":
    unittest.main()
