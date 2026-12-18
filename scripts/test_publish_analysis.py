import unittest

import publish_analysis


class PublishAnalysisTests(unittest.TestCase):
    def finding(self, exploration, verification):
        return {
            "exploration": exploration,
            "verification": verification,
            "fingerprint": "a" * 20,
        }

    def test_allows_distinct_independent_provider(self):
        item = self.finding(
            {"provider": "nvidia"},
            {"mode": "independent", "provider": "openrouter"},
        )
        self.assertTrue(publish_analysis.is_independently_verified(item))

    def test_rejects_same_provider_self_review(self):
        item = self.finding(
            {"provider": "openrouter"},
            {"mode": "same-provider", "provider": "openrouter"},
        )
        self.assertFalse(publish_analysis.is_independently_verified(item))

    def test_rejects_missing_or_inconsistent_verification(self):
        missing = {"fingerprint": "a" * 20}
        same = self.finding(
            {"provider": "openrouter"},
            {"mode": "independent", "provider": "openrouter"},
        )
        self.assertFalse(publish_analysis.is_independently_verified(missing))
        self.assertFalse(publish_analysis.is_independently_verified(same))

    def test_digest_requires_explicit_mode_and_strict_shape(self):
        digest = {
            "theme": "digest",
            "title": "GeoStudio weekly digest",
            "body": "A factual weekly summary. " * 8,
            "fingerprint": "b" * 20,
            "severity": "low",
            "confidence": "high",
            "effort": "small",
        }
        self.assertEqual(publish_analysis.publishable_findings([digest], mode="digest"), [digest])
        self.assertEqual(publish_analysis.publishable_findings([digest]), [])
        invalid = dict(digest, severity="critical")
        with self.assertRaises(ValueError):
            publish_analysis.publishable_findings([invalid], mode="digest")

    def test_digest_mode_rejects_multiple_items(self):
        digest = {
            "theme": "digest",
            "title": "GeoStudio weekly digest",
            "body": "A factual weekly summary. " * 8,
            "fingerprint": "b" * 20,
            "severity": "low",
            "confidence": "high",
            "effort": "small",
        }
        with self.assertRaises(ValueError):
            publish_analysis.publishable_findings([digest, digest], mode="digest")

    def test_publishable_findings_filters_unverified_candidates(self):
        verified = self.finding(
            {"provider": "nvidia"},
            {"mode": "independent", "provider": "openrouter"},
        )
        unverified = self.finding(
            {"provider": "openrouter"},
            {"mode": "same-provider", "provider": "openrouter"},
        )
        self.assertEqual(publish_analysis.publishable_findings([verified, unverified]), [verified])


if __name__ == "__main__":
    unittest.main()
