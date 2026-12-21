import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import provider_matrix_smoke


class ProviderMatrixSequentialTests(unittest.TestCase):
    def test_providers_are_probed_in_declared_order_one_at_a_time(self):
        gateways = {"groq": object(), "gemini": object(), "cloudflare": object(), "openrouter": object()}
        calls = []

        def probe(provider, gateway):
            calls.append(provider)
            return {"provider": provider, "status": "success"}

        with patch.object(provider_matrix_smoke, "_probe_provider", side_effect=probe):
            results = provider_matrix_smoke._run_probes_sequential(
                provider_matrix_smoke.PROBE_PROVIDER_ORDER, gateways
            )

        self.assertEqual(calls, ["groq", "gemini", "cloudflare", "openrouter"])
        self.assertEqual(list(results), ["groq", "kilo", "gemini", "cloudflare", "openrouter"])
        self.assertTrue(all(item["status"] == "success" for item in results.values()))
        self.assertNotIn("kilo", provider_matrix_smoke.REQUIRED_PROVIDER_ORDER)
        self.assertNotIn("kilo", provider_matrix_smoke.PROBE_PROVIDER_ORDER)
        self.assertIn("free-tier inference eligibility is not demonstrated", provider_matrix_smoke.DISABLED_PROVIDER_REASONS["kilo"])
        self.assertEqual(provider_matrix_smoke.DISABLED_PROVIDER_REASONS["nvidia"].split(":")[0], "Temporarily disabled")


if __name__ == "__main__":
    unittest.main()
