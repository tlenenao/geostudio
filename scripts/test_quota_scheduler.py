import tempfile
import threading
import unittest
from pathlib import Path

from scripts.quota_scheduler import QuotaExceeded, QuotaStore


class QuotaStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = QuotaStore(Path(self.tmp.name) / "quota.sqlite3")
        self.store.set_limit("groq:account", "rpm", 2, 60,
                             source="https://console.groq.com/docs/rate-limits",
                             confidence="documented")
        self.store.set_limit("groq:account", "tpm", 100, 60,
                             source="response_header", confidence="header")

    def tearDown(self):
        self.tmp.cleanup()

    def test_reservation_settlement_and_persistence(self):
        reservation = self.store.reserve("groq:account", {"rpm": 1, "tpm": 40}, now=120)
        self.assertEqual(self.store.usage("groq:account", now=120)["rpm"]["remaining"], 1)
        self.store.settle(reservation, {"rpm": 1, "tpm": 25}, now=120)
        self.assertEqual(self.store.usage("groq:account", now=120)["tpm"]["used"], 25)
        reopened = QuotaStore(self.store.path)
        self.assertEqual(reopened.usage("groq:account", now=120)["rpm"]["used"], 1)

    def test_unknown_limits_fail_closed(self):
        with self.assertRaises(QuotaExceeded):
            self.store.reserve("groq:account", {"rpd": 1}, now=120)

    def test_concurrent_reservations_cannot_oversubscribe(self):
        barrier = threading.Barrier(8)
        outcomes = []
        lock = threading.Lock()
        def worker():
            barrier.wait()
            try:
                self.store.reserve("groq:account", {"rpm": 1}, now=120)
                result = "reserved"
            except QuotaExceeded:
                result = "blocked"
            with lock:
                outcomes.append(result)
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(outcomes.count("reserved"), 2)
        self.assertEqual(outcomes.count("blocked"), 6)

    def test_provider_observed_remaining_tightens_local_quota_and_expires(self):
        self.store.observe_remaining("groq:account", "tpm", 12, 100,
                                      reset_at=180, now=120)
        state = self.store.usage("groq:account", now=120)["tpm"]
        self.assertEqual(state["remaining"], 12)
        self.assertEqual(state["observed_remaining"], 12)
        self.assertEqual(state["observed_source"], "response_header")
        self.assertEqual(self.store.usage("groq:account", now=181)["tpm"]["remaining"], 100)

    def test_account_api_snapshot_is_not_double_subtracted_on_refresh(self):
        self.store.set_limit("groq:account", "rpd", 100, 86400,
                             source="https://provider.example/limits",
                             confidence="documented")
        reservation = self.store.reserve("groq:account", {"rpd": 1}, now=120)
        self.store.settle(reservation, {"rpd": 1}, now=120)
        self.store.observe_remaining("groq:account", "rpd", 40, 100,
                                     reset_at=86400, source="account_api", now=120)
        state = self.store.usage("groq:account", now=120)["rpd"]
        self.assertEqual(state["remaining"], 40)
        self.assertEqual(state["observed_source"], "account_api")
        next_reservation = self.store.reserve("groq:account", {"rpd": 1}, now=121)
        self.store.settle(next_reservation, {"rpd": 1}, now=121)
        self.assertEqual(self.store.usage("groq:account", now=121)["rpd"]["remaining"], 39)

    def test_account_snapshot_decreases_after_each_local_request(self):
        self.store.set_limit("groq:account", "rpd", 100, 86400,
                             source="https://provider.example/limits",
                             confidence="documented")
        self.store.observe_remaining("groq:account", "rpd", 40, 100,
                                     reset_at=86400, source="account_api", now=120)
        first = self.store.reserve("groq:account", {"rpd": 1}, now=121)
        self.store.settle(first, {"rpd": 1}, now=121)
        second = self.store.reserve("groq:account", {"rpd": 1}, now=122)
        self.store.settle(second, {"rpd": 1}, now=122)
        self.assertEqual(self.store.usage("groq:account", now=122)["rpd"]["remaining"], 38)

    def test_model_health_quarantine_expires_and_can_be_cleared(self):
        self.store.block_model("gemini", "retired-model", "http_404_model_unavailable",
                               60, now=100)
        self.assertTrue(self.store.model_blocked("gemini", "retired-model", now=120))
        self.assertFalse(self.store.model_blocked("gemini", "retired-model", now=161))
        self.store.block_model("kilo", "toolcall-only", "plain_chat_unsupported",
                               3600, now=100)
        self.store.clear_model_block("kilo", "toolcall-only")
        self.assertFalse(self.store.model_blocked("kilo", "toolcall-only", now=120))

    def test_release_and_expiry_restore_capacity(self):
        reservation = self.store.reserve("groq:account", {"rpm": 2}, now=120)
        self.store.release(reservation)
        self.store.reserve("groq:account", {"rpm": 2}, now=120)
        self.assertEqual(self.store.usage("groq:account", now=120)["rpm"]["remaining"], 0)
        self.store.reserve("groq:account", {"rpm": 2}, now=301)
        self.assertEqual(self.store.usage("groq:account", now=301)["rpm"]["remaining"], 0)





    def test_route_health_is_persistent_and_scoped_by_endpoint_and_role(self):
        endpoint = "https://api.example/v1/chat/completions"
        self.store.block_route("provider-a", "model-a", endpoint, "bug_hunter",
                               "empty_assistant_content", 300, now=100)
        self.assertTrue(self.store.route_blocked(
            "provider-a", "model-a", endpoint, "bug_hunter", now=101))
        self.assertFalse(self.store.route_blocked(
            "provider-a", "model-a", endpoint, "independent_critic", now=101))
        self.assertFalse(self.store.route_blocked(
            "provider-a", "model-a", "https://other.example/v1/chat/completions",
            "bug_hunter", now=101))
        reopened = QuotaStore(self.store.path)
        self.assertTrue(reopened.route_blocked(
            "provider-a", "model-a", endpoint, "bug_hunter", now=101))
        self.assertFalse(reopened.route_blocked(
            "provider-a", "model-a", endpoint, "bug_hunter", now=401))
        reopened.clear_route_block("provider-a", "model-a", endpoint, "bug_hunter")
        self.assertFalse(reopened.route_blocked(
            "provider-a", "model-a", endpoint, "bug_hunter", now=101))

if __name__ == "__main__":
    unittest.main()
