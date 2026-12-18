#!/usr/bin/env python3
"""Tests for durable mission state and P0 runtime safety primitives."""
from __future__ import annotations
import tempfile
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
    def test_secret_redaction(self):
        source = "token=supersecretvalue123 ghp_abcdefghijklmnopqrstuvwxyz123456"
        cleaned, count = runtime.redact_secrets(source)
        self.assertNotIn("supersecretvalue123", cleaned)
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz123456", cleaned)
        self.assertEqual(count, 2)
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


    def test_gateway_reserves_worst_case_completion_cost_before_network(self):
        config = {
            "providers": {"origin": {"base_url": "https://origin.invalid/v1", "api_key_env": "ORIGIN_KEY"}},
            "roles": {"bug_hunter": {"max_completion_tokens": 1000, "routes": [
                {"provider": "origin", "model": "m", "input_usd_per_million": 1, "output_usd_per_million": 100}
            ]}}
        }
        gateway = runtime.OpenAICompatibleGateway(config)
        usage = runtime.Usage()
        budget = runtime.Budget(max_cost_usd=0.01)
        with mock.patch.dict(runtime.os.environ, {"ORIGIN_KEY": "x"}), mock.patch.object(
            runtime.urllib.request, "urlopen"
        ) as request:
            with self.assertRaises(runtime.BudgetExceeded):
                gateway.complete("bug_hunter", [{"role": "user", "content": "short"}], budget, usage)
        request.assert_not_called()
        self.assertEqual(usage.calls, 0)


    def test_exclusive_lease_blocks_second_worker_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = mission_state.MissionStore(Path(tmp) / "missions.sqlite3")
            store.acquire_lease("m-lock", "worker-a", ttl_seconds=60)
            with self.assertRaises(RuntimeError):
                store.acquire_lease("m-lock", "worker-b", ttl_seconds=60)
            store.release_lease("m-lock", "worker-a")
            store.acquire_lease("m-lock", "worker-b", ttl_seconds=60)
            store.release_lease("m-lock", "worker-b")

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
