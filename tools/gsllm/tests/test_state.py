# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gsllm import state
from gsllm.state import STATE_FILES, StateError, load_state, save_state, validate_tree

ROOT = Path(__file__).resolve().parents[1]


class StateTests(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.d = Path(self._t.name)

    def test_roundtrip_and_missing(self):
        self.assertEqual(load_state(self.d), {})
        s = {"ledger.json": {"b": 1, "a": [1, 2]}, "queue.json": {}}
        save_state(self.d, s)
        self.assertEqual(load_state(self.d), s)

    def test_output_is_deterministic(self):
        save_state(self.d, {"ledger.json": {"b": 1, "a": 2}})
        self.assertEqual((self.d / "ledger.json").read_text(),
                         '{\n  "a": 2,\n  "b": 1\n}\n')

    def test_unknown_key_refused_and_nothing_written(self):
        with self.assertRaises(StateError):
            save_state(self.d, {"ledger.json": {}, "../x.json": {}})
        self.assertEqual(os.listdir(self.d), [])

    def test_non_dict_value_refused(self):
        for bad in ([], "x", None, 3):
            with self.assertRaises(StateError):
                save_state(self.d, {"ledger.json": bad})
        self.assertEqual(os.listdir(self.d), [])

    def test_corrupt_json_raises_and_file_untouched(self):
        p = self.d / "queue.json"
        p.write_text("{not json")
        with self.assertRaises(StateError):
            load_state(self.d)
        self.assertEqual(p.read_text(), "{not json")

    def test_non_object_top_level_raises(self):
        (self.d / "perf.json").write_text("[1]")
        with self.assertRaises(StateError):
            load_state(self.d)

    def test_oversize_raises(self):
        (self.d / "perf.json").write_text(" " * (state.MAX_BYTES + 1))
        with self.assertRaises(StateError):
            load_state(self.d)

    def test_symlink_rejected_not_followed(self):
        outside = self.d / "secret"
        outside.write_text("{}")
        sub = self.d / "s"
        sub.mkdir()
        os.symlink(outside, sub / "ledger.json")
        with self.assertRaises(StateError):
            load_state(sub)

    def test_non_regular_file_rejected(self):
        (self.d / "ledger.json").mkdir()
        with self.assertRaises(StateError):
            load_state(self.d)

    def test_unknown_files_ignored_by_load(self):
        (self.d / "evil.json").write_text("garbage")
        self.assertEqual(load_state(self.d), {})

    def test_failed_replace_keeps_old_file_and_cleans_tmp(self):
        save_state(self.d, {"ledger.json": {"v": 1}})
        with mock.patch("gsllm.state.os.replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                save_state(self.d, {"ledger.json": {"v": 2}})
        self.assertEqual(load_state(self.d), {"ledger.json": {"v": 1}})
        self.assertEqual(os.listdir(self.d), ["ledger.json"])

    def test_unserialisable_value_leaves_no_tmp(self):
        with self.assertRaises(TypeError):
            save_state(self.d, {"ledger.json": {"x": object()}})
        self.assertEqual(os.listdir(self.d), [])

    def test_nan_and_infinity_refused_nothing_written(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(StateError):
                    save_state(self.d, {"perf.json": {}, "ledger.json": {"x": bad}})
                self.assertEqual(os.listdir(self.d), [])

    def test_real_shapes_roundtrip(self):
        from gsllm.jobs import Job, Queue, Rules
        from gsllm.ledger import Ledger
        now = [1000.0]
        clock = lambda: now[0]  # noqa: E731
        ledger = Ledger(clock=clock)
        tok = ledger.reserve("p/m", {"rpd": 1, "tpd": 100}, {"rpd": 10, "tpd": 1000})
        ledger.settle(tok, {"rpd": 1, "tpd": 90})
        ledger.observe("p/m", "rpd", 7, 5000.0)
        ledger.block("q/m", 9000.0, "rate_limit")
        rules = Rules(("bug",), ("core",), resolve_range=lambda r: True)
        queue = Queue({}, rules)
        queue.push(Job("a", "audit_module", {"module": "core", "theme": "bug"}, 10, 1.5))
        queue.drop({"id": "x", "type": "t"}, "raison")
        perf = {"p/m": {"ok": 1, "fail": 0, "accepted": 2, "rejected": 1}}
        coverage = {"core|bug": 1234.5}
        save_state(self.d, {"ledger.json": ledger.to_state(), "queue.json": queue.to_state(),
                            "perf.json": perf, "coverage.json": coverage})
        back = load_state(self.d)
        ledger2, queue2 = Ledger(back["ledger.json"], clock=clock), Queue(back["queue.json"], rules)
        self.assertEqual(ledger2.to_state(), ledger.to_state())
        self.assertEqual(ledger2.used("p/m", "tpd"), 90)
        self.assertEqual(ledger2.blocked("q/m"), "rate_limit")
        self.assertEqual(queue2.to_state(), queue.to_state())
        self.assertEqual((back["perf.json"], back["coverage.json"]), (perf, coverage))

    def test_save_replaces_a_symlink_never_writes_through_it(self):
        target = self.d / "outside.json"
        target.write_text('{"keep": true}')
        sub = self.d / "s"
        sub.mkdir()
        os.symlink(target, sub / "ledger.json")
        save_state(sub, {"ledger.json": {"v": 1}})
        self.assertFalse((sub / "ledger.json").is_symlink())
        self.assertEqual(load_state(sub), {"ledger.json": {"v": 1}})
        self.assertEqual(target.read_text(), '{"keep": true}')

    def test_utf8_is_written_raw_not_escaped(self):
        save_state(self.d, {"perf.json": {"k": "éé"}})
        self.assertIn("éé", (self.d / "perf.json").read_text(encoding="utf-8"))

    def test_validate_tree_accepts_whitelist(self):
        validate_tree(list(STATE_FILES))
        validate_tree(["./ledger.json"])
        validate_tree([])

    def test_validate_tree_rejects(self):
        bad = [["../x"], ["ledger.json", "../x"], ["sub/ledger.json"], ["/ledger.json"],
               ["Ledger.json"], ["ledger.json\n"], ["ledger.json\0"], ["ledger.json "],
               ["x.json"], [".github/workflows/a.yml"], ["ledger.json", "ledger.json"],
               ["ledger.json", "./ledger.json"], ["././ledger.json"], [".//ledger.json"],
               ["ledger.json/"], [""], [None], [b"ledger.json"], "ledger.json"]
        for names in bad:
            with self.subTest(names=names):
                with self.assertRaises(StateError):
                    validate_tree(names)

    def test_cli(self):
        def run(*a):
            return subprocess.run([sys.executable, "-m", "gsllm.state", *a], cwd=ROOT,
                                  capture_output=True, text=True)
        ok = run("validate-tree", "ledger.json", "queue.json")
        self.assertEqual((ok.returncode, ok.stderr), (0, ""))
        ko = run("validate-tree", "ledger.json", "../x")
        self.assertEqual(ko.returncode, 2)
        self.assertIn("../x", ko.stderr)
        self.assertEqual(run("bogus").returncode, 2)


if __name__ == "__main__":
    unittest.main()
