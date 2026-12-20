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
            provider, model = "groq", "model-c"
        return runtime.Completion(json.dumps(payload), provider, model, 100, 50)


# Live [mission-smoke] revalidation: semantic contract quarantine and immediate fallback.
class OrchestratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = runtime.load_config()

    def test_failure_report_writer_emits_parseable_json_and_real_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "failure-report.json"
            expected = {"status": "partial", "failure": {"type": "ProviderError"}}
            runtime.write_report(path, expected)
            raw = path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(raw), expected)
            self.assertTrue(raw.endswith("\n"))
            self.assertFalse(raw.endswith("\\n"))

    def test_invoke_emits_success_trace_after_reviewer_contract_acceptance(self):
        gateway = FakeGateway()
        orchestrator = runtime.Orchestrator(gateway, config=self.config)
        usage = runtime.Usage(
            mission_id="mission-trace-test",
            trace_context={
                "mission_id": "mission-trace-test",
                "finding_id": "finding-trace-test",
                "confrontation_id": "confrontation-trace-test",
                "attempt_count": 1,
                "last_attempt_id": "attempt-trace-test",
                "last_attempt": 1,
            },
        )
        usage.events.append({
            "mission_id": "mission-trace-test",
            "finding_id": "finding-trace-test",
            "confrontation_id": "confrontation-trace-test",
            "attempt_id": "attempt-trace-test",
            "role": "repository_mapper",
            "provider": "groq",
            "model": "model-c",
            "attempt": 1,
            "event": "dispatch_started",
            "status": "started",
            "http_status": None,
            "error_type": None,
            "timestamp": 1.0,
            "quota_scope": {"account": "groq:account", "model": "groq:model-c"},
            "tokens": {"prompt": None, "completion": None},
        })
        _parsed, completion = orchestrator._invoke(
            "repository_mapper", "deep", [], usage,
        )
        self.assertEqual(completion.provider, "groq")
        success = next(event for event in usage.events
                       if event.get("event") == "dispatch_succeeded")
        self.assertEqual(success["attempt_id"], "attempt-trace-test")
        self.assertEqual(success["mission_id"], "mission-trace-test")
        self.assertEqual(success["finding_id"], "finding-trace-test")
        self.assertEqual(success["confrontation_id"], "confrontation-trace-test")
        self.assertEqual(success["provider"], "groq")
        self.assertEqual(success["status"], "success")

    def test_contract_rejection_immediately_falls_back_to_new_independent_provider(self):
        class ContractFallbackGateway:
            def __init__(self):
                self.calls = []
                self.rejections = []

            def complete(self, role, messages, budget, usage, exclude=None):
                usage.calls += 1
                if role == "repository_mapper":
                    payload, provider, model = (
                        {"findings": [], "map": {"modules": ["src"]}}, "gemini", "mapper-free"
                    )
                elif role == "bug_hunter":
                    payload, provider, model = ({
                        "findings": [{
                            "category": "correctness", "subject": "stale result race",
                            "summary": "A stale asynchronous result can overwrite current state.",
                            "confidence": "high",
                            "evidence": [{"kind": "repository", "path": "src/feature.py",
                                          "line_start": 1, "line_end": 2}],
                            "counter_evidence": "Original counter-evidence supplied as text.",
                            "uncertainties": "Original uncertainty supplied as text.",
                        }]
                    }, "cloudflare", "@cf/zai-org/glm-4.7-flash")
                else:
                    reviewer_provider = "kilo" if not any(x[1] == "kilo" for x in self.calls) else "groq"
                    usage.events.append({
                        "event": "dispatch_started", "task": role,
                        "provider": reviewer_provider,
                        "model": ("liquid/lfm-3-1.7b:free" if reviewer_provider == "kilo"
                                  else "openai/gpt-oss-20b"),
                    })
                    self.calls.append((role, reviewer_provider, set(exclude or ())))
                    if self.calls[-1][1] == "kilo":
                        return runtime.Completion(
                            '{"findings":"invalid","verdict":"confirm"}',
                            "kilo", "liquid/lfm-3-1.7b:free", 30, 12
                        )
                    payload = {
                        "findings": [], "verdict": "challenge",
                        "counter_evidence": ["The call site guards stale responses."],
                        "confidence": "medium", "rationale": "The evidence indicates a race guard.",
                    }
                    provider, model = "groq", "llama-3.3-70b-versatile"
                return runtime.Completion(json.dumps(payload), provider, model, 80, 40)

            def reject_response(self, role, completion, reason, *, usage=None, details=None):
                self.rejections.append((role, completion.provider, completion.model, reason))
                usage.events.append({
                    "event": "agent_contract_rejected", "task": role,
                    "provider": completion.provider, "model": completion.model,
                    "reason": reason, "details": details,
                })

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/feature.py").write_text("def feature():\n    return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = ContractFallbackGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            with (
                patch.object(runtime, "tracked_files", return_value=["src/feature.py"]),
                patch.object(runtime, "git_head", return_value="a" * 40),
                patch.object(runtime, "choose_roles",
                             return_value=["repository_mapper", "bug_hunter", "independent_critic"]),
            ):
                result = orchestrator.run(mission="audit")

        self.assertEqual(gateway.rejections, [(
            "independent_critic", "kilo", "liquid/lfm-3-1.7b:free", "findings_not_array"
        )])
        self.assertEqual([call[1] for call in gateway.calls], ["kilo", "groq"])
        self.assertIn(("kilo", "liquid/lfm-3-1.7b:free"), gateway.calls[1][2])
        self.assertEqual(result["confrontations"][0]["critic_provider"], "groq")
        target = result["confrontations"][0]["target"]
        self.assertEqual(target["counter_evidence"], [
            "Original counter-evidence supplied as text.",
            "The call site guards stale responses.",
        ])
        self.assertEqual(target["uncertainties"], [
            "Original uncertainty supplied as text.",
            "Independent critic verdict: challenge",
        ])
        self.assertTrue(result["confrontations"][0]["independent"])
        self.assertEqual(result["confrontations"][0]["verdict"], "challenge")
        self.assertEqual(
            sum(event.get("event") == "reviewer_fallback_triggered"
                for event in result["usage"]["provider_events"]), 1
        )
        self.assertEqual(result["reviewer_metrics"]["reviewer_attempted"], 2)
        self.assertEqual(result["reviewer_metrics"]["reviewer_rejected"], 1)
        self.assertEqual(result["reviewer_metrics"]["reviewer_accepted"], 1)
        self.assertEqual(result["reviewer_metrics"]["fallback_provider"], "groq")

    def test_reviewer_never_waits_for_rate_limit_reset_before_cross_provider_fallback(self):
        self.assertFalse(runtime.reviewer_retry_requires_quota_reset([
            {"status": "rate_limited", "http_status": 429}
        ]))
        self.assertFalse(runtime.reviewer_retry_requires_quota_reset([
            {"event": "dispatch_retried", "http_status": 429}
        ]))
        self.assertFalse(runtime.reviewer_retry_requires_quota_reset([
            {"event": "agent_contract_rejected", "reason": "findings_not_array"}
        ]))
        self.assertFalse(runtime.reviewer_retry_requires_quota_reset([
            {"event": "dispatch_timeout", "reason": "TimeoutError"}
        ]))

    def test_invalid_reviewer_schema_records_provider_contract_failure(self):
        class ContractFailureGateway:
            def __init__(self):
                self.rejections = []

            def complete(self, role, messages, budget, usage, exclude=None):
                usage.calls += 1
                return runtime.Completion(
                    '{"findings":"not-an-array"}', "kilo", "kilo-auto/free", 20, 8
                )

            def reject_response(self, role, completion, reason, *, usage=None, details=None):
                self.rejections.append((role, completion.provider, completion.model, reason, details))
                usage.events.append({
                    "event": "agent_contract_rejected", "task": role,
                    "provider": completion.provider, "model": completion.model,
                    "reason": reason, "details": details,
                })

        gateway = ContractFailureGateway()
        orchestrator = runtime.Orchestrator(gateway, config=self.config)
        usage = runtime.Usage()
        with self.assertRaisesRegex(runtime.ProviderError, "findings must be an array"):
            orchestrator._invoke(
                "independent_critic", "deep", [], usage,
                extra={"subject": "test finding"},
            )
        self.assertEqual(gateway.rejections[0][:4], (
            "independent_critic", "kilo", "kilo-auto/free", "findings_not_array"
        ))
        self.assertEqual(usage.events[-1]["details"]["findings_type"], "str")
        self.assertNotIn("not-an-array", json.dumps(usage.events))

    def test_reviewer_contract_requires_findings_and_all_verdict_fields(self):
        invalid_payloads = [
            ({}, "findings_missing"),
            ({"findings": []}, "critic_verdict_invalid"),
            ({"findings": [], "verdict": "maybe", "counter_evidence": [],
              "confidence": "medium", "rationale": "Reason."}, "critic_verdict_invalid"),
            ({"findings": [], "verdict": "confirm", "counter_evidence": "text",
              "confidence": "medium", "rationale": "Reason."}, "critic_counter_evidence_invalid"),
            ({"findings": [], "verdict": "confirm", "counter_evidence": [],
              "confidence": "certain", "rationale": "Reason."}, "critic_confidence_invalid"),
            ({"findings": [], "verdict": "confirm", "counter_evidence": [],
              "confidence": "high", "rationale": " "}, "critic_rationale_missing"),
        ]
        for payload, expected_reason in invalid_payloads:
            with self.subTest(reason=expected_reason):
                class InvalidContractGateway:
                    def __init__(self):
                        self.rejections = []
                    def complete(self, role, messages, budget, usage, exclude=None):
                        usage.calls += 1
                        return runtime.Completion(
                            json.dumps(payload), "kilo", "kilo-auto/free", 20, 8
                        )
                    def reject_response(self, role, completion, reason, *, usage=None, details=None):
                        self.rejections.append((role, reason, details))
                        usage.events.append({
                            "event": "agent_contract_rejected", "task": role,
                            "provider": completion.provider, "model": completion.model,
                            "reason": reason, "details": details,
                        })
                gateway = InvalidContractGateway()
                usage = runtime.Usage()
                orchestrator = runtime.Orchestrator(gateway, config=self.config)
                with self.assertRaises(runtime.ProviderError):
                    orchestrator._invoke(
                        "independent_critic", "deep", [], usage,
                        extra={"subject": "contract test"},
                    )
                self.assertEqual(gateway.rejections[0][1], expected_reason)
                self.assertNotIn(json.dumps(payload), json.dumps(usage.events))

    def test_reviewer_contract_accepts_complete_verdict_payload(self):
        class ValidContractGateway:
            def complete(self, role, messages, budget, usage, exclude=None):
                usage.calls += 1
                return runtime.Completion(json.dumps({
                    "findings": [], "verdict": "confirm",
                    "counter_evidence": ["No counterexample found."],
                    "confidence": "high", "rationale": "The evidence is consistent.",
                }), "groq", "openai/gpt-oss-20b", 20, 16)
        result, completion = runtime.Orchestrator(
            ValidContractGateway(), config=self.config
        )._invoke("independent_critic", "deep", [], runtime.Usage(),
                  extra={"subject": "contract test"})
        self.assertEqual(result["verdict"], "confirm")
        self.assertEqual(completion.provider, "groq")

    def test_critic_prompt_reserve_is_budget_metadata_not_model_capability(self):
        config = runtime.load_config()
        critic = config["roles"]["independent_critic"]
        self.assertNotIn("min_prompt_tokens", critic["requirements"])
        self.assertEqual(critic["budget_reserve"]["min_prompt_tokens"], 4096)

    def test_config_has_profiles_and_valid_routes(self):
        for role in runtime.agent_registry.list_roles(enabled_only=True):
            self.assertIn(role, self.config["roles"])
        for profile in self.config["roles"].values():
            self.assertNotIn("routes", profile)
            self.assertTrue(profile["requirements"]["chat"])
            self.assertGreater(profile["requirements"]["min_context_tokens"], 0)

    def test_primary_budget_reserves_future_roles_dynamically_not_fixed_token_caps(self):
        budget = runtime.Budget(max_calls=12, max_prompt_tokens=40000,
                                max_completion_tokens=12000, max_total_tokens=52000)
        usage = runtime.Usage(calls=2, prompt_tokens=8000, completion_tokens=2500)
        roles = ["repository_mapper", "bug_hunter", "test_analyst",
                 "independent_critic"]
        profiles = {
            "repository_mapper": {"requirements": {"min_output_tokens": 1000}},
            "bug_hunter": {"requirements": {"min_output_tokens": 1200}},
            "test_analyst": {"requirements": {"min_output_tokens": 900}},
            "independent_critic": {"requirements": {"min_output_tokens": 512}},
        }
        allocated = runtime.allocate_primary_budget(budget, usage, roles, 0, profiles)
        self.assertEqual(allocated.max_calls, 6)  # two future specialists × two attempts + two critic attempts
        self.assertEqual(allocated.max_completion_tokens, 8876)
        self.assertEqual(allocated.max_total_tokens, 38636)
        self.assertEqual(allocated.max_prompt_tokens, 29760)

    def test_primary_budget_reserves_prompt_and_completion_for_each_critic_attempt(self):
        budget = runtime.Budget(max_calls=8, max_prompt_tokens=20000,
                                max_completion_tokens=4000, max_total_tokens=24000)
        usage = runtime.Usage()
        roles = ["repository_mapper", "independent_critic"]
        profiles = {
            "repository_mapper": {"requirements": {"min_output_tokens": 500}},
            "independent_critic": {
                "requirements": {"min_output_tokens": 512},
                "budget_reserve": {"min_prompt_tokens": 1024},
            },
        }
        one_attempt = runtime.allocate_primary_budget(
            budget, usage, roles, 0, profiles, critic_call_reserve=1
        )
        two_attempts = runtime.allocate_primary_budget(
            budget, usage, roles, 0, profiles, critic_call_reserve=2
        )
        self.assertEqual(one_attempt.max_completion_tokens, 3488)
        self.assertEqual(two_attempts.max_completion_tokens, 2976)
        self.assertEqual(one_attempt.max_prompt_tokens, 18976)
        self.assertEqual(two_attempts.max_prompt_tokens, 17952)

    def test_primary_budget_scales_critic_retry_reserve_to_provider_diversity(self):
        budget = runtime.Budget(max_calls=12, max_prompt_tokens=40000,
                                max_completion_tokens=12000, max_total_tokens=52000)
        usage = runtime.Usage(calls=0, prompt_tokens=0, completion_tokens=0)
        roles = ["repository_mapper", "independent_critic"]
        profiles = {
            "repository_mapper": {"requirements": {"min_output_tokens": 1000}},
            "independent_critic": {"requirements": {"min_output_tokens": 512}},
        }
        one_provider = runtime.allocate_primary_budget(
            budget, usage, roles, 0, profiles, critic_call_reserve=0
        )
        two_providers = runtime.allocate_primary_budget(
            budget, usage, roles, 0, profiles, critic_call_reserve=1
        )
        self.assertGreater(one_provider.max_calls, two_providers.max_calls)

    def test_primary_budget_preserves_mission_deadline(self):
        budget = runtime.Budget(max_calls=12, max_prompt_tokens=40000,
                                max_completion_tokens=12000, max_total_tokens=52000,
                                timeout_seconds=30, max_runtime_seconds=180,
                                deadline_monotonic=12345.0)
        usage = runtime.Usage()
        roles = ["repository_mapper", "independent_critic"]
        profiles = {
            "repository_mapper": {"requirements": {"min_output_tokens": 1000}},
            "independent_critic": {"requirements": {"min_output_tokens": 512}},
        }
        allocated = runtime.allocate_primary_budget(budget, usage, roles, 0, profiles)
        self.assertEqual(allocated.deadline_monotonic, 12345.0)
        self.assertEqual(allocated.max_runtime_seconds, 180)

    def test_primary_budget_releases_reserves_as_mission_progresses(self):
        budget = runtime.Budget(max_calls=12, max_prompt_tokens=40000,
                                max_completion_tokens=12000, max_total_tokens=52000)
        roles = ["repository_mapper", "bug_hunter", "test_analyst",
                 "independent_critic"]
        profiles = {
            "repository_mapper": {"requirements": {"min_output_tokens": 1000}},
            "bug_hunter": {"requirements": {"min_output_tokens": 1200}},
            "test_analyst": {"requirements": {"min_output_tokens": 900}},
            "independent_critic": {"requirements": {"min_output_tokens": 512}},
        }
        usage = runtime.Usage(calls=3, prompt_tokens=9000, completion_tokens=2500)
        first = runtime.allocate_primary_budget(budget, usage, roles, 0, profiles)
        second = runtime.allocate_primary_budget(budget, usage, roles, 1, profiles)
        self.assertGreater(second.max_calls, first.max_calls)
        self.assertGreater(second.max_completion_tokens, first.max_completion_tokens)

    def test_role_selection_is_bounded_and_adds_critic_only_for_code(self):
        roles = runtime.choose_roles("audit", ["src/a.py", "tests/test_a.py"], {"observations": {}})
        self.assertIn("bug_hunter", roles)
        self.assertIn("test_analyst", roles)
        self.assertIn("independent_critic", roles)
        self.assertNotIn("architecture_reviewer", roles)
        docs = runtime.choose_roles("audit", ["README.md"], {"observations": {}})
        self.assertNotIn("independent_critic", docs)

    def test_live_budget_is_derived_from_quota_pool_not_static_mission_caps(self):
        class DynamicGateway:
            def _discover(self, *, force=False):
                self.forced = force
                return ["route-a", "route-b"]
            def derive_quota_pool(self, records, *, role_count, max_runtime_seconds):
                self.args = (records, role_count, max_runtime_seconds)
                return {"max_calls": 41, "max_tokens": 123456,
                        "horizon_seconds": max_runtime_seconds,
                        "provider_count": 2, "model_count": 2, "providers": []}
        gateway = DynamicGateway()
        usage = runtime.Usage(calls=3, prompt_tokens=1000, completion_tokens=200)
        budget, pool = runtime.derive_runtime_budget(
            gateway, ["bug_hunter", "independent_critic"],
            {"max_runtime_seconds": 240, "timeout_seconds": 50,
             "max_calls": 1, "max_prompt_tokens": 2,
             "max_completion_tokens": 3, "max_total_tokens": 4},
            usage, deadline_monotonic=999.0,
        )
        self.assertTrue(gateway.forced)
        self.assertEqual(gateway.args, (["route-a", "route-b"], 2, 240))
        self.assertEqual(budget.max_calls, 44)
        self.assertEqual(budget.max_prompt_tokens, 124456)
        self.assertEqual(budget.max_completion_tokens, 123656)
        self.assertEqual(budget.max_total_tokens, 124656)
        self.assertEqual(budget.timeout_seconds, 50)
        self.assertEqual(budget.deadline_monotonic, 999.0)
        self.assertEqual(pool["provider_count"], 2)

    def test_live_budget_fails_closed_without_quota_discovery(self):
        with self.assertRaisesRegex(runtime.ProviderError, "verified quota discovery"):
            runtime.derive_runtime_budget(
                FakeGateway(), ["bug_hunter"],
                {"max_runtime_seconds": 300, "timeout_seconds": 60},
                runtime.Usage(),
            )

    def test_cli_fails_closed_for_legacy_live_routing(self):
        with patch.object(runtime.sys, "argv", ["repo_orchestrator.py", "--mission", "audit"]):
            with self.assertRaises(SystemExit) as raised:
                runtime.main()
        self.assertEqual(raised.exception.code, 2)

    def test_live_gateway_fails_closed_without_free_tier_and_quota_evidence(self):
        gateway = runtime.OpenAICompatibleGateway(self.config)
        with patch.object(runtime.urllib.request, "urlopen") as request:
            with self.assertRaises(runtime.ProviderError):
                gateway.complete("bug_hunter", [{"role": "user", "content": "test"}],
                                 runtime.Budget(), runtime.Usage())
            # Authenticated model discovery is allowed; inference is not.
            self.assertFalse(any(
                "/chat/completions" in call.args[0].full_url
                for call in request.call_args_list
            ))


    def test_lease_loss_stops_dispatch_before_gateway_call(self):
        gateway = FakeGateway()
        orchestrator = runtime.Orchestrator(gateway, config=self.config)
        orchestrator._lease_error = "OperationalError"
        with self.assertRaises(RuntimeError):
            orchestrator._invoke("bug_hunter", "audit", [], runtime.Usage())
        self.assertEqual(gateway.calls, [])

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
        self.assertEqual(
            runtime.finding_origin_pairs(merged[0]),
            {("openrouter", "model-a"), ("gemini", "model-b")},
        )

    def test_same_provider_or_same_model_is_not_independent(self):
        base = {"category": "bug", "subject": "x", "summary": "a",
                "evidence": [{"kind": "repository", "path": "a.py"}],
                "origin_role": "bug_hunter", "origin_provider": "openrouter", "origin_model": "same"}
        same_provider = dict(base, origin_role="test_analyst", origin_provider="openrouter", origin_model="other")
        same_model = dict(base, origin_role="test_analyst", origin_provider="gemini", origin_model="same")
        merged = runtime.consolidate_findings([base, same_provider, same_model])
        self.assertEqual(merged[0]["independent_confirmations"], [])
        self.assertEqual(
            runtime.finding_origin_pairs(merged[0]),
            {("openrouter", "same"), ("openrouter", "other"), ("gemini", "same")},
        )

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
            orchestrator = runtime.Orchestrator(gateway, config=self.config, budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000, max_completion_tokens=100000, max_total_tokens=200000), root=root)
            with patch.object(runtime, "tracked_files", return_value=list(paths)), patch.object(runtime, "git_head", return_value="a" * 40):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["status"], "partial")
            mapper_call = next(call for call in gateway.calls if call[0] == "repository_mapper")
            mapper_payload = json.loads(mapper_call[1][1]["content"])
            self.assertIn("repository_file_inventory", mapper_payload)
            self.assertEqual(mapper_payload["repository_file_inventory"], list(paths))
            self.assertTrue(any(x["role"] == "test_analyst" for x in result["errors"]))
            self.assertEqual(len(result["confrontations"]), 1)
            self.assertEqual(result["confrontations"][0]["verdict"], "challenge")
            self.assertEqual(result["confrontations"][0]["status"], "refuted")
            self.assertTrue(result["confrontations"][0]["independent"])
            self.assertEqual(result["observations_persisted"], 1)
            saved = runtime.engineering_intelligence.load_ledger(root / ".github/intelligence-ledger.json")
            self.assertEqual(len(saved["observations"]), 1)
            self.assertEqual(next(iter(saved["observations"].values()))["status"], "observed")
            self.assertEqual(saved["repository_map"]["data"]["modules"], ["src"])

    def test_every_selected_finding_gets_independent_provider_review(self):
        class TwoFindingSameModelGateway(FakeGateway):
            def complete(self, role, messages, budget, usage, exclude=None):
                if role == "bug_hunter":
                    completion = super().complete(role, messages, budget, usage, exclude)
                    payload = json.loads(completion.text)
                    second = dict(payload["findings"][0])
                    second["subject"] = "second independent defect"
                    second["summary"] = "A second defect requires a separate review."
                    payload["findings"].append(second)
                    return runtime.Completion(
                        json.dumps(payload), completion.provider, completion.model,
                        completion.prompt_tokens, completion.completion_tokens,
                    )
                if role == "independent_critic":
                    self.calls.append((role, messages, exclude))
                    usage.calls += 1
                    # Same model identifier is valid independence when the
                    # provider boundary differs from the finding's origin.
                    self.assert_excluded_origin = exclude == {("openrouter", "model-a")}
                    return runtime.Completion(
                        json.dumps({"findings": [], "verdict": "confirm",
                                    "counter_evidence": [], "confidence": "medium",
                                    "rationale": "Reviewed independently."}),
                        "gemini", "model-a", 100, 50,
                    )
                return super().complete(role, messages, budget, usage, exclude)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = ("src/feature.py", "tests/test_feature.py")
            for path in paths:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature(): return True\\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = TwoFindingSameModelGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            with patch.object(runtime, "tracked_files", return_value=list(paths)), \
                 patch.object(runtime, "git_head", return_value="e" * 40):
                result = orchestrator.run(mission="audit")
            reviews = [item for item in result["confrontations"] if item.get("independent")]
            self.assertEqual(result["reviewer_targets"], 2)
            self.assertEqual(result["reviewer_completed"], 2)
            self.assertTrue(result["reviewer_coverage_complete"])
            self.assertEqual(len(reviews), 2)
            self.assertEqual(len([call for call in gateway.calls
                                  if call[0] == "independent_critic"]), 2)
            self.assertTrue(gateway.assert_excluded_origin)
            self.assertTrue(all(item["critic_provider"] == "gemini"
                                for item in reviews))
            self.assertEqual(result["reviewer_metrics"]["reviewer_accepted"], 2)
            self.assertEqual(result["reviewer_metrics"]["reviewer_rejected"], 0)
            self.assertEqual(result["reviewer_metrics"]["reviewer_coverage"], 1.0)
            self.assertTrue(result["reviewer_metrics"]["reviewer_independent"])

    def test_reviewer_failure_preserves_successful_specialists_and_returns_partial(self):
        class ReviewerBudgetFailureGateway(FakeGateway):
            def complete(self, role, messages, budget, usage, exclude=None):
                if role == "independent_critic":
                    self.calls.append((role, messages, exclude))
                    usage.calls += 1
                    raise runtime.BudgetExceeded("simulated reviewer budget exhaustion")
                return super().complete(role, messages, budget, usage, exclude)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = ("src/feature.py", "tests/test_feature.py")
            for path in paths:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature(): return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = ReviewerBudgetFailureGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            with (
                patch.object(runtime, "tracked_files", return_value=list(paths)),
                patch.object(runtime, "git_head", return_value="c" * 40),
            ):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["status"], "partial")
            self.assertEqual(len(result["agent_results"]), 2)
            self.assertTrue(result["confrontations"])
            self.assertTrue(all(x["status"] == "not_executed" for x in result["confrontations"]))
            self.assertTrue(any(x["error_type"] == "BudgetExceeded" for x in result["errors"]))

    def test_reviewer_skips_confrontations_when_live_quota_pool_is_empty(self):
        class EmptyReviewerQuotaGateway(FakeGateway):
            def _discover(self, force=False):
                return [type("Record", (), {"provider_id": provider})()
                        for provider in ("groq", "gemini", "kilo")]
            def _healthy_records(self, role=None):
                return self._discover()
            def derive_quota_pool(self, records, *, role_count, max_runtime_seconds):
                return {"max_calls": 0, "max_tokens": 0, "provider_count": 0}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = ("src/feature.py", "tests/test_feature.py")
            for path in paths:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature(): return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = EmptyReviewerQuotaGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            with patch.object(runtime, "tracked_files", return_value=list(paths)), \
                 patch.object(runtime, "git_head", return_value="b" * 40):
                result = orchestrator.run(mission="audit")
            critic_calls = [call for call in gateway.calls if call[0] == "independent_critic"]
            self.assertEqual(critic_calls, [])
            self.assertTrue(result["confrontations"])
            self.assertTrue(all(item.get("status") == "not_executed"
                                for item in result["confrontations"]))
            self.assertTrue(any(event.get("event") == "reviewer_reserve_adjusted"
                                and event.get("planned_confrontations") == 0
                                for event in result["usage"]["provider_events"]))

    def test_specialists_execute_serially_to_protect_reviewer_deadline(self):
        import threading
        import time

        class ConcurrentGateway:
            def __init__(self):
                self.lock = threading.Lock()
                self.active = 0
                self.maximum_active = 0

            def complete(self, role, messages, budget, usage, exclude=None):
                with self.lock:
                    self.active += 1
                    self.maximum_active = max(self.maximum_active, self.active)
                time.sleep(0.08)
                with self.lock:
                    self.active -= 1
                payload = {"findings": [], "map": {"modules": ["src"]}} if role == "repository_mapper" else {"findings": []}
                usage.calls += 1
                return runtime.Completion(json.dumps(payload), "groq", f"model-{role}", 100, 40)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/feature.py").write_text("def feature(): return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = ConcurrentGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=12, max_prompt_tokens=30000,
                                      max_completion_tokens=30000, max_total_tokens=30000),
                root=root,
            )
            with patch.object(runtime, "tracked_files", return_value=["src/feature.py"]), \
                 patch.object(runtime, "git_head", return_value="a" * 40), \
                 patch.object(runtime, "choose_roles", return_value=["repository_mapper", "bug_hunter"]):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(gateway.maximum_active, 1)
            self.assertEqual({item["role"] for item in result["agent_results"]},
                             {"repository_mapper", "bug_hunter"})
            event_names = {item.get("event") for item in result["usage"]["provider_events"]}
            self.assertTrue({"task_graph_created", "task_ready", "task_dispatched",
                             "worker_started", "worker_completed",
                             "budget_reservation_created", "budget_reservation_settled",
                             "scheduler_rebalanced"}.issubset(event_names))

    def test_invalid_mission_and_malformed_agent_json_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                runtime.Orchestrator(FakeGateway(), config=self.config, root=Path(tmp)).run(mission="merge")
        with self.assertRaises(ValueError):
            runtime.parse_json_object("not-json")
        with self.assertRaises(ValueError):
            runtime.parse_json_object("[]")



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
            orchestrator = runtime.Orchestrator(gateway, config=self.config, budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000, max_completion_tokens=100000, max_total_tokens=200000), root=root)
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
            orchestrator = runtime.Orchestrator(gateway, config=self.config, budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000, max_completion_tokens=100000, max_total_tokens=200000), root=root)
            with patch.object(runtime, "tracked_files", return_value=["src/feature.py"]), patch.object(runtime, "git_head", return_value="d" * 40):
                result = orchestrator.run(mission="audit")
            self.assertEqual(result["confrontations"][0]["verdict"], "unavailable")
            self.assertFalse(result["confrontations"][0]["independent"])
            self.assertEqual(result["primary_summary"]["critic_unavailable"], 1)

    def test_config_rejects_hardcoded_model_routes(self):
        config = json.loads(json.dumps(self.config))
        config["roles"]["bug_hunter"]["routes"] = [{"provider": "groq", "model": "static-id"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                runtime.load_config(path)

    def test_config_accepts_omitted_static_budget_caps(self):
        config = json.loads(json.dumps(self.config))
        for mission in config["missions"].values():
            for field in ("max_calls", "max_prompt_tokens", "max_completion_tokens", "max_total_tokens"):
                mission.pop(field, None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            loaded = runtime.load_config(path)
        self.assertNotIn("max_calls", loaded["missions"]["deep"])

    def test_config_rejects_zero_call_budget(self):
        config = json.loads(json.dumps(self.config))
        config["missions"]["audit"]["max_calls"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                runtime.load_config(path)


    def test_invalid_provider_json_is_classified_as_provider_response_failure(self):
        class InvalidJsonGateway:
            def complete(self, role, messages, budget, usage, exclude=None):
                usage.calls += 1
                return runtime.Completion("not-json", "groq", "free-model", 10, 2)

        orchestrator = runtime.Orchestrator(InvalidJsonGateway(), config=self.config)
        with self.assertRaisesRegex(runtime.ProviderError, "provider returned invalid JSON"):
            orchestrator._invoke("bug_hunter", "audit", [], runtime.Usage())

    def test_software_value_error_in_critic_is_not_downgraded_to_unavailable(self):
        class BrokenCriticGateway(FakeGateway):
            def complete(self, role, messages, budget, usage, exclude=None):
                if role == "independent_critic":
                    raise ValueError("reproducible reviewer adapter bug")
                return super().complete(role, messages, budget, usage, exclude)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ("src/feature.py", "tests/test_feature.py"):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature():\n    return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            orchestrator = runtime.Orchestrator(
                BrokenCriticGateway(), config=self.config,
                budget=runtime.Budget(max_calls=20, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            with (
                patch.object(runtime, "tracked_files",
                             return_value=["src/feature.py", "tests/test_feature.py"]),
                patch.object(runtime, "git_head", return_value="e" * 40),
                patch.object(runtime, "choose_roles",
                             return_value=["repository_mapper", "bug_hunter", "independent_critic"]),
            ):
                with self.assertRaisesRegex(ValueError, "reproducible reviewer adapter bug"):
                    orchestrator.run(mission="audit")

    def test_primary_scheduler_reserves_fallback_for_every_admitted_specialist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ("src/feature.py", "tests/test_feature.py"):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("def feature():\n    return True\n", encoding="utf-8")
            (root / ".github").mkdir()
            runtime.engineering_intelligence.save_ledger(
                root / ".github/intelligence-ledger.json",
                runtime.engineering_intelligence.empty_ledger(),
            )
            gateway = FakeGateway()
            orchestrator = runtime.Orchestrator(
                gateway, config=self.config,
                budget=runtime.Budget(max_calls=10, max_prompt_tokens=100000,
                                      max_completion_tokens=100000, max_total_tokens=200000),
                root=root,
            )
            roles = ["repository_mapper", "bug_hunter", "test_analyst",
                     "documentation_auditor", "independent_critic"]
            with patch.object(runtime, "tracked_files",
                              return_value=["src/feature.py", "tests/test_feature.py"]), \
                 patch.object(runtime, "git_head", return_value="f" * 40), \
                 patch.object(runtime, "choose_roles", return_value=roles):
                result = orchestrator.run(mission="audit")
            reservations = [
                event for event in result["usage"]["provider_events"]
                if event.get("event") == "budget_reservation_created"
            ]
            self.assertEqual(len(reservations), 3)
            self.assertTrue(all(2 <= event["calls"] <= 4 for event in reservations))
            self.assertEqual(orchestrator.last_usage.calls, result["usage"]["calls"])
            self.assertTrue(any(event.get("reason") == "primary_fallback_reserve_exhausted"
                                for event in result["usage"]["provider_events"]))

    def test_reviewer_target_selection_prefers_distinct_origin_providers(self):
        groq_first = {"subject": "groq finding A", "origin_provider": "groq"}
        groq_second = {"subject": "groq finding B", "origin_provider": "groq"}
        gemini = {"subject": "gemini finding", "origin_provider": "gemini"}
        selected = runtime.select_reviewer_findings(
            [groq_first, groq_second, gemini], limit=2
        )
        self.assertEqual(selected, [groq_first, gemini])

    def test_reviewer_target_selection_fills_when_only_one_origin_provider_exists(self):
        first = {"subject": "finding A", "origin_provider": "groq"}
        second = {"subject": "finding B", "origin_provider": "groq"}
        third = {"subject": "finding C", "origin_provider": "groq"}
        self.assertEqual(
            runtime.select_reviewer_findings([first, second, third], limit=2),
            [first, second],
        )


if __name__ == "__main__":
    unittest.main()

# Live mission marker: validate quota-aware reviewer reserve against current free-tier availability.

# Live [mission-smoke] marker: exercise the post-hardening cross-provider critic path.
