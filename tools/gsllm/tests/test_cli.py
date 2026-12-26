# SPDX-License-Identifier: Apache-2.0
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gsllm.cli import main
from gsllm.findings import Evidence, Finding, fingerprint
from gsllm.publish import verdict_to_record
from gsllm.panel import Verdict
from gsllm import jobs, review
from gsllm.jobs import Job
from gsllm.runtime import MAX_GIT_CHARS, Repo, compact_findings, merge_findings, normalize_item
from gsllm.state import MAX_BYTES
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
        if repo.exists():
            return repo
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
                    stdout=out, stderr=err, clock=lambda: NOW, sleep=lambda s: None)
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

    def test_sync_never_sends_a_key_to_a_disabled_or_ungated_provider(self):
        fp = self.fake([Response(200, {"data": []})] * 3)
        manifest(self.prov, "off", fp.base_url, enabled=False)
        manifest(self.prov, "gated", fp.base_url, gates=["G_OK"])
        manifest(self.prov, "train", fp.base_url, data_use="may_train")
        env = {"OFF_KEY": SECRET, "GATED_KEY": SECRET, "TRAIN_KEY": SECRET}
        for pid in ("off", "gated"):
            code, _, err = self.run_cli("providers", "sync", pid, env=env)
            self.assertEqual(code, 2, pid)
        self.assertEqual(fp.requests, [])
        self.assertEqual(self.run_cli("providers", "sync", "train", env=env)[0], 0)  # consent is not needed to list
        self.assertEqual(len(fp.requests), 1)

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

    def change(self):
        """A repo left on the base while the reviewed commit adds a line to core/a.py (and a doc)."""
        repo = self.make_repo()
        (repo / "core" / "a.py").write_text("value = compute(1, 2)\nother = compute(3, 4)\n")
        (repo / "docs").mkdir()
        (repo / "docs" / "x.md").write_text("prose\n")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "two")
        git(repo, "branch", "head")
        git(repo, "reset", "-q", "--hard", "HEAD~1")
        return repo

    def test_challenge_enqueues_one_job_per_lot_at_priority_90(self):
        code, _, err = self.run_cli("--checkout", str(self.change()), "challenge", "--range", "HEAD..head", runner=subprocess.run)
        self.assertEqual(code, 0, err)
        (job,) = self.queue()
        self.assertEqual((job["type"], job["priority"], job["params"]),
                         ("challenge_change", 90, {"range": "HEAD..head", "lot": 1}))

    def test_review_checks_the_quotes_on_the_reviewed_commit_and_reports_its_coverage(self):
        repo, summary = self.change(), self.root / "summary.md"
        content = json.dumps({"findings": [{"kind": "bug", "severity": "high", "claim": "ligne ajoutée fautive",
                                            "reproduction": "repro", "confidence": 0.9,
                                            "evidence": [{"path": "core/a.py", "line_start": 2, "line_end": 2,
                                                          "quote": "other = compute(3, 4)"}]}]})
        server = self.fake([Response(200, {"choices": [{"message": {"content": content}}], "usage": {}})])
        manifest(self.prov, "a", server.base_url)
        base = ("--checkout", str(repo))
        self.assertEqual(self.run_cli(*base, "challenge", "--range", "HEAD..head", runner=subprocess.run)[0], 0)
        code, out, err = self.run_cli(*base, "tick", "--no-rotation", "--max-jobs", "2", runner=subprocess.run,
                                      env={"A_KEY": SECRET, "GITHUB_STEP_SUMMARY": str(summary), "GSLLM_RANGE": "HEAD..head"})
        self.assertEqual(code, 0, err)
        (entry,) = load_state(self.state)["findings.json"].values()
        self.assertEqual(entry["status"], "single-family", entry)  # the base checkout has no line 2
        self.assertIn("revue complète — 1 fichier(s) relu(s) sur 1, dont 0 déjà relu(s) sur dev et 1 lot(s) sur 1", out)
        self.assertIn("ligne ajoutée fautive", summary.read_text())
        self.assertNotIn("x.md", summary.read_text())

    def test_dev_is_reviewed_as_it_goes_and_the_pr_only_reads_the_rest(self):
        repo = self.make_repo()
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

        def commit(**files):
            for name, text in files.items():
                (repo / "core" / f"{name}.py").write_text(text)
            git(repo, "add", ".")
            git(repo, "commit", "-q", "-m", "x")

        def read():
            return {k.split("|")[1] for k in load_state(self.state)["coverage.json"] if k.startswith("read|")}

        def tick(*answers):
            server = self.fake([Response(200, {"choices": [{"message": {"content": a}}], "usage": {}}) for a in answers])
            manifest(self.prov, "a", server.base_url)
            code, out, err = self.run_cli("--checkout", str(repo), "tick", "--max-jobs", "1", runner=subprocess.run,
                                          env={"A_KEY": SECRET} if answers else {})
            self.assertEqual(code, 0, err)
            return out, server
        nothing = '{"findings": []}'
        commit(a="value = compute(1, 2)\nun = 1\n", b="b = 1\n")
        self.assertIn("1 lot(s) ajouté(s), 0 relu(s), 1 en attente", tick()[0])
        commit(b="b = 2\n")                                  # lands while the first range is still queued
        out, _ = tick(nothing)
        self.assertIn("0 lot(s) ajouté(s), 1 relu(s), 0 en attente", out)
        self.assertEqual(read(), {"core/a.py", "core/b.py"})   # b as it was in the first range
        pr = ("--checkout", str(repo), "challenge", "--range", "origin/main..HEAD")
        self.assertEqual(self.run_cli(*pr, runner=subprocess.run)[0], 0)
        summary = self.root / "summary.md"
        server = self.fake([Response(200, {"choices": [{"message": {"content": nothing}}], "usage": {}})])
        manifest(self.prov, "a", server.base_url)
        _, out, _ = self.run_cli("--checkout", str(repo), "tick", "--no-rotation", "--out", str(self.root / "pr"),
                                 runner=subprocess.run,
                                 env={"A_KEY": SECRET, "GSLLM_RANGE": "origin/main..HEAD", "GITHUB_STEP_SUMMARY": str(summary)})
        self.assertIn("revue complète — 2 fichier(s) relu(s) sur 2, dont 1 déjà relu(s) sur dev et 1 lot(s) sur 1", out)
        sent = json.dumps(server.requests[0].body)
        self.assertIn("core/b.py", sent)
        self.assertNotIn("core/a.py", sent)
        self.assertIn("Aucun constat.", summary.read_text())

    def test_a_file_whose_earlier_change_was_not_read_is_not_marked(self):
        repo = self.make_repo()
        git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        for text in ("value = 1\n", "value = 2\n"):
            (repo / "core" / "a.py").write_text(text)
            git(repo, "commit", "-q", "-am", "x")
        r, coverage = Repo(repo), {}
        job = Job("r", "challenge_change", {"range": f"{r.commit('HEAD~1')}..{r.commit('HEAD')}", "lot": 1}, 90, 1.0)
        review.record(r, coverage, [job], NOW)
        self.assertFalse([k for k in coverage if k.startswith("read|")])
        job = Job("r", "challenge_change", {"range": f"origin/main..{r.commit('HEAD')}", "lot": 1}, 90, 1.0)
        review.record(r, coverage, [job], NOW)
        self.assertEqual(len([k for k in coverage if k.startswith("read|core/a.py|")]), 1)

    def test_a_review_without_any_model_says_so(self):
        repo, summary = self.change(), self.root / "summary.md"
        manifest(self.prov, "a")
        base = ("--checkout", str(repo))
        self.run_cli(*base, "challenge", "--range", "HEAD..head", runner=subprocess.run)
        code, out, _ = self.run_cli(*base, "tick", "--no-rotation", runner=subprocess.run,
                                    env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(summary), "GSLLM_RANGE": "HEAD..head"})
        self.assertEqual(code, 0)
        self.assertIn("::warning title=gsllm::REVUE NON FAITE", out)
        self.assertIn("core/a.py", summary.read_text())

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

    def test_list_hides_triage_outcomes_unless_all(self):
        store = load_state(self.state)["findings.json"]
        store["1" * 16] = {"status": "unverified", "models": [], "notes": [], "first_seen": 3.0, "human": None,
                           "reason": "", "finding": dict(store[self.fp]["finding"], kind="triage", claim="issue n°4 : valid")}
        save_state(self.state, {"findings.json": store})
        self.assertNotIn("1" * 16, self.run_cli("findings", "list")[1])
        self.assertIn("1" * 16, self.run_cli("findings", "list", "--all")[1])
        self.assertIn("0" * 16, self.run_cli("findings", "list")[1])  # a refuted real finding stays listed

    def test_accept_refuses_a_non_publishable_entry(self):
        code, _, err = self.run_cli("findings", "accept", "0" * 16)
        self.assertEqual(code, 2)
        self.assertIn("non publiable", err)
        self.assertEqual(load_state(self.state)["perf.json"], {})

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
        self.assertNotIn("finding", e)  # judged: compacted
        merge_findings(store, [Verdict(f, "1" * 16, "unverified", (), ())], now=60.0)
        self.assertEqual((store["1" * 16]["first_seen"], store["1" * 16]["human"]), (60.0, None))
        self.assertEqual(store["1" * 16]["finding"]["claim"], "claim")


class FindingsBudgetTests(unittest.TestCase):
    def worst(self, i, status="confirmed"):
        ev = tuple(Evidence(f"core/f{i}_{j}.py", 1, 1, f"q{j} " + "é" * 1990) for j in range(8))
        f = Finding("bug", "high", "é" * 4000, ev, "é" * 4000, 0.9)
        return Verdict(f, fingerprint(f), status, tuple("m" * 200 for _ in range(10)), tuple("é" * 2000 for _ in range(20)))

    def test_worst_case_store_stays_under_max_bytes_and_loads(self):
        store = {}
        for i in range(1100):
            v = self.worst(i)
            store[v.fingerprint] = merge_findings({}, [v], now=float(i))[v.fingerprint]
            if i < 600:
                store[v.fingerprint].update(human="accepted", reason="r" * 2000)
        newest = self.worst(1099).fingerprint
        compact_findings(store)
        with tempfile.TemporaryDirectory() as d:
            save_state(Path(d), {"findings.json": store})
            self.assertLessEqual((Path(d) / "findings.json").stat().st_size, MAX_BYTES)
            back = load_state(Path(d))["findings.json"]
        judged = [e for e in back.values() if e["human"]]
        self.assertEqual(len(judged), 600)
        self.assertTrue(all("finding" not in e and "notes" not in e for e in judged))
        self.assertIn(newest, back)  # oldest undecided go first
        self.assertLess(len(back), 1100)

    def test_judged_entries_beyond_2000_are_dropped_oldest_first(self):
        store = {f"{i:016x}": {"status": "confirmed", "models": [], "first_seen": float(i), "human": "rejected",
                               "reason": ""} for i in range(2100)}
        compact_findings(store)
        self.assertEqual(len(store), 2000)
        self.assertNotIn(f"{0:016x}", store)

    def test_refuted_keeps_claim_and_first_evidence_only(self):
        v = self.worst(1, status="refuted")
        e = merge_findings({}, [v], now=1.0)[v.fingerprint]
        self.assertEqual(len(e["finding"]["evidence"]), 1)
        self.assertLessEqual(len(e["finding"]["evidence"][0]["quote"]), 300)
        self.assertEqual(e["finding"]["claim"], v.finding.claim)


def git(repo: Path, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                    *args], check=True, capture_output=True)


class _Out(io.BytesIO):
    pos = 0

    def close(self):
        self.pos = self.tell()
        super().close()


class FakeProc:
    def __init__(self, argv, kw, data, code):
        self.argv, self.kw, self.stdout, self.returncode, self.killed = argv, kw, _Out(data), code, False

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return self.returncode


class FakePopen:
    def __init__(self, data, code=0):
        self.data, self.code, self.procs = data, code, []

    def __call__(self, argv, **kw):
        self.procs.append(FakeProc(list(argv), kw, self.data, self.code))
        return self.procs[-1]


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
        popen = FakePopen(b":100644 100644 aa bb M\0core/a.py\0")
        r = Repo(self.repo, root=self.repo, popen=popen)
        self.assertEqual([p for p, _ in r.diff_files("a..b")], ["core/a.py"])
        r.git_log("a..b")
        self.assertEqual(r.diff_files("--output=/tmp/x"), [])
        self.assertEqual(len(popen.procs), 3)
        for proc in popen.procs:
            self.assertIs(proc.kw["shell"], False)
            self.assertLess(proc.argv.index("--end-of-options"), proc.argv.index("a..b"))
            self.assertIn("--", proc.argv)

    def test_git_output_is_read_bounded_and_the_process_killed_on_overflow(self):
        popen = FakePopen(b"x" * (MAX_GIT_CHARS * 3))
        out = Repo(self.repo, root=self.repo, popen=popen).git_log("a..b")
        self.assertLessEqual(len(out), MAX_GIT_CHARS + 20)
        self.assertTrue(popen.procs[0].killed)
        self.assertLessEqual(popen.procs[0].stdout.pos, MAX_GIT_CHARS + 1)

    def test_real_diff_and_read_at_against_the_checkout(self):
        (self.repo / "core" / "a.py").write_text("value = compute(1, 3)\n")
        (self.repo / "core" / "[id].py").write_text("bracket = 1\n")
        (self.repo / "core" / "package-lock.json").write_text("{}\n")
        os.symlink("a.py", self.repo / "core" / "alias.py")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "two")
        r = Repo(self.repo)
        diffs = dict(r.diff_files("HEAD~1..HEAD"))
        self.assertIn("+value = compute(1, 3)", diffs["core/a.py"])
        self.assertIn("+bracket = 1", diffs["core/[id].py"])
        self.assertNotIn("core/package-lock.json", diffs)
        self.assertIn("two", r.git_log("HEAD~1..HEAD"))
        self.assertEqual(r.read_at("HEAD..HEAD~1")("core/a.py"), "value = compute(1, 2)\n")
        self.assertEqual(r.read_at("HEAD~1..HEAD")("core/a.py"), "value = compute(1, 3)\n")
        for bad in ("core/alias.py", "core", "../x", "absent.py"):
            self.assertIsNone(r.read_at("HEAD~1..HEAD")(bad), bad)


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

    def test_normalize_item_is_idempotent(self):
        raw = {"number": 2, "title": "t", "body": "b", "labels": [{"name": "llm-finding"}], "state": "OPEN",
               "author": {"login": "app/github-actions", "is_bot": True}, "createdAt": "x", "comments": [{"body": "c"}]}
        once = normalize_item(raw)
        self.assertEqual((once["labels"], once["author"], once["author_is_bot"]), (["llm-finding"], "app/github-actions", True))
        self.assertEqual(normalize_item(once), once)
        self.assertFalse(normalize_item(dict(once, author_is_bot="true"))["author_is_bot"])  # exactly True only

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

    def test_app_bot_login_is_accepted_and_deduplicates_on_real_gh_author(self):
        fp = record()["fingerprint"]
        body = f"x\n<!-- gsllm:fp={fp} -->\n"
        forged = [{"body": body, "labels": [{"name": "llm-finding"}],
                   "author": {"login": "github-actions", "is_bot": False}, "createdAt": "2020-01-01T00:00:00Z"}]
        real = [dict(forged[0], author={"id": "", "is_bot": True, "login": "app/github-actions", "name": ""})]
        for existing, skipped in ((real, True), (forged, False)):
            runner = FakeRunner({("gh", "issue", "list"): (0, json.dumps(existing))})
            code, out, err = self.run_cli("publish", "--verdicts", str(self.verdicts), "--mode", "dry-run",
                                          "--repo", "o/r", "--bot-login", "app/github-actions", runner=runner, env={})
            self.assertEqual(code, 0, err)
            self.assertEqual("déjà publié" in out, skipped, out)

    def test_bot_login_shapes(self):
        runner = FakeRunner({("gh", "issue", "list"): (0, "[]")})
        for bad in ("app/", "app/x/y", "x/github-actions", "app/-x", "a b"):
            code, _, _ = self.run_cli("publish", "--verdicts", str(self.verdicts), "--repo", "o/r",
                                      "--bot-login", bad, runner=runner, env={})
            self.assertEqual(code, 2, bad)

    def test_possible_truncation_fails_closed(self):
        runner = FakeRunner({("gh", "issue", "list"): (0, json.dumps([{}, {}]))})
        code, _, err = self.publish("on", runner, limit="2")
        self.assertEqual(code, 1)
        self.assertIn("limit", err)
        self.assertFalse(any(a[1:3] == ["issue", "create"] for a, _ in runner.calls))

    def test_sha_is_validated_and_published(self):
        runner = FakeRunner({("gh", "issue", "list"): (0, "[]"), ("gh", "issue", "create"): (0, "u\n")})
        sha = "a" * 40
        code, _, err = self.run_cli("publish", "--verdicts", str(self.verdicts), "--mode", "on", "--repo", "o/r",
                                    "--bot-login", "app/github-actions", "--sha", sha, runner=runner, env={})
        self.assertEqual(code, 0, err)
        (create,) = [kw["input"].decode() for a, kw in runner.calls if a[1:3] == ["issue", "create"]]
        self.assertIn(f"`{sha}`", create)
        code, _, _ = self.run_cli("publish", "--verdicts", str(self.verdicts), "--repo", "o/r",
                                  "--bot-login", "app/github-actions", "--sha", "dev", runner=runner, env={})
        self.assertEqual(code, 2)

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
        self.assertEqual(json.loads((out_dir / "verdicts" / "verdicts.json").read_text()), [])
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
        self.assertEqual(json.loads((out_dir / "verdicts" / "verdicts.json").read_text()), [])
        (entry,) = load_state(out_dir)["findings.json"].values()
        self.assertEqual(entry["status"], "refuted")

    def test_crash_inside_tick_still_writes_the_state(self):
        manifest(self.prov, "a")
        out_dir, repo = self.root / "out", self.make_repo()
        save_state(self.state, {"perf.json": {"a/a/m": {"ok": 4, "fail": 0, "accepted": 0, "rejected": 0}}})
        with mock.patch("gsllm.cli.Tick.run", side_effect=RuntimeError("boom " + SECRET)):
            code, out, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(out_dir),
                                          env={"A_KEY": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 1)
        self.assertNotIn(SECRET, out + err)
        st = load_state(out_dir)
        self.assertEqual(set(st), {"ledger.json", "queue.json", "perf.json", "coverage.json", "findings.json"})
        self.assertEqual(st["perf.json"]["a/a/m"]["ok"], 4)

    def test_runner_crash_after_a_call_keeps_the_spend_and_drops_the_job(self):
        repo = self.make_repo()
        fp_server = self.fake([Response(200, {"choices": [{"message": {"content": '{"findings": []}'}}],
                                              "usage": {"prompt_tokens": 10, "completion_tokens": 10}})])
        manifest(self.prov, "a", fp_server.base_url)

        def crashing(job, ctx):
            ctx.panel.run("t", "contexte", "correctness")
            raise KeyError("sk-leak")
        out_dir = self.root / "out"
        with mock.patch.dict(jobs.JOB_TYPES, {"audit_module": jobs.JobType(crashing, {"module": "module", "theme": "theme"})}):
            code, out, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(out_dir), "--max-jobs", "1",
                                          env={"A_KEY": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        st = load_state(out_dir)
        day = (NOW // 86400) * 86400
        self.assertEqual(st["ledger.json"]["usage"]["a/a/m"]["rpd"], {"start": day, "used": 1})
        self.assertEqual(st["queue.json"]["dropped"][-1]["reason"], "erreur interne : KeyError")
        self.assertNotIn("sk-leak", json.dumps(st))

    def tick_with_inputs(self, issues, pulls=(), coverage=None, state=None, bot_login="github-actions[bot]"):
        manifest(self.prov, "a")  # no key: nothing routable, jobs stay queued
        repo, out_dir = self.make_repo(), self.root / "out"
        if coverage is not None:
            save_state(self.state, {"coverage.json": coverage})
        inputs = self.root / "inputs.json"
        inputs.write_text(json.dumps({"issues": list(issues), "pulls": list(pulls)}))
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--inputs", str(inputs), "--out", str(out_dir),
                                      "--bot-login", bot_login, runner=subprocess.run,
                                      *([] if state is None else ["--state", str(state)]))
        self.assertEqual(code, 0, err)
        return out_dir, [j for j in load_state(out_dir)["queue.json"]["jobs"] if j["type"] == "triage_issue"]

    @staticmethod
    def issue(n, login="human", state="OPEN", labels=()):
        return {"number": n, "title": "t", "body": "b", "labels": [{"name": x} for x in labels],
                "author": {"login": login}, "createdAt": "2026-12-01T00:00:00Z", "comments": [], "state": state}

    def test_auto_triage_queues_only_open_human_uncovered_issues(self):
        issues = [self.issue(1), self.issue(2, login="github-actions[bot]"), self.issue(3), self.issue(4, state="CLOSED"),
                  self.issue(5, labels=("llm-finding",)), self.issue(7, labels=("needs-claude-triage",))]
        out_dir, triage = self.tick_with_inputs(issues, pulls=[self.issue(6)],
                                                coverage={"triage|3": NOW - 86400, "triage|1": NOW - 20 * 86400})
        self.assertEqual([(j["id"], j["priority"], j["params"]) for j in triage], [("triage:1", 20, {"number": 1})])
        _, again = self.tick_with_inputs(issues, state=out_dir)  # second tick from the saved state
        self.assertEqual([j["id"] for j in again], ["triage:1"])

    def test_auto_triage_skips_the_real_app_bot_but_not_a_forged_human(self):
        bot = dict(self.issue(1), author={"id": "", "is_bot": True, "login": "app/github-actions", "name": ""})
        human = dict(self.issue(2), author={"login": "github-actions", "is_bot": False})
        forged = dict(self.issue(3), author={"login": "app/github-actions", "is_bot": False})
        _, triage = self.tick_with_inputs([bot, human, forged], bot_login="app/github-actions")
        self.assertEqual(sorted(j["id"] for j in triage), ["triage:2", "triage:3"])

    def test_auto_triage_caps_three_per_tick(self):
        _, triage = self.tick_with_inputs([self.issue(n) for n in range(10, 16)])
        self.assertEqual(len(triage), 3)

    def test_no_rotation_runs_only_queued_jobs(self):
        repo = self.make_repo()
        fp_server = self.fake([Response(200, {"choices": [{"message": {"content": '{"findings": []}'}}],
                                              "usage": {"prompt_tokens": 10, "completion_tokens": 10}})] * 3)
        manifest(self.prov, "a", fp_server.base_url)
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(self.root / "out"), "--no-rotation",
                                      env={"A_KEY": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        self.assertEqual(fp_server.requests, [])
        self.assertIn("queue-empty", out)
        self.assertEqual(load_state(self.root / "out")["coverage.json"], {})

    def idle_tick(self, coverage, *args):
        repo, ran = self.make_repo(), []

        def runner(job, ctx):
            ran.append(job.id)
            return []
        save_state(self.state, {"coverage.json": coverage})
        with mock.patch.dict(jobs.JOB_TYPES, {"audit_module": jobs.JobType(runner, {"module": "module", "theme": "theme"})}), \
                mock.patch("gsllm.cli.routable", return_value=lambda job: True):
            code, _, err = self.run_cli("--checkout", str(repo), "tick", "--out", str(self.root / "out"), *args,
                                        env={}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        return ran

    def test_idle_tick_runs_idle_jobs_not_max_jobs(self):
        self.assertEqual(len(self.idle_tick({})), 2)  # --idle-jobs 2 by default, not --max-jobs 12
        self.assertEqual(len(self.idle_tick({}, "--idle-jobs", "5")), 5)

    def test_idle_tick_skips_pairs_audited_within_min_age(self):
        rules = jobs.load_rules()
        recent = {f"{m}|{t}": NOW - 3600 for m in rules.modules for t in rules.themes}
        recent["core|security"] = NOW - 25 * 3600
        self.assertEqual(self.idle_tick(recent), ["audit:core:security"])
        self.assertEqual(len(self.idle_tick(recent, "--rotation-min-age-hours", "0")), 2)

    def test_interrupt_after_a_job_keeps_its_findings_and_verdicts(self):
        repo = self.make_repo()
        v = Verdict(finding(), fingerprint(finding()), "confirmed", ("a/a/m", "b/b/m"), ())

        def one_then_interrupt(job, ctx):
            if job.id.startswith("audit:core:correctness"):
                return [v]
            raise KeyboardInterrupt
        manifest(self.prov, "a", models=["a/m"])
        out_dir = self.root / "out"
        with mock.patch.dict(jobs.JOB_TYPES, {"audit_module": jobs.JobType(one_then_interrupt,
                                                                          {"module": "module", "theme": "theme"})}), \
                mock.patch("gsllm.cli.routable", return_value=lambda job: True):
            with self.assertRaises(KeyboardInterrupt):
                self.run_cli("--checkout", str(repo), "tick", "--out", str(out_dir), "--max-jobs", "3",
                             env={"A_KEY": SECRET}, runner=subprocess.run)
        (rec,) = json.loads((out_dir / "verdicts" / "verdicts.json").read_text())
        self.assertEqual(rec["fingerprint"], v.fingerprint)
        self.assertIn(v.fingerprint, load_state(out_dir)["findings.json"])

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
        # already judged by a human: never re-emitted, even if the machine status is publishable
        self.assertEqual(json.loads((out_dir / "verdicts" / "verdicts.json").read_text()), [])
        st = load_state(out_dir)
        self.assertEqual((st["findings.json"][fp]["human"], st["findings.json"][fp]["first_seen"]), ("rejected", 5.0))
        self.assertEqual(st["findings.json"][fp]["status"], "single-family")
        self.assertIn("core|correctness", st["coverage.json"])
        self.assertNotIn(SECRET, out + err + json.dumps(st))


class EndToEndTests(CliCase):
    """collect -> tick -> publish through main() only: no internal module mocked."""

    def test_collect_tick_publish_chain(self):
        repo = self.make_repo()
        ev = [{"path": "core/a.py", "line_start": 1, "line_end": 1, "quote": "value = compute(1, 2)"}]
        new = {"kind": "bug", "severity": "high", "claim": "nouveau défaut", "reproduction": "r", "confidence": 0.9,
               "evidence": ev}
        judged = dict(new, kind="security", claim="déjà rejeté")
        judged_fp = fingerprint(Finding("security", "high", "x", (Evidence("core/a.py", 1, 1, ev[0]["quote"]),), "r", 0.9))
        save_state(self.state, {"findings.json": {judged_fp: {"status": "confirmed", "models": [], "notes": [],
                                                              "first_seen": 5.0, "human": "rejected", "reason": "non"}}})
        usage = {"prompt_tokens": 10, "completion_tokens": 10}
        a = self.fake([Response(200, {"choices": [{"message": {"content": json.dumps({"findings": [new, judged]})}}],
                                      "usage": usage})] * 2)
        upheld = {"choices": [{"message": {"content": json.dumps({"verdicts": [
            {"id": i, "verdict": "upheld", "reason": "tient"} for i in (1, 2)]})}}], "usage": usage}
        b = self.fake([Response(200, upheld)] * 4)
        manifest(self.prov, "a", a.base_url)
        manifest(self.prov, "b", b.base_url)
        bot = {"id": "", "is_bot": True, "login": "app/github-actions", "name": ""}
        issues = [{"number": 1, "title": "court", "body": "", "labels": [], "author": {"login": "alice", "is_bot": False},
                   "createdAt": "2026-12-01T00:00:00Z", "comments": [], "state": "OPEN"},
                  {"number": 2, "title": "[llm] x", "body": "b" * 200, "labels": [{"name": "llm-finding"}],
                   "author": bot, "createdAt": "2026-12-01T00:00:00Z", "comments": [], "state": "OPEN"}]
        pulls = [{"number": 3, "title": "pr", "body": "", "labels": [], "author": {"login": "alice"},
                  "createdAt": "2026-12-01T00:00:00Z", "comments": [], "state": "OPEN"}]
        d = self.root / "run"
        gh = FakeRunner({("gh", "issue", "list"): (0, json.dumps(issues)), ("gh", "pr", "list"): (0, json.dumps(pulls))})
        code, _, err = self.run_cli("collect", "--out", str(d), runner=gh)
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("--checkout", str(repo), "tick", "--inputs", str(d / "inputs.json"),
                                      "--out", str(d / "out"), "--max-jobs", "2", "--bot-login", "app/github-actions",
                                      env={"A_KEY": SECRET, "B_KEY": SECRET}, runner=subprocess.run)
        self.assertEqual(code, 0, err)
        st = load_state(d / "out")
        queued = {j["id"] for j in st["queue.json"]["jobs"]}
        self.assertTrue("triage|1" in st["coverage.json"] or "triage:1" in queued)  # human issue: triaged
        self.assertFalse("triage|2" in st["coverage.json"] or "triage:2" in queued)  # bot issue: never
        verdicts = json.loads((d / "out" / "verdicts" / "verdicts.json").read_text())
        self.assertEqual([(v["finding"]["claim"], v["status"]) for v in verdicts], [("nouveau défaut", "confirmed")])
        self.assertEqual(st["findings.json"][judged_fp]["human"], "rejected")
        code, out, err = self.run_cli("publish", "--verdicts", str(d / "out" / "verdicts" / "verdicts.json"),
                                      "--repo", "o/r", "--bot-login", "app/github-actions", "--mode", "dry-run",
                                      "--limit", "1000", runner=FakeRunner({("gh", "issue", "list"): (0, "[]")}))
        self.assertEqual(code, 0, err)
        self.assertIn("1 à créer", out)
        self.assertIn("[llm] nouveau défaut", out)
        self.assertNotIn("déjà rejeté", out)
        self.assertNotIn(SECRET, out + err)


class ReportTests(CliCase):
    """G01: dry-run observation report (accept rate, calls per provider, zero-cost check)."""

    def setUp(self):
        super().setUp()
        manifest(self.prov, "free", gates=["FREE_OK"])
        manifest(self.prov, "other", gates=["OTHER_OK"])
        manifest(self.prov, "nogate")
        manifest(self.prov, "off", enabled=False, gates=["OFF_OK"])

    def save(self, perf, findings=None, usage=None):
        save_state(self.state, {"perf.json": perf, "findings.json": findings or {},
                                "ledger.json": {"usage": usage or {}, "obs": {}, "blocks": {}}})

    @staticmethod
    def judged(n_acc, n_rej, first_seen=NOW - 8 * 86400):
        out = {}
        for i in range(n_acc + n_rej):
            out[f"{i:016x}"] = {"status": "confirmed", "models": [], "first_seen": first_seen,
                                "human": "accepted" if i < n_acc else "rejected", "reason": ""}
        return out

    def report(self):
        code, out, err = self.run_cli("report", "--json")
        return code, (json.loads(out) if out else None), err

    def test_calls_are_summed_per_provider(self):
        self.save({"free/free/m": {"ok": 3, "fail": 1, "accepted": 0, "rejected": 0},
                   "free/free/n": {"ok": 2, "fail": 0, "accepted": 0, "rejected": 0},
                   "other/other/m": {"ok": 0, "fail": 4, "accepted": 0, "rejected": 0}})
        code, doc, err = self.report()
        self.assertEqual(code, 0, err)
        self.assertEqual(doc["calls"], {"free": {"ok": 5, "fail": 1}, "other": {"ok": 0, "fail": 4}})

    def test_accept_rate_ignores_triage_and_unjudged(self):
        f = self.judged(12, 9)
        f["aaaaaaaaaaaaaaaa"] = {"status": "confirmed", "human": None, "first_seen": NOW}
        f["bbbbbbbbbbbbbbbb"] = {"status": "unverified", "human": "accepted", "finding": {"kind": "triage"}}
        self.save({}, f)
        code, doc, err = self.report()
        self.assertEqual((doc["judged"], doc["accepted"], doc["accept_rate"]), (21, 12, round(12 / 21, 3)))
        self.assertEqual(doc["decision"], "publish")

    def test_decision_thresholds(self):
        for acc, rej, want in ((10, 10, "publish"), (9, 11, "adjust_panel"), (15, 4, "insufficient_sample")):
            with self.subTest(acc=acc, rej=rej):
                self.save({}, self.judged(acc, rej))
                self.assertEqual(self.report()[1]["decision"], want)

    def test_observation_shorter_than_seven_days_is_insufficient(self):
        self.save({}, self.judged(20, 0, first_seen=NOW - 3 * 86400))
        code, doc, err = self.report()
        self.assertEqual((doc["observed_days"], doc["decision"]), (3.0, "observation_in_progress"))

    def test_zero_cost_fails_on_ungated_disabled_or_unknown_provider(self):
        self.save({"free/free/m": {"ok": 1, "fail": 0, "accepted": 0, "rejected": 0},
                   "nogate/nogate/m": {"ok": 1, "fail": 0, "accepted": 0, "rejected": 0},
                   "off/off/m": {"ok": 0, "fail": 1, "accepted": 0, "rejected": 0}},
                  usage={"ghost/x/m": {"rpd": {"start": 0, "used": 1}}})
        code, doc, err = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(sorted(doc["cost_violations"]), ["ghost", "nogate", "off"])

    def test_zero_cost_ok_when_every_called_provider_is_gated(self):
        self.save({"free/free/m": {"ok": 1, "fail": 0, "accepted": 0, "rejected": 0}},
                  usage={"other/other/m": {"rpd": {"start": 0, "used": 1}}})
        code, doc, err = self.report()
        self.assertEqual((code, doc["cost_violations"]), (0, []))

    def test_text_report_names_the_decision(self):
        self.save({"free/free/m": {"ok": 1, "fail": 0, "accepted": 0, "rejected": 0}}, self.judged(10, 10))
        code, out, err = self.run_cli("report")
        self.assertEqual(code, 0, err)
        for needle in ("free : 1 ok / 0 échec", "10/20", "GSLLM_PUBLISH --body true", "coût zéro"):
            self.assertIn(needle, out)


class CoverageTests(CliCase):
    """G04: audit coverage measured over the closed module x theme catalogue."""

    def setUp(self):
        super().setUp()
        rules = jobs.load_rules()
        self.pairs = len(rules.modules) * len(rules.themes)
        cov = {f"docs/adr|{t}": NOW - 86400 for t in rules.themes}
        cov |= {"core/alembic|security": NOW, "triage|12": NOW, "ghost|security": NOW, "core|nope": NOW,
                "core|tests": "hier"}
        save_state(self.state, {"coverage.json": cov})

    def test_report_measures_audited_pairs_per_module(self):
        code, out, err = self.run_cli("report", "--json")
        cov = json.loads(out)["coverage"]
        self.assertEqual((cov["pairs"], cov["audited"]), (self.pairs, 7))  # triage, off-catalogue, non-numeric ignored
        self.assertEqual(cov["modules"]["docs/adr"], {"audited": 6, "last": NOW - 86400})
        self.assertEqual(cov["modules"]["core/alembic"], {"audited": 1, "last": NOW})
        self.assertEqual(cov["modules"][".github/workflows"], {"audited": 0, "last": None})
        self.assertEqual(cov["modules"]["core"]["audited"], 0)
        code, out, err = self.run_cli("report")
        self.assertIn(f"couverture : 7/{self.pairs}", out)

    def test_dashboard_lists_coverage_per_module(self):
        out = self.root / "t.md"
        self.run_cli("dashboard", "--out", str(out))
        page = out.read_text(encoding="utf-8")
        self.assertIn(f"7/{self.pairs}", page)
        self.assertIn("| docs/adr | 6/6 |", page)
        self.assertIn("| .github/workflows | 0/6 | - |", page)


class DashboardTests(CliCase):
    """G03: Markdown dashboard of quotas and findings, generated into docs/ from the state alone."""

    def setUp(self):
        super().setUp()
        manifest(self.prov, "free", gates=["FREE_OK"])
        manifest(self.prov, "off", enabled=False)
        manifest(self.prov, "jammed")
        day = (NOW // 86400) * 86400
        save_state(self.state, {
            "ledger.json": {"usage": {"free/free/m": {"rpd": {"start": day, "used": 7}}}, "obs": {},
                            "blocks": {"jammed/jammed/m": {"until": NOW + 600, "reason": "rate_limit"}}},
            "perf.json": {"free/free/m": {"ok": 6, "fail": 1, "accepted": 1, "rejected": 1}},
            "queue.json": {"jobs": [{"type": "audit"}, {"type": "audit"}], "dropped": []},
            "findings.json": {
                "0123456789abcdef": {"status": "confirmed", "human": None, "first_seen": NOW - 86400, "models": [],
                                     "finding": {"claim": "fuite | voir [ici](http://evil.example) @someone\nfin"}},
                "fedcba9876543210": {"status": "rejected", "human": "rejected", "first_seen": NOW, "models": [],
                                     "finding": {"claim": "faux positif"}},
                "aaaaaaaaaaaaaaaa": {"status": "unverified", "human": None, "first_seen": NOW,
                                     "finding": {"kind": "triage", "claim": "issue n°1 : valid"}},
                "bbbbbbbbbbbbbbbb": {"status": "unverified", "human": None, "first_seen": NOW, "models": [],
                                     "finding": {"claim": "hypothèse non vérifiée"}}}})
        self.out = self.root / "docs" / "tableau.md"

    def dashboard(self, env=None):
        code, _, err = self.run_cli("dashboard", "--out", str(self.out), env=env)
        self.assertEqual(code, 0, err)
        return self.out.read_text(encoding="utf-8")

    def test_page_shows_quotas_report_and_findings(self):
        page = self.dashboard()
        for needle in ("| free/free/m |", "rpd 7/100", "disponible", "| off/off/m |", "désactivé",
                       "bloqué (rate_limit)", "6 ok / 1 échec", "50 %", "file : 2 job(s)",
                       "continuer le dry-run", "coût zéro", "0123456789abcdef", "faux positif"):
            self.assertIn(needle, page)
        self.assertNotIn("issue n°1", page)  # triage counted, never listed
        self.assertIn("triage : 1", page)

    def test_unverified_finding_is_counted_never_listed(self):
        page = self.dashboard()  # ADR 0041: only the verified survivor (PUBLISHABLE) or a human verdict goes to docs/
        self.assertIn("unverified : 1", page)
        self.assertNotIn("bbbbbbbbbbbbbbbb", page)
        self.assertNotIn("hypothèse non vérifiée", page)

    def test_page_depends_on_state_only_never_on_env(self):
        env = {"FREE_KEY": SECRET, "FREE_OK": "true", "GSLLM_DATA_USE_ACCEPTED": "free,off,jammed",
               "JAMMED_KEY": SECRET}
        self.assertEqual(self.dashboard(), self.dashboard(env=env))
        self.assertNotIn(SECRET, self.out.read_text(encoding="utf-8"))

    def test_untrusted_claim_cannot_break_the_table_or_link_out(self):
        row = next(ln for ln in self.dashboard().splitlines() if "0123456789abcdef" in ln)
        self.assertEqual(row.count("|") - row.count("\\|"), 6)  # 5 columns, claim pipe escaped
        self.assertNotIn("http://evil", row)
        self.assertNotIn("@someone", row)


if __name__ == "__main__":
    unittest.main()
