import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "engineering_state", Path(__file__).with_name("engineering_state.py")
)
engineering_state = importlib.util.module_from_spec(SPEC)
sys.modules["engineering_state"] = engineering_state
SPEC.loader.exec_module(engineering_state)


class RepositoryInventoryTests(unittest.TestCase):
    def test_inventory_groups_only_supplied_tracked_paths(self):
        paths = [
            "core/app/main.py",
            "core/tests/test_main.py",
            "shell/src/app.tsx",
            ".github/workflows/ci.yml",
            "docs/architecture.md",
            "core/pyproject.toml",
            "shell/package.json",
            ".env",
            "node_modules/pkg/index.js",
            "untracked.py",
        ]
        result = engineering_state.build_inventory(paths, root=Path("."))
        self.assertEqual(result["counts"]["source"], 2)
        self.assertEqual(result["counts"]["tests"], 1)
        self.assertEqual(result["counts"]["workflows"], 1)
        self.assertEqual(result["counts"]["documentation"], 1)
        self.assertEqual(result["counts"]["manifests"], 2)
        self.assertNotIn(".env", result["files"]["source"])
        self.assertNotIn("untracked.py", result["files"]["source"])
        self.assertNotIn("node_modules/pkg/index.js", result["files"]["source"])

    def test_inventory_is_deterministic(self):
        paths = ["z.py", "a.ts", "tests/test_a.py", ".github/workflows/ci.yml"]
        first = engineering_state.build_inventory(paths, root=Path("."))
        second = engineering_state.build_inventory(reversed(paths), root=Path("."))
        self.assertEqual(first, second)

    def test_manifest_dependency_counts_are_reported_when_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\ndependencies = ["fastapi", "httpx"]\n', encoding="utf-8"
            )
            result = engineering_state.build_inventory(["pyproject.toml"], root=root)
        self.assertEqual(result["manifests"][0]["declared_dependencies"], 2)


class EngineeringLedgerTests(unittest.TestCase):
    def test_create_and_same_state_update_are_idempotent(self):
        state = engineering_state.empty_ledger()
        first = engineering_state.create_task(state, "TASK-1", "Map repository", now="2026-12-18T00:00:00Z")
        second = engineering_state.create_task(state, "TASK-1", "Map repository", now="2026-12-18T01:00:00Z")
        self.assertEqual(first, second)
        self.assertEqual(len(state["tasks"]), 1)
        updated = engineering_state.transition_task(state, "TASK-1", "queued", now="2026-12-18T02:00:00Z")
        self.assertEqual(updated["status"], "queued")

    def test_reusing_task_id_with_different_title_is_rejected(self):
        state = engineering_state.empty_ledger()
        engineering_state.create_task(state, "TASK-1", "First title")
        with self.assertRaises(ValueError):
            engineering_state.create_task(state, "TASK-1", "Different title")

    def test_only_declared_transitions_are_allowed(self):
        state = engineering_state.empty_ledger()
        engineering_state.create_task(state, "TASK-1", "Map repository")
        engineering_state.transition_task(state, "TASK-1", "running")
        engineering_state.transition_task(state, "TASK-1", "completed")
        with self.assertRaises(ValueError):
            engineering_state.transition_task(state, "TASK-1", "queued")

    def test_running_can_fail_then_be_requeued(self):
        state = engineering_state.empty_ledger()
        engineering_state.create_task(state, "TASK-1", "Map repository")
        engineering_state.transition_task(state, "TASK-1", "running")
        engineering_state.transition_task(state, "TASK-1", "failed", evidence={"error": "timeout"})
        engineering_state.transition_task(state, "TASK-1", "queued")
        self.assertEqual(state["tasks"]["TASK-1"]["status"], "queued")

    def test_unknown_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            engineering_state.validate_ledger({"schema_version": 99, "tasks": {}})

    def test_save_and_load_round_trip(self):
        state = engineering_state.empty_ledger()
        engineering_state.create_task(state, "TASK-1", "Map repository")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            engineering_state.save_ledger(target, state)
            self.assertEqual(engineering_state.load_ledger(target), state)
            self.assertEqual(list(Path(tmp).iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
