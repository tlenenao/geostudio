import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "engineering_contract", Path(__file__).with_name("engineering_contract.py")
)
engineering_contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engineering_contract)


def valid_work_item():
    return {
        "id": "ENG-001",
        "title": "Prevent stale search results",
        "intent": "Ensure older requests cannot overwrite newer search results.",
        "acceptance_criteria": ["A stale response never replaces the latest result."],
        "test_plan": ["RED: add a deterministic out-of-order response test."],
        "implementation_steps": ["GREEN: add request-generation fencing."],
        "verification_commands": ["npm run test -- search.test.ts"],
        "tdd_phases": ["red", "green", "refactor", "verify"],
        "risk": "medium",
        "autonomy": "propose",
    }


class EngineeringContractTests(unittest.TestCase):
    def test_accepts_complete_tdd_work_item(self):
        errors = engineering_contract.validate_work_item(valid_work_item())
        self.assertEqual(errors, [])

    def test_rejects_missing_test_plan(self):
        item = valid_work_item()
        item["test_plan"] = []
        self.assertIn("test_plan must contain at least one test-first case", engineering_contract.validate_work_item(item))

    def test_rejects_tdd_phase_reordering(self):
        item = valid_work_item()
        item["tdd_phases"] = ["green", "red", "refactor", "verify"]
        self.assertIn("tdd_phases must be red -> green -> refactor -> verify", engineering_contract.validate_work_item(item))

    def test_rejects_unbounded_autonomy(self):
        item = valid_work_item()
        item["autonomy"] = "merge"
        self.assertIn("autonomy must be observe or propose", engineering_contract.validate_work_item(item))

    def test_rejects_missing_acceptance_criteria(self):
        item = valid_work_item()
        item["acceptance_criteria"] = []
        self.assertIn("acceptance_criteria must not be empty", engineering_contract.validate_work_item(item))

    def test_markdown_packet_contains_tdd_and_safety_sections(self):
        rendered = engineering_contract.render_work_item(valid_work_item())
        self.assertIn("## TDD", rendered)
        self.assertIn("RED", rendered)
        self.assertIn("## Autonomy boundary", rendered)
        self.assertIn("No merge or direct push", rendered)


if __name__ == "__main__":
    unittest.main()
