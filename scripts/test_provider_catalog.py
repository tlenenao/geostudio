import unittest
import tempfile
import os
import json
from unittest.mock import patch
import urllib.error
from scripts.quota_scheduler import QuotaStore
from pathlib import Path

from scripts.provider_catalog import (
    ModelRecord, VERIFIED_FREE, UNKNOWN, CONDITIONAL, NOT_FREE, attach_eligibility, is_routable,
    normalize_gemini_models, normalize_openai_models, select_candidate, CatalogCache, QuotaAwareRouter,
    discover_gemini,
)


class ProviderCatalogTests(unittest.TestCase):
    def test_openai_catalog_normalizes_without_inventing_capabilities_or_free_status(self):
        items = normalize_openai_models("sample", {"data": [
            {"id": "m1", "context_length": 8192}, {"name": "missing-id"}
        ]}, now=100)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].context_length, 8192)
        self.assertEqual(items[0].free_tier_eligibility, UNKNOWN)
        self.assertEqual(items[0].capabilities, {})


    def test_openai_catalog_preserves_free_endpoint_and_data_use_metadata(self):
        items = normalize_openai_models("kilo", {"data": [{
            "id": "upstage/solar-mini-4-5-free",
            "isFree": True,
            "mayTrainOnYourPrompts": False,
            "pricing": {"prompt": "0", "completion": "0"},
            "per_request_limits": None,
        }]}, now=100)
        self.assertTrue(items[0].provider_metadata["is_free"])
        self.assertFalse(items[0].provider_metadata["may_train_on_prompts"])
        self.assertEqual(items[0].provider_metadata["pricing_prompt"], "0")

    def test_quota_store_labels_local_guardrails_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            quotas.set_limit("kilo:account", "tpm", 12000, 60,
                             source="local_policy", confidence="local_guardrail")
            self.assertEqual(quotas.limits("kilo:account")["tpm"]["confidence"],
                             "local_guardrail")
            with self.assertRaises(ValueError):
                quotas.set_limit("kilo:account", "tpd", 50000, 86400,
                                 source="local_policy", confidence="documented")

    def test_openrouter_catalog_extracts_capabilities_but_does_not_assume_free(self):
        items = normalize_openai_models("openrouter", {"data": [
            {"id": "dynamic-free", "context_length": 65536,
             "top_provider": {"max_completion_tokens": 4096},
             "supported_parameters": ["tools", "response_format", "reasoning"],
             "architecture": {"input_modalities": ["text", "image"],
                              "output_modalities": ["text"], "modality": "text+image->text"},
             "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "dynamic-paid", "pricing": {"prompt": "0.1", "completion": "0.2"}}
        ]}, now=100)
        free_like, paid = items
        self.assertEqual(free_like.max_output_tokens, 4096)
        self.assertTrue(free_like.capabilities["tools"])
        self.assertTrue(free_like.capabilities["json_schema"])
        self.assertTrue(free_like.capabilities["reasoning"])
        self.assertTrue(free_like.capabilities["vision"])
        self.assertEqual(free_like.free_tier_eligibility, CONDITIONAL)
        self.assertEqual(paid.free_tier_eligibility, NOT_FREE)
        self.assertIsNone(free_like.capabilities.get("chat"))

    def test_gemini_discovery_uses_x_goog_api_key_header_not_query_string(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1):
                return json.dumps({"models": [{"name": "models/gemini-test",
                    "supportedGenerationMethods": ["generateContent"]}]}).encode()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret"}):
            with patch("scripts.provider_catalog.urllib.request.urlopen", return_value=Response()) as mocked:
                result = discover_gemini()
        request = mocked.call_args.args[0]
        self.assertEqual(request.full_url, "https://generativelanguage.googleapis.com/v1beta/models")
        self.assertEqual(request.get_header("X-goog-api-key"), "test-secret")
        self.assertNotIn("test-secret", request.full_url)
        self.assertEqual(result[0].model_id, "gemini-test")

    def test_gemini_401_diagnostic_keeps_google_status_without_exposing_body(self):
        body = json.dumps({"error": {"code": 401, "status": "UNAUTHENTICATED",
            "message": "API key not valid. Please pass a valid API key.",
            "errors": [{"reason": "API_KEY_INVALID"}]}}).encode()
        error = urllib.error.HTTPError("https://generativelanguage.googleapis.com/v1beta/models",
            401, "Unauthorized", {}, __import__("io").BytesIO(body))
        with patch("scripts.provider_catalog.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 401.*UNAUTHENTICATED.*API_KEY_INVALID"):
                from scripts.provider_catalog import _request_json
                _request_json("https://generativelanguage.googleapis.com/v1beta/models")

    def test_gemini_catalog_methods_do_not_prove_free_tier(self):
        items = normalize_gemini_models({"models": [{
            "name": "models/gemini-example", "inputTokenLimit": 32768,
            "outputTokenLimit": 4096,
            "supportedGenerationMethods": ["generateContent", "streamGenerateContent"]
        }]}, now=100)
        self.assertEqual(items[0].model_id, "gemini-example")
        self.assertTrue(items[0].capabilities["chat"])
        self.assertIsNone(items[0].capabilities["tools"])
        self.assertEqual(items[0].free_tier_eligibility, UNKNOWN)

    def test_malformed_and_empty_catalogs(self):
        self.assertEqual(normalize_openai_models("x", {"data": []}), [])
        self.assertEqual(normalize_gemini_models({"models": []}), [])
        with self.assertRaises(ValueError):
            normalize_openai_models("x", {"models": []})

    def test_free_eligibility_requires_source_timestamp_and_scope(self):
        record = ModelRecord("p", "m")
        downgraded = attach_eligibility(record, status=VERIFIED_FREE,
            evidence={"source": "not-a-url", "checked_at": 1, "scope": "account"},
            account_access="verified")
        self.assertEqual(downgraded.free_tier_eligibility, UNKNOWN)
        self.assertFalse(is_routable(downgraded, now=10))


    def test_expired_free_tier_evidence_is_not_routable(self):
        record = ModelRecord("p", "m", capabilities={"chat": True},
            free_tier_eligibility=VERIFIED_FREE,
            eligibility_evidence={"source": "https://provider.example/free",
                                  "checked_at": 100, "scope": "account"},
            availability="available", last_successful_health_check=100 + 31 * 86400,
            account_access="verified")
        self.assertFalse(is_routable(record, now=100 + 31 * 86400))

    def test_only_verified_free_accessible_healthy_capable_models_route(self):
        base = ModelRecord("p", "m", context_length=65536,
            capabilities={"chat": True, "tools": True},
            free_tier_eligibility=VERIFIED_FREE,
            eligibility_evidence={"source": "https://provider.example/pricing",
                                  "checked_at": 100, "scope": "provider_policy"},
            discovered_at=100, availability="available",
            last_successful_health_check=100, account_access="verified")
        self.assertIsNotNone(select_candidate([base], {"chat": True, "tools": True,
                                                       "min_context_tokens": 32768}, now=110))
        self.assertIsNone(select_candidate([base], {"vision": True}, now=110))
        self.assertIsNone(select_candidate([base], {"tools": True,
            "min_context_tokens": 100000}, now=110))
        self.assertIsNone(select_candidate([base], {"chat": True},
            excluded_pairs={("p", "m")}, now=110))


    def test_catalog_cache_ttl_stale_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = CatalogCache(Path(tmp) / "catalog.sqlite3")
            records = normalize_openai_models("groq", {"data": [{"id": "dynamic-id"}]}, now=100)
            cache.put("groq", records, fetched_at=100)
            fresh = cache.get("groq", ttl_seconds=60, now=120)
            self.assertIsNotNone(fresh)
            self.assertEqual(fresh[0][0].model_id, "dynamic-id")
            self.assertIsNone(cache.get("groq", ttl_seconds=60, now=200))
            stale = cache.get("groq", ttl_seconds=60, now=200, allow_stale=True)
            self.assertEqual(stale[0][0].availability, UNKNOWN)
            self.assertIsNone(stale[0][0].last_successful_health_check)
            cache.invalidate("groq")
            self.assertIsNone(cache.get("groq", ttl_seconds=60, now=120))


    def test_quota_aware_router_reserves_and_settles_only_eligible_dynamic_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            quotas.set_limit("groq:account", "rpm", 5, 60,
                             source="https://console.groq.com/docs/rate-limits",
                             confidence="documented")
            quotas.set_limit("groq:account", "tpm", 1000, 60,
                             source="response_header", confidence="header")
            quotas.set_limit("groq:catalog-discovered-id", "rpd", 100, 86400,
                             source="https://console.groq.com/docs/rate-limits",
                             confidence="documented")
            record = ModelRecord("groq", "catalog-discovered-id", context_length=32768,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={"source": "https://console.groq.com/docs/rate-limits",
                                      "checked_at": 100, "scope": "provider_policy"},
                discovered_at=100, availability="available",
                last_successful_health_check=100, account_access="verified")
            router = QuotaAwareRouter(quotas)
            reservation = router.select_and_reserve([record], {"chat": True,
                "min_context_tokens": 8192}, estimated_prompt_tokens=100,
                estimated_output_tokens=50, now=110)
            self.assertIsNotNone(reservation)
            self.assertEqual(reservation.record.model_id, "catalog-discovered-id")
            self.assertEqual(quotas.usage("groq:account", now=110)["rpm"]["reserved"], 1)
            router.settle(reservation, prompt_tokens=80, completion_tokens=40)
            self.assertEqual(quotas.usage("groq:account", now=110)["rpm"]["used"], 1)
            self.assertEqual(quotas.usage("groq:account", now=110)["tpm"]["used"], 120)
            self.assertEqual(quotas.usage("groq:catalog-discovered-id", now=110)["rpd"]["used"], 1)

    def test_router_prefers_route_with_more_live_quota_headroom(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            records = []
            for provider, model, remaining in (("groq", "busy", 100), ("kilo", "free", 900)):
                scope = f"{provider}:account"
                quotas.set_limit(scope, "rpm", 10, 60,
                                 source="local_policy", confidence="local_guardrail")
                quotas.set_limit(scope, "tpm", 1000, 60,
                                 source="local_policy", confidence="local_guardrail")
                if remaining < 1000:
                    used = 1000 - remaining
                    reservation = quotas.reserve(scope, {"rpm": 1, "tpm": used}, now=120)
                    quotas.settle(reservation, {"rpm": 1, "tpm": used}, now=120)
                quotas.set_limit(f"{provider}:{model}", "rpm", 10, 60,
                                 source="local_policy", confidence="local_guardrail")
                quotas.set_limit(f"{provider}:{model}", "tpm", 1000, 60,
                                 source="local_policy", confidence="local_guardrail")
                records.append(ModelRecord(
                    provider, model, context_length=32768, max_output_tokens=4096,
                    capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                    eligibility_evidence={"source": "https://provider.example/free",
                                          "checked_at": 120, "scope": "provider_policy"},
                    availability="available", last_successful_health_check=120,
                    account_access="verified",
                ))
            router = QuotaAwareRouter(quotas)
            reservation = router.select_and_reserve(
                records, {"chat": True, "min_context_tokens": 8192},
                estimated_prompt_tokens=50, estimated_output_tokens=50, now=120,
            )
            self.assertIsNotNone(reservation)
            self.assertEqual(reservation.record.provider_id, "kilo")

    def test_quota_reservation_uses_selected_models_output_capacity(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            for scope in ("groq:account", "groq:compact-model"):
                quotas.set_limit(scope, "rpm", 5, 60,
                                 source="local_policy", confidence="local_guardrail")
                quotas.set_limit(scope, "tpm", 2000, 60,
                                 source="local_policy", confidence="local_guardrail")
            record = ModelRecord(
                "groq", "compact-model", context_length=8192, max_output_tokens=200,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={"source": "https://provider.example/free",
                                      "checked_at": 100, "scope": "provider_policy"},
                availability="available", last_successful_health_check=100,
                account_access="verified",
            )
            router = QuotaAwareRouter(quotas)
            reservation = router.select_and_reserve(
                [record], {"chat": True}, estimated_prompt_tokens=100,
                estimated_output_tokens=1000, now=110,
            )
            self.assertIsNotNone(reservation)
            self.assertEqual(quotas.usage("groq:account", now=110)["tpm"]["reserved"], 300)

    def test_router_derives_output_from_remaining_tpm_after_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            for scope in ("groq:account", "groq:adaptive-model"):
                quotas.set_limit(scope, "rpm", 5, 60,
                                 source="local_policy", confidence="local_guardrail")
                quotas.set_limit(scope, "tpm", 1000, 60,
                                 source="local_policy", confidence="local_guardrail")
                used = 700
                reservation = quotas.reserve(scope, {"tpm": used}, now=120)
                quotas.settle(reservation, {"tpm": used}, now=120)
            record = ModelRecord(
                "groq", "adaptive-model", context_length=8192, max_output_tokens=4096,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={"source": "https://provider.example/free",
                                      "checked_at": 100, "scope": "provider_policy"},
                availability="available", last_successful_health_check=100,
                account_access="verified",
            )
            router = QuotaAwareRouter(quotas)
            reservation = router.select_and_reserve(
                [record], {"chat": True, "min_output_tokens": 100},
                estimated_prompt_tokens=200, estimated_output_tokens=2000, now=120,
            )
            self.assertIsNotNone(reservation)
            self.assertEqual(reservation.output_tokens, 100)
            self.assertEqual(quotas.usage("groq:account", now=120)["tpm"]["reserved"], 300)

    def test_quota_router_reserves_and_settles_model_specific_neurons(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            source = "https://developers.cloudflare.com/workers-ai/platform/pricing/"
            for scope in ("cloudflare:account", "cloudflare:@cf/zai-org/glm-4.7-flash"):
                quotas.set_limit(scope, "rpm", 30, 60, source="local_policy",
                                 confidence="local_guardrail")
                quotas.set_limit(scope, "tpm", 12000, 60, source="local_policy",
                                 confidence="local_guardrail")
                quotas.set_limit(scope, "neurons", 10000, 86400, source=source,
                                 confidence="documented")
            record = ModelRecord(
                "cloudflare", "@cf/zai-org/glm-4.7-flash", context_length=131072,
                capabilities={"chat": True},
                free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={"source": source, "checked_at": 100,
                                      "scope": "provider_policy"},
                availability="available", last_successful_health_check=100,
                account_access="verified",
                provider_metadata={"neurons_per_million_input": 5500,
                                    "neurons_per_million_output": 36400},
            )
            router = QuotaAwareRouter(quotas)
            reservation = router.select_and_reserve(
                [record], {"chat": True}, estimated_prompt_tokens=100,
                estimated_output_tokens=200, now=110,
            )
            self.assertIsNotNone(reservation)
            self.assertEqual(quotas.usage("cloudflare:account", now=110)["neurons"]["reserved"], 8)
            router.settle(reservation, prompt_tokens=100, completion_tokens=100)
            self.assertEqual(quotas.usage("cloudflare:account", now=110)["neurons"]["used"], 5)

    def test_quota_aware_router_rejects_unknown_limits_and_non_independent_critic(self):
        with tempfile.TemporaryDirectory() as tmp:
            quotas = QuotaStore(Path(tmp) / "quota.sqlite3")
            record = ModelRecord("groq", "m", context_length=32768,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence={"source": "https://example.test/policy",
                                      "checked_at": 100, "scope": "provider_policy"},
                availability="available", last_successful_health_check=100,
                account_access="verified")
            router = QuotaAwareRouter(quotas)
            self.assertIsNone(router.select_and_reserve([record], {"chat": True},
                estimated_prompt_tokens=10, estimated_output_tokens=10, now=110))
            self.assertIsNone(router.select_and_reserve([record], {"chat": True},
                estimated_prompt_tokens=10, estimated_output_tokens=10,
                excluded_pairs={("other-provider", "m")}, now=110))

    def test_excluded_pair_does_not_exclude_other_models_from_same_provider(self):
        evidence = {"source": "https://example.test/free", "checked_at": 100,
                    "scope": "provider_policy"}
        records = [
            ModelRecord("openrouter", "model-a", context_length=32768,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence=evidence, availability="available",
                last_successful_health_check=100, account_access="verified"),
            ModelRecord("openrouter", "model-b", context_length=32768,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence=evidence, availability="available",
                last_successful_health_check=100, account_access="verified"),
            ModelRecord("groq", "model-c", context_length=32768,
                capabilities={"chat": True}, free_tier_eligibility=VERIFIED_FREE,
                eligibility_evidence=evidence, availability="available",
                last_successful_health_check=100, account_access="verified"),
        ]
        selected = select_candidate(
            records[:2], {"chat": True},
            excluded_pairs={("openrouter", "model-a")}, now=110,
        )
        self.assertEqual((selected.provider_id, selected.model_id), ("openrouter", "model-b"))

    def test_unknown_capability_is_not_treated_as_supported(self):
        record = ModelRecord("p", "m", capabilities={"tools": None})
        self.assertIsNone(select_candidate([record], {"tools": True}, now=10))


if __name__ == "__main__":
    unittest.main()
