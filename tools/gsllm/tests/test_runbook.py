# SPDX-License-Identifier: Apache-2.0
"""G07: every active provider key has a row in the runbook's quarterly review log."""
import unittest
from pathlib import Path

from gsllm.manifest import load_providers

ROOT = Path(__file__).resolve().parents[3]
RUNBOOK = ROOT / "docs/runbooks/gsllm.md"
SECTION = "## Revue trimestrielle des clés"


def review_log_rows() -> dict[str, list[str]]:
    text = RUNBOOK.read_text(encoding="utf-8")
    assert SECTION in text, f"section absente : {SECTION}"
    section = text.split(SECTION, 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 4 and cells[0].endswith("_API_KEY"):
            rows[cells[0]] = cells
    return rows


class RunbookReviewLogTests(unittest.TestCase):
    def test_every_enabled_provider_key_is_in_the_review_log(self):
        providers = load_providers(ROOT / "tools/gsllm/providers")
        rows = review_log_rows()
        for p in providers.values():
            if p.enabled:
                self.assertIn(p.key_env, rows, f"{p.id} : clé absente du journal de revue trimestrielle")

    def test_log_has_no_key_of_a_disabled_or_unknown_provider(self):
        enabled = {p.key_env for p in load_providers(ROOT / "tools/gsllm/providers").values() if p.enabled}
        self.assertEqual(set(review_log_rows()) - enabled, set())


if __name__ == "__main__":
    unittest.main()
