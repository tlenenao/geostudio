# SPDX-License-Identifier: Apache-2.0
"""Mechanical verification: a claim is only as good as the quotes that really exist in the code."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .findings import Finding

SLACK = 2
MIN_QUOTE = 8  # non-space chars; shorter quotes would match anywhere
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    reasons: tuple


def _squash(s: str) -> str:
    # Removes ALL whitespace: `import os` matches `importos` and a quote may glue across line breaks.
    # Acceptable: the gate is fail-closed on existence only; the challenger LLM re-reads the real code.
    return _WS.sub("", s)


def verify(f: Finding, read_file) -> VerifyResult:
    if not f.evidence:
        return VerifyResult(False, ("aucune preuve citée",))
    reasons = []
    for e in f.evidence:
        where = f"{e.path}:{e.line_start}"
        quote = _squash(e.quote)
        if len(quote) < MIN_QUOTE:
            reasons.append(f"citation trop courte : {where}")
            continue
        text = read_file(e.path)
        if text is None:
            reasons.append(f"fichier introuvable : {e.path}")
            continue
        lines = text.splitlines()
        if not all(type(n) is int for n in (e.line_start, e.line_end)) or not 1 <= e.line_start <= e.line_end <= len(lines):
            reasons.append(f"lignes hors fichier : {e.path}:{e.line_start}-{e.line_end}")
            continue
        window = _squash("".join(lines[max(0, e.line_start - 1 - SLACK):e.line_end + SLACK]))
        if quote not in window:
            reasons.append(f"citation introuvable : {where}")
    return VerifyResult(not reasons, tuple(reasons))
