# SPDX-License-Identifier: Apache-2.0
import unittest

from gsllm.findings import Evidence, Finding
from gsllm.verify import verify

FILES = {"core/app/x.py": "a = 1\ndef save(path):\n    open(path, 'w').write(data)\nreturn a\n",
         "core/app/y.py": "l1\nl2\nl3\nl4\nl5\nl6\nTARGET_LINE_XYZ\nl8\n",
         "core/app/h.html": "value = a <<< b\n"}
Q = "open(path, 'w').write(data)"


def finding(**over):
    base = dict(kind="bug", severity="medium", claim="c", reproduction="r", confidence=0.7,
                evidence=(Evidence("core/app/x.py", 3, 3, Q),))
    base.update(over)
    return Finding(**base)


class VerifyTests(unittest.TestCase):
    def read(self, path):
        return FILES.get(path)

    def ok(self, *evs):
        return verify(finding(evidence=tuple(evs)), self.read)

    def test_accepts_an_exact_quote(self):
        self.assertTrue(verify(finding(), self.read).ok)

    def test_accepts_a_quote_within_two_lines_of_the_cited_range(self):
        self.assertTrue(self.ok(Evidence("core/app/x.py", 2, 2, Q)).ok)

    def test_slack_is_exactly_two_lines(self):
        t = "TARGET_LINE_XYZ"  # line 7
        self.assertTrue(self.ok(Evidence("core/app/y.py", 5, 5, t)).ok)
        self.assertTrue(self.ok(Evidence("core/app/y.py", 8, 8, t)).ok)
        self.assertFalse(self.ok(Evidence("core/app/y.py", 4, 4, t)).ok)

    def test_rejects_a_hallucinated_quote(self):
        r = self.ok(Evidence("core/app/x.py", 3, 3, "os.system(cmd)"))
        self.assertFalse(r.ok)
        self.assertIn("citation introuvable", r.reasons[0])

    def test_rejects_missing_file_and_out_of_range_lines(self):
        self.assertFalse(self.ok(Evidence("nope.py", 1, 1, Q)).ok)
        self.assertFalse(self.ok(Evidence("core/app/x.py", 40, 41, Q)).ok)
        self.assertFalse(self.ok(Evidence("core/app/x.py", 0, 1, Q)).ok)
        self.assertFalse(self.ok(Evidence("core/app/x.py", 3, 2, Q)).ok)

    def test_rejects_non_int_lines_defensively(self):
        for bad in (1.0, True, "1"):
            self.assertFalse(self.ok(Evidence("core/app/x.py", bad, 3, Q)).ok, bad)

    def test_rejects_a_finding_without_evidence(self):
        self.assertFalse(verify(finding(evidence=()), self.read).ok)

    def test_all_evidence_must_hold(self):
        r = self.ok(Evidence("core/app/x.py", 3, 3, Q), Evidence("core/app/x.py", 3, 3, "os.system(cmd)"))
        self.assertFalse(r.ok)
        self.assertEqual(len(r.reasons), 1)

    def test_short_or_empty_quotes_never_verify(self):
        for q in ("", "   ", "a", "a = 1", "def  s \n"):
            self.assertFalse(self.ok(Evidence("core/app/x.py", 1, 2, q)).ok, repr(q))
        self.assertIn("trop courte", self.ok(Evidence("core/app/x.py", 1, 1, "a")).reasons[0])

    def test_whitespace_insensitive(self):
        self.assertTrue(self.ok(Evidence("core/app/x.py", 3, 3, "open( path,'w' ).write( data )")).ok)
        self.assertTrue(self.ok(Evidence("core/app/x.py", 2, 3, "def save(path):\n open(path, 'w')")).ok)
        self.assertTrue(self.ok(Evidence("core/app/x.py", 3, 3, "open(path, 'w').\twrite(data)")).ok)

    def test_tolerates_angle_run_spacing_added_by_sanitizer(self):
        self.assertTrue(self.ok(Evidence("core/app/h.html", 1, 1, "value = a < << b")).ok)

    def test_does_not_match_across_the_cited_window(self):
        self.assertFalse(self.ok(Evidence("core/app/y.py", 1, 1, "TARGET_LINE_XYZ")).ok)


if __name__ == "__main__":
    unittest.main()
