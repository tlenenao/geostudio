# SPDX-License-Identifier: Apache-2.0
"""Deterministic publisher: the ONLY code that writes to GitHub (job with ``issues: write``, no LLM,
no provider secret). Last line of defence between model text and a public repo.

Record schema (JSON written by the ``think`` job, an artifact: semi-trusted DATA, every field is
type/shape/length checked by ``record_from_json``, unknown keys refused)::

    {"fingerprint": "<16 lowercase hex>", "status": "confirmed|single-family|refuted|unverified",
     "models": ["<provider/model>", ...<=10], "notes": ["<model text <=2000>", ...<=20],
     "finding": {"kind", "severity", "claim", "reproduction", "confidence",
                 "evidence": [{"path", "line_start", "line_end", "quote"}]}}   # = findings.Finding

Publication rules (tests/test_publish.py): ``confirmed``, or ``single-family`` with confidence >= 0.8
and severity medium/high; never refuted/unverified; the fingerprint must equal ``fingerprint(finding)``
(a forged one would bypass deduplication); a fingerprint already on GitHub (open or closed issue) or
seen earlier in the batch is skipped; caps ``max_per_run`` and ``max_per_day - published_today``.
Caps are per call: the day count comes from GitHub (``count_published_today``), not from process
state. Order: severity high first, confidence desc, fingerprint asc. Every skip carries a reason.

Rendering: title ``[llm] `` + defanged claim on one line, cut to 80 chars; labels are exactly LABELS
(pre-created by the owner, runbook: ``gh issue create --label`` never creates a label, it fails);
the verified ``sha`` (if given) is shown as ``**Vérifié au SHA**``;
model text is defanged (no URL), then every ``#N``/``GH-N`` is broken (no closing keyword, no backlink);
quotes and reproduction sit in a fence longer than any backtick run they contain; notes appear as
short defanged excerpts only. The marker ``<!-- gsllm:fp=... -->`` is the LAST line: a quote may
contain a fake marker, ``existing_fingerprints_from`` only trusts the last one, and only in items
labelled llm-finding authored by one of ``bot_logins`` (a forged issue cannot suppress a finding).
Published text keeps no URL at all (``defang(allowed_hosts=())``); the claim is ``> ``-quoted; NUL is
dropped and bidi overrides made visible inside quotes and reproduction.

``apply_plan`` runs only ``gh issue create --repo R --title T --body-file - --label L --label L2``
(body on stdin), re-checks every draft and argv against the constant allowlists, and never raises
for one failing issue. ``gh(argv, stdin) -> str`` receives argv WITHOUT the leading ``gh``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .findings import MAX_TEXT, Evidence, Finding, _one, fingerprint
from .panel import Verdict
from .sanitize import defang

LABELS = ("llm-finding", "needs-claude-triage")
ALLOWED_SUBCOMMANDS = (("issue", "create"),)
ALLOWED_FLAGS = frozenset({"--title", "--body-file", "--label", "--repo"})
MODES = ("dry-run", "on")
STATUSES = ("confirmed", "single-family", "refuted", "unverified")
WARNING = "Hypothèse automatique : à reproduire avant toute action (voir AGENTS.md)"
TITLE_PREFIX = "[llm] "
TITLE_MAX = 80
MAX_MODELS, MAX_NOTES, MAX_NOTE = 10, 20, 2000
NOTE_EXCERPT, NOTES_SHOWN = 200, 3
SINGLE_FAMILY_MIN_CONFIDENCE = 0.8
RANK = {"high": 0, "medium": 1, "low": 2}

_HEX = re.compile(r"[0-9a-f]{16}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
_MODEL = re.compile(r"[A-Za-z0-9@_.:/+-]{1,200}\Z")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_MARKER = re.compile(r"^<!-- gsllm:fp=([0-9a-f]{16}) -->\r?$", re.M)  # CRLF after a web-UI edit
_REF = re.compile(r"#(?=\d)")
_GH_REF = re.compile(r"(?i)\b(GH)-(?=\d)")
_ZWSP = "​"
_BIDI = re.compile(r"[\u202a-\u202e\u2066-\u2069]")
_RECORD_KEYS = {"fingerprint", "status", "models", "notes", "finding"}
_FINDING_KEYS = {"kind", "severity", "claim", "evidence", "reproduction", "confidence"}
_EVIDENCE_KEYS = {"path", "line_start", "line_end", "quote"}


@dataclass(frozen=True)
class IssueDraft:
    title: str
    body: str
    labels: tuple[str, ...]
    fingerprint: str


@dataclass(frozen=True)
class Plan:
    create: tuple[IssueDraft, ...]
    skipped: tuple[tuple[str, str], ...]


# -- record schema -----------------------------------------------------------
def verdict_to_record(v: Verdict) -> dict:
    f = v.finding
    return {"fingerprint": v.fingerprint, "status": v.status, "models": list(v.models), "notes": list(v.notes),
            "finding": {"kind": f.kind, "severity": f.severity, "claim": f.claim, "reproduction": f.reproduction,
                        "confidence": f.confidence,
                        "evidence": [{"path": e.path, "line_start": e.line_start, "line_end": e.line_end,
                                      "quote": e.quote} for e in f.evidence]}}


def _exact_keys(d, keys: set, what: str) -> None:
    if not isinstance(d, dict) or set(d) != keys:
        raise ValueError(f"{what}: expected exactly the keys {sorted(keys)}")


def _strs(v, n_max: int, check: Callable[[str], bool], what: str) -> tuple:
    if not isinstance(v, list) or len(v) > n_max or not all(isinstance(s, str) and check(s) for s in v):
        raise ValueError(f"{what}: invalid")
    return tuple(v)


def record_from_json(d) -> Verdict:
    """Validated record -> Verdict. Raises ValueError on any type/shape/length deviation."""
    _exact_keys(d, _RECORD_KEYS, "record")
    fp, status, raw = d["fingerprint"], d["status"], d["finding"]
    if not isinstance(fp, str) or not _HEX.match(fp):
        raise ValueError("fingerprint: 16 lowercase hex expected")
    if status not in STATUSES:
        raise ValueError("status: unknown")
    models = _strs(d["models"], MAX_MODELS, lambda s: bool(_MODEL.match(s)), "models")
    notes = _strs(d["notes"], MAX_NOTES, lambda s: len(s) <= MAX_NOTE, "notes")
    _exact_keys(raw, _FINDING_KEYS, "finding")
    if not isinstance(raw["evidence"], list):
        raise ValueError("evidence: list expected")
    for e in raw["evidence"]:
        _exact_keys(e, _EVIDENCE_KEYS, "evidence")
    if any(isinstance(raw[k], str) and len(raw[k]) > MAX_TEXT for k in ("claim", "reproduction")):
        raise ValueError("finding: text too long")  # _one would truncate silently
    f = _one(raw)
    if f is None:
        raise ValueError("finding: invalid")
    return Verdict(f, fp, status, models, notes)


# -- rendering ---------------------------------------------------------------
def _public(text: str, max_chars: int = 2000) -> str:
    """defang + no issue reference (kills closing keywords and backlinks on other issues)."""
    out = defang(text, max_chars=max_chars, allowed_hosts=())  # no URL at all: own-repo links backlink too
    return _GH_REF.sub(r"\1" + _ZWSP + "-", _REF.sub("#" + _ZWSP, out))


def _code(text: str) -> str:
    """Code shown verbatim, except NUL (dropped) and bidi overrides (made visible: Trojan Source)."""
    return _BIDI.sub(lambda m: f"[U+{ord(m.group()):04X}]", text.replace("\x00", ""))


def _line(text: str) -> str:
    return " ".join(text.split())


def safe_fence(text: str) -> str:
    """Fenced block whose fence is longer than any backtick run in ``text``; content kept verbatim."""
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def _title(f: Finding) -> str:
    return TITLE_PREFIX + _line(_public(f.claim))[:TITLE_MAX].rstrip()


def _body(v: Verdict, sha: str | None = None) -> str:
    f = v.finding
    claim = "\n".join(f"> {ln}".rstrip() for ln in _public(f.claim).splitlines())  # no forged heading/section
    parts = ["**Constat**", "", claim, "", "**Preuves**", ""]
    for e in f.evidence:
        parts += [f"- {_public(f'{e.path}:{e.line_start}-{e.line_end}', 300)}", "", safe_fence(_code(e.quote)), ""]
    parts += ["**Reproduction**", "", safe_fence(_public(_code(f.reproduction), 1000)), "",
              f"**Statut** : {v.status} (confiance {f.confidence:.2f}, sévérité {f.severity})", "",
              "**Modèles** : " + ", ".join(_public(m, 200) for m in v.models)]
    if sha:
        parts += ["", f"**Vérifié au SHA** : `{sha}`"]
    notes = [_line(_public(n, NOTE_EXCERPT)) for n in v.notes[:NOTES_SHOWN]]
    if notes:
        parts += ["", "**Notes (extraits)** :"] + [f"- {n}" for n in notes]
    parts += ["", f"> {WARNING}", "", f"<!-- gsllm:fp={v.fingerprint} -->", ""]
    return "\n".join(parts)


# -- planning ----------------------------------------------------------------
def _ineligible(v: Verdict) -> str | None:
    f = v.finding
    if v.fingerprint != fingerprint(f):
        return "empreinte incohérente avec le constat"
    if not f.evidence:
        return "aucune preuve"
    if v.status == "confirmed":
        return None
    if v.status == "single-family":
        if f.confidence >= SINGLE_FAMILY_MIN_CONFIDENCE and f.severity in ("medium", "high"):
            return None
        return "single-family : confiance < 0.8 ou sévérité basse"
    return f"statut {v.status} : jamais publié"


def _count(name: str, v) -> int:
    if type(v) is not int or v < 0:
        raise ValueError(f"{name}: non-negative int expected")
    return v


def plan_publication(verdicts: list, existing_fingerprints: set, *, published_today: int,
                     max_per_run: int = 5, max_per_day: int = 10, sha: str | None = None) -> Plan:
    """``sha``: the commit the citations were verified at (40 lowercase hex), shown in every body."""
    if sha is not None and not (isinstance(sha, str) and SHA.match(sha)):
        raise ValueError("sha: 40 lowercase hex expected")
    budget = min(_count("max_per_run", max_per_run),
                 max(0, _count("max_per_day", max_per_day) - _count("published_today", published_today)))
    skipped, ok = [], []
    for i, raw in enumerate(verdicts):
        try:
            v = record_from_json(raw)
        except ValueError as e:
            skipped.append((f"#{i}", f"enregistrement invalide ({e})"))
            continue
        why = _ineligible(v) or (None if _line(_public(v.finding.claim)) else "constat vide")
        if why:
            skipped.append((v.fingerprint, why))
        else:
            ok.append(v)
    ok.sort(key=lambda v: (RANK[v.finding.severity], -v.finding.confidence, v.fingerprint))
    create, seen = [], set()
    for v in ok:
        if v.fingerprint in existing_fingerprints:
            skipped.append((v.fingerprint, "déjà publié (issue ouverte ou fermée)"))
        elif v.fingerprint in seen:
            skipped.append((v.fingerprint, "doublon dans le lot"))
        elif len(create) >= budget:
            seen.add(v.fingerprint)
            skipped.append((v.fingerprint, "plafond atteint (exécution ou jour)"))
        else:
            seen.add(v.fingerprint)
            create.append(IssueDraft(_title(v.finding), _body(v, sha), LABELS, v.fingerprint))
    return Plan(tuple(create), tuple(skipped))


# -- applying ----------------------------------------------------------------
def _draft_ok(d: IssueDraft) -> bool:
    return (isinstance(d.fingerprint, str) and bool(_HEX.match(d.fingerprint)) and d.labels == LABELS
            and isinstance(d.title, str) and d.title.startswith(TITLE_PREFIX) and len(d.title) <= len(TITLE_PREFIX) + TITLE_MAX
            and _line(d.title) == d.title
            and isinstance(d.body, str) and d.body.endswith(f"\n<!-- gsllm:fp={d.fingerprint} -->\n"))


def _argv_ok(argv: list) -> bool:
    if tuple(argv[:2]) not in ALLOWED_SUBCOMMANDS or len(argv) % 2:
        return False
    for flag, value in zip(argv[2::2], argv[3::2]):
        if flag not in ALLOWED_FLAGS or not isinstance(value, str):
            return False
        if (flag == "--body-file" and value != "-") or (flag == "--label" and value not in LABELS) \
                or (flag == "--repo" and (not _REPO.match(value) or ".." in value)):
            return False
    return True


def apply_plan(plan: Plan, mode: str, gh: Callable[[list, str | None], str], *, repo: str) -> list[str]:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if not isinstance(repo, str) or not _REPO.match(repo) or ".." in repo:
        raise ValueError("repo must be owner/name")
    if mode == "dry-run":
        return [d.title for d in plan.create]
    out = []
    for d in plan.create:
        argv = ["issue", "create", "--repo", repo, "--title", d.title, "--body-file", "-"]
        for label in d.labels:
            argv += ["--label", label]
        if not _draft_ok(d) or not _argv_ok(argv):
            out.append(f"refusé : brouillon non conforme ({d.fingerprint!r:.40})")
            continue
        try:
            url = gh(argv, d.body)
        except Exception as e:  # one failure must not stop the others; message may echo secrets
            out.append(f"échec : {d.title} ({type(e).__name__})")
            continue
        out.append(f"créé : {_line(str(url))[:200]}")
    return out


# -- GitHub JSON (pure functions over `gh issue list` output) ------------------
# The caller runs: gh issue list --repo R --state all --label llm-finding
#                   --json body,labels,author,createdAt --limit N
# gh returns 30 items by default: pass an explicit --limit and the same N as ``limit`` here; a list of
# exactly N items may be truncated and raises ValueError (fail closed).
# ``bot_logins``: logins allowed to have published findings. gh reports an issue created with the
# workflow's GITHUB_TOKEN as ``{"login": "app/github-actions", "is_bot": true}`` (observed on this
# repository; Task 16 re-checks it on the real run). An item counts only if it carries the llm-finding
# label AND ``author_is(author, login)`` for some login; an empty collection trusts nothing (anyone can
# open a public issue ending with a forged marker).
def author_is(author, login: str) -> bool:
    """Exact login match; an ``app/`` login (a GitHub App: no human account can hold a ``/``) also needs
    ``is_bot`` to be exactly True."""
    return (isinstance(author, dict) and author.get("login") == login
            and (not login.startswith("app/") or author.get("is_bot") is True))


def _items(gh_json: str, bot_logins, limit: int | None) -> list:
    if isinstance(bot_logins, (str, bytes)) or not all(isinstance(b, str) for b in bot_logins):
        raise ValueError("bot_logins: collection of logins expected")
    try:
        items = json.loads(gh_json)
    except (ValueError, RecursionError) as e:
        raise ValueError("gh output is not JSON") from e
    if not isinstance(items, list):
        raise ValueError("gh output: list expected")  # fail closed: never treat as "nothing published"
    if limit is not None and len(items) >= limit:
        raise ValueError("possible truncation: raise --limit")
    trusted = set(bot_logins)
    return [it for it in items if isinstance(it, dict) and isinstance(it.get("labels"), list)
            and any(isinstance(lb, dict) and lb.get("name") == LABELS[0] for lb in it["labels"])
            and any(author_is(it.get("author"), b) for b in trusted)]


def existing_fingerprints_from(gh_json: str, *, bot_logins, limit: int | None = None) -> set[str]:
    """Fingerprints of trusted items: the last marker line of each body (see block comment above)."""
    out = set()
    for it in _items(gh_json, bot_logins, limit):
        body = it.get("body")
        if isinstance(body, str):
            found = _MARKER.findall(body)
            if found:
                out.add(found[-1])
    return out


def count_published_today(gh_json: str, now: datetime, *, bot_logins, limit: int | None = None) -> int:
    """Trusted items created on ``now``'s UTC day; ``now`` must be aware.

    A trusted item with an unparseable date counts (fail closed on the daily cap).
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    day, n = now.astimezone(timezone.utc).date(), 0
    for it in _items(gh_json, bot_logins, limit):
        try:
            created = datetime.fromisoformat(str(it.get("createdAt")).replace("Z", "+00:00"))
            n += created.tzinfo is None or created.astimezone(timezone.utc).date() == day
        except ValueError:
            n += 1
    return n
