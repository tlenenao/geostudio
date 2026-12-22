# SPDX-License-Identifier: Apache-2.0
import shutil
import tempfile
import unittest
from pathlib import Path

from gsllm.client import ProviderError, chat
from gsllm.ledger import Ledger
from gsllm.manifest import load_providers
from gsllm.router import Need, Router
from tests.fake_provider import FakeProvider, Response

REAL = Path(__file__).resolve().parents[1] / "providers"
OK = {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
NEED = Need(est_input=500, est_output=200)
MSG = [{"role": "user", "content": "hi"}]


class RealManifestsTests(unittest.TestCase):
    def test_every_shipped_manifest_loads_and_is_internally_consistent(self):
        providers = load_providers(REAL)
        self.assertGreaterEqual(len(providers), 7)
        for p in providers.values():
            self.assertTrue(p.models, f"{p.id}: no model")
            for m in p.models:
                self.assertTrue(m.limits, f"{p.id}/{m.id}: a free route without any limit cannot be budgeted")

    def test_openrouter_models_are_all_free_variants(self):
        for p in load_providers(REAL).values():
            if p.id == "openrouter":
                self.assertTrue(all(m.id.endswith(":free") for m in p.models))

    def test_providers_without_keys_yield_no_route(self):
        self.assertEqual(Router(load_providers(REAL), Ledger(), {}).candidates(NEED), [])

    def test_unconfirmed_providers_stay_disabled_and_may_train_needs_consent(self):
        providers = load_providers(REAL)
        for pid in ("aihorde", "ovh"):
            self.assertFalse(providers[pid].enabled)
            self.assertEqual(providers[pid].data_use, "may_train")
        env = {p.key_env: "k" for p in providers.values()}
        env.update({n: "x" for p in providers.values() for n in p.extra_env})
        self.assertEqual(Router(providers, Ledger(), env).candidates(NEED), [])  # keys alone: fail closed
        gates = {"gemini": "GEMINI_FREE_TIER_CONFIRMED", "groq": "GROQ_FREE_PLAN_CONFIRMED",
                 "cloudflare": "CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED", "nvidia": "NVIDIA_NIM_ENDPOINT_ENABLED"}
        for pid, var in gates.items():
            self.assertEqual(providers[pid].requires_env_true, (var,))
            full = {**env, var: "true", "GSLLM_DATA_USE_ACCEPTED": pid}
            got = {c.provider.id for c in Router(providers, Ledger(), full).candidates(NEED)}
            self.assertEqual(got, {pid})

    def test_published_limits_only_where_the_archive_publishes_them(self):
        providers = load_providers(REAL)
        for p in providers.values():
            for m in p.models:
                if m.limit_source == "published":
                    self.assertEqual(p.id, "groq")
                    self.assertEqual(m.limits, {"rpm": 10, "rpd": 100, "tpm": 8000, "tpd": 200000})


class AddRemoveProviderTests(unittest.TestCase):
    """Adding or removing a provider is a file operation: no code, no routing change."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = FakeProvider([Response(200, OK)] * 5)
        self.addCleanup(self.fake.close)

    def manifest(self, pid, url):
        (self.dir / f"{pid}.toml").write_text(f'''
id = "{pid}"
enabled = true
protocol = "openai-chat"
base_url = "{url}"
key_env = "{pid.upper()}_KEY"
data_use = "none"
[[models]]
id = "{pid}/model"
family = "fam-{pid}"
context = 8000
max_output = 512
limits = {{ rpd = 50, rpm = 10 }}
''')

    def test_new_provider_is_routable_and_callable_with_zero_code_change(self):
        self.manifest("newco", self.fake.base_url)
        providers = load_providers(self.dir)
        router = Router(providers, Ledger(), {"NEWCO_KEY": "k"})
        route = router.pick(NEED)
        self.assertEqual(route.provider.id, "newco")
        got = chat(route.provider, route.model, {"NEWCO_KEY": "k"}, MSG, max_tokens=10)
        self.assertEqual(got.text, "ok")

    def test_removed_provider_disappears_and_the_other_keeps_working(self):
        self.manifest("one", self.fake.base_url)
        self.manifest("two", self.fake.base_url)
        env = {"ONE_KEY": "k", "TWO_KEY": "k"}
        (self.dir / "one.toml").unlink()
        router = Router(load_providers(self.dir), Ledger(), env)
        self.assertEqual({c.provider.id for c in router.candidates(NEED)}, {"two"})

    def test_provider_error_then_ledger_block_removes_the_route(self):
        self.manifest("flaky", self.fake.base_url)
        ledger = Ledger()
        router = Router(load_providers(self.dir), ledger, {"FLAKY_KEY": "k"})
        route = router.pick(NEED)
        bad = FakeProvider([Response(404, {"error": "gone"})])
        self.addCleanup(bad.close)
        self.manifest("flaky", bad.base_url)
        p = load_providers(self.dir)["flaky"]
        with self.assertRaises(ProviderError) as e:
            chat(p, route.model, {"FLAKY_KEY": "k"}, MSG, max_tokens=5)
        ledger.block(route.key, 10**12, e.exception.kind)
        self.assertIsNone(router.pick(NEED))


class ExtraEnvUrlTests(unittest.TestCase):
    """Cloudflare style: the account id is part of the URL and must never leak into errors."""

    ACCOUNT = "acc-9f3a77c1"

    def provider(self, url):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "cf.toml").write_text(f'''
id = "cf"
enabled = true
protocol = "openai-chat"
base_url = "{url}/accounts/{{CF_ACCOUNT_ID}}/ai/v1"
key_env = "CF_KEY"
extra_env = ["CF_ACCOUNT_ID"]
data_use = "none"
[[models]]
id = "@cf/x/y"
family = "y"
context = 8000
max_output = 512
limits = {{ rpd = 50 }}
''')
        p = load_providers(tmp)["cf"]
        return p, p.models[0]

    def test_account_id_is_substituted_in_the_url(self):
        fake = FakeProvider([Response(200, OK)])
        self.addCleanup(fake.close)
        p, m = self.provider(fake.base_url)
        got = chat(p, m, {"CF_KEY": "sk-1", "CF_ACCOUNT_ID": self.ACCOUNT}, MSG, max_tokens=5)
        self.assertEqual(got.text, "ok")
        self.assertTrue(fake.requests[0].path.startswith(f"/accounts/{self.ACCOUNT}/ai/v1/"), fake.requests[0].path)

    def test_account_id_never_appears_in_a_raised_error(self):
        body = {"error": f"account {self.ACCOUNT} not found, key sk-1"}
        fake = FakeProvider([Response(404, body)])
        self.addCleanup(fake.close)
        p, m = self.provider(fake.base_url)
        with self.assertRaises(ProviderError) as e:
            chat(p, m, {"CF_KEY": "sk-1", "CF_ACCOUNT_ID": self.ACCOUNT}, MSG, max_tokens=5)
        self.assertNotIn(self.ACCOUNT, str(e.exception))
        self.assertNotIn("sk-1", str(e.exception))

    def test_missing_extra_env_is_an_auth_error_without_network(self):
        p, m = self.provider("http://127.0.0.1:1")
        with self.assertRaises(ProviderError) as e:
            chat(p, m, {"CF_KEY": "sk-1"}, MSG, max_tokens=5)
        self.assertEqual(e.exception.kind, "auth")


if __name__ == "__main__":
    unittest.main()
