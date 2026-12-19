import tempfile
import unittest
from pathlib import Path

from check_reviewer_workflows import validate_workflow


class ReviewerWorkflowContractTests(unittest.TestCase):
    def validate(self, content: str, files=()):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in files:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# test\n", encoding="utf-8")
            return validate_workflow(Path(".github/workflows/test.yml"), content, root)

    def test_detects_missing_python_script(self):
        errors = self.validate("jobs:\n  test:\n    steps:\n      - run: python3 scripts/missing.py\n")
        self.assertTrue(any("does not exist" in item for item in errors))

    def test_accepts_existing_python_script(self):
        errors = self.validate("jobs:\n  test:\n    steps:\n      - run: python3 scripts/check.py\n", ["scripts/check.py"])
        self.assertEqual(errors, [])

    def test_detects_empty_env_mapping(self):
        errors = self.validate("jobs:\n  test:\n    steps:\n      - env:\n        run: echo nope\n")
        self.assertTrue(any("empty env" in item for item in errors))

    def test_detects_duplicate_env_keys(self):
        content = "jobs:\n  test:\n    env:\n      TOKEN: one\n      TOKEN: two\n"
        errors = self.validate(content)
        self.assertTrue(any("duplicate env key TOKEN" in item for item in errors))

    def test_detects_unpinned_actions(self):
        errors = self.validate("jobs:\n  test:\n    steps:\n      - uses: actions/checkout@v4\n")
        self.assertTrue(any("not pinned" in item for item in errors))

    def test_detects_escaped_expressions(self):
        escaped = chr(92) + chr(36) + "{{ github.run_id }}"
        errors = self.validate("name: test\nvalue: " + escaped + "\n")
        self.assertTrue(any("escaped GitHub expression" in item for item in errors))


if __name__ == "__main__":
    unittest.main()
