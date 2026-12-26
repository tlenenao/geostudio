# SPDX-License-Identifier: Apache-2.0
"""Real I/O behind the CLI: git checkout access, inputs.json, findings store, provider catalog.

Contracts:
- ``Repo.read_file`` returns a file only if it is tracked by git (``git ls-files`` of the top level),
  is a regular file (no symlink, at any depth: the real path must equal top level + path), is at most
  MAX_FILE_BYTES and decodes as UTF-8; None otherwise. File contents go to third-party LLMs.
- git runs with an argv list, ``shell=False``, ``--end-of-options`` and a ``--`` terminator. Small
  outputs (rev-parse, ls-files) go through the injected ``run`` (subprocess.run signature, timeout);
  diff/log go through the injected ``popen`` with a bounded read: the process is killed past
  MAX_GIT_CHARS bytes (visible ``[tronqué]``) or after GIT_TIMEOUT seconds. A failure yields "".
- inputs.json (written by ``collect``) is untrusted DATA: only typed, size-capped fields are kept.
- findings store (findings.json, shape in state.py): a merge updates the machine fields, never
  ``first_seen`` nor a human decision. ``compact_findings`` keeps the file loadable forever: judged
  entries lose ``notes``/``finding``; at most MAX_JUDGED judged entries (oldest dropped); then entries
  are evicted, oldest UNDECIDED first, then oldest judged, until the serialised size (same json.dumps
  options as save_state) is <= FINDINGS_BUDGET (4 MiB, under state.MAX_BYTES).
- auto-triage candidates: open issues (never PRs) not authored by the bot (publish.author_is), without the llm-finding /
  needs-claude-triage labels, not triaged in the last TRIAGE_EVERY seconds (coverage ``triage|<n>``).
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

from .findings import _safe_path
from .jobs import GIT_TIMEOUT, _range_parts
from .publish import LABELS, author_is, verdict_to_record

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_GIT_CHARS = 200000
# Never sent to review: prose, lockfiles, generated or recorded files (they ate the whole diff budget).
NOT_REVIEWED = tuple(f":(top,exclude,glob){g}" for g in (
    "docs/**", "**/*.md", "**/*.jsonl", "**/*.lock", "**/package-lock.json", "**/requirements*.txt", "**/*.svg",
    "**/*-snapshots/**", "**/__snapshots__/**", "core/openapi.json", "shell/src/api/generated/**",
    "shell/src/styles/tokens/build/**"))
DIFF_OPTS = ("--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")
MAX_INPUTS_BYTES = 20 * 1024 * 1024
TITLE_CAP, BODY_CAP, COMMENT_CAP, MAX_COMMENTS = 500, 20000, 4000, 30
MAX_NOTES, MAX_NOTE, MAX_REASON, MAX_QUOTE_KEPT = 20, 2000, 500, 300
FINDINGS_BUDGET = 4 * 1024 * 1024
MAX_JUDGED = 2000
HUMAN = ("accepted", "rejected")
PUBLISHABLE = ("confirmed", "single-family")
JUDGED_KEYS = ("status", "models", "first_seen", "human", "reason")
TRIAGE_EVERY = 14 * 86400
MAX_TRIAGE_PER_TICK = 3


def write_json(path: Path, obj) -> None:
    """Atomic write (tmp + replace: a symlink at ``path`` is replaced, never written through)."""
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8")
    try:
        with tmp:
            tmp.write(text)
        os.replace(tmp.name, path)
    except BaseException:
        Path(tmp.name).unlink(missing_ok=True)
        raise


# -- git checkout ------------------------------------------------------------
class Repo:
    def __init__(self, path, run=subprocess.run, root: Path | None = None, popen=subprocess.Popen):
        self.run, self.popen = run, popen
        if root is None:
            top = self._git_at(Path(path), ["rev-parse", "--show-toplevel"]).strip()
            if not top:
                raise ValueError(f"pas un dépôt git : {path}")
            root = Path(top)
        self.root = Path(os.path.realpath(root))
        self.already: dict = {}  # coverage of the continuous review (see review.py): versions to leave out
        self._tracked: frozenset | None = None

    def _git_at(self, where: Path, args: list) -> str:
        try:
            r = self.run(["git", "-C", str(where), *args], shell=False, capture_output=True,
                         timeout=GIT_TIMEOUT, check=False)
        except (OSError, subprocess.SubprocessError):
            return ""
        if r.returncode != 0:
            return ""
        out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
        return out[:MAX_GIT_CHARS]

    def _git(self, args: list) -> str:
        """Bounded read: never more than MAX_GIT_CHARS bytes in memory, never longer than GIT_TIMEOUT."""
        try:
            proc = self.popen(["git", "-C", str(self.root), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, shell=False)
        except OSError:
            return ""
        timer = threading.Timer(GIT_TIMEOUT, proc.kill)
        timer.start()
        try:
            data = proc.stdout.read(MAX_GIT_CHARS + 1)
            over = len(data) > MAX_GIT_CHARS
            if over:
                proc.kill()
        finally:
            timer.cancel()
            proc.stdout.close()
            code = proc.wait()
        if not over and code != 0:  # includes a kill by the timer
            return ""
        text = data[:MAX_GIT_CHARS].decode("utf-8", "replace")
        return text + "\n[tronqué]" if over else text

    def tracked(self) -> frozenset:
        if self._tracked is None:
            try:
                r = self.run(["git", "-C", str(self.root), "ls-files", "-z"], shell=False, capture_output=True,
                             timeout=GIT_TIMEOUT, check=False)
                raw = r.stdout if r.returncode == 0 and isinstance(r.stdout, bytes) else b""
            except (OSError, subprocess.SubprocessError):
                raw = b""
            self._tracked = frozenset(p for p in raw.decode("utf-8", "replace").split("\0") if p)
        return self._tracked

    def read_file(self, path) -> str | None:
        if not _safe_path(path) or path not in self.tracked():
            return None
        full = os.path.join(str(self.root), path)
        if os.path.realpath(full) != full:  # a symlink somewhere on the way
            return None
        try:
            fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            return None
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_FILE_BYTES:
                return None
            data = f.read(MAX_FILE_BYTES + 1)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    def module_files(self, module) -> list:
        if not _safe_path(module):
            return []
        return sorted(p for p in self.tracked() if p.startswith(module + "/"))

    def commit(self, rev) -> str:
        """Full sha of ``rev``, "" when it does not resolve."""
        return self._git(["rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}"]).strip()

    def merge_base(self, a, b) -> str:
        return self._git(["merge-base", "--end-of-options", a, b]).strip()

    def changes(self, rng) -> list:
        """[(path, old blob, new blob)] of the range, docs and generated files left out."""
        if _range_parts(rng) is None:
            return []
        raw = self._git(["diff", "--raw", "--no-abbrev", "-z", *DIFF_OPTS, "--end-of-options", rng, "--", ".", *NOT_REVIEWED])
        # ponytail: MAX_GIT_CHARS cuts the list beyond ~1200 files; page it if a change ever gets there
        rows = raw.split("\0")
        return [(p, m.split(" ")[2], m.split(" ")[3]) for m, p in zip(rows[::2], rows[1::2])
                if m.startswith(":") and _safe_path(p)]

    def diff_files(self, rng) -> list:
        """[(path, diff)] of the changes not already read (``already``). Data only: nothing is executed."""
        return [(p, self._git(["diff", *DIFF_OPTS, "--end-of-options", rng, "--", f":(top,literal){p}"]))
                for p, _, new in self.changes(rng) if f"read|{p}|{new}" not in self.already]

    def read_at(self, rng) -> Callable[[str], str | None]:
        """``read_file`` of the head commit of ``rng`` (the reviewed code, never checked out nor executed)."""
        parts = _range_parts(rng)

        def read(path) -> str | None:
            if not _safe_path(path) or parts is None:
                return None
            entry = self._git(["ls-tree", "-z", "--full-tree", "--end-of-options", parts[-1], "--", path]).split("\0")[0]
            meta, _, name = entry.partition("\t")
            mode, _, rest = meta.partition(" ")
            if name != path or mode not in ("100644", "100755"):  # no symlink, no submodule
                return None
            return self._git(["cat-file", "blob", rest.split(" ")[1]])
        return read

    def git_log(self, rng) -> str:
        if _range_parts(rng) is None:
            return ""
        return self._git(["log", "--no-color", "--max-count=50", "--format=%h %s%n%b", "--end-of-options", rng, "--"])


# -- inputs.json (collect -> tick) ------------------------------------------
def _s(v, cap: int) -> str:
    return v[:cap] if isinstance(v, str) else ""


def normalize_item(raw) -> dict | None:
    """One `gh issue/pr list --json` item -> capped, typed dict; None if unusable.

    Idempotent: an already normalized item (labels as strings, author as a string + author_is_bot,
    as written by ``collect``) normalizes to itself, so ``load_inputs`` keeps labels and author."""
    if not isinstance(raw, dict) or type(raw.get("number")) is not int or raw["number"] <= 0:
        return None
    labels = [(lb.get("name") if isinstance(lb, dict) else lb) for lb in raw.get("labels") or []]
    author = raw.get("author")
    if isinstance(author, dict):
        login, is_bot = author.get("login"), author.get("is_bot") is True
    else:
        login, is_bot = author, raw.get("author_is_bot") is True
    comments = [c.get("body") if isinstance(c, dict) else c for c in raw.get("comments") or []]
    return {"number": raw["number"], "title": _s(raw.get("title"), TITLE_CAP), "body": _s(raw.get("body"), BODY_CAP),
            "labels": [lb[:100] for lb in labels if isinstance(lb, str)][:50], "author": _s(login, 100),
            "author_is_bot": is_bot,
            "createdAt": _s(raw.get("createdAt"), 40), "state": _s(raw.get("state"), 20),
            "comments": [_s(c, COMMENT_CAP) for c in comments if isinstance(c, str)][-MAX_COMMENTS:]}


def load_inputs(path: Path | None) -> dict:
    """number -> normalized item. Missing file: {}. Corrupt/oversized: ValueError."""
    if path is None or not Path(path).exists():
        return {}
    if Path(path).stat().st_size > MAX_INPUTS_BYTES:
        raise ValueError(f"{path}: trop volumineux")
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: objet JSON attendu")
    out = {}
    for kind in ("issues", "pulls"):
        for it in doc.get(kind) or []:
            item = normalize_item(it)
            if item is not None:
                out.setdefault(item["number"], {**item, "kind": kind[:-1]})  # "issue" | "pull"
    return out


def triage_candidates(items: dict, coverage: dict, *, bot_login: str | None, now: float) -> list:
    """Issue numbers worth a triage_issue job, newest first (see module docstring)."""
    out = []
    for n in sorted(items, reverse=True):
        it, seen = items[n], coverage.get(f"triage|{n}")
        if it.get("kind") != "issue" or str(it.get("state")).upper() != "OPEN":
            continue
        by_bot = bool(bot_login) and author_is({"login": it.get("author"), "is_bot": it.get("author_is_bot")}, bot_login)
        if by_bot or set(it.get("labels") or ()) & set(LABELS):
            continue
        if type(seen) in (int, float) and now - seen < TRIAGE_EVERY:
            continue
        out.append(n)
    return out


# -- findings store ------------------------------------------------------------
def _stored_finding(v) -> dict:
    f = verdict_to_record(v)["finding"]
    if v.status not in PUBLISHABLE:  # never published: claim + first evidence is enough to judge
        f["evidence"] = [dict(e, quote=e["quote"][:MAX_QUOTE_KEPT]) for e in f["evidence"][:1]]
        f["reproduction"] = f["reproduction"][:MAX_QUOTE_KEPT]
    return f


def merge_findings(store: dict, verdicts, now: float) -> dict:
    for v in verdicts:
        old = store.get(v.fingerprint)
        old = old if isinstance(old, dict) else {}
        first = old.get("first_seen")
        store[v.fingerprint] = {
            "status": v.status, "models": [str(m)[:200] for m in v.models][:10],
            "notes": [str(n)[:MAX_NOTE] for n in v.notes][:MAX_NOTES],
            "first_seen": first if type(first) in (int, float) else now,
            "human": old.get("human") if old.get("human") in HUMAN else None,
            "reason": old.get("reason")[:MAX_REASON] if isinstance(old.get("reason"), str) else "",
            "finding": _stored_finding(v)}
    return compact_findings(store)


def _entry_size(k: str, e) -> int:  # same options as state.save_state: exact per entry, braces over-counted
    return len(json.dumps({k: e}, ensure_ascii=False, sort_keys=True, indent=2).encode())


def compact_findings(store: dict, budget: int = FINDINGS_BUDGET) -> dict:
    def age(k):
        fs = store[k].get("first_seen")
        return (fs if type(fs) in (int, float) else 0, k)
    for k, e in list(store.items()):
        if not isinstance(e, dict):
            del store[k]
        elif e.get("human") in HUMAN:
            store[k] = {f: e.get(f) for f in JUDGED_KEYS}
            store[k]["reason"] = str(e.get("reason") or "")[:MAX_REASON]
    judged = sorted((k for k, e in store.items() if e.get("human") in HUMAN), key=age)
    for k in judged[:max(0, len(judged) - MAX_JUDGED)]:
        del store[k]
    sizes = {k: _entry_size(k, e) for k, e in store.items()}
    total = sum(sizes.values())
    undecided = sorted((k for k, e in store.items() if e.get("human") not in HUMAN), key=age)
    for k in undecided + [k for k in judged if k in store]:
        if total <= budget:
            break
        total -= sizes.pop(k)
        del store[k]
    return store


# -- provider catalog (providers sync) ----------------------------------------
def catalog_items(payload) -> list | None:
    """OpenAI-style catalog ({"data": [...]} or a bare list) -> items with a string id; None if unknown."""
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return None
    out = [i for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)]
    return out if out or not items else None


def _zero(v) -> bool:
    try:
        return float(v) == 0.0
    except (TypeError, ValueError):
        return False


def looks_free(item: dict) -> bool:
    """Free per the manifests' policy: an explicit ``:free``/``/free`` variant, or zero prompt AND completion price."""
    if item["id"].endswith((":free", "/free")):
        return True
    pricing = item.get("pricing")
    return isinstance(pricing, dict) and _zero(pricing.get("prompt")) and _zero(pricing.get("completion"))


_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f‪-‮⁦-⁩]")


def clean(text) -> str:
    """Terminal-safe: control and bidi characters removed."""
    return _CTRL.sub("", str(text))
