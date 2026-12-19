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
        gateways = {"groq": object(), "kilo": object(), "nvidia": object()}
        calls = []

        def probe(provider, gateway):
            calls.append(provider)
            return {"provider": provider, "status": "success"}

        with patch.object(provider_matrix_smoke, "_probe_provider", side_effect=probe):
            results = provider_matrix_smoke._run_probes_sequential(
                ("groq", "kilo", "nvidia", "gemini", "cloudflare"), gateways
            )

        self.assertEqual(calls, ["groq", "kilo", "nvidia"])
        self.assertEqual(list(results), ["groq", "kilo", "nvidia"])
        self.assertTrue(all(item["status"] == "success" for item in results.values()))


if __name__ == "__main__":
    unittest.main()
