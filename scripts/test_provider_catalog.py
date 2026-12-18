import unittest
import tempfile
from pathlib import Path

from scripts.provider_catalog import (
    ModelRecord, VERIFIED_FREE, UNKNOWN, attach_eligibility, is_routable,
    normalize_gemini_models, normalize_openai_models, select_candidate, CatalogCache,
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

    def test_unknown_capability_is_not_treated_as_supported(self):
        record = ModelRecord("p", "m", capabilities={"tools": None})
        self.assertIsNone(select_candidate([record], {"tools": True}, now=10))


if __name__ == "__main__":
    unittest.main()
