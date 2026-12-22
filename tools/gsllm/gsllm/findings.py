# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass

KINDS = {"bug", "security", "test-gap", "doc-drift", "stale-issue"}
SEVERITIES = {"low", "medium", "high"}
MAX_TEXT = 4000  # claim / reproduction are truncated to this
MAX_QUOTE = 2000
MAX_EVIDENCE = 8
MAX_LINE = 10**7
_FENCE = re.compile(r"```[A-Za-z]*\s*(.*?)```", re.S)
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class Evidence:
    path: str
    line_start: int
    line_end: int
    quote: str


@dataclass(frozen=True)
class Finding:
    kind: str
    severity: str
    claim: str
    evidence: tuple
    reproduction: str
    confidence: float


def _safe_path(p) -> bool:
    if not isinstance(p, str) or not p or "\\" in p or _CTRL.search(p) or p.startswith(("/", "~")):
        return False
    return all(seg not in ("", ".", "..", ".git") for seg in p.split("/"))


def _int(v) -> int:
    if type(v) is not int or not 1 <= v <= MAX_LINE:
        raise ValueError("bad line number")
    return v


def _str(v) -> str:
    if not isinstance(v, str):
        raise ValueError("not a string")
    return v


def _one(item: dict) -> Finding | None:
    try:
        seen, ev = set(), []
        raw_ev = item["evidence"]
        if not isinstance(raw_ev, list):
            return None
        for e in raw_ev:
            x = Evidence(_str(e["path"]), _int(e["line_start"]), _int(e["line_end"]), _str(e["quote"]))
            if x.line_end < x.line_start or len(x.quote) > MAX_QUOTE or not _safe_path(x.path):
                return None
            if x not in seen:
                seen.add(x)
                ev.append(x)
        c = item["confidence"]
        if type(c) not in (int, float) or not math.isfinite(c) or not 0.0 <= c <= 1.0:
            return None
        if len(ev) > MAX_EVIDENCE:
            return None
        f = Finding(_str(item["kind"]), _str(item["severity"]), _str(item["claim"])[:MAX_TEXT],
                    tuple(ev), _str(item["reproduction"])[:MAX_TEXT], float(c))
    except (KeyError, TypeError, ValueError):
        return None
    return f if f.kind in KINDS and f.severity in SEVERITIES else None


MAX_RAW_CHARS = 262144  # LLM output larger than this is refused outright (DoS bound on all scans below)
MAX_EMBEDDED_ATTEMPTS = 50  # failed raw_decode tries on prose-embedded objects before giving up
_EMBEDDED = re.compile(r'\{\s*"findings"')


def _shaped(doc) -> bool:
    return isinstance(doc, dict) and isinstance(doc.get("findings"), list)


def _document(raw: str):
    """First candidate (whole text, each fence, each embedded object) shaped {"findings": [...]}."""
    if len(raw) > MAX_RAW_CHARS:
        raise ValueError("output too large")
    try:
        try:
            whole = json.loads(raw)
        except json.JSONDecodeError:
            whole = None
        else:
            if _shaped(whole):
                return whole
            raise ValueError('expected {"findings": [...]}')  # valid JSON, wrong shape: never dig inside
        for m in _FENCE.finditer(raw):
            try:
                doc = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            if _shaped(doc):
                return doc
        dec = json.JSONDecoder()
        for n, m in enumerate(_EMBEDDED.finditer(raw)):
            if n >= MAX_EMBEDDED_ATTEMPTS:
                break
            try:
                doc, _ = dec.raw_decode(raw, m.start())
            except json.JSONDecodeError:
                continue
            if _shaped(doc):
                return doc
    except RecursionError as e:
        raise ValueError("not JSON") from e
    raise ValueError('expected {"findings": [...]}')


def parse_findings(raw: str) -> list:
    doc = _document(raw)
    return [f for f in (_one(i) for i in doc["findings"] if isinstance(i, dict)) if f]


def fingerprint(f: Finding) -> str:
    parts = sorted({f"{e.path}:{' '.join(e.quote.split())}" for e in f.evidence})
    return hashlib.sha256("\n".join([f.kind, *parts]).encode()).hexdigest()[:16]
