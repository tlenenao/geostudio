# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path

from gsllm.manifest import ManifestError, load_providers

GOOD = """
id = "acme"
enabled = true
protocol = "openai-chat"
base_url = "https://api.acme.test/v1"
key_env = "ACME_API_KEY"
data_use = "may_train"
reset_hour_utc = 0
reserve = 0.1

[[models]]
id = "acme/small"
family = "acme-small"
context = 32000
max_output = 4096
json_mode = true
limit_source = "published"
limits = { rpm = 10, rpd = 100, tpm = 8000, tpd = 200000 }
"""


def load(text: str, name: str = "acme.toml"):
    with tempfile.TemporaryDirectory() as d:
        Path(d, name).write_text(text)
        return load_providers(Path(d))


class ManifestTests(unittest.TestCase):
    def test_loads_a_valid_manifest(self):
        p = load(GOOD)["acme"]
        self.assertEqual(p.models[0].limits["rpd"], 100)
        self.assertEqual(p.models[0].family, "acme-small")
        self.assertEqual(p.extra_env, ())

    def test_rejects_unknown_protocol(self):
        with self.assertRaisesRegex(ManifestError, "protocol"):
            load(GOOD.replace("openai-chat", "carrier-pigeon"))

    def test_rejects_model_without_family(self):
        with self.assertRaisesRegex(ManifestError, "family"):
            load(GOOD.replace('family = "acme-small"\n', ""))

    def test_rejects_unknown_limit_dimension(self):
        with self.assertRaisesRegex(ManifestError, "limit"):
            load(GOOD.replace("rpm = 10", "rps = 10"))

    def test_rejects_reserve_out_of_range(self):
        with self.assertRaisesRegex(ManifestError, "reserve"):
            load(GOOD.replace("reserve = 0.1", "reserve = 0.9"))

    def test_rejects_bad_data_use(self):
        with self.assertRaisesRegex(ManifestError, "data_use"):
            load(GOOD.replace("may_train", "whatever"))

    def test_rejects_file_name_not_matching_id(self):
        with self.assertRaisesRegex(ManifestError, "file name"):
            load(GOOD, name="other.toml")

    def test_rejects_duplicate_model_ids(self):
        dup = GOOD + GOOD[GOOD.index("[[models]]"):]
        with self.assertRaisesRegex(ManifestError, "duplicate"):
            load(dup)

    def test_rejects_placeholder_env_not_declared(self):
        bad = GOOD.replace('"https://api.acme.test/v1"', '"https://api.acme.test/{ACCT}/v1"')
        with self.assertRaisesRegex(ManifestError, "ACCT"):
            load(bad)


if __name__ == "__main__":
    unittest.main()
