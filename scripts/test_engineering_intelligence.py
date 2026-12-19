import importlib.util
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("engineering_intelligence", Path(__file__).with_name("engineering_intelligence.py"))
ledger_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ledger_module)

COMMIT = "a" * 40


def add_one(state):
    return ledger_module.record_observation(
        state, role="bug_hunter", category="correctness", subject="stale response",
        summary="An older request may overwrite a newer response.", commit=COMMIT,
        evidence=[{"kind": "repository", "path": "src/search.ts", "line_start": 10, "line_end": 15}],
        confidence="medium", now="2026-12-18T10:00:00Z",
    )


class IntelligenceLedgerTests(unittest.TestCase):
    def test_empty_ledger_and_observation_round_trip(self):
        state = ledger_module.empty_ledger("2026-12-18T00:00:00Z")
        item = add_one(state)
        self.assertEqual(item["status"], "observed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            ledger_module.save_ledger(path, state)
            self.assertEqual(ledger_module.load_ledger(path), state)

    def test_repeat_observation_is_deduplicated_and_keeps_decision(self):
        state = ledger_module.empty_ledger()
        item = add_one(state)
        ledger_module.transition_observation(state, item["id"], "triaged", actor="primary_agent", rationale="Relevant")
        add_one(state)
        self.assertEqual(len(state["observations"]), 1)
        self.assertEqual(item["occurrences"], 2)
        self.assertEqual(item["status"], "triaged")

    def test_same_subject_in_different_files_is_not_deduplicated(self):
        state = ledger_module.empty_ledger()
        first = add_one(state)
        second = ledger_module.record_observation(
            state, role="bug_hunter", category="correctness", subject="stale response",
            summary="The same symptom is observed in another module.", commit=COMMIT,
            evidence=[{"kind": "repository", "path": "src/other-search.ts", "line_start": 2, "line_end": 4}],
        )
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(len(state["observations"]), 2)

    def test_secondary_agent_cannot_accept_or_triage(self):
        state = ledger_module.empty_ledger()
        item = add_one(state)
        with self.assertRaises(PermissionError):
            ledger_module.transition_observation(state, item["id"], "triaged", actor="secondary_agent", rationale="self approval")

    def test_only_primary_or_human_can_accept(self):
        state = ledger_module.empty_ledger()
        item = add_one(state)
        ledger_module.transition_observation(state, item["id"], "triaged", actor="primary_agent", rationale="Evidence reviewed")
        ledger_module.transition_observation(state, item["id"], "accepted", actor="human", rationale="Approved for planning")
        self.assertEqual(item["status"], "accepted")

    def test_accepted_is_terminal(self):
        state = ledger_module.empty_ledger()
        item = add_one(state)
        ledger_module.transition_observation(state, item["id"], "triaged", actor="primary_agent", rationale="Review")
        ledger_module.transition_observation(state, item["id"], "accepted", actor="primary_agent", rationale="Accept")
        with self.assertRaises(ValueError):
            ledger_module.transition_observation(state, item["id"], "stale", actor="human", rationale="late")

    def test_rejects_invalid_commit_and_evidence(self):
        state = ledger_module.empty_ledger()
        with self.assertRaises(ValueError):
            ledger_module.record_observation(
                state, role="bug_hunter", category="bug", subject="bad", summary="bad", commit="main",
                evidence=[{"kind": "repository", "path": "../secret"}],
            )

    def test_head_commit_is_validated_and_round_trips(self):
        state = ledger_module.empty_ledger(commit=COMMIT)
        self.assertEqual(state["head_commit"], COMMIT)
        ledger_module.validate_ledger(state)
        with self.assertRaises(ValueError):
            ledger_module.empty_ledger(commit="main")

    def test_head_commit_is_validated_and_round_trips(self):
        state = ledger_module.empty_ledger(commit=COMMIT)
        self.assertEqual(state["head_commit"], COMMIT)
        ledger_module.validate_ledger(state)
        with self.assertRaises(ValueError):
            ledger_module.empty_ledger(commit="main")

    def test_external_research_requires_url_and_retrieval_date(self):
        state = ledger_module.empty_ledger()
        with self.assertRaises(ValueError):
            ledger_module.record_observation(
                state, role="dependency_researcher", category="dependency", subject="library",
                summary="Potential compatibility issue", commit=COMMIT,
                evidence=[{"kind": "external", "url": "https://example.com"}],
            )

    def test_test_result_requires_command_and_exit_code(self):
        state = ledger_module.empty_ledger()
        with self.assertRaises(ValueError):
            ledger_module.record_observation(
                state, role="test_analyst", category="test", subject="unit tests",
                summary="Tests passed", commit=COMMIT,
                evidence=[{"kind": "test", "command": "pytest"}],
            )

    def test_counter_evidence_must_be_structured_strings(self):
        state = ledger_module.empty_ledger()
        with self.assertRaises(ValueError):
            ledger_module.record_observation(
                state, role="bug_hunter", category="bug", subject="invalid counter evidence",
                summary="Bad evidence type.", commit=COMMIT,
                evidence=[{"kind": "repository", "path": "src/a.py"}],
                counter_evidence=[{"claim": "not a string"}],
            )

    def test_bad_path_and_status_are_rejected(self):
        state = ledger_module.empty_ledger()
        for path in ("/etc/passwd", "../../secret"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                ledger_module.record_observation(
                    state, role="bug_hunter", category="bug", subject="bad path", summary="bad",
                    commit=COMMIT, evidence=[{"kind": "repository", "path": path}],
                )


if __name__ == "__main__":
    unittest.main()
