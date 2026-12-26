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
    def test_requires_env_true_defaults_empty_and_validates(self):
        self.assertEqual(load(GOOD)["acme"].requires_env_true, ())
        ok = load(GOOD.replace("reserve = 0.1", 'reserve = 0.1\nrequires_env_true = ["A_OK", "B2"]'))["acme"]
        self.assertEqual(ok.requires_env_true, ("A_OK", "B2"))
        for bad in ('"A_OK"', '[1]', '["lower"]', '["A-B"]', '[""]', '["1A"]'):
            with self.assertRaises(ManifestError, msg=bad):
                load(GOOD.replace("reserve = 0.1", f"reserve = 0.1\nrequires_env_true = {bad}"))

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

    def test_rejects_wrong_typed_values(self):
        cases = {
            "enabled": GOOD.replace("enabled = true", 'enabled = "false"'),
            "json_mode": GOOD.replace("json_mode = true", 'json_mode = "false"'),
            "context": GOOD.replace("context = 32000", "context = true"),
            "context ": GOOD.replace("context = 32000", "context = 0"),
            "limits": GOOD.replace("limits = { rpm = 10, rpd = 100, tpm = 8000, tpd = 200000 }", "limits = 5"),
            "models": GOOD[: GOOD.index("[[models]]")] + 'models = ["x"]\n',
            "extra_env": GOOD.replace('key_env =', 'extra_env = "ACCT"\nkey_env ='),
            "base_url": GOOD.replace('base_url = "https://api.acme.test/v1"', "base_url = 5"),
            "reset_hour_utc": GOOD.replace("reset_hour_utc = 0", "reset_hour_utc = 2.7"),
            "reserve": GOOD.replace("reserve = 0.1", 'reserve = "x"'),
        }
        for key, text in cases.items():
            with self.subTest(key=key):
                with self.assertRaisesRegex(ManifestError, key.strip()):
                    load(text)

    def test_rejects_out_of_range_and_invalid(self):
        for key, text in {
            "reset_hour_utc": GOOD.replace("reset_hour_utc = 0", "reset_hour_utc = 24"),
            "limit_source": GOOD.replace('"published"', '"rumour"'),
            "id": GOOD.replace('id = "acme/small"\n', ""),
        }.items():
            with self.subTest(key=key):
                with self.assertRaisesRegex(ManifestError, key):
                    load(text)

    def test_syntax_error_names_the_file(self):
        with self.assertRaisesRegex(ManifestError, "acme.toml"):
            load("id = = 1")

    def test_model_errors_name_the_model(self):
        with self.assertRaisesRegex(ManifestError, "acme/small"):
            load(GOOD.replace("rpm = 10", "rps = 10"))

    def test_reasoning_models_have_their_switch_and_nothing_else_is_accepted(self):
        from gsllm.protocols import ADAPTERS
        providers = load_providers(Path(__file__).resolve().parent.parent / "providers")
        glm = providers["cloudflare"].models[0]
        _, body = ADAPTERS["openai-chat"].build(glm, [], 100, False)
        self.assertEqual((body["chat_template_kwargs"], body["model"]), ({"enable_thinking": False}, glm.id))
        self.assertTrue(all(m.body == {"reasoning_effort": "low"} for m in providers["groq"].models))
        with tempfile.TemporaryDirectory() as d:
            src = (Path(__file__).resolve().parent.parent / "providers" / "groq.toml").read_text(encoding="utf-8")
            (Path(d) / "groq.toml").write_text(src.replace("reasoning_effort", "model"), encoding="utf-8")
            with self.assertRaises(ManifestError):
                load_providers(Path(d))

    def test_shipped_families_are_lineages_not_size_tiers(self):
        """The challenger must be another family: Flash-Lite may never "confirm" Flash."""
        providers = load_providers(Path(__file__).resolve().parent.parent / "providers")
        self.assertEqual({m.family for m in providers["gemini"].models}, {"gemini"})
        tiers = ("lite", "flash", "mini", "nano", "small", "large", "pro", "ultra")
        for p in providers.values():
            for m in p.models:
                self.assertFalse(set(m.family.split("-")) & set(tiers), (p.id, m.id, m.family))

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(load_providers(Path(d)), {})


if __name__ == "__main__":
    unittest.main()
