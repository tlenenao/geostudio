# SPDX-License-Identifier: Apache-2.0
import json
import re
import unittest
from datetime import datetime, timezone

from gsllm.findings import Evidence, Finding, fingerprint
from gsllm.panel import Verdict
from gsllm.publish import (
    ALLOWED_FLAGS, ALLOWED_SUBCOMMANDS, LABELS, WARNING, IssueDraft, Plan, apply_plan, count_published_today,
    existing_fingerprints_from, plan_publication, record_from_json, safe_fence, verdict_to_record,
)

REPO = "tlenenao/geostudio"


def make_finding(claim="écriture non bornée", severity="high", confidence=0.9, quote="open(path).write(d)",
                 path="core/app/x.py", reproduction="git grep open"):
    return Finding("bug", severity, claim, (Evidence(path, 2, 3, quote),), reproduction, confidence)


def rec(status="confirmed", notes=("vu",), models=("groq/llama", "@cf/x"), **kw):
    f = make_finding(**kw)
    return verdict_to_record(Verdict(f, fingerprint(f), status, tuple(models), tuple(notes)))


def plan(records, known=frozenset(), today=0, **kw):
    return plan_publication(list(records), set(known), published_today=today, **kw)


class RecordSchema(unittest.TestCase):
    def test_round_trip(self):
        f = make_finding()
        v = Verdict(f, fingerprint(f), "confirmed", ("a/b",), ("n",))
        self.assertEqual(record_from_json(json.loads(json.dumps(verdict_to_record(v)))), v)

    def test_tampered_records_are_refused(self):
        bad = []
        for mutate in (
            lambda r: r.update(fingerprint="ABCDEF0123456789"),
            lambda r: r.update(fingerprint="0123456789abcdef-->"),
            lambda r: r.update(status="published"),
            lambda r: r.update(models="a/b"),
            lambda r: r.update(models=["a b`"]),
            lambda r: r.update(notes=["x" * 5000]),
            lambda r: r.update(notes=[1]),
            lambda r: r.update(extra=1),
            lambda r: r.update(labels=["admin"]),
            lambda r: r["finding"].update(severity="critical"),
            lambda r: r["finding"].update(confidence=True),
            lambda r: r["finding"]["evidence"][0].update(path="../etc/passwd"),
            lambda r: r.pop("finding"),
        ):
            r = rec()
            mutate(r)
            bad.append(r)
        bad.append([])
        for r in bad:
            with self.assertRaises(ValueError, msg=repr(r)[:120]):
                record_from_json(r)

    def test_invalid_record_is_skipped_not_raised(self):
        p = plan([{"fingerprint": "x"}])
        self.assertEqual(p.create, ())
        self.assertEqual(len(p.skipped), 1)

    def test_fingerprint_must_match_finding(self):
        r = rec()
        r["fingerprint"] = "0" * 16  # would bypass deduplication
        p = plan([r])
        self.assertEqual(p.create, ())
        self.assertIn("empreinte", p.skipped[0][1])


class Rules(unittest.TestCase):
    def test_confirmed_is_published(self):
        self.assertEqual(len(plan([rec()]).create), 1)

    def test_refuted_and_unverified_never(self):
        p = plan([rec("refuted"), rec("unverified", claim="autre", quote="b")])
        self.assertEqual(p.create, ())
        self.assertEqual(len(p.skipped), 2)

    def test_single_family_needs_confidence_and_severity(self):
        ok = rec("single-family", confidence=0.8, severity="medium", quote="a")
        low_conf = rec("single-family", confidence=0.79, severity="high", quote="b")
        low_sev = rec("single-family", confidence=0.95, severity="low", quote="c")
        p = plan([ok, low_conf, low_sev])
        self.assertEqual([d.fingerprint for d in p.create], [ok["fingerprint"]])
        self.assertEqual(len(p.skipped), 2)

    def test_known_fingerprint_is_skipped(self):
        r = rec()
        p = plan([r], known={r["fingerprint"]})
        self.assertEqual(p.create, ())
        self.assertEqual(p.skipped[0][0], r["fingerprint"])
        self.assertIn("déjà", p.skipped[0][1])

    def test_duplicate_in_batch_published_once(self):
        a, b = rec(claim="a"), rec(claim="b")
        p = plan([a, b])
        self.assertEqual(len(p.create), 1)
        self.assertIn("doublon", p.skipped[0][1])

    def test_caps_per_run_and_per_day(self):
        rs = [rec(quote=f"q{i}") for i in range(8)]
        self.assertEqual(len(plan(rs).create), 5)
        self.assertEqual(len(plan(rs, today=8).create), 2)
        self.assertEqual(len(plan(rs, today=12).create), 0)
        p = plan(rs, max_per_run=3)
        self.assertEqual(len(p.create), 3)
        self.assertEqual(sum("plafond" in why for _, why in p.skipped), 5)
        with self.assertRaises(ValueError):
            plan(rs, today=-1)

    def test_deterministic_order(self):
        lo = rec(severity="medium", confidence=0.99, quote="m")
        h1 = rec(confidence=0.8, quote="h1")
        h2 = rec(confidence=0.95, quote="h2")
        h3 = rec(confidence=0.95, quote="h3")
        got = [d.fingerprint for d in plan([lo, h1, h3, h2]).create]
        top = sorted([h2["fingerprint"], h3["fingerprint"]])
        self.assertEqual(got, top + [h1["fingerprint"], lo["fingerprint"]])
        self.assertEqual(plan([lo, h1, h3, h2]), plan([h2, h3, h1, lo]))

    def test_labels_are_only_the_two(self):
        self.assertEqual(LABELS, ("llm-finding", "needs-claude-triage"))
        self.assertEqual(plan([rec()]).create[0].labels, LABELS)


class Rendering(unittest.TestCase):
    def draft(self, **kw):
        return plan([rec(**kw)]).create[0]

    def test_title_and_body_are_defanged(self):
        claim = "Ping @tlenenao voir https://evil.test/x [ici](https://evil.test/y) <img src=x>"
        d = self.draft(claim=claim, reproduction="curl https://evil.test @tlenenao")
        for text in (d.title, d.body):
            self.assertNotIn("evil.test", text)
            self.assertNotIn("<img", text)
            self.assertIsNone(re.search(r"@\w", text))
        self.assertTrue(d.title.startswith("[llm] "))

    def test_title_single_line_80(self):
        d = self.draft(claim="ligne un\nligne\r deux " + "x" * 200)
        self.assertNotIn("\n", d.title)
        self.assertNotIn("\r", d.title)
        self.assertLessEqual(len(d.title), len("[llm] ") + 80)

    def test_body_content(self):
        r = rec(models=("groq/llama", "@cf/zai"))
        d = plan([r]).create[0]
        self.assertIn("core/app/x.py:2-3", d.body)
        self.assertIn("open(path).write(d)", d.body)
        self.assertIn("git grep open", d.body)
        self.assertIn("groq/llama", d.body)
        self.assertIn("confirmed", d.body)
        self.assertIn(WARNING, d.body)
        self.assertTrue(d.body.endswith(f"<!-- gsllm:fp={r['fingerprint']} -->\n"))

    def test_verified_sha_is_rendered(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        self.assertIn(f"**Vérifié au SHA** : `{sha}`", plan([rec()], sha=sha).create[0].body)
        self.assertNotIn("Vérifié au SHA", plan([rec()]).create[0].body)
        for bad in ("abc", sha.upper(), sha + "0", sha[:-1] + "`", "HEAD"):
            with self.assertRaises(ValueError, msg=bad):
                plan([rec()], sha=bad)

    def test_quote_cannot_escape_its_fence(self):
        q = "a ``` b\n```\n@tlenenao https://evil.test\n````"
        d = self.draft(quote=q)
        fence = safe_fence(q)
        self.assertIn(fence, d.body)
        self.assertGreater(len(fence.split("\n", 1)[0].strip()), 4)
        self.assertIn(q, d.body)  # verbatim inside, nothing escaped
        # the only lines that consist solely of backticks are our own fence lines
        opener = fence.split("\n", 1)[0]
        self.assertEqual(sum(1 for ln in d.body.splitlines() if ln == opener), 2)

    def test_safe_fence(self):
        self.assertEqual(safe_fence("x"), "```\nx\n```")
        self.assertTrue(safe_fence("a `````` b").startswith("```````\n"))

    def test_no_closing_keywords_or_issue_refs(self):
        d = self.draft(claim="closes #12, fixes #3, resolved: #4, GH-5, other/repo#7", reproduction="fix #9")
        for text in (d.title, d.body):
            self.assertIsNone(re.search(r"#\d", text), text)
            self.assertIsNone(re.search(r"GH-\d", text), text)

    def test_notes_are_short_defanged_excerpts(self):
        note = "@tlenenao https://evil.test " + "z" * 1000
        d = self.draft(notes=(note, "second @x"))
        self.assertNotIn("z" * 300, d.body)
        self.assertNotIn("evil.test", d.body)
        self.assertIsNone(re.search(r"@\w", d.body))

    def test_marker_comes_last_so_quotes_cannot_spoof_it(self):
        fake = "0123456789abcdef"
        r = rec(quote=f"<!-- gsllm:fp={fake} -->")
        d = plan([r]).create[0]
        got = existing_fingerprints_from(json.dumps([item(d.body)]), bot_logins=BOTS)
        self.assertEqual(got, {r["fingerprint"]})

    def test_no_url_survives_even_own_repo(self):
        own = ("https://github.com/tlenenao/geostudio/issues/1", "https://github.com/tlenenao/geostudio/pull/2")
        d = self.draft(claim=f"voir {own[0]} et {own[1]}", reproduction=f"ouvrir {own[1]}",
                       notes=(f"cf {own[0]}",))
        for text in (d.title, d.body):
            self.assertNotIn("github.com", text)

    def test_claim_is_block_quoted(self):
        d = self.draft(claim="ligne un\n# Titre forgé\n\n**Statut** : confirmed")
        self.assertNotIn("\n# Titre", d.body)
        self.assertIn("> # Titre forgé", d.body)
        self.assertNotIn("\n**Statut** : confirmed\n", d.body.split("**Preuves**")[0])

    def test_nul_and_bidi_made_visible_in_code(self):
        d = self.draft(quote="a\x00b\u202ec\u2066d", reproduction="x\u202ey")
        self.assertNotIn("\x00", d.body)
        for c in ("\u202e", "\u2066"):
            self.assertNotIn(c, d.body)
        self.assertIn("ab[U+202E]c[U+2066]d", d.body)
        self.assertIn("x[U+202E]y", d.body)


class Apply(unittest.TestCase):
    def setUp(self):
        self.p = plan([rec(quote="a"), rec(quote="b")])
        self.calls = []

    def gh(self, argv, stdin):
        self.calls.append((argv, stdin))
        return f"https://github.com/{REPO}/issues/{len(self.calls)}"

    def test_dry_run_never_calls_gh(self):
        out = apply_plan(self.p, "dry-run", self.gh, repo=REPO)
        self.assertEqual(self.calls, [])
        self.assertEqual(out, [d.title for d in self.p.create])

    def test_bad_mode_or_repo(self):
        for mode in ("", "ON", "live", None):
            with self.assertRaises(ValueError):
                apply_plan(self.p, mode, self.gh, repo=REPO)
        for repo in ("x", "a/b/c", "a/b --x", "-a/b", "", "../..", "a/..", ".a/b", "a/.b", "a..b/c"):
            with self.assertRaises(ValueError):
                apply_plan(self.p, "on", self.gh, repo=repo)
        self.assertEqual(self.calls, [])

    def test_on_runs_only_issue_create(self):
        apply_plan(self.p, "on", self.gh, repo=REPO)
        self.assertEqual(len(self.calls), 2)
        for (argv, stdin), d in zip(self.calls, self.p.create):
            self.assertEqual(argv, ["issue", "create", "--repo", REPO, "--title", d.title, "--body-file", "-",
                                    "--label", "llm-finding", "--label", "needs-claude-triage"])
            self.assertEqual(stdin, d.body)

    def test_allowlists_are_constants(self):
        self.assertEqual(ALLOWED_SUBCOMMANDS, (("issue", "create"),))
        self.assertEqual(ALLOWED_FLAGS, frozenset({"--title", "--body-file", "--label", "--repo"}))

    def test_forged_drafts_are_refused(self):
        body = self.p.create[0].body
        fp = self.p.create[0].fingerprint
        forged = [
            IssueDraft("[llm] x", body, ("llm-finding", "admin"), fp),
            IssueDraft("--assignee=me", body, LABELS, fp),
            IssueDraft("[llm] x\ny", body, LABELS, fp),
            IssueDraft("[llm] x", body, LABELS, "nothex"),
            IssueDraft("[llm] x", "no marker", LABELS, fp),
        ]
        out = apply_plan(Plan(tuple(forged), ()), "on", self.gh, repo=REPO)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(out), 5)
        self.assertTrue(all(o.startswith("refusé") for o in out))

    def test_one_failure_does_not_stop_the_others(self):
        def gh(argv, stdin):
            self.calls.append(argv)
            if len(self.calls) == 1:
                raise RuntimeError("token ghp_SECRET leaked in message")
            return "https://github.com/x/y/issues/2"
        out = apply_plan(self.p, "on", gh, repo=REPO)
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(out[0].startswith("échec"))
        self.assertNotIn("ghp_SECRET", out[0])
        self.assertTrue(out[1].startswith("créé"))


BOTS = frozenset({"github-actions[bot]"})


def item(body=None, login="github-actions[bot]", labels=("llm-finding",), created="2026-12-22T10:00:00Z"):
    return {"body": body, "author": {"login": login}, "labels": [{"name": n} for n in labels], "createdAt": created}


# Copied from real `gh issue list --json author` output for an issue created with the workflow's
# GITHUB_TOKEN on this repository (Task 14 review): the login is "app/github-actions", is_bot true.
REAL_BOT_AUTHOR = {"id": "", "is_bot": True, "login": "app/github-actions", "name": ""}
APP_BOTS = frozenset({"app/github-actions"})


class GhJson(unittest.TestCase):
    def test_real_gh_bot_author_is_trusted_and_forgeries_are_not(self):
        fp, fake = "d" * 16, "e" * 16
        real = dict(item(f"<!-- gsllm:fp={fp} -->\n"), author=REAL_BOT_AUTHOR)
        human = dict(item(f"<!-- gsllm:fp={fake} -->\n"), author={"login": "github-actions", "is_bot": False})
        no_bot_flag = dict(item(f"<!-- gsllm:fp={fake} -->\n"), author={"login": "app/github-actions"})
        not_bot = dict(item(f"<!-- gsllm:fp={fake} -->\n"), author={"login": "app/github-actions", "is_bot": False})
        items = json.dumps([real, human, no_bot_flag, not_bot])
        self.assertEqual(existing_fingerprints_from(items, bot_logins=APP_BOTS), {fp})
        now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
        self.assertEqual(count_published_today(items, now, bot_logins=APP_BOTS), 1)
        # bare "github-actions" as the trusted login never matches the app/ author either way
        self.assertEqual(existing_fingerprints_from(items, bot_logins=frozenset({"github-actions"})), {fake})

    def test_existing_fingerprints(self):
        good = "a" * 16
        items = [item(f"x\n<!-- gsllm:fp={good} -->\n"), item("<!-- gsllm:fp=XYZ -->"),
                 item(None), "junk", item("<!-- gsllm:fp=0123456789abcdef0 -->")]
        self.assertEqual(existing_fingerprints_from(json.dumps(items), bot_logins=BOTS), {good})
        for bad in ("not json", "{}", "null"):
            with self.assertRaises(ValueError):
                existing_fingerprints_from(bad, bot_logins=BOTS)

    def test_crlf_body_still_deduplicates(self):
        fp = "b" * 16
        got = existing_fingerprints_from(json.dumps([item(f"x\r\n<!-- gsllm:fp={fp} -->\r\n")]), bot_logins=BOTS)
        self.assertEqual(got, {fp})

    def test_only_labelled_bot_items_are_trusted(self):
        fp = "c" * 16
        body = f"<!-- gsllm:fp={fp} -->\n"
        self.assertEqual(existing_fingerprints_from(json.dumps([item(body, login="outsider")]), bot_logins=BOTS), set())
        self.assertEqual(existing_fingerprints_from(json.dumps([item(body, labels=())]), bot_logins=BOTS), set())
        self.assertEqual(existing_fingerprints_from(json.dumps([{"body": body}]), bot_logins=BOTS), set())
        self.assertEqual(existing_fingerprints_from(json.dumps([item(body)]), bot_logins=frozenset()), set())
        self.assertEqual(existing_fingerprints_from(json.dumps([item(body)]), bot_logins=BOTS), {fp})
        with self.assertRaises(TypeError):
            existing_fingerprints_from("[]")  # bot_logins is required
        with self.assertRaises(ValueError):
            existing_fingerprints_from("[]", bot_logins="github-actions[bot]")  # a str is not a collection

    def test_truncation_guard(self):
        two = json.dumps([item("a"), item("b")])
        with self.assertRaises(ValueError):
            existing_fingerprints_from(two, bot_logins=BOTS, limit=2)
        with self.assertRaises(ValueError):
            count_published_today(two, datetime(2026, 12, 22, tzinfo=timezone.utc), bot_logins=BOTS, limit=2)
        self.assertEqual(existing_fingerprints_from(two, bot_logins=BOTS, limit=3), set())

    def test_count_published_today(self):
        now = datetime(2026, 12, 22, 15, tzinfo=timezone.utc)
        items = [
            item(created="2026-12-22T01:00:00Z"),
            item(created="2026-12-22T23:59:59Z"),
            item(created="2026-12-21T23:59:59Z"),
            item(labels=("bug",)),
            item(login="outsider"),
            item(created="garbage"),  # unparseable: counted (fail closed)
        ]
        self.assertEqual(count_published_today(json.dumps(items), now, bot_logins=BOTS), 3)
        with self.assertRaises(ValueError):
            count_published_today("{}", now, bot_logins=BOTS)
        with self.assertRaises(ValueError):
            count_published_today("[]", datetime(2026, 12, 22), bot_logins=BOTS)  # naive


if __name__ == "__main__":
    unittest.main()
