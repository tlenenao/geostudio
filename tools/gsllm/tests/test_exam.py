# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from collections import Counter

from gsllm import exam, watch
from gsllm.client import Completion, ProviderError, list_models
from gsllm.ledger import Ledger
from gsllm.manifest import Model, Provider
from gsllm.panel import Panel
from gsllm.router import Router
from tests.fake_provider import FakeProvider, Response

NOW = 10 * 86400 + 6 * 3600
CASES = exam.load_cases()


def provider(pid, *, enabled=True, base="http://127.0.0.1:9", models=("m",)):
    return Provider(pid, enabled, "openai-chat", base, f"{pid.upper()}_KEY", (), "none", 0, 0.1,
                    tuple(Model(m, pid, 32000, 2048, False, {"rpd": 100}, "guardrail") for m in models))


def panel(*pids, call=None):
    env = {f"{p.upper()}_KEY": "k" for p in pids}
    ledger = Ledger(clock=lambda: NOW)
    return Panel(Router({p: provider(p) for p in pids}, ledger, env, clock=lambda: NOW), ledger, env, lambda p: None, call=call)


def answer(verdicts):
    return Completion(json.dumps({"verdicts": [{"id": i, "verdict": v, "reason": "r"} for i, v in enumerate(verdicts, 1)]}),
                      {"input": 1, "output": 1}, {})


def entry(wrong_true=0, wrong_false=0):
    out, left = {}, {"upheld": wrong_true, "refuted": wrong_false}
    for c in CASES:
        left[c["expected"]] -= 1
        out[c["id"]] = "unclear" if left[c["expected"]] >= 0 else c["expected"]
    return {"answers": out}


class CasesTests(unittest.TestCase):
    def test_thirty_cases_half_true_half_false_and_a_pair_is_never_asked_together(self):
        self.assertEqual(Counter(c["expected"] for c in CASES), {"upheld": 15, "refuted": 15})
        self.assertEqual(len({c["id"] for c in CASES}), 30)
        for i in range(0, 30, exam.BATCH):
            stems = [c["id"].removesuffix("-a").removesuffix("-b") for c in CASES[i:i + exam.BATCH]]
            self.assertEqual(len(set(stems)), exam.BATCH, stems)
        for c in CASES:
            self.assertTrue(c["claim"] and c["code"] and c["why"], c["id"])


class ExamTests(unittest.TestCase):
    def sit(self, p, coverage, times=1):
        for _ in range(times):
            exam.sit(p, coverage, CASES, lambda: NOW, lambda: False)

    def test_admission_needs_24_good_answers_and_12_on_each_side(self):
        for wrong, ok in (((0, 0), True), ((3, 3), True), ((3, 4), False), ((4, 0), False), ((0, 4), False)):
            self.assertIs(exam.score(CASES, entry(*wrong))["admitted"], ok, wrong)
        partial = entry()
        partial["answers"].popitem()
        self.assertFalse(exam.score(CASES, partial)["admitted"])

    def test_a_model_that_always_upholds_is_refused(self):
        coverage = {}
        p = panel("a", call=lambda *a, **k: answer(["upheld"] * 5))
        self.sit(p, coverage, times=8)
        self.assertEqual(len(p.calls), 6)  # one batch per pass, nothing left after six
        (row,) = coverage.values()
        self.assertEqual({k: exam.score(CASES, row)[k] for k in ("seen", "true", "false", "admitted")},
                         {"seen": 30, "true": 15, "false": 0, "admitted": False})
        self.assertEqual(exam.admitted(coverage, CASES), set())

    def test_a_provider_failure_is_not_an_answer_but_a_second_unreadable_one_is(self):
        def down(*a, **k):
            raise ProviderError("server", "x")
        coverage = {}
        self.sit(panel("a", call=down), coverage)
        self.assertEqual(coverage, {})
        garbage = panel("a", call=lambda *a, **k: Completion("bla", {}, {}))
        self.sit(garbage, coverage)
        (row,) = coverage.values()
        self.assertEqual((row["answers"], row["tries"]), ({}, 1))
        self.sit(garbage, coverage)
        self.assertEqual(set(row["answers"].values()), {exam.UNREADABLE})
        self.assertEqual(len(row["answers"]), exam.BATCH)

    def test_old_versions_are_dropped_and_no_call_is_made_out_of_time(self):
        coverage = {"exam|00000000|a/m": {"answers": {}}, "head|x": 1}
        p = panel("a")
        exam.sit(p, coverage, CASES, lambda: NOW, lambda: True)
        self.assertEqual((coverage, p.calls), ({"head|x": 1}, []))


class FakeRepo:
    def commit(self, rev):
        return "f" * 40

    def read_at(self, rng):
        return {"core/a.py": "\n".join(f"ligne {i}" for i in range(1, 200))}.get


def issue(n, body="voir core/a.py:10-12", title="[Audit] x", state="OPEN", kind="issue"):
    return {"number": n, "title": title, "body": body, "state": state, "kind": kind}


class RefuteTests(unittest.TestCase):
    def setUp(self):
        self.sent = []

        def call(p, m, env, messages, **kw):
            self.sent.append((p.id, messages[1]["content"]))
            return answer(["refuted"])
        self.panel = panel("a", "b", call=call)
        self.coverage = {f"exam|{exam.version(CASES)}|b/m": entry()}

    def refute(self, *issues, coverage=None):
        return exam.refute(self.panel, FakeRepo(), self.coverage if coverage is None else coverage,
                           {i["number"]: i for i in issues}, CASES, lambda: NOW, "origin/main")

    def test_only_an_admitted_model_reads_one_issue_per_tick_with_the_real_code(self):
        self.assertIsNone(self.refute(issue(1), coverage={}))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.refute(issue(1), issue(2)), 1)
        ((pid, prompt),) = self.sent
        self.assertEqual(pid, "b")
        self.assertIn("10: ligne 10", prompt)
        self.assertEqual((self.coverage["refute|1"]["verdict"], self.coverage["refute|1"]["main"]), ("refuted", "f" * 40))
        self.assertEqual(self.refute(issue(1), issue(2)), 2)
        self.assertIsNone(self.refute(issue(1), issue(2)))
        self.assertEqual(self.refute(issue(1, body="core/a.py:20 corrigé")), 1)  # the text changed: read again

    def test_closed_uncited_and_other_issues_are_left_alone(self):
        self.coverage["refute|5"] = {"body": "x"}
        self.assertIsNone(self.refute(issue(1, body="sans citation"), issue(2, title="autre"), issue(3, kind="pull"),
                                      issue(4, body="absent.py:3"), issue(5, state="CLOSED")))
        self.assertEqual(self.sent, [])
        self.assertNotIn("refute|5", self.coverage)


class WatchTests(unittest.TestCase):
    def test_catalogue_is_a_baseline_then_reports_changes_once_a_day_without_the_key_of_a_disabled_provider(self):
        def catalog(*free):
            return Response(200, {"data": [{"id": i, "pricing": {"prompt": "0", "completion": "0"}} for i in free]
                                  + [{"id": "payant", "pricing": {"prompt": "1", "completion": "1"}}]})
        server = FakeProvider([catalog("m", "x"), catalog("x", "y"), Response(401, {})])
        self.addCleanup(server.close)
        off = provider("off", enabled=False, base=server.base_url)
        router = Router({"off": off}, Ledger(), {"OFF_KEY": "sk-SECRET"})
        coverage = {}
        self.assertEqual(watch.look(router, coverage, NOW), [])
        self.assertEqual(coverage["catalog|off"]["ids"], ["m", "x"])
        self.assertEqual(watch.look(router, coverage, NOW + 3600), [])
        self.assertEqual(len(server.requests), 1)
        self.assertEqual(watch.look(router, coverage, NOW + 86400), [("off", ["y"], ["m"], [])])
        self.assertEqual(watch.look(router, coverage, NOW + 2 * 86400), [])  # refused: the last list is kept
        self.assertEqual(coverage["catalog|off"]["ids"], ["x", "y"])
        self.assertFalse(any(r.headers.get("Authorization") for r in server.requests))

    def test_an_enabled_provider_uses_its_key_and_lists_the_models_no_longer_served(self):
        server = FakeProvider([Response(200, {"data": [{"id": "models/m"}]})])
        self.addCleanup(server.close)
        router = Router({"on": provider("on", base=server.base_url, models=("m", "vieux"))}, Ledger(), {"ON_KEY": "k"})
        self.assertEqual(watch.look(router, {}, NOW), [("on", [], [], ["vieux"])])
        self.assertEqual(server.requests[0].headers["Authorization"], "Bearer k")
        with self.assertRaises(ProviderError):
            list_models(provider("on"), {})


if __name__ == "__main__":
    unittest.main()
