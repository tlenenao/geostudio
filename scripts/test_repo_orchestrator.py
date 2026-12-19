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

    def test_config_exposes_ovh_only_as_anonymous_free_route(self):
        provider = self.config["providers"]["ovh"]
        self.assertTrue(provider["allow_anonymous"])
        self.assertEqual(provider["base_url"], "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1")
        self.assertNotIn("api_key_env", provider)
        self.assertEqual(provider["enable_env"], "ENABLE_OVH_FREE")
        for profile in self.config["roles"].values():
            route = next(x for x in profile["routes"] if x["provider"] == "ovh")
            self.assertEqual(route["model"], "gpt-oss-20b")
            self.assertEqual(route["input_usd_per_million"], 0.0)
            self.assertEqual(route["output_usd_per_million"], 0.0)

    def test_ovh_gateway_call_is_anonymous_and_free(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":3,"completion_tokens":2}}'
        config = {
            "providers": {"ovh": {
                "base_url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
                "allow_anonymous": True, "enable_env": "ENABLE_OVH_FREE"
            }},
            "roles": {"bug_hunter": {"max_completion_tokens": 10, "routes": [{
                "provider": "ovh", "model": "gpt-oss-20b",
                "input_usd_per_million": 0.0, "output_usd_per_million": 0.0
            }]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        usage = runtime.Usage()
        with patch.dict(runtime.os.environ, {"ENABLE_OVH_FREE": "true"}, clear=True), patch.object(
            runtime.urllib.request, "urlopen", return_value=Response()
        ) as request:
            completion = gateway.complete("bug_hunter", [{"role":"user","content":"hello"}],
                                          runtime.Budget(), usage)
        req = request.call_args.args[0]
        self.assertEqual(completion.provider, "ovh")
        self.assertIsNone(req.get_header("Authorization"))
        self.assertEqual(req.full_url, "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions")
        self.assertEqual(usage.estimated_cost_usd, 0.0)

    def test_ovh_anonymous_gateway_requires_enable_flag(self):
        config = {
            "providers": {"ovh": {
                "base_url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
                "allow_anonymous": True, "enable_env": "ENABLE_OVH_FREE"
            }},
            "roles": {"bug_hunter": {"routes": [{
                "provider": "ovh", "model": "gpt-oss-20b",
                "input_usd_per_million": 0.0, "output_usd_per_million": 0.0
            }]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {}, clear=True), patch.object(
            runtime.urllib.request, "urlopen"
        ) as request:
            with self.assertRaises(runtime.ProviderError):
                gateway.complete("bug_hunter", [{"role":"user","content":"hello"}],
                                 runtime.Budget(), runtime.Usage())
            request.assert_not_called()

    def test_ovh_local_rate_limit_caps_two_requests_per_minute_per_model(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":3,"completion_tokens":2}}'
        config = {
            "providers": {"ovh": {
                "base_url": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
                "allow_anonymous": True, "enable_env": "ENABLE_OVH_FREE"
            }},
            "roles": {"bug_hunter": {"max_completion_tokens": 10, "routes": [{
                "provider": "ovh", "model": "gpt-oss-20b",
                "input_usd_per_million": 0.0, "output_usd_per_million": 0.0
            }]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {"ENABLE_OVH_FREE": "true"}, clear=True), patch.object(
            runtime.urllib.request, "urlopen", side_effect=[Response(), Response()]
        ) as request:
            gateway.complete("bug_hunter", [{"role":"user","content":"hello"}],
                             runtime.Budget(), runtime.Usage())
            gateway.complete("bug_hunter", [{"role":"user","content":"hello"}],
                             runtime.Budget(), runtime.Usage())
            usage = runtime.Usage()
            with self.assertRaises(runtime.ProviderError):
                gateway.complete("bug_hunter", [{"role":"user","content":"hello"}],
                                 runtime.Budget(), usage)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(usage.events[0]["status"], "provider_rate_limited_local")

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
        self.assertIn("repository_mapper", result["plan"]["role_contexts"])
        self.assertGreater(result["plan"]["inventory_count"], 0)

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
        self.assertEqual(merged[0]["contradictions"][0]["provider"], "gemini")
        self.assertEqual(merged[0]["contradictions"][0]["model"], "model-b")
        self.assertEqual(merged[0]["independent_confirmations"][0]["evidence"], second["evidence"])
        self.assertEqual(merged[0]["contradictions"][0]["evidence"], second["evidence"])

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
            self.assertEqual(result["status"], "partial")
            mapper_payload = json.loads(gateway.calls[0][1][1]["content"])
            self.assertIn("repository_file_inventory", mapper_payload)
            self.assertEqual(mapper_payload["repository_file_inventory"], list(paths))
            self.assertTrue(any(x["role"] == "test_analyst" for x in result["errors"]))
            self.assertEqual(len(result["confrontations"]), 1)
            self.assertEqual(result["confrontations"][0]["verdict"], "challenge")
            self.assertTrue(result["confrontations"][0]["independent"])
            self.assertEqual(result["observations_persisted"], 1)
            saved = runtime.engineering_intelligence.load_ledger(root / ".github/intelligence-ledger.json")
            self.assertEqual(len(saved["observations"]), 1)
            self.assertEqual(next(iter(saved["observations"].values()))["status"], "observed")
            self.assertEqual(saved["repository_map"]["data"]["modules"], ["src"])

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

    def test_implementation_proposer_requires_triaged_or_accepted_memory(self):
        files = ["src/a.py"]
        observed = {"observations": {"one": {"status": "observed"}}}
        self.assertNotIn("implementation_proposer", runtime.choose_roles("engineering", files, observed))
        triaged = {"observations": {"one": {"status": "triaged"}}}
        self.assertIn("implementation_proposer", runtime.choose_roles("engineering", files, triaged))

    def test_audit_role_selection_reserves_room_for_critic(self):
        files = ["src/a.py", "core/app/auth/routes.py", "pyproject.toml", "docs/readme.md"]
        roles = runtime.choose_roles("audit", files, {"observations": {}})
        self.assertLessEqual(len([x for x in roles if x != "independent_critic"]), 4)
        self.assertIn("independent_critic", roles)

    def test_memory_context_carries_prior_decisions(self):
        ledger = {"observations": {"a": {
            "id": "a", "role": "bug_hunter", "category": "bug", "subject": "known issue",
            "summary": "Previously observed.", "status": "rejected",
            "decision": {"actor": "human", "rationale": "Not reproducible"},
            "evidence": [{"kind": "repository", "path": "src/a.py"}],
            "updated_at": "2026-12-18T10:00:00Z"
        }}}
        memory = runtime.memory_context(ledger, [{"path": "src/a.py", "content": "code"}])
        self.assertEqual(memory[0]["status"], "rejected")
        self.assertEqual(memory[0]["decision"]["actor"], "human")

    def test_gateway_falls_back_after_timeout_and_tracks_attempts(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":3,"completion_tokens":2}}'

        config = {
            "providers": {
                "one": {"base_url": "https://one.invalid/v1", "api_key_env": "ONE_KEY"},
                "two": {"base_url": "https://two.invalid/v1", "api_key_env": "TWO_KEY"}
            },
            "roles": {"bug_hunter": {"max_completion_tokens": 10, "routes": [
                {"provider": "one", "model": "model-one", "input_usd_per_million": 1, "output_usd_per_million": 2},
                {"provider": "two", "model": "model-two", "input_usd_per_million": 1, "output_usd_per_million": 2}
            ]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        usage = runtime.Usage()
        with patch.dict(runtime.os.environ, {"ONE_KEY": "one", "TWO_KEY": "two"}), patch.object(
            runtime.urllib.request, "urlopen", side_effect=[TimeoutError(), Response()]
        ) as request:
            answer = gateway.complete("bug_hunter", [{"role": "user", "content": "hello"}],
                                      runtime.Budget(), usage)
        self.assertEqual(answer.provider, "two")
        self.assertEqual(usage.calls, 2)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(usage.events[0]["status"], "provider_error")
        self.assertGreater(usage.prompt_tokens, 3)

    def test_gateway_stops_fallback_when_call_budget_is_exhausted(self):
        config = {
            "providers": {
                "one": {"base_url": "https://one.invalid/v1", "api_key_env": "ONE_KEY"},
                "two": {"base_url": "https://two.invalid/v1", "api_key_env": "TWO_KEY"}
            },
            "roles": {"bug_hunter": {"routes": [
                {"provider": "one", "model": "one", "input_usd_per_million": 1, "output_usd_per_million": 1},
                {"provider": "two", "model": "two", "input_usd_per_million": 1, "output_usd_per_million": 1}
            ]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {"ONE_KEY": "one", "TWO_KEY": "two"}), patch.object(
            runtime.urllib.request, "urlopen", side_effect=TimeoutError()
        ) as request:
            with self.assertRaises(runtime.BudgetExceeded):
                gateway.complete("bug_hunter", [{"role": "user", "content": "hello"}],
                                 runtime.Budget(max_calls=1), runtime.Usage())
        self.assertEqual(request.call_count, 1)

    def test_gateway_excludes_same_provider_or_same_model_for_independence(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":2,"completion_tokens":1}}'

        config = {
            "providers": {
                "origin": {"base_url": "https://origin.invalid/v1", "api_key_env": "ORIGIN_KEY"},
                "other": {"base_url": "https://other.invalid/v1", "api_key_env": "OTHER_KEY"}
            },
            "roles": {"independent_critic": {"routes": [
                {"provider": "origin", "model": "different", "input_usd_per_million": 1, "output_usd_per_million": 1},
                {"provider": "other", "model": "origin-model", "input_usd_per_million": 1, "output_usd_per_million": 1},
                {"provider": "other", "model": "independent-model", "input_usd_per_million": 1, "output_usd_per_million": 1}
            ]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        with patch.dict(runtime.os.environ, {"ORIGIN_KEY": "x", "OTHER_KEY": "y"}), patch.object(
            runtime.urllib.request, "urlopen", return_value=Response()
        ) as request:
            result = gateway.complete("independent_critic", [{"role": "user", "content": "test"}],
                                      runtime.Budget(), runtime.Usage(),
                                      exclude={("origin", "origin-model")})
        self.assertEqual(result.provider, "other")
        self.assertEqual(result.model, "independent-model")
        self.assertEqual(request.call_count, 1)

    def test_critic_counter_evidence_is_retained_in_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "src/feature.py"
            target.parent.mkdir(parents=True)
            target.write_text("def feature():" + chr(10) + "    return True" + chr(10), encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json", runtime.engineering_intelligence.empty_ledger()
            )
            gateway = FakeGateway()
            paths = ["src/feature.py", "tests/test_feature.py"]
            (root / "tests").mkdir()
            (root / "tests/test_feature.py").write_text("def test_feature():" + chr(10) + "    assert True" + chr(10), encoding="utf-8")
            orchestrator = runtime.Orchestrator(gateway, config=self.config, root=root)
            with patch.object(runtime, "tracked_files", return_value=paths), patch.object(runtime, "git_head", return_value="b" * 40):
                result = orchestrator.run(mission="audit")
            item = next(iter(runtime.engineering_intelligence.load_ledger(
                root / ".github/intelligence-ledger.json"
            )["observations"].values()))
            self.assertIn("The call site may cancel stale requests.", item["counter_evidence"])
            self.assertIn("Independent critic verdict: challenge", item["uncertainties"])
            self.assertEqual(result["primary_summary"]["critic_challenges"], 1)
            self.assertEqual(runtime.engineering_intelligence.load_ledger(
                root / ".github/intelligence-ledger.json"
            )["repository_map"]["data"]["modules"], ["src"])

    def test_ledger_persists_corroborations_and_contradictions(self):
        ledger = runtime.engineering_intelligence.empty_ledger()
        evidence = [{"kind": "repository", "path": "src/a.py", "line_start": 1, "line_end": 1}]
        corroboration = {"role": "test_analyst", "provider": "gemini", "model": "model-b"}
        contradiction = {"role": "architecture_reviewer", "provider": "nvidia",
                         "model": "model-c", "summary": "The caller prevents this state."}
        item = runtime.engineering_intelligence.record_observation(
            ledger, role="bug_hunter", category="bug", subject="race", summary="Race possible",
            commit="c" * 40, evidence=evidence, corroborations=[corroboration],
            contradictions=[contradiction],
        )
        runtime.engineering_intelligence.validate_ledger(ledger)
        self.assertEqual(item["corroborations"], [corroboration])
        self.assertEqual(item["contradictions"], [contradiction])

    def test_unavailable_independent_critic_is_explicit_not_confirmation(self):
        class NoCriticGateway(FakeGateway):
            def complete(self, role, messages, budget, usage, exclude=None):
                if role == "independent_critic":
                    raise runtime.ProviderError("no independent route available")
                return super().complete(role, messages, budget, usage, exclude)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/feature.py").write_text("one" + chr(10) + "two" + chr(10), encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json", runtime.engineering_intelligence.empty_ledger()
            )
            gateway = NoCriticGateway()
            orchestrator = runtime.Orchestrator(gateway, config=self.config, root=root)
            with patch.object(runtime, "tracked_files", return_value=["src/feature.py"]), patch.object(runtime, "git_head", return_value="d" * 40):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["confrontations"][0]["verdict"], "unavailable")
            self.assertFalse(result["confrontations"][0]["independent"])
            self.assertEqual(result["primary_summary"]["critic_unavailable"], 1)

    def test_config_rejects_negative_model_price(self):
        config = json.loads(json.dumps(self.config))
        config["roles"]["bug_hunter"]["routes"][0]["input_usd_per_million"] = -1
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                runtime.load_config(path)

    def test_config_rejects_zero_call_budget(self):
        config = json.loads(json.dumps(self.config))
        config["missions"]["audit"]["max_calls"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                runtime.load_config(path)


if __name__ == "__main__":
    unittest.main()
