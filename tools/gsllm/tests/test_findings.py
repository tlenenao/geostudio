# SPDX-License-Identifier: Apache-2.0
import json
import time
import unittest

from gsllm.findings import MAX_RAW_CHARS, Evidence, Finding, fingerprint, parse_findings


def ev(**over):
    d = dict(path="a.py", line_start=1, line_end=1, quote="some quote here")
    d.update(over)
    return d


def item(**over):
    d = dict(kind="bug", severity="low", claim="c", reproduction="r", confidence=0.5, evidence=[ev()])
    d.update(over)
    return d


def raw(items):
    return json.dumps({"findings": items})


def finding(**over):
    base = dict(kind="bug", severity="medium", claim="x", reproduction="r", confidence=0.7,
                evidence=(Evidence("core/app/x.py", 3, 3, "open(path, 'w').write(data)"),))
    base.update(over)
    return Finding(**base)


class ParseTests(unittest.TestCase):
    def n(self, items):
        return len(parse_findings(raw(items)))

    def test_parses_a_valid_document(self):
        self.assertEqual(self.n([item()]), 1)

    def test_rejects_non_json_and_wrong_shape(self):
        for bad in ("not json", "[]", json.dumps({"nope": 1}), json.dumps({"findings": {}}),
                    json.dumps([{"findings": []}])):
            with self.assertRaises(ValueError):
                parse_findings(bad)

    def test_drops_unsafe_paths_or_unknown_kind(self):
        bad = ["../etc/passwd", "a/../b", "/abs", "a\\b", "a\x00b", "~/x", "~", ".git/config",
               "x/.git/hooks/pre-commit", "a//b", "./a", "", "a/", "a\nb"]
        items = [item(evidence=[ev(path=p)]) for p in bad] + [item(kind="exploit-me"), item(severity="x"), item()]
        self.assertEqual(self.n(items), 1)

    def test_keeps_gitignore_like_names(self):
        self.assertEqual(self.n([item(evidence=[ev(path=".gitignore")]), item(evidence=[ev(path="x/.github/ci.yml")])]), 2)

    def test_numeric_hardening(self):
        for bad in (dict(line_start=1.5), dict(line_start=True), dict(line_end="2"), dict(line_start=0),
                    dict(line_start=3, line_end=2), dict(line_end=10**9), dict(line_start=-1)):
            self.assertEqual(self.n([item(evidence=[ev(**bad)])]), 0, bad)
        for bad in (True, float("nan"), float("inf"), -0.1, 1.1, "0.5", None):
            self.assertEqual(self.n([item(confidence=bad)]), 0, bad)
        self.assertEqual(self.n([item(confidence=1)]), 1)

    def test_text_fields_must_be_str_and_are_bounded(self):
        for k in ("claim", "reproduction"):
            self.assertEqual(self.n([item(**{k: 5})]), 0)
            self.assertEqual(self.n([item(**{k: None})]), 0)
        f = parse_findings(raw([item(claim="é" * 5000)]))[0]
        self.assertEqual(len(f.claim), 4000)
        self.assertEqual(self.n([item(evidence=[ev(quote=7)])]), 0)
        self.assertEqual(self.n([item(evidence=[ev(quote="q" * 3000)])]), 0)

    def test_evidence_shape_dedupe_and_cap(self):
        self.assertEqual(self.n([item(evidence="x"), item(evidence=[1])]), 0)
        f = parse_findings(raw([item(evidence=[ev(), ev(), ev(line_start=2, line_end=2)])]))[0]
        self.assertEqual(len(f.evidence), 2)
        many = [ev(line_start=i, line_end=i) for i in range(1, 10)]
        self.assertEqual(self.n([item(evidence=many)]), 0)
        self.assertEqual(self.n([item(evidence=many[:8])]), 1)

    def test_non_dict_items_ignored(self):
        self.assertEqual(self.n([1, "x", None, item()]), 1)

    def test_fenced_block(self):
        self.assertEqual(len(parse_findings("```json\n" + raw([item()]) + "\n```")), 1)

    def test_prose_and_multiple_fences(self):
        good = raw([item()])
        self.assertEqual(len(parse_findings("Voici:\n" + good + "\nvoilà")), 1)
        multi = "```\nnot json\n```\ntext\n```json\n" + good + "\n```\n```json\n" + raw([]) + "\n```"
        self.assertEqual(len(parse_findings(multi)), 1)  # first fence that holds the document wins
        with self.assertRaises(ValueError):
            parse_findings("prose {not: json} ```json\n[]\n```")


class HostileInputTests(unittest.TestCase):
    PAYLOADS = {
        "objs": '{"a":' * 40000,
        "findings": '{"findings":' * 15000,
        "fences": "```json\n" * 25000,
        "deep_list": "[" * 100000,
        "deep_obj": '{"a":[' * 30000,
        "deep_embedded": "x " + '{"findings":[' * 15000,
    }

    def test_hostile_inputs_fail_fast_with_value_error(self):
        for name, raw in self.PAYLOADS.items():
            self.assertLess(len(raw), MAX_RAW_CHARS, name)
            t = time.perf_counter()
            with self.assertRaises(ValueError, msg=name):
                parse_findings(raw)
            self.assertLess(time.perf_counter() - t, 2.0, name)

    def test_oversized_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_findings(" " * (MAX_RAW_CHARS + 1) + raw([item()]))
        self.assertEqual(len(parse_findings(raw([item()]) + " " * 1000)), 1)

    def test_findings_object_after_junk_prose_braces(self):
        junk = "{ nope } " * 10
        self.assertEqual(len(parse_findings(junk + raw([item()]))), 1)


class FingerprintTests(unittest.TestCase):
    def test_ignores_wording_but_not_evidence_or_kind(self):
        a = finding(claim="un")
        self.assertEqual(fingerprint(a), fingerprint(finding(claim="deux", severity="high", confidence=0.1)))
        self.assertNotEqual(fingerprint(a), fingerprint(finding(evidence=(Evidence("core/app/x.py", 3, 3, "autre"),))))
        self.assertNotEqual(fingerprint(a), fingerprint(finding(kind="security")))
        self.assertEqual(len(fingerprint(a)), 16)

    def test_stable_under_order_whitespace_and_duplicates(self):
        e1, e2 = Evidence("a.py", 1, 1, "foo  bar"), Evidence("b.py", 2, 2, "baz")
        base = fingerprint(finding(evidence=(e1, e2)))
        self.assertEqual(base, fingerprint(finding(evidence=(e2, e1))))
        self.assertEqual(base, fingerprint(finding(evidence=(Evidence("a.py", 9, 9, " foo\n bar "), e2))))
        self.assertEqual(base, fingerprint(finding(evidence=(e1, e2, e1))))


if __name__ == "__main__":
    unittest.main()
