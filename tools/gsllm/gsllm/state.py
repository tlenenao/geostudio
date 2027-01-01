# SPDX-License-Identifier: Apache-2.0
"""Persistent state: five JSON files on the orphan branch ``automation/state``.

Written by the workflow's ``persist`` job, read by ``collect``. What is loaded comes from a git
branch, so it is semi-trusted: a corrupt, oversized, non-object or symlinked file raises
StateError (never followed, never overwritten, never silently ignored). Unknown files in the
directory are ignored by ``load_state`` but ``validate_tree`` (run by persist before ``git add``)
rejects any path that is not EXACTLY one of STATE_FILES.

Values are serialised before anything is written; NaN/Infinity raise StateError (``allow_nan=False``).
A pre-existing symlink at a target path is replaced (``os.replace``), its target never written.

Shapes (each file is a JSON object):
- ledger.json: ``Ledger.to_state()``; queue.json: ``Queue.to_state()``; perf.json: ``Router.perf``;
  coverage.json: progress of the continuous review (review.py), of the exam and counter-expertise (exam.py) and
  last catalogue of each provider (watch.py).
- findings.json: ``{fingerprint: {"status": str, "models": [str], "first_seen": epoch,
  "human": null | "accepted" | "rejected", "reason": str, "notes": [str], "finding": {...}}}`` written
  by ``runtime.merge_findings``/``compact_findings``: ``finding`` is the publish record's finding (full
  for confirmed/single-family; claim + first evidence, quote <= 300 chars, otherwise); ``notes`` and
  ``finding`` are dropped once a human judged the entry. Byte budget: see runtime.compact_findings.
UTF-8 is written raw (``ensure_ascii=False``): MAX_BYTES counts bytes, escaping would inflate x6.

CLI: ``python3 -m gsllm.state validate-tree <paths...>``: exit 0 if valid, 2 + message on stderr.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
from pathlib import Path

STATE_FILES = ("ledger.json", "queue.json", "perf.json", "coverage.json", "findings.json")
MAX_BYTES = 5 * 1024 * 1024


class StateError(RuntimeError):
    pass


def load_state(directory: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name in STATE_FILES:
        path = Path(directory) / name
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode):  # symlink, directory, fifo...
            raise StateError(f"{name}: not a regular file (symlinks are never followed)")
        if st.st_size > MAX_BYTES:
            raise StateError(f"{name}: {st.st_size} bytes exceeds {MAX_BYTES}")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)  # closes the lstat/open race
            with os.fdopen(fd, "rb") as f:
                data = json.loads(f.read(MAX_BYTES + 1))
        except (OSError, ValueError) as e:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
            raise StateError(f"{name}: unreadable ({e})") from e
        if not isinstance(data, dict):
            raise StateError(f"{name}: top level must be a JSON object")
        out[name] = data
    return out


def save_state(directory: Path, state: dict[str, dict]) -> None:
    for name, value in state.items():
        if name not in STATE_FILES:
            raise StateError(f"unknown state file: {name!r}")
        if not isinstance(value, dict):
            raise StateError(f"{name}: value must be a dict")
    texts = {}
    for name, value in state.items():  # serialise everything first: a bad value writes nothing
        try:
            texts[name] = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
        except ValueError as e:  # NaN/Infinity: not JSON, would not load back elsewhere
            raise StateError(f"{name}: {e}") from e
    for name, text in texts.items():
        tmp = tempfile.NamedTemporaryFile("w", dir=directory, delete=False, encoding="utf-8")
        try:
            with tmp:
                tmp.write(text)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name, Path(directory) / name)
        except BaseException:
            try:
                os.unlink(tmp.name)
            except FileNotFoundError:
                pass
            raise


def validate_tree(names: list[str]) -> None:
    if not isinstance(names, (list, tuple)):
        raise StateError("names must be a list of paths")
    seen: set[str] = set()
    for raw in names:
        if not isinstance(raw, str):
            raise StateError(f"path is not a string: {raw!r}")
        name = raw[2:] if raw.startswith("./") else raw  # exactly one "./" is tolerated
        if name not in STATE_FILES:  # exact match: no subdir, "..", case variant, NUL, newline
            raise StateError(f"path outside the state whitelist: {raw!r}")
        if name in seen:
            raise StateError(f"duplicate path: {raw!r}")
        seen.add(name)


def main(argv: list[str]) -> int:
    if len(argv) < 1 or argv[0] != "validate-tree":
        print("usage: python3 -m gsllm.state validate-tree <paths...>", file=sys.stderr)
        return 2
    try:
        validate_tree(argv[1:])
    except StateError as e:
        print(f"StateError: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
