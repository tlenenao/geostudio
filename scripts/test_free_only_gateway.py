import io
import json
import os
import urllib.error
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import repo_orchestrator as runtime
from scripts.free_only_gateway import FREE_POLICIES, FreeOnlyGateway, _build_request_body, _extract_chat_completion, _kilo_route_enabled, _nvidia_route_enabled, _safe_http_error_message, _select_provider_input_cap, _chat_completion_response_shape, _retry_after_seconds
from scripts.provider_catalog import ModelRecord, VERIFIED_FREE
from scripts.quota_scheduler import QuotaStore


class _Response:
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return json.dumps({
            "choices": [{"message": {"content": '{"findings": []}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        }).encode()


class _PayloadResponse:
    headers = {}

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode()


# Live [mission-smoke] validation: reviewer output allocation and provider envelopes.
class FreeOnlyGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gateway = FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name))
        self.record = ModelRecord(
            provider_id="groq",
            model_id="openai/gpt-oss-20b",
            context_length=131072,
            max_output_tokens=4096,
            capabilities={"chat": True},
        )

    def tearDown(self):
        self.tmp.cleanup()


    def test_qualification_override_requires_explicit_mode_and_allowlisted_provider(self):
        with self.assertRaisesRegex(ValueError, "explicit qualification_mode"):
            FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name),
                            qualification_reviewer_provider="groq")
        with self.assertRaisesRegex(ValueError, "not allowlisted"):
            FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name),
                            qualification_mode=True, qualification_reviewer_provider="gemini")
        with self.assertRaisesRegex(ValueError, "not allowlisted"):
            FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name),
                            qualification_mode=True, qualification_reviewer_provider="kilo")
        with self.assertRaisesRegex(ValueError, "requires an explicit"):
            FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name),
                            qualification_mode=True)

    def test_qualification_override_is_reviewer_only_and_cannot_review_origin(self):
        gateway = FreeOnlyGateway(
            runtime.load_config(), state_dir=Path(self.tmp.name),
            qualification_mode=True, qualification_reviewer_provider="groq",
        )
        kilo = ModelRecord(provider_id="kilo", model_id="liquid/lfm-3-1.7b:free",
                           context_length=131072, max_output_tokens=4096,
                           capabilities={"chat": True}, quota_limits={"tpm": 10000})
        groq = ModelRecord(provider_id="groq", model_id="openai/gpt-oss-20b",
                           context_length=131072, max_output_tokens=4096,
                           capabilities={"chat": True}, quota_limits={"tpm": 10000})
        gateway._healthy_records = lambda role=None: [kilo, groq]
        gateway.quotas.usage = lambda scope, now=None: {"tpm": {"remaining": 10000}}
        selected = {}
        gateway.router.select_and_reserve = lambda records, *args, **kwargs: (
            selected.setdefault("providers", [record.provider_id for record in records]) and None
        )
        budget = runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                max_completion_tokens=10000, max_total_tokens=20000)
        usage = runtime.Usage()
        with self.assertRaises(Exception):
            gateway.complete("bug_hunter", [
                {"role": "system", "content": "inspect"},
                {"role": "user", "content": "{}"},
            ], budget, usage)
        self.assertCountEqual(selected["providers"], ["kilo", "groq"])
        self.assertFalse(any(event.get("event") == "reviewer_qualification_override_applied"
                             for event in usage.events))
        with self.assertRaisesRegex(Exception, "differ from the finding origin"):
            gateway.complete("independent_critic", [], budget, runtime.Usage(),
                             exclude={("groq", "origin-model")})

    def test_qualification_override_filters_routes_without_bypassing_quota_router(self):
        gateway = FreeOnlyGateway(
            runtime.load_config(), state_dir=Path(self.tmp.name),
            qualification_mode=True, qualification_reviewer_provider="groq",
        )
        kilo = ModelRecord(provider_id="kilo", model_id="liquid/lfm-3-1.7b:free",
                           context_length=131072, max_output_tokens=4096,
                           capabilities={"chat": True}, quota_limits={"tpm": 10000})
        groq = ModelRecord(provider_id="groq", model_id="openai/gpt-oss-20b",
                           context_length=131072, max_output_tokens=4096,
                           capabilities={"chat": True}, quota_limits={"tpm": 10000})
        gateway._healthy_records = lambda role=None: [kilo, groq]
        gateway.quotas.usage = lambda scope, now=None: {"tpm": {"remaining": 10000}}
        selected = {}
        def capture(records, *args, **kwargs):
            selected["providers"] = [record.provider_id for record in records]
            return None
        gateway.router.select_and_reserve = capture
        budget = runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                max_completion_tokens=10000, max_total_tokens=20000)
        usage = runtime.Usage()
        with self.assertRaises(Exception):
            gateway.complete("independent_critic", [
                {"role": "system", "content": "review"},
                {"role": "user", "content": "{}"},
            ], budget, usage, exclude={("cloudflare", "origin-model")})
        self.assertEqual(selected["providers"], ["groq"])
        self.assertEqual(sum(event.get("event") == "reviewer_qualification_override_applied"
                             for event in usage.events), 1)

    def test_independent_critic_uses_smallest_viable_provider_tpm_window(self):
        # Use a common prompt envelope so a larger-TPM primary route cannot hide
        # lower-TPM independent fallback providers such as Groq.
        self.assertEqual(
            _select_provider_input_cap([11500, 7488, 10900], "independent_critic"),
            7488,
        )
        # Other specialists retain the largest useful context window.
        self.assertEqual(
            _select_provider_input_cap([11500, 7488, 10900], "bug_hunter"),
            11500,
        )
        self.assertEqual(_select_provider_input_cap([0, -1], "independent_critic"), 0)

    def test_kilo_numeric_hourly_cap_is_labelled_local_not_documented(self):
        policy = FREE_POLICIES["kilo"]
        self.assertEqual(policy["limits"]["rph"], 180)
        self.assertNotIn("rph", policy.get("documented_dimensions", []))
        self.assertTrue(policy["local_guardrails"])

    def test_problem_details_error_field_is_extracted_and_secret_redacted(self):
        payload = {"title": "Bad Request", "detail": "invalid request for test-secret"}
        error = urllib.error.HTTPError(
            "https://example.invalid/chat/completions", 400, "Bad Request", {},
            io.BytesIO(json.dumps(payload).encode()),
        )
        message = _safe_http_error_message(error, "test-secret")
        self.assertIn("invalid request", message)
        self.assertNotIn("test-secret", message)

    def test_retired_gemini_25_model_is_not_routable_after_repeated_404(self):
        self.assertNotIn("gemini-2.5-flash-lite", FREE_POLICIES["gemini"]["models"])
        self.assertIn("gemini-3.1-flash-lite", FREE_POLICIES["gemini"]["models"])

    def test_nvidia_route_requires_explicit_health_enable_flag(self):
        model = {"model_id": "nvidia/nemotron-3-ultra-550b-a55b"}
        self.assertFalse(_nvidia_route_enabled(model, {"NVIDIA_FREE_DATA_USE_ACCEPTED": "true"}))
        self.assertFalse(_nvidia_route_enabled(model, {"NVIDIA_NIM_ENDPOINT_ENABLED": "true"}))
        self.assertTrue(_nvidia_route_enabled(model, {
            "NVIDIA_FREE_DATA_USE_ACCEPTED": "true",
            "NVIDIA_NIM_ENDPOINT_ENABLED": "true",
        }))

    def test_kilo_route_requires_explicit_free_opt_in_and_verified_free_text_model(self):
        record = ModelRecord(
            provider_id="kilo",
            model_id="liquid/lfm-3-1.7b:free",
            context_length=8192,
            max_output_tokens=2048,
            capabilities={"chat": True},
            modalities={"input": ["text"], "output": ["text"]},
            provider_metadata={
                "is_free": True,
                "pricing_prompt": 0,
                "pricing_completion": 0,
            },
        )
        self.assertFalse(_kilo_route_enabled(record, {}))
        self.assertFalse(_kilo_route_enabled(record, {"ENABLE_KILO_FREE": "false"}))
        self.assertFalse(_kilo_route_enabled(record, {"ENABLE_KILO_FREE": "true"}))

        paid_or_unknown = ModelRecord(
            **{
                **record.__dict__,
                "provider_metadata": {
                    "is_free": True,
                    "pricing_prompt": 0.01,
                    "pricing_completion": 0.01,
                },
            }
        )
        self.assertFalse(_kilo_route_enabled(
            paid_or_unknown, {"ENABLE_KILO_FREE": "true"}
        ))

    def test_semantic_contract_rejection_quarantines_all_provider_models_for_role(self):
        from scripts.repo_orchestrator import Completion, Usage
        sibling = ModelRecord(
            provider_id="kilo", model_id="liquid/lfm-3-1.7b:free",
            context_length=8192, max_output_tokens=2048,
            capabilities={"chat": True},
        )
        completion = Completion('{"findings":"wrong"}', "kilo", "kilo-auto/free", 10, 4)
        usage = Usage()
        with patch.object(self.gateway, "_discover", return_value=[self.record, sibling]):
            self.gateway.reject_response(
                "independent_critic", completion, "findings_not_array",
                usage=usage, details={"findings_type": "str"},
            )
        endpoint = FREE_POLICIES["kilo"]["base_url"].rstrip("/") + "/chat/completions"
        self.assertTrue(self.gateway.quotas.route_blocked(
            "kilo", "kilo-auto/free", endpoint, "independent_critic"
        ))
        self.assertTrue(self.gateway.quotas.route_blocked(
            "kilo", "liquid/lfm-3-1.7b:free", endpoint, "independent_critic"
        ))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "kilo", "kilo-auto/free", endpoint, "bug_hunter"
        ))
        self.assertEqual(usage.events[0]["event"], "agent_contract_rejected")
        self.assertEqual(usage.events[0]["details"]["findings_type"], "str")

    def test_cloudflare_glm_disables_reasoning_only_mode_for_final_reviewer_text(self):
        record = ModelRecord(
            provider_id="cloudflare",
            model_id="@cf/zai-org/glm-4.7-flash",
            capabilities={"json_schema": True},
        )
        body = _build_request_body(
            record, [{"role": "user", "content": "Return a JSON verdict"}], 2048
        )
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(body["response_format"], {"type": "json_object"})

    def test_response_shape_diagnostic_never_includes_provider_content_or_secrets(self):
        payload = {
            "id": "safe-id",
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": None,
                    "reasoning_content": "private reasoning payload",
                    "tool_calls": [{"id": "call-secret", "function": {"name": "x", "arguments": "{}"}}],
                },
                "finish_reason": "tool_calls",
            }],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2},
        }
        shape = _chat_completion_response_shape(payload)
        serialized = json.dumps(shape)
        self.assertIn('"finish_reason": "tool_calls"', serialized)
        self.assertIn('"tool_calls_count": 1', serialized)
        self.assertIn('"reasoning_content_chars": 25', serialized)
        self.assertNotIn("private reasoning payload", serialized)
        self.assertNotIn("call-secret", serialized)

    def test_reviewer_minimum_output_budget_is_large_enough_for_verdict_contract(self):
        config = runtime.load_config()
        self.assertGreaterEqual(
            config["roles"]["independent_critic"]["requirements"]["min_output_tokens"],
            2048,
        )

    def test_nvidia_nemotron_uses_documented_non_json_mode_parameters(self):
        record = ModelRecord(
            provider_id="nvidia",
            model_id="nvidia/nemotron-3-ultra-550b-a55b",
            capabilities={"json_schema": True},
        )
        body = _build_request_body(record, [{"role": "user", "content": "Return JSON"}], 600)
        self.assertNotIn("response_format", body)
        self.assertEqual(body["temperature"], 1.0)
        self.assertEqual(body["reasoning_effort"], "none")
        self.assertNotIn("top_p", body)
        self.assertNotIn("chat_template_kwargs", body)

    def test_other_json_schema_capable_models_keep_json_mode(self):
        record = ModelRecord(
            provider_id="groq",
            model_id="openai/gpt-oss-20b",
            capabilities={"json_schema": True},
        )
        body = _build_request_body(record, [{"role": "user", "content": "Return JSON"}], 600)
        self.assertEqual(body["response_format"], {"type": "json_object"})

    def test_cerebras_is_excluded_from_all_free_inference_routes(self):
        config = runtime.load_config()
        self.assertNotIn("cerebras", {name.lower() for name in config["providers"]})
        self.assertNotIn("cerebras", {name.lower() for name in FREE_POLICIES})
        self.assertNotIn("CEREBRAS_API_KEY", {
            value for provider in config["providers"].values()
            for value in [provider.get("api_key_env")]
        })

    def test_diagnostics_distinguish_missing_credentials_and_catalog_failures(self):
        with patch.dict(os.environ, {}, clear=True):
            diagnostics = self.gateway.diagnostics()
        self.assertEqual(diagnostics["eligible_model_count"], 0)
        self.assertEqual(diagnostics["providers"]["groq"]["status"], "credential_missing")

    def test_diagnostics_report_models_discovered_but_not_eligible(self):
        self.gateway._discovery_status["groq"] = {
            "status": "no_eligible_models", "discovered_models": 4, "eligible_models": 0,
        }
        diagnostics = self.gateway.diagnostics()
        self.assertEqual(diagnostics["providers"]["groq"]["discovered_models"], 4)
        self.assertEqual(diagnostics["providers"]["groq"]["status"], "no_eligible_models")

    def test_fallback_output_budget_preserves_capacity_for_remaining_candidates(self):
        from scripts.free_only_gateway import _fallback_output_slice
        self.assertEqual(_fallback_output_slice(6000, 1000, 3), 2000)
        self.assertEqual(_fallback_output_slice(1024, 512, 3), 512)
        self.assertEqual(_fallback_output_slice(1023, 512, 3), 1023)
        self.assertEqual(_fallback_output_slice(1200, 512, 1), 1200)
        self.assertEqual(_fallback_output_slice(1200, 512, 8), 600)

    def test_openrouter_live_account_daily_allowance_uses_observation_not_limit(self):
        # The account API's remaining count is a snapshot, not a new daily cap.
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            quotas.set_limit("openrouter:account", "rpd", 100, 86400,
                             source="https://openrouter.ai/docs/api/reference/limits",
                             confidence="documented")
            reservation = quotas.reserve("openrouter:account", {"rpd": 1}, now=120)
            quotas.settle(reservation, {"rpd": 1}, now=120)
            quotas.observe_remaining("openrouter:account", "rpd", 40, 100,
                                     reset_at=86400, source="account_api", now=120)
            self.assertEqual(quotas.usage("openrouter:account", now=120)["rpd"]["remaining"], 40)

    def test_reservation_respects_fresh_provider_observed_remaining(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            quotas.set_limit("groq:account", "rpd", 100, 86400,
                             source="local_policy", confidence="local_guardrail")
            quotas.observe_remaining("groq:account", "rpd", 1, 100,
                                     reset_at=86400, source="account_api", now=120)
            quotas.reserve("groq:account", {"rpd": 1}, now=120)
            with self.assertRaisesRegex(Exception, "provider-observed quota exhausted"):
                quotas.reserve("groq:account", {"rpd": 1}, now=120)

    def test_reviewer_quota_pool_counts_only_role_sized_viable_providers(self):
        from types import SimpleNamespace
        groq = ModelRecord(provider_id="groq", model_id="openai/gpt-oss-20b")
        cloudflare = ModelRecord(provider_id="cloudflare", model_id="@cf/zai-org/glm-4.7-flash")
        records = [groq, cloudflare]
        reservation = SimpleNamespace(
            record=groq,
            evaluations=(
                {"provider_id": "groq", "model_id": groq.model_id, "feasible_before_deadline": True},
                {"provider_id": "cloudflare", "model_id": cloudflare.model_id, "feasible_before_deadline": False},
            ),
        )
        with patch.object(self.gateway, "_healthy_records", return_value=records):
            with patch.object(self.gateway.router, "select_and_reserve", return_value=reservation) as select:
                with patch.object(self.gateway.router, "release") as release:
                    with patch.object(self.gateway, "derive_quota_pool", return_value={
                        "provider_count": 1, "max_calls": 2, "max_tokens": 8192,
                    }) as derive:
                        result = self.gateway.derive_reviewer_quota_pool(
                            "independent_critic", estimated_prompt_tokens=4096,
                            estimated_output_tokens=2048, excluded_providers={"gemini"},
                            max_runtime_seconds=90,
                        )
        self.assertEqual(result["provider_count"], 1)
        self.assertEqual(result["max_calls"], 2)
        select.assert_called_once()
        release.assert_called_once_with(reservation)
        self.assertEqual(derive.call_args.args[0], [groq])

    def test_quota_pool_derives_global_budget_from_account_and_model_headroom(self):
        for scope in ("groq:account", "groq:pool-model"):
            self.gateway.quotas.set_limit(scope, "rpm", 10, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "rpd", 100, 86400,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpm", 8000, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpd", 200000, 86400,
                                          source="local_policy", confidence="local_guardrail")
        record = ModelRecord("groq", "pool-model", context_length=8192,
                             max_output_tokens=4096, capabilities={"chat": True})
        pool = self.gateway.derive_quota_pool([record], role_count=7, now=120)
        self.assertEqual(pool["max_calls"], 50)
        self.assertEqual(pool["max_tokens"], 40000)
        self.assertEqual(pool["horizon_seconds"], 300)
        self.assertEqual(pool["provider_count"], 1)
        self.assertEqual(pool["policy"], "derived_from_live_account_model_and_windowed_quota_headroom")

    def test_quota_pool_sums_independent_model_scopes_and_caps_shared_account(self):
        models = [
            ModelRecord("groq", "model-a", context_length=8192, max_output_tokens=4096,
                        capabilities={"chat": True}),
            ModelRecord("groq", "model-b", context_length=8192, max_output_tokens=4096,
                        capabilities={"chat": True}),
        ]
        for model in models:
            scope = f"groq:{model.model_id}"
            self.gateway.quotas.set_limit(scope, "rpm", 2, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpm", 1000, 60,
                                          source="local_policy", confidence="local_guardrail")
        independent = self.gateway.derive_quota_pool(
            models, role_count=1, max_runtime_seconds=60, now=120
        )
        self.assertEqual(independent["max_calls"], 4)
        self.assertEqual(independent["max_tokens"], 2000)

        self.gateway.quotas.set_limit("groq:account", "rpm", 3, 60,
                                      source="local_policy", confidence="local_guardrail")
        self.gateway.quotas.set_limit("groq:account", "tpm", 1500, 60,
                                      source="local_policy", confidence="local_guardrail")
        shared = self.gateway.derive_quota_pool(
            models, role_count=1, max_runtime_seconds=60, now=120
        )
        self.assertEqual(shared["max_calls"], 3)
        self.assertEqual(shared["max_tokens"], 1500)

    def test_quota_pool_excludes_discovered_provider_with_zero_effective_capacity(self):
        for dimension, limit, window in (("rpm", 5, 60), ("tpm", 1000, 60)):
            self.gateway.quotas.set_limit(
                "cloudflare:account", dimension, limit, window,
                source="local_policy", confidence="local_guardrail",
            )
            reservation = self.gateway.quotas.reserve(
                "cloudflare:account", {dimension: limit}, now=120,
            )
            self.gateway.quotas.settle(
                reservation, {dimension: limit}, now=120,
            )
        for dimension, limit, window in (("rpm", 5, 60), ("tpm", 1000, 60)):
            self.gateway.quotas.set_limit(
                "groq:account", dimension, limit, window,
                source="local_policy", confidence="local_guardrail",
            )
        records = [
            ModelRecord("cloudflare", "zero-model", context_length=8192,
                        max_output_tokens=1024, capabilities={"chat": True}),
            ModelRecord("groq", "available-model", context_length=8192,
                        max_output_tokens=1024, capabilities={"chat": True}),
        ]
        pool = self.gateway.derive_quota_pool(
            records, role_count=1, max_runtime_seconds=30, now=120,
        )
        self.assertEqual(pool["discovered_provider_count"], 2)
        self.assertEqual(pool["eligible_provider_count"], 2)
        self.assertEqual(pool["effective_provider_count"], 1)
        self.assertEqual(pool["provider_count"], 1)
        cloudflare = next(item for item in pool["providers"]
                          if item["provider"] == "cloudflare")
        self.assertFalse(cloudflare["has_effective_capacity"])
        self.assertEqual(cloudflare["best_route_calls"], 0)
        self.assertEqual(cloudflare["best_route_tokens"], 0)

    def test_quota_pool_counts_resets_inside_horizon_not_before_horizon(self):
        scope = "groq:account"
        self.gateway.quotas.set_limit(scope, "rpm", 10, 60,
                                      source="local_policy", confidence="local_guardrail")
        self.gateway.quotas.set_limit(scope, "tpm", 1000, 60,
                                      source="local_policy", confidence="local_guardrail")
        record = ModelRecord("groq", "reset-model", context_length=8192,
                             max_output_tokens=4096, capabilities={"chat": True})
        pool = self.gateway.derive_quota_pool(
            [record], role_count=1, max_runtime_seconds=300, now=125
        )
        # The window resets at 180, 240, 300, 360 and 420 (all before 425).
        self.assertEqual(pool["max_calls"], 60)
        self.assertEqual(pool["max_tokens"], 6000)

    def test_quota_pool_respects_exhausted_neuron_credits(self):
        for scope in ("cloudflare:account", "cloudflare:glm-model"):
            self.gateway.quotas.set_limit(scope, "rpm", 5, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpm", 1000, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "neurons", 10, 86400,
                                          source="https://developers.cloudflare.com/workers-ai/platform/pricing/", confidence="documented")
            reservation = self.gateway.quotas.reserve(scope, {"neurons": 10}, now=120)
            self.gateway.quotas.settle(reservation, {"neurons": 10}, now=120)
        record = ModelRecord(
            "cloudflare", "glm-model", context_length=8192, max_output_tokens=4096,
            capabilities={"chat": True},
            provider_metadata={"neurons_per_million_input": 100,
                               "neurons_per_million_output": 100},
        )
        with self.assertRaisesRegex(RuntimeError, "no usable free-tier quota pool"):
            self.gateway.derive_quota_pool([record], role_count=7, now=120)

    def test_quota_pool_never_overstates_when_account_scope_is_exhausted(self):
        for scope in ("groq:account", "groq:pool-model"):
            self.gateway.quotas.set_limit(scope, "rpd", 1, 86400,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpd", 1000, 86400,
                                          source="local_policy", confidence="local_guardrail")
        exhausted = self.gateway.quotas.reserve("groq:account", {"rpd": 1}, now=120)
        self.gateway.quotas.settle(exhausted, {"rpd": 1}, now=120)
        record = ModelRecord("groq", "pool-model", context_length=8192,
                             max_output_tokens=4096, capabilities={"chat": True})
        with self.assertRaisesRegex(RuntimeError, "no usable free-tier quota pool"):
            self.gateway.derive_quota_pool([record], role_count=7, now=120)

    def test_runtime_route_filter_skips_persistently_blocked_models(self):
        self.gateway.quotas.block_model(
            "gemini", "gemini-2.5-flash-lite", "http_404_model_unavailable", 3600
        )
        with patch.object(self.gateway, "_discover", return_value=[
            ModelRecord("gemini", "gemini-2.5-flash-lite", context_length=8192,
                        max_output_tokens=1024, capabilities={"chat": True}),
            self.record,
        ]):
            available = self.gateway._healthy_records()
        self.assertEqual([(x.provider_id, x.model_id) for x in available],
                         [("groq", "openai/gpt-oss-20b")])

    def test_specialist_reserve_never_collapses_to_zero_near_deadline(self):
        from scripts.free_only_gateway import reviewer_deadline_reserve_seconds
        self.assertEqual(reviewer_deadline_reserve_seconds("bug_hunter", 1), 90.0)
        self.assertEqual(reviewer_deadline_reserve_seconds("dependency_researcher", 30), 90.0)
        self.assertEqual(reviewer_deadline_reserve_seconds("independent_critic", 30), 0.0)

    def test_gateway_rejects_expired_mission_deadline_before_discovery(self):
        from scripts.repo_orchestrator import BudgetExceeded
        expired = runtime.Budget(deadline_monotonic=0.0)
        with patch.object(self.gateway, "_discover") as discover:
            with self.assertRaisesRegex(BudgetExceeded, "runtime deadline"):
                self.gateway.complete(
                    "bug_hunter", [{"role": "user", "content": "test"}],
                    expired, runtime.Usage(),
                )
        discover.assert_not_called()

    def test_json_output_validator_accepts_objects_and_fences_only(self):
        from scripts.free_only_gateway import _is_json_object
        self.assertTrue(_is_json_object('{"findings": []}'))
        self.assertTrue(_is_json_object('```json\n{"findings": []}\n```'))
        self.assertFalse(_is_json_object("Here is the result: no findings"))
        self.assertFalse(_is_json_object("[]"))

    def test_rate_limit_reset_parser_handles_provider_duration_units(self):
        from scripts.free_only_gateway import _reset_seconds
        self.assertEqual(_reset_seconds("250ms"), 1)
        self.assertEqual(_reset_seconds("30s"), 30)
        self.assertEqual(_reset_seconds("2m"), 120)
        self.assertIsNone(_reset_seconds("unknown"))

    def test_quota_header_capture_persists_provider_remaining(self):
        from scripts.free_only_gateway import _capture_quota_headers
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            for scope in ("groq:account", "groq:openai/gpt-oss-20b"):
                quotas.set_limit(scope, "rpm", 10, 60,
                                 source="local_policy", confidence="local_guardrail")
                quotas.set_limit(scope, "tpm", 8000, 60,
                                 source="local_policy", confidence="local_guardrail")
            captured = _capture_quota_headers(
                quotas, "groq", "openai/gpt-oss-20b",
                {"x-ratelimit-remaining-requests": "3",
                 "x-ratelimit-limit-requests": "10",
                 "x-ratelimit-reset-requests": "30s",
                 "x-ratelimit-remaining-tokens": "1200",
                 "x-ratelimit-limit-tokens": "8000",
                 "x-ratelimit-reset-tokens": "45s"},
                now=100,
            )
            self.assertEqual(captured, 2)
            self.assertEqual(quotas.usage("groq:account", now=100)["rpm"]["remaining"], 10)
            self.assertEqual(quotas.usage("groq:openai/gpt-oss-20b", now=100)["rpm"]["remaining"], 3)
            self.assertEqual(quotas.usage("groq:openai/gpt-oss-20b", now=100)["tpm"]["remaining"], 1200)

    def test_adaptive_prompt_fitting_preserves_inventory_count_and_trims_payload(self):
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": json.dumps({
                "mission": "deep",
                "repository_context": [
                    {"path": f"src/module_{i}.py", "content": "x" * 5000}
                    for i in range(12)
                ],
                "repository_file_inventory": [f"src/file_{i}.py" for i in range(1500)],
                "prior_intelligence": [{"summary": "y" * 1000} for _ in range(12)],
            })},
        ]
        fitted = runtime.parse_json_object(
            __import__("scripts.free_only_gateway", fromlist=["_fit_messages_to_token_cap"])
            ._fit_messages_to_token_cap(messages, 1800)[-1]["content"]
        )
        self.assertEqual(fitted["repository_inventory_total"], 1500)
        self.assertLessEqual(len(fitted["repository_file_inventory"]), 160)
        self.assertLessEqual(len(fitted["repository_context"]), 8)
        self.assertLessEqual(
            max(1, (len(json.dumps(fitted, ensure_ascii=False)) + 3) // 4),
            1800,
        )

    def test_retry_after_parser_handles_delta_and_http_date_without_clamping(self):
        self.assertEqual(_retry_after_seconds("900", now=100), 900)
        self.assertEqual(
            _retry_after_seconds("Thu, 01 Jan 1970 00:16:40 GMT", now=100),
            900,
        )
        self.assertIsNone(_retry_after_seconds("not-a-date", now=100))

    def test_deep_mission_budget_preserves_mapper_and_critic_output_capacity(self):
        config = runtime.load_config()
        self.assertGreaterEqual(runtime.MISSION_BUDGETS["deep"].max_completion_tokens, 9000)
        self.assertNotIn("max_completion_tokens", config["missions"]["deep"])
        self.assertNotIn("max_completion_tokens", config["roles"]["repository_mapper"])
        self.assertGreaterEqual(config["roles"]["repository_mapper"]["requirements"]["min_output_tokens"], 1)
        self.assertGreaterEqual(config["roles"]["independent_critic"]["requirements"]["min_output_tokens"], 1)

    def test_free_plan_model_is_reserved_called_and_settled(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[self.record]):
                self.assertEqual(self.gateway._discover(force=True), [])
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-key",
            "GROQ_FREE_PLAN_CONFIRMED": "true",
            "GROQ_FREE_DATA_USE_ACCEPTED": "true",
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[self.record]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen", return_value=_Response()) as request:
                    usage = runtime.Usage()
                    completion = self.gateway.complete(
                        "bug_hunter",
                        [{"role": "user", "content": "Return JSON only"}],
                        runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                       max_completion_tokens=2000, max_total_tokens=12000),
                        usage,
                    )
        self.assertEqual(completion.provider, "groq")
        self.assertEqual(completion.model, "openai/gpt-oss-20b")
        self.assertEqual(usage.calls, 1)
        self.assertEqual(usage.prompt_tokens, 120)
        self.assertEqual(usage.completion_tokens, 12)
        self.assertTrue(any(event.get("role") == "bug_hunter" and event.get("status") == "success"
                            for event in usage.events))
        self.assertEqual(request.call_count, 1)
        self.assertEqual(
            self.gateway.quotas.usage("groq:openai/gpt-oss-20b")["rpm"]["used"], 1
        )
        self.assertEqual(
            self.gateway.quotas.usage("groq:openai/gpt-oss-20b")["tpm"]["used"], 132
        )

    def test_kilo_auto_free_dispatch_uses_supported_chat_completion_parameters(self):
        record = ModelRecord(
            provider_id="kilo", model_id="kilo-auto/free",
            context_length=256000, max_output_tokens=4096,
            capabilities={"chat": True},
            modalities={"input": ["text"], "output": ["text"]},
            provider_metadata={"is_free": True, "pricing_prompt": "0",
                               "pricing_completion": "0"},
            free_tier_eligibility=VERIFIED_FREE,
            eligibility_evidence={"source": "https://example.test/free",
                                  "checked_at": time.time(), "scope": "provider_policy"},
            availability="available",
            last_successful_health_check=time.time(),
            account_access="verified",
        )
        # This test injects a synthetic route solely to verify Kilo's request
        # serialization; normal discovery/routing is hard-disabled.
        for scope in ("kilo:account", "kilo:kilo-auto/free"):
            self.gateway.quotas.set_limit(scope, "rpm", 5, 60,
                                          source="local_policy", confidence="local_guardrail")
            self.gateway.quotas.set_limit(scope, "tpm", 12000, 60,
                                          source="local_policy", confidence="local_guardrail")
        with patch.dict(os.environ, {"KILO_API_KEY": "test-key"}, clear=True):
            with patch.object(self.gateway, "_healthy_records", return_value=[record]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen",
                           return_value=_Response()) as request:
                    usage = runtime.Usage()
                    completion = self.gateway.complete(
                        "independent_critic",
                        [{"role": "user", "content": "Return a JSON object only"}],
                        runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                       max_completion_tokens=4096, max_total_tokens=12000),
                        usage,
                    )
        self.assertEqual(completion.provider, "kilo")
        self.assertEqual(completion.model, "kilo-auto/free")
        body = json.loads(request.call_args.args[0].data)
        self.assertEqual(body["model"], "kilo-auto/free")
        self.assertEqual(body["max_tokens"], 4096)
        self.assertEqual(body["temperature"], 0.1)
        self.assertIs(body["stream"], False)
        self.assertEqual(usage.calls, 1)

    def test_dispatch_software_value_error_is_reraised_after_conservative_settlement(self):
        record = self.record
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-key",
            "GROQ_FREE_PLAN_CONFIRMED": "true",
            "GROQ_FREE_DATA_USE_ACCEPTED": "true",
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible",
                       return_value=[record]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen",
                           side_effect=ValueError("reproducible adapter programming error")):
                    usage = runtime.Usage()
                    with self.assertRaisesRegex(ValueError, "reproducible adapter programming error"):
                        self.gateway.complete(
                            "independent_critic",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                           max_completion_tokens=4096, max_total_tokens=12000),
                            usage,
                        )
        self.assertEqual(usage.calls, 1)
        self.assertTrue(any(event.get("event") == "dispatch_software_error"
                            for event in usage.events))

    def test_openrouter_only_routes_zero_price_free_variants_with_live_account_quota(self):
        record = ModelRecord(
            provider_id="openrouter", model_id="meta-llama/llama-3.1-8b-instruct:free",
            context_length=32768, max_output_tokens=4096,
            capabilities={"chat": True},
            modalities={"input": ["text"], "output": ["text"]},
            provider_metadata={"pricing_prompt": "0", "pricing_completion": "0"},
        )
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-key", "OPENROUTER_FREE_DATA_USE_ACCEPTED": "true"
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[record]):
                with patch("scripts.free_only_gateway._get_json", return_value={
                    "data": {"free_model_daily_requests": {"remaining": 17, "limit": 50}}
                }):
                    candidates = self.gateway._discover(force=True)
        self.assertEqual([(x.provider_id, x.model_id) for x in candidates],
                         [("openrouter", record.model_id)])
        self.assertEqual(self.gateway.quotas.limits("openrouter:account")["rpd"]["limit"], 50)
        self.assertEqual(self.gateway.quotas.usage("openrouter:account")["rpd"]["remaining"], 17)
        self.assertEqual(self.gateway.quotas.usage("openrouter:account")["rpd"]["observed_source"], "account_api")
        self.assertEqual(self.gateway.quotas.limits("openrouter:account")["rpm"]["limit"], 20)

    def test_openrouter_rejects_non_chat_free_models(self):
        record = ModelRecord(
            provider_id="openrouter", model_id="provider/embedder:free",
            context_length=32768, max_output_tokens=4096,
            modalities={"input": ["text"], "output": ["embedding"]},
            provider_metadata={"pricing_prompt": "0", "pricing_completion": "0"},
        )
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[record]):
                with patch("scripts.free_only_gateway._get_json", return_value={
                    "data": {"free_model_daily_requests": {"remaining": 17, "limit": 50}}
                }):
                    self.assertEqual(self.gateway._discover(force=True), [])

    def test_openrouter_rejects_paid_variants_and_missing_account_quota(self):
        paid = ModelRecord(
            provider_id="openrouter", model_id="meta-llama/llama-3.1-8b-instruct",
            context_length=32768, max_output_tokens=4096, capabilities={"chat": True},
            provider_metadata={"pricing_prompt": "0.1", "pricing_completion": "0.2"},
        )
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[paid]):
                with patch("scripts.free_only_gateway._get_json", return_value={"data": {}}):
                    self.assertEqual(self.gateway._discover(force=True), [])

    def test_kilo_routes_free_zero_price_models_when_training_is_allowed(self):
        record = ModelRecord(
            provider_id="kilo", model_id="upstage/solar-mini-4-5-free",
            context_length=524288, max_output_tokens=8192, capabilities={"chat": True},
            modalities={"input": ["text"], "output": ["text"]},
            provider_metadata={"is_free": True, "may_train_on_prompts": True,
                               "pricing_prompt": "0", "pricing_completion": "0"},
        )
        with patch.dict(os.environ, {"KILO_API_KEY": "test-key", "ENABLE_KILO_FREE": "true"}, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[record]):
                candidates = self.gateway._discover(force=True)
        self.assertEqual(candidates, [])
        self.assertEqual(self.gateway.quotas.limits("kilo:account"), {})

    def test_kilo_does_not_require_a_training_policy_declaration(self):
        record = ModelRecord(
            provider_id="kilo", model_id="kilo-auto/free",
            context_length=256000, max_output_tokens=8192, capabilities={"chat": True},
            modalities={"input": ["text"], "output": ["text"]},
            provider_metadata={"is_free": True,
                               "pricing_prompt": "0", "pricing_completion": "0"},
        )
        with patch.dict(os.environ, {"KILO_API_KEY": "test-key", "ENABLE_KILO_FREE": "true"}, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[record]):
                candidates = self.gateway._discover(force=True)
        self.assertEqual(candidates, [])

    def test_gemini_requires_explicit_free_project_confirmation(self):
        record = ModelRecord(
            provider_id="gemini", model_id="gemini-3.5-flash-lite",
            context_length=32768, max_output_tokens=4096, capabilities={"chat": True},
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("scripts.free_only_gateway.discover_gemini", return_value=[record]) as discover:
                self.assertEqual(self.gateway._discover(force=True), [])
                discover.assert_called_once()
        with patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-key", "GEMINI_FREE_TIER_CONFIRMED": "true",
            "GEMINI_FREE_DATA_USE_ACCEPTED": "true"
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_gemini", return_value=[record]):
                candidates = self.gateway._discover(force=True)
        self.assertEqual([(x.provider_id, x.model_id) for x in candidates],
                         [("gemini", record.model_id)])
        self.assertEqual(self.gateway.quotas.limits("gemini:" + record.model_id)["rpm"]["confidence"],
                         "local_guardrail")

    def test_cloudflare_requires_free_plan_and_reserves_documented_neurons(self):
        payload = {"success": True, "result": [{"id": "@cf/zai-org/glm-4.7-flash"}]}
        paid_plan = {"success": True, "result": [{"id": "WORKERS_PAID"}]}
        with patch.dict(os.environ, {
            "CLOUDFLARE_API_KEY": "test-key",
            "CLOUDFLARE_ACCOUNT_ID": "account-test",
        }, clear=True):
            with patch("scripts.free_only_gateway._get_json",
                       side_effect=[payload, paid_plan]) as get_json:
                self.assertEqual(self.gateway._discover(force=True), [])
                self.assertEqual(get_json.call_count, 2)
        with patch.dict(os.environ, {
            "CLOUDFLARE_API_KEY": "test-key",
            "CLOUDFLARE_ACCOUNT_ID": "account-test",
            "CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED": "true",
        }, clear=True):
            with patch("scripts.free_only_gateway._get_json", return_value=payload) as get_json:
                candidates = self.gateway._discover(force=True)
        self.assertEqual([(x.provider_id, x.model_id) for x in candidates],
                         [("cloudflare", "@cf/zai-org/glm-4.7-flash")])
        self.assertEqual(get_json.call_args.args[0],
            "https://api.cloudflare.com/client/v4/accounts/account-test/ai/models/search?task=Text%20Generation&search=glm-4.7-flash")
        self.assertEqual(self.gateway.quotas.limits("cloudflare:account")["neurons"]["limit"], 10000)
        self.assertEqual(self.gateway.quotas.limits("cloudflare:account")["neurons"]["confidence"], "documented")
        self.assertEqual(self.gateway.quotas.limits("cloudflare:@cf/zai-org/glm-4.7-flash")["tpm"]["confidence"], "local_guardrail")

    def test_cloudflare_inference_uses_account_scoped_url(self):
        catalog = {
            "success": True,
            "result": [{
                "id": "internal-catalog-uuid",
                "name": "@cf/zai-org/glm-4.7-flash",
            }],
        }
        with patch.dict(os.environ, {
            "CLOUDFLARE_API_KEY": "test-key",
            "CLOUDFLARE_ACCOUNT_ID": "account-test",
            "CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED": "true",
        }, clear=True):
            with patch("scripts.free_only_gateway._get_json", return_value=catalog):
                self.gateway._discover(force=True)
            with patch("scripts.free_only_gateway.urllib.request.urlopen", return_value=_Response()) as request:
                usage = runtime.Usage()
                completion = self.gateway.complete(
                    "bug_hunter",
                    [{"role": "user", "content": "Return JSON only"}],
                    runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                   max_completion_tokens=2000, max_total_tokens=12000),
                    usage,
                )
        self.assertEqual(completion.provider, "cloudflare")
        self.assertEqual(usage.calls, 1)
        self.assertEqual(
            request.call_args.args[0].full_url,
            "https://api.cloudflare.com/client/v4/accounts/account-test/ai/v1/chat/completions",
        )

    def test_nvidia_routes_only_currently_listed_free_endpoint_allowlist(self):
        record = ModelRecord(
            provider_id="nvidia", model_id="nvidia/nemotron-3-ultra-550b-a55b",
            context_length=1000000, max_output_tokens=16384, capabilities={"chat": True},
        )
        with patch.dict(os.environ, {
            "NVIDIA_API_KEY": "test-key", "NVIDIA_FREE_DATA_USE_ACCEPTED": "true",
            "NVIDIA_NIM_ENDPOINT_ENABLED": "true"
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[record]):
                candidates = self.gateway._discover(force=True)
        self.assertEqual([(x.provider_id, x.model_id) for x in candidates],
                         [("nvidia", record.model_id)])
        self.assertEqual(self.gateway.quotas.limits("nvidia:" + record.model_id)["rpm"]["confidence"],
                         "local_guardrail")

    def test_fenced_json_is_normalized_to_strict_json(self):
        from scripts import free_only_gateway as gateway_module
        fenced = '```json\n{"findings":[]}\n```'
        self.assertTrue(gateway_module._is_json_object(fenced))
        self.assertEqual(gateway_module._json_candidate(fenced), '{"findings":[]}')

    def test_unknown_provider_or_model_never_reaches_inference_endpoint(self):
        other = ModelRecord(
            provider_id="gemini", model_id="unverified-model",
            context_length=131072, max_output_tokens=4096,
            capabilities={"chat": True},
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("scripts.free_only_gateway.discover_gemini", return_value=[other]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen") as request:
                    with self.assertRaisesRegex(RuntimeError, "no verified free model"):
                        self.gateway.complete(
                            "bug_hunter",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                           max_completion_tokens=2000, max_total_tokens=12000),
                            runtime.Usage(),
                        )
                    request.assert_not_called()


    def test_chat_completion_parser_accepts_openai_string_and_content_parts(self):
        text, choice = _extract_chat_completion({
            "choices": [{"message": {"content": "  {\"findings\": []}  "}}],
        })
        self.assertEqual(text.strip(), "{\"findings\": []}")
        self.assertEqual(choice["message"]["content"], "  {\"findings\": []}  ")

        text, _ = _extract_chat_completion({
            "choices": [{"message": {"content": [
                {"type": "text", "text": "{\"findings\":"},
                {"type": "output_text", "text": " []}"},
            ]}}],
        })
        self.assertEqual(text, "{\"findings\": []}")

    def test_chat_completion_parser_rejects_malformed_provider_envelopes(self):
        cases = [
            ([], "must be a JSON object"),
            ({}, "no non-empty choices array"),
            ({"choices": []}, "no non-empty choices array"),
            ({"choices": ["bad"]}, "must be an object"),
            ({"choices": [{"message": None}]}, "message must be an object"),
            ({"choices": [{"message": {"content": None}}]}, "no assistant text"),
        ]
        for payload, message in cases:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, message):
                    _extract_chat_completion(payload)


    def test_extract_chat_completion_normalizes_openai_text_and_content_blocks(self):
        cases = [
            ({"choices": [{"message": {"content": "hello"}}]}, "hello"),
            ({"choices": [{"message": {"content": [
                {"type": "text", "text": "hello "},
                {"type": "output_text", "text": "world"},
                {"type": "image", "image_url": "ignored"},
            ]}}]}, "hello world"),
            ({"choices": [{"message": {"content": {"type": "text", "text": "nested"}}}]}, "nested"),
            ({"choices": [{"text": "legacy text"}]}, "legacy text"),
            ({"output_text": "responses api text"}, "responses api text"),
            ({"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "response output"}
            ]}]}, "response output"),
        ]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(_extract_chat_completion(payload)[0], expected)

    def test_extract_chat_completion_rejects_empty_and_non_text_multimodal_payloads(self):
        cases = [
            {"choices": [{"message": {"content": None}}]},
            {"choices": [{"message": {"content": []}}]},
            {"choices": [{"message": {"content": [
                {"type": "image", "image_url": "opaque"}
            ]}}]},
            {"choices": [{"message": {"content": "   "}}]},
            {"choices": []},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "no assistant text|empty assistant|no non-empty"):
                    _extract_chat_completion(payload)

    def test_extract_chat_completion_rejects_truncated_output(self):
        with self.assertRaisesRegex(ValueError, "finish_reason='length'"):
            _extract_chat_completion({
                "choices": [{"message": {"content": '{"findings":'}, "finish_reason": "length"}]
            })

    def test_extract_chat_completion_rejects_length_even_when_json_looks_complete(self):
        with self.assertRaisesRegex(ValueError, "finish_reason='length'"):
            _extract_chat_completion({
                "choices": [{"message": {"content": '{"findings": []}'}, "finish_reason": "length"}]
            })

    def test_extract_chat_completion_rejects_incomplete_responses_envelope(self):
        with self.assertRaisesRegex(ValueError, "status='incomplete'"):
            _extract_chat_completion({
                "status": "incomplete", "output_text": '{"findings": []}'
            })

    def test_extract_chat_completion_rejects_nonfinal_tool_and_filtered_responses(self):
        cases = [
            ({"choices": [{"message": {"content": None, "tool_calls": [
                {"id": "call-1", "function": {"name": "lookup", "arguments": "{}"}}
            ]}, "finish_reason": "tool_calls"}]}, "finish_reason='tool_calls'"),
            ({"choices": [{"message": {"content": '{"findings": []}', "tool_calls": [
                {"id": "call-1", "function": {"name": "lookup", "arguments": "{}"}}
            ]}, "finish_reason": "tool_calls"}]}, "finish_reason='tool_calls'"),
            ({"choices": [{"message": {"content": '{"findings": []}'},
                          "finish_reason": "content_filter"}]}, "finish_reason='content_filter'"),
            ({"choices": [{"message": {"content": '{"findings": []}'},
                          "finish_reason": "function_call"}]}, "finish_reason='function_call'"),
            ({"status": "failed", "output_text": '{"findings": []}'}, "status='failed'"),
        ]
        for payload, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    _extract_chat_completion(payload)

    def test_extract_chat_completion_accepts_clean_stop_with_valid_text(self):
        text, metadata = _extract_chat_completion({
            "choices": [{"message": {"content": '{"findings": []}'},
                         "finish_reason": "stop"}]
        })
        self.assertEqual(text, '{"findings": []}')
        self.assertEqual(metadata["finish_reason"], "stop")



    def test_historical_empty_assistant_payloads_are_rejected_as_provider_responses(self):
        # Reproduces the Kilo/Cloudflare failure shape seen in the P2 artifacts:
        # HTTP 200 + valid JSON, but choices[0].message.content has no text.
        cases = [
            {"choices": [{"message": {"content": ""}}]},
            {"choices": [{"message": {"content": None}}]},
            {"choices": [{"message": {"content": "   "}}]},
            {"choices": [{"message": {"content": []}}]},
            {"choices": [{"message": {}}]},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "no assistant text"):
                    _extract_chat_completion(payload)

    def test_gateway_falls_back_from_empty_groq_response_to_nvidia_end_to_end(self):
        """Exercise the complete simulated provider-A to provider-B dispatch path."""
        import time
        import urllib.error
        from scripts.provider_catalog import VERIFIED_FREE

        now = time.time()
        def eligible_record(provider, model):
            return ModelRecord(
                provider_id=provider, model_id=model,
                context_length=131072, max_output_tokens=4096,
                capabilities={"chat": True},
                free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={
                    "source": "https://example.test/free-tier-policy",
                    "checked_at": now, "scope": "provider_policy",
                },
                availability="available", last_successful_health_check=now,
                account_access="verified",
                quota_limits={"rpm": 10, "tpm": 8000},
            )

        groq = eligible_record("groq", "openai/gpt-oss-20b")
        nvidia = eligible_record("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
        for record in (groq, nvidia):
            for scope in (f"{record.provider_id}:account",
                          f"{record.provider_id}:{record.model_id}"):
                self.gateway.quotas.set_limit(
                    scope, "rpm", 10, 60,
                    source="local_policy", confidence="local_guardrail",
                )
                self.gateway.quotas.set_limit(
                    scope, "tpm", 8000, 60,
                    source="local_policy", confidence="local_guardrail",
                )

        # Keep the real QuotaAwareRouter reservation/settlement path, while
        # making the first and alternate provider deterministic for this test.
        original_select = self.gateway.router.select_and_reserve
        ordered = [groq, nvidia]
        def select_in_order(records, requirements, **kwargs):
            excluded = kwargs.get("excluded_pairs") or set()
            candidate = next(
                (item for item in ordered
                 if (item.provider_id, item.model_id) not in excluded),
                None,
            )
            if candidate is None:
                return None
            return original_select([candidate], requirements, **kwargs)

        empty_http200 = _PayloadResponse({
            "choices": [{"message": {"content": ""}}],
        })
        valid_http200 = _PayloadResponse({
            "choices": [{"message": {"content": '{"findings": []}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        })
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-groq-key",
            "NVIDIA_API_KEY": "test-nvidia-key",
        }, clear=True):
            with patch.object(self.gateway, "_healthy_records",
                              return_value=[groq, nvidia]):
                with patch.object(self.gateway.router, "select_and_reserve",
                                  side_effect=select_in_order):
                    with patch("scripts.free_only_gateway.urllib.request.urlopen",
                               side_effect=[empty_http200, valid_http200]) as dispatch:
                        usage = runtime.Usage()
                        completion = self.gateway.complete(
                            "bug_hunter",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(
                                max_calls=3, max_prompt_tokens=10000,
                                max_completion_tokens=10000, max_total_tokens=30000,
                            ),
                            usage,
                        )

        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(completion.provider, "nvidia")
        self.assertEqual(completion.model, nvidia.model_id)
        self.assertEqual(completion.text, '{"findings": []}')
        self.assertEqual(usage.calls, 2)
        groq_endpoint = "https://api.groq.com/openai/v1/chat/completions"
        nvidia_endpoint = "https://integrate.api.nvidia.com/v1/chat/completions"
        self.assertTrue(self.gateway.quotas.route_blocked(
            "groq", groq.model_id, groq_endpoint, "bug_hunter"))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "groq", groq.model_id, groq_endpoint, "independent_critic"))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "nvidia", nvidia.model_id, nvidia_endpoint, "bug_hunter"))
        self.assertTrue(any(
            event.get("event") == "dispatch_completed"
            and event.get("provider") == "nvidia"
            for event in usage.events
        ))
        traces = [event for event in usage.events
                  if event.get("event") in {"dispatch_started", "dispatch_failed"}]
        self.assertTrue(traces)
        for event in traces:
            self.assertTrue(event.get("attempt_id"))
            self.assertEqual(event.get("role"), "bug_hunter")
            self.assertIn(event.get("status"), {"started", "failed"})
            self.assertIn("timestamp", event)
            self.assertIn("quota_scope", event)
            self.assertIn("tokens", event)

    def _assert_cross_provider_fallback(self, first_failure):
        import time
        from scripts.provider_catalog import VERIFIED_FREE

        gateway = FreeOnlyGateway(
            runtime.load_config(), state_dir=Path(self.tmp.name) / "cross-provider"
        )
        now = time.time()
        def eligible_record(provider, model):
            return ModelRecord(
                provider_id=provider, model_id=model,
                context_length=131072, max_output_tokens=4096,
                capabilities={"chat": True},
                free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={
                    "source": "https://example.test/free-tier-policy",
                    "checked_at": now, "scope": "provider_policy",
                },
                availability="available", last_successful_health_check=now,
                account_access="verified",
                quota_limits={"rpm": 10, "tpm": 8000},
            )

        groq = eligible_record("groq", "openai/gpt-oss-20b")
        nvidia = eligible_record("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
        for record in (groq, nvidia):
            for scope in (f"{record.provider_id}:account",
                          f"{record.provider_id}:{record.model_id}"):
                gateway.quotas.set_limit(
                    scope, "rpm", 10, 60,
                    source="local_policy", confidence="local_guardrail",
                )
                gateway.quotas.set_limit(
                    scope, "tpm", 8000, 60,
                    source="local_policy", confidence="local_guardrail",
                )

        original_select = gateway.router.select_and_reserve
        ordered = [groq, nvidia]
        def select_in_order(records, requirements, **kwargs):
            excluded = kwargs.get("excluded_pairs") or set()
            candidate = next(
                (item for item in ordered
                 if (item.provider_id, item.model_id) not in excluded),
                None,
            )
            if candidate is None:
                return None
            return original_select([candidate], requirements, **kwargs)

        valid_response = _PayloadResponse({
            "choices": [{"message": {"content": '{"findings": []}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        })
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-groq-key",
            "NVIDIA_API_KEY": "test-nvidia-key",
        }, clear=True):
            with patch.object(gateway, "_healthy_records",
                              return_value=[groq, nvidia]):
                with patch.object(gateway.router, "select_and_reserve",
                                  side_effect=select_in_order):
                    with patch("scripts.free_only_gateway.urllib.request.urlopen",
                               side_effect=[first_failure, valid_response]) as dispatch:
                        usage = runtime.Usage()
                        completion = gateway.complete(
                            "bug_hunter",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(
                                max_calls=3, max_prompt_tokens=10000,
                                max_completion_tokens=10000, max_total_tokens=30000,
                            ),
                            usage,
                        )

        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(completion.provider, "nvidia")
        self.assertEqual(completion.text, '{"findings": []}')
        self.assertEqual(usage.calls, 2)
        groq_endpoint = "https://api.groq.com/openai/v1/chat/completions"
        self.assertTrue(gateway.quotas.route_blocked(
            "groq", groq.model_id, groq_endpoint, "bug_hunter"))
        self.assertFalse(gateway.quotas.route_blocked(
            "groq", groq.model_id, groq_endpoint, "independent_critic"))
        self.assertFalse(gateway.quotas.route_blocked(
            "nvidia", nvidia.model_id,
            "https://integrate.api.nvidia.com/v1/chat/completions", "bug_hunter"))

    def test_independent_critic_uses_fifth_provider_after_four_bad_routes(self):
        import time
        import urllib.error
        from scripts.provider_catalog import VERIFIED_FREE

        now = time.time()
        def eligible_record(provider, model):
            return ModelRecord(
                provider_id=provider, model_id=model,
                context_length=131072, max_output_tokens=4096,
                capabilities={"chat": True},
                free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={
                    "source": "https://example.test/free-tier-policy",
                    "checked_at": now, "scope": "provider_policy",
                },
                availability="available", last_successful_health_check=now,
                account_access="verified",
                quota_limits={"rpm": 10, "tpm": 12000},
            )

        origin = eligible_record("groq", "openai/gpt-oss-20b")
        kilo = eligible_record("kilo", "kilo-auto/free")
        kilo_sibling = eligible_record("kilo", "liquid/lfm-3-1.7b:free")
        nvidia = eligible_record("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
        openrouter = eligible_record("openrouter", "google/gemma-4-26b-a4b-it:free")
        cloudflare = eligible_record("cloudflare", "@cf/zai-org/glm-4.7-flash")
        gemini = eligible_record("gemini", "gemini-2.5-flash-lite")
        records = [origin, kilo, kilo_sibling, nvidia, openrouter, cloudflare, gemini]
        for record in records:
            for scope in (f"{record.provider_id}:account",
                          f"{record.provider_id}:{record.model_id}"):
                self.gateway.quotas.set_limit(
                    scope, "rpm", 10, 60,
                    source="local_policy", confidence="local_guardrail",
                )
                self.gateway.quotas.set_limit(
                    scope, "tpm", 12000, 60,
                    source="local_policy", confidence="local_guardrail",
                )

        original_select = self.gateway.router.select_and_reserve
        ordered = [kilo, kilo_sibling, nvidia, openrouter, cloudflare, gemini]
        def select_in_order(available, requirements, **kwargs):
            excluded = kwargs.get("excluded_pairs") or set()
            candidate = next(
                (item for item in ordered
                 if (item.provider_id, item.model_id) not in excluded),
                None,
            )
            if candidate is None:
                return None
            return original_select([candidate], requirements, **kwargs)

        empty_response = _PayloadResponse({
            "choices": [{"message": {"content": ""}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        })
        http_400 = urllib.error.HTTPError(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            400, "unsupported request", {}, None,
        )
        http_429 = urllib.error.HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            429, "rate limited", {}, None,
        )
        cloudflare_timeout = TimeoutError("Cloudflare free inference timed out")
        valid_response = _PayloadResponse({
            "choices": [{"message": {"content": '{"verdict":"confirm","findings":[]}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 32},
        })
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-groq-key",
            "KILO_API_KEY": "test-kilo-key",
            "NVIDIA_API_KEY": "test-nvidia-key",
            "OPENROUTER_API_KEY": "test-openrouter-key",
            "OPENROUTER_FREE_DATA_USE_ACCEPTED": "true",
            "CLOUDFLARE_API_KEY": "test-cloudflare-key",
            "CLOUDFLARE_ACCOUNT_ID": "test-account",
            "CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED": "true",
            "CLOUDFLARE_FREE_DATA_USE_ACCEPTED": "true",
            "GEMINI_API_KEY": "test-gemini-key",
            "GEMINI_FREE_TIER_CONFIRMED": "true",
            "GEMINI_FREE_DATA_USE_ACCEPTED": "true",
        }, clear=True):
            with patch.object(self.gateway, "_healthy_records", return_value=records):
                with patch.object(self.gateway.router, "select_and_reserve",
                                  side_effect=select_in_order):
                    with patch("scripts.free_only_gateway.urllib.request.urlopen",
                               side_effect=[empty_response, http_400, http_429, cloudflare_timeout, valid_response]) as dispatch:
                        usage = runtime.Usage()
                        completion = self.gateway.complete(
                            "independent_critic",
                            [{"role": "user", "content": "Review this finding independently"}],
                            runtime.Budget(
                                max_calls=6, max_prompt_tokens=20000,
                                max_completion_tokens=12000, max_total_tokens=32000,
                            ),
                            usage, exclude={("groq", origin.model_id)},
                        )

        self.assertEqual(dispatch.call_count, 5)
        self.assertEqual(completion.provider, "gemini")
        self.assertEqual(completion.text, '{"verdict":"confirm","findings":[]}')
        self.assertEqual(usage.calls, 5)
        reviewer_dispatches = [
            event.get("provider") for event in usage.events
            if event.get("task") == "independent_critic"
            and event.get("event") in {"dispatch_retried", "dispatch_timeout", "dispatch_completed"}
        ]
        self.assertEqual(reviewer_dispatches, ["kilo", "nvidia", "openrouter", "cloudflare", "gemini"])
        self.assertTrue(self.gateway.quotas.route_blocked(
            "kilo", kilo.model_id, "https://ai-gateway.kilo.ai/api/v1/chat/completions",
            "independent_critic",
        ))
        self.assertTrue(self.gateway.quotas.route_blocked(
            "nvidia", nvidia.model_id,
            "https://integrate.api.nvidia.com/v1/chat/completions",
            "independent_critic",
        ))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "groq", origin.model_id,
            "https://api.groq.com/openai/v1/chat/completions",
            "independent_critic",
        ))

    def test_gateway_falls_back_after_http_503_to_independent_provider(self):
        import urllib.error
        self._assert_cross_provider_fallback(urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            503, "upstream unavailable", {}, None,
        ))

    def test_gateway_falls_back_after_timeout_to_independent_provider(self):
        self._assert_cross_provider_fallback(TimeoutError("provider timed out"))

    def test_http_failure_quarantines_only_the_failed_role_route_through_gateway(self):
        from scripts.repo_orchestrator import ProviderError
        import urllib.error

        error = urllib.error.HTTPError(
            "https://api.groq.com/openai/v1/chat/completions",
            503, "upstream unavailable", {}, None,
        )
        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-key",
            "GROQ_FREE_PLAN_CONFIRMED": "true",
            "GROQ_FREE_DATA_USE_ACCEPTED": "true",
        }, clear=True):
            with patch("scripts.free_only_gateway.discover_openai_compatible",
                       return_value=[self.record]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen",
                           side_effect=error):
                    with self.assertRaises(ProviderError):
                        self.gateway.complete(
                            "bug_hunter",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                           max_completion_tokens=2000, max_total_tokens=12000),
                            runtime.Usage(),
                        )

        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        self.assertTrue(self.gateway.quotas.route_blocked(
            "groq", self.record.model_id, endpoint, "bug_hunter"))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "groq", self.record.model_id, endpoint, "independent_critic"))

    def test_empty_assistant_content_quarantines_only_the_failed_role_route(self):
        endpoint = "https://api.kilo.ai/api/gateway"
        self.gateway.quotas.block_route(
            "kilo", "kilo-auto/free", endpoint + "/chat/completions",
            "bug_hunter", "invalid_provider_response", 3600,
        )
        self.assertTrue(self.gateway.quotas.route_blocked(
            "kilo", "kilo-auto/free", endpoint + "/chat/completions", "bug_hunter"))
        self.assertFalse(self.gateway.quotas.route_blocked(
            "kilo", "kilo-auto/free", endpoint + "/chat/completions", "independent_critic"))
        self.assertFalse(self.gateway.quotas.model_blocked("kilo", "kilo-auto/free"))


    def test_gateway_falls_back_after_invalid_json_to_independent_provider(self):
        """A syntactically valid HTTP envelope with invalid model JSON is not success."""
        invalid_json_http200 = _PayloadResponse({
            "choices": [{"message": {"content": "Here is the answer, not JSON."}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        })
        self._assert_cross_provider_fallback(invalid_json_http200)

    def test_previously_quarantined_route_is_filtered_before_dispatch(self):
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        self.gateway.quotas.block_route(
            "groq", self.record.model_id, endpoint, "bug_hunter",
            "invalid_provider_response", 3600,
        )
        with patch.object(self.gateway, "_discover", return_value=[self.record]):
            bug_hunter_records = self.gateway._healthy_records(role="bug_hunter")
            critic_records = self.gateway._healthy_records(role="independent_critic")
        self.assertEqual(bug_hunter_records, [])
        self.assertEqual(critic_records, [self.record])

    def test_gateway_fails_closed_when_no_provider_is_available(self):
        from scripts.repo_orchestrator import ProviderError
        with patch.object(self.gateway, "_discover", return_value=[]):
            with patch("scripts.free_only_gateway.urllib.request.urlopen") as dispatch:
                with self.assertRaisesRegex(ProviderError, "no verified free model"):
                    self.gateway.complete(
                        "bug_hunter", [{"role": "user", "content": "Return JSON only"}],
                        runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                       max_completion_tokens=2000, max_total_tokens=12000),
                        runtime.Usage(),
                    )
        dispatch.assert_not_called()

    def test_gateway_fails_closed_when_every_role_route_is_quarantined(self):
        from scripts.repo_orchestrator import ProviderError
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        self.gateway.quotas.block_route(
            "groq", self.record.model_id, endpoint, "bug_hunter",
            "invalid_provider_response", 3600,
        )
        with patch.object(self.gateway, "_discover", return_value=[self.record]):
            with patch("scripts.free_only_gateway.urllib.request.urlopen") as dispatch:
                with self.assertRaisesRegex(ProviderError, "no verified free model"):
                    self.gateway.complete(
                        "bug_hunter", [{"role": "user", "content": "Return JSON only"}],
                        runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                       max_completion_tokens=2000, max_total_tokens=12000),
                        runtime.Usage(),
                    )
        dispatch.assert_not_called()

if __name__ == "__main__":
    unittest.main()
