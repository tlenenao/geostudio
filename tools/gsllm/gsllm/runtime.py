# SPDX-License-Identifier: Apache-2.0
"""Real I/O behind the CLI: git checkout access, inputs.json, findings store, provider catalog.

Contracts:
- ``Repo.read_file`` returns a file only if it is tracked by git (``git ls-files`` of the top level),
  is a regular file (no symlink, at any depth: the real path must equal top level + path), is at most
  MAX_FILE_BYTES and decodes as UTF-8; None otherwise. File contents go to third-party LLMs.
- git runs through the injected ``run`` (subprocess.run signature): argv list, ``shell=False``,
  timeout, ``--end-of-options`` and a ``--`` terminator, output capped. A failure yields "".
- inputs.json (written by ``collect``) is untrusted DATA: only typed, size-capped fields are kept.
- findings store (findings.json, shape in state.py, plus ``finding`` = publish record's finding):
  a merge updates the machine fields, never ``first_seen`` nor a human decision.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path

from .findings import _safe_path
from .jobs import GIT_TIMEOUT, _range_parts
from .publish import verdict_to_record

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_GIT_CHARS = 200000
MAX_INPUTS_BYTES = 20 * 1024 * 1024
TITLE_CAP, BODY_CAP, COMMENT_CAP, MAX_COMMENTS = 500, 20000, 4000, 30
MAX_FINDINGS = 500
MAX_NOTES, MAX_NOTE = 20, 2000
HUMAN = ("accepted", "rejected")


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
    def __init__(self, path, run=subprocess.run, root: Path | None = None):
        self.run = run
        if root is None:
            top = self._git_at(Path(path), ["rev-parse", "--show-toplevel"]).strip()
            if not top:
                raise ValueError(f"pas un dépôt git : {path}")
            root = Path(top)
        self.root = Path(os.path.realpath(root))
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
        return self._git_at(self.root, args)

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

    def git_diff(self, rng) -> str:
        if _range_parts(rng) is None:
            return ""
        return self._git(["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--end-of-options", rng, "--"])

    def git_log(self, rng) -> str:
        if _range_parts(rng) is None:
            return ""
        return self._git(["log", "--no-color", "--max-count=50", "--format=%h %s%n%b", "--end-of-options", rng, "--"])


# -- inputs.json (collect -> tick) ------------------------------------------
def _s(v, cap: int) -> str:
    return v[:cap] if isinstance(v, str) else ""


def normalize_item(raw) -> dict | None:
    """One `gh issue/pr list --json` item -> capped, typed dict; None if unusable."""
    if not isinstance(raw, dict) or type(raw.get("number")) is not int or raw["number"] <= 0:
        return None
    labels = [lb["name"][:100] for lb in raw.get("labels") or [] if isinstance(lb, dict) and isinstance(lb.get("name"), str)]
    author = raw.get("author")
    comments = [c.get("body") if isinstance(c, dict) else c for c in raw.get("comments") or []]
    return {"number": raw["number"], "title": _s(raw.get("title"), TITLE_CAP), "body": _s(raw.get("body"), BODY_CAP),
            "labels": labels[:50], "author": _s(author.get("login"), 100) if isinstance(author, dict) else "",
            "createdAt": _s(raw.get("createdAt"), 40),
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
                out.setdefault(item["number"], item)
    return out


# -- findings store ------------------------------------------------------------
def merge_findings(store: dict, verdicts, now: float) -> dict:
    for v in verdicts:
        old = store.get(v.fingerprint)
        old = old if isinstance(old, dict) else {}
        first = old.get("first_seen")
        store[v.fingerprint] = {
            "status": v.status, "models": [str(m) for m in v.models][:10],
            "notes": [str(n)[:MAX_NOTE] for n in v.notes][:MAX_NOTES],
            "first_seen": first if type(first) in (int, float) else now,
            "human": old.get("human") if old.get("human") in HUMAN else None,
            "reason": old.get("reason") if isinstance(old.get("reason"), str) else "",
            "finding": verdict_to_record(v)["finding"]}
    if len(store) > MAX_FINDINGS:  # ponytail: evict oldest undecided; archive elsewhere if history matters
        def age(k):
            e = store[k]
            return e.get("first_seen", 0) if isinstance(e, dict) and type(e.get("first_seen")) in (int, float) else 0
        undecided = sorted((k for k, e in store.items() if not (isinstance(e, dict) and e.get("human") in HUMAN)), key=age)
        for k in undecided[:len(store) - MAX_FINDINGS]:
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
