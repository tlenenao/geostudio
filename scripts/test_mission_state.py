#!/usr/bin/env python3
"""Tests for durable mission state and P0 runtime safety primitives."""
from __future__ import annotations
import tempfile
from contextlib import closing
import unittest
from unittest import mock
from pathlib import Path
import mission_state
import repo_orchestrator as runtime

class MissionStateTests(unittest.TestCase):
    def test_checkpoint_roundtrip_and_idempotent_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            state = {"mission": "audit", "status": "running", "completed_roles": ["mapper"]}
            store.checkpoint("m-1", state, event="agent_completed", idempotency_key="m-1:mapper")
            store.checkpoint("m-1", state, event="agent_completed", idempotency_key="m-1:mapper")
            self.assertEqual(store.load("m-1"), state)
            self.assertEqual(len(store.events("m-1")), 1)
    def test_atomic_mission_budget_reservations_cannot_oversubscribe(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            barrier = threading.Barrier(2)
            limits = {"max_calls": 1, "max_prompt_tokens": 100,
                      "max_completion_tokens": 100, "max_total_tokens": 200,
                      "reserve_calls": 1, "reserve_prompt_tokens": 10,
                      "reserve_completion_tokens": 10}
            def reserve(task):
                barrier.wait()
                try:
                    return store.reserve_budget("m-budget", f"r-{task}", task,
                                                limits=limits, baseline_usage={})
                except RuntimeError:
                    return False
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(reserve, ("a", "b")))
            self.assertEqual(sum(results), 1)

    def test_budget_reservation_is_idempotent_and_ambiguous_usage_stays_charged(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            limits = {"max_calls": 2, "max_prompt_tokens": 100,
                      "max_completion_tokens": 100, "max_total_tokens": 200,
                      "reserve_calls": 1, "reserve_prompt_tokens": 20,
                      "reserve_completion_tokens": 30}
            self.assertTrue(store.reserve_budget("m-budget", "r-a", "task-a",
                                                 limits=limits, baseline_usage={}))
            self.assertFalse(store.reserve_budget("m-budget", "r-a", "task-a",
                                                  limits=limits, baseline_usage={}))
            self.assertTrue(store.settle_budget("r-a", calls=1, prompt_tokens=4,
                                                completion_tokens=5, ambiguous=True))
            self.assertFalse(store.settle_budget("r-a", calls=1, prompt_tokens=4,
                                                 completion_tokens=5))
            with self.assertRaises(RuntimeError):
                store.reserve_budget("m-budget", "r-b", "task-b",
                                     limits=dict(limits, max_calls=1,
                                                 reserve_calls=1, reserve_prompt_tokens=1,
                                                 reserve_completion_tokens=1),
                                     baseline_usage={})

    def test_abandoned_budget_reservations_recover_as_ambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            limits = {"max_calls": 2, "max_prompt_tokens": 100,
                      "max_completion_tokens": 100, "max_total_tokens": 200,
                      "reserve_calls": 1, "reserve_prompt_tokens": 20,
                      "reserve_completion_tokens": 30}
            store.reserve_budget("m-recover", "r-a", "task-a",
                                 limits=limits, baseline_usage={})
            self.assertEqual(store.recover_abandoned_budget_reservations("m-recover"), 1)
            self.assertFalse(store.release_budget("r-a"))

    def test_secret_redaction(self):
        source = "token=supersecretvalue123 ghp_abcdefghijklmnopqrstuvwxyz123456"
        cleaned, count = runtime.redact_secrets(source)
        self.assertNotIn("supersecretvalue123", cleaned)
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz123456", cleaned)
        self.assertEqual(count, 2)

    def test_model_output_redaction_covers_groq_and_bearer_tokens(self):
        groq_token = "gsk_" + "A" * 32
        bearer_token = "Bearer " + "B" * 32
        cleaned = runtime.redact_payload({
            "summary": "credential " + groq_token,
            "details": ["header " + bearer_token],
        })
        serialized = str(cleaned)
        self.assertNotIn(groq_token, serialized)
        self.assertNotIn(bearer_token, serialized)
        self.assertIn("[REDACTED_SECRET]", serialized)

    def test_evidence_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "src").mkdir()
            (root / "src/a.py").write_text("print('safe')\n", encoding="utf-8")
            evidence = [{"kind": "repository", "path": "src/a.py", "line_start": 1, "line_end": 1}]
            enriched = runtime.evidence_with_fingerprints(root, evidence, "a" * 40)
            self.assertEqual(enriched[0]["commit"], "a" * 40)
            self.assertEqual(len(enriched[0]["content_sha256"]), 64)
    def test_evidence_rejects_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = runtime.evidence_with_fingerprints(Path(tmp),
                [{"kind": "repository", "path": "../outside", "line_start": 1, "line_end": 1}], "a" * 40)
            self.assertEqual(result, [])


    def test_live_gateway_is_disabled_without_free_tier_and_quota_evidence(self):
        gateway = runtime.OpenAICompatibleGateway({})
        with mock.patch.object(runtime.urllib.request, "urlopen") as request:
            with self.assertRaises(runtime.ProviderError):
                gateway.complete("bug_hunter", [{"role": "user", "content": "test"}],
                                 runtime.Budget(), runtime.Usage())
            request.assert_not_called()


    def test_exclusive_lease_blocks_second_worker_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            store.acquire_lease("m-lock", "worker-a", ttl_seconds=60)
            with self.assertRaises(RuntimeError):
                store.acquire_lease("m-lock", "worker-b", ttl_seconds=60)
            store.release_lease("m-lock", "worker-a")
            store.acquire_lease("m-lock", "worker-b", ttl_seconds=60)
            store.release_lease("m-lock", "worker-b")


    def test_lease_heartbeat_renews_and_rejects_lost_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            with mock.patch.object(mission_state.time, "time", return_value=100):
                store.acquire_lease("m-heartbeat", "worker-a", ttl_seconds=60)
            with mock.patch.object(mission_state.time, "time", return_value=120):
                store.renew_lease("m-heartbeat", "worker-a", ttl_seconds=90)
            with closing(mission_state.sqlite3.connect(store.path)) as db:
                expires = db.execute("SELECT expires_at FROM mission_leases WHERE mission_id=?",
                                     ("m-heartbeat",)).fetchone()[0]
            self.assertEqual(expires, 210)
            with self.assertRaises(RuntimeError):
                store.renew_lease("m-heartbeat", "wrong-owner", ttl_seconds=90)
            store.release_lease("m-heartbeat", "worker-a")

    def test_expired_lease_can_be_reclaimed(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            store.acquire_lease("m-expire", "worker-a", ttl_seconds=1)
            with mock.patch.object(mission_state.time, "time", return_value=mission_state.time.time() + 2):
                store.acquire_lease("m-expire", "worker-b", ttl_seconds=60)
            store.release_lease("m-expire", "worker-b")

    def test_checkpoint_export_import_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = mission_state.MissionStore(root / "source.sqlite3")
            state = {"mission": "audit", "status": "running", "completed_roles": ["mapper"]}
            store.checkpoint("m-export", state, event="agent_completed",
                             idempotency_key="m-export:mapper")
            exported = root / "artifacts" / "checkpoint.sqlite3"
            store.export_to(exported)
            restored = mission_state.MissionStore.import_from(exported, root / "restored.sqlite3")
            self.assertEqual(restored.load("m-export"), state)
            self.assertEqual(len(restored.events("m-export")), 1)

if __name__ == "__main__":
    unittest.main()
