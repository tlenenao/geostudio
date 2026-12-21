import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ProviderCheckWorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (ROOT / ".github/workflows/provider-check.yml").read_text(encoding="utf-8")
        cls.matrix = (ROOT / "scripts/provider_matrix_smoke.py").read_text(encoding="utf-8")

    def test_manual_inputs_are_explicit_and_default_off(self):
        self.assertIn("workflow_dispatch:", self.workflow)
        for name in ("run_provider_matrix", "run_mission_smoke"):
            self.assertIn(f"      {name}:", self.workflow)
            self.assertIn("default: false", self.workflow)
            self.assertIn("type: boolean", self.workflow)
            self.assertIn(f"inputs.{name}", self.workflow)

    def test_no_commit_message_dependency(self):
        self.assertNotIn("github.event.head_commit.message", self.workflow)

    def test_live_steps_are_opt_in_and_explicitly_skipped_by_default(self):
        self.assertIn("if: success() && inputs.run_provider_matrix", self.workflow)
        self.assertIn("if: success() && inputs.run_mission_smoke", self.workflow)
        self.assertIn("Provider matrix — SKIPPED (manual opt-in disabled)", self.workflow)
        self.assertIn("Mission smoke — SKIPPED (manual opt-in disabled)", self.workflow)
        self.assertIn("no inference request was attempted", self.workflow)

    def test_live_checks_cannot_be_enabled_together(self):
        self.assertIn("must run in separate dispatches", self.workflow)

    def test_provider_discovery_skips_when_secrets_are_missing(self):
        self.assertIn("Provider catalog discovery — SKIPPED (no credentials configured)", self.workflow)
        self.assertNotIn("REQUIRED_PROVIDERS:", self.workflow)

    def test_kilo_is_not_an_inference_candidate(self):
        required = self.matrix.split("REQUIRED_PROVIDER_ORDER =", 1)[1].split("\n", 1)[0]
        self.assertNotIn("kilo", required)
        self.assertIn('"kilo": "Disabled:', self.matrix)
        self.assertIn("free-tier inference eligibility is not demonstrated", self.matrix)

    def test_no_permissive_failure_masking(self):
        self.assertNotIn("continue-on-error:", self.workflow)


if __name__ == "__main__":
    unittest.main()
