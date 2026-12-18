import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import repo_orchestrator as runtime


class FakeGateway:
    def __init__(self):
        self.calls = []

    def complete(self, role, messages, budget, usage, exclude=None):
        self.calls.append((role, messages, exclude))
        usage.calls += 1
        if role == "test_analyst":
            raise runtime.ProviderError("simulated provider outage")
        if role == "bug_hunter":
            payload = {"findings": [{
                "category": "correctness", "subject": "stale result overwrites current result",
                "summary": "A stale asynchronous response can overwrite the latest result.",
                "confidence": "medium",
                "evidence": [{"kind": "repository", "path": "src/feature.py", "line_start": 1, "line_end": 2}],
                "counter_evidence": [], "uncertainties": ["No runtime reproduction was executed."]
            }]}
            provider, model = "openrouter", "model-a"
        elif role == "independent_critic":
            payload = {"findings": [], "verdict": "challenge",
                       "counter_evidence": ["The call site may cancel stale requests."],
                       "confidence": "medium", "rationale": "A counterexample needs checking."}
            provider, model = "gemini", "model-b"
            assert exclude and all(provider != p and model != m for p, m in exclude)
        else:
            payload = {"findings": [], "map": {"modules": ["src"]}}
            provider, model = "cerebras", "model-c"
        return runtime.Completion(json.dumps(payload), provider, model, 100, 50, 0.001)


class OrchestratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = runtime.load_config()

    def test_config_has_profiles_and_valid_routes(self):
        for role in runtime.agent_registry.list_roles(enabled_only=True):
            self.assertIn(role, self.config["roles"])
        for profile in self.config["roles"].values():
            for route in profile["routes"]:
                self.assertIn(route["provider"], self.config["providers"])
                self.assertTrue(route["model"])

    def test_role_selection_is_bounded_and_adds_critic_only_for_code(self):
        roles = runtime.choose_roles("audit", ["src/a.py", "tests/test_a.py"], {"observations": {}})
        self.assertIn("bug_hunter", roles)
        self.assertIn("test_analyst", roles)
        self.assertIn("independent_critic", roles)
        self.assertNotIn("architecture_reviewer", roles)
        docs = runtime.choose_roles("audit", ["README.md"], {"observations": {}})
        self.assertNotIn("independent_critic", docs)

    def test_dry_run_never_calls_gateway(self):
        gateway = FakeGateway()
        result = runtime.Orchestrator(gateway, config=self.config).run(mission="deep", dry_run=True)
        self.assertEqual(result["status"], "planned")
        self.assertEqual(result["usage"]["calls"], 0)
        self.assertEqual(gateway.calls, [])
        self.assertTrue(result["plan"]["read_only"])
        self.assertFalse(result["plan"]["implementation_enabled"])

    def test_safe_evidence_requires_real_relative_file_and_valid_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/a.py").write_text("one\ntwo\n", encoding="utf-8")
            good = [{"kind": "repository", "path": "src/a.py", "line_start": 1, "line_end": 2}]
            self.assertTrue(runtime.safe_evidence(root, good))
            self.assertFalse(runtime.safe_evidence(root, [{"kind": "repository", "path": "../secret", "line_start": 1, "line_end": 1}]))
            self.assertFalse(runtime.safe_evidence(root, [{"kind": "repository", "path": "src/a.py", "line_start": 1, "line_end": 4}]))
            self.assertFalse(runtime.safe_evidence(root, [{"kind": "external", "url": "https://example.test"}]))

    def test_duplicate_findings_merge_provenance_and_keep_disagreement(self):
        base = {
            "category": "bug", "subject": "stale response", "summary": "A can happen.",
            "evidence": [{"kind": "repository", "path": "src/a.py", "line_start": 1, "line_end": 2}],
            "origin_role": "bug_hunter", "origin_provider": "openrouter", "origin_model": "model-a",
        }
        second = dict(base, summary="B may also happen.", origin_role="architecture_reviewer",
                      origin_provider="gemini", origin_model="model-b")
        merged = runtime.consolidate_findings([base, second])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["supporting_roles"], ["bug_hunter", "architecture_reviewer"])
        self.assertEqual(len(merged[0]["independent_confirmations"]), 1)
        self.assertEqual(len(merged[0]["contradictions"]), 1)

    def test_same_provider_or_same_model_is_not_independent(self):
        base = {"category": "bug", "subject": "x", "summary": "a",
                "evidence": [{"kind": "repository", "path": "a.py"}],
                "origin_role": "bug_hunter", "origin_provider": "openrouter", "origin_model": "same"}
        same_provider = dict(base, origin_role="test_analyst", origin_provider="openrouter", origin_model="other")
        same_model = dict(base, origin_role="test_analyst", origin_provider="gemini", origin_model="same")
        merged = runtime.consolidate_findings([base, same_provider, same_model])
        self.assertEqual(merged[0]["independent_confirmations"], [])

    def test_orchestrator_handles_partial_failure_and_challenge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = ("src/feature.py", "tests/test_feature.py", "core/app/auth/routes.py",
                     "pyproject.toml", "docs/readme.md")
            for path in paths:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature():\n    return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            ledger = runtime.engineering_intelligence.empty_ledger()
            runtime.engineering_intelligence.save_ledger(root / ".github/intelligence-ledger.json", ledger)
            gateway = FakeGateway()
            orchestrator = runtime.Orchestrator(gateway, config=self.config, root=root)
            with patch.object(runtime, "tracked_files", return_value=list(paths)), patch.object(runtime, "git_head", return_value="a" * 40):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["status"], "completed")
            self.assertTrue(any(x["role"] == "test_analyst" for x in result["errors"]))
            self.assertEqual(len(result["confrontations"]), 1)
            self.assertEqual(result["confrontations"][0]["verdict"], "challenge")
            self.assertTrue(result["confrontations"][0]["independent"])
            self.assertEqual(result["observations_persisted"], 1)
            saved = runtime.engineering_intelligence.load_ledger(root / ".github/intelligence-ledger.json")
            self.assertEqual(len(saved["observations"]), 1)
            self.assertEqual(next(iter(saved["observations"].values()))["status"], "observed")

    def test_invalid_mission_and_malformed_agent_json_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                runtime.Orchestrator(FakeGateway(), config=self.config, root=Path(tmp)).run(mission="merge")
        with self.assertRaises(ValueError):
            runtime.parse_json_object("not-json")
        with self.assertRaises(ValueError):
            runtime.parse_json_object("[]")

    def test_budget_is_checked_before_network_request(self):
        config = {
            "providers": {"test": {"base_url": "https://example.invalid/v1", "api_key_env": "TEST_KEY"}},
            "roles": {"bug_hunter": {"routes": [{
                "provider": "test", "model": "m", "input_usd_per_million": 1,
                "output_usd_per_million": 1
            }]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {"TEST_KEY": "secret"}):
            with self.assertRaises(runtime.BudgetExceeded):
                gateway.complete("bug_hunter", [{"role": "user", "content": "test"}],
                                 runtime.Budget(max_calls=0), runtime.Usage())

    def test_unpriced_routes_fail_closed_without_network(self):
        config = {
            "providers": {"test": {"base_url": "https://example.invalid/v1", "api_key_env": "TEST_KEY"}},
            "roles": {"bug_hunter": {"routes": [{
                "provider": "test", "model": "m", "input_usd_per_million": None,
                "output_usd_per_million": None
            }]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {"TEST_KEY": "secret"}), patch.object(runtime.urllib.request, "urlopen") as request:
            with self.assertRaises(runtime.ProviderError):
                gateway.complete("bug_hunter", [{"role": "user", "content": "test"}],
                                 runtime.Budget(), runtime.Usage())
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
