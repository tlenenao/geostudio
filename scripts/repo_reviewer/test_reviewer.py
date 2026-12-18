# SPDX-License-Identifier: Apache-2.0
import importlib.util
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("reviewer", Path(__file__).with_name("reviewer.py"))
reviewer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reviewer)

class ReviewerTests(unittest.TestCase):
    def test_redacts_assignment_and_bearer(self):
        value = reviewer.redact("OPENROUTER_API_KEY=secret-value Bearer abc.def")
        self.assertNotIn("secret-value", value)
        self.assertNotIn("abc.def", value)

    def test_rejects_path_traversal(self):
        with self.assertRaises(ValueError):
            reviewer.safe_file("../../etc/passwd")

    def test_memory_atomic_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "memory.json"
            expected = {"schema_version": 1, "investigations": {}, "discoveries": [], "runs": []}
            tmp = p.with_suffix(p.suffix + ".tmp")
            tmp.write_text(__import__("json").dumps(expected), encoding="utf-8")
            tmp.replace(p)
            self.assertEqual(reviewer.memory_load(p), expected)

    def test_corrupt_memory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "memory.json"
            p.write_text("{bad", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                reviewer.memory_load(p)
            self.assertEqual(p.read_text(encoding="utf-8"), "{bad")

if __name__ == "__main__":
    unittest.main()
