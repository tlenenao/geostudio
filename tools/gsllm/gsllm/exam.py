# SPDX-License-Identifier: Apache-2.0
"""Counter-expert: which free model can tell a real defect from a false alarm, and what it says of open issues.

Exam: ``bench/cases.json`` holds 30 claims about frozen code of this repository, half true and half false, each
annotated by reading the code. A route is admitted at >= PASS good answers, >= PASS_SIDE on each side: a model
that always says "upheld" (or always "refuted") fails. ``unclear`` and a missing answer are wrong answers.
Batches of BATCH claims, one batch per route and per round, rounds repeated while the tick has time, with the same prompt as the real contestation.
Progress lives in coverage.json (public branch: public code only):
- ``exam|<version>|<route>``: {"answers": {case id: verdict}, "tries": n, "at": epoch}. The version is a digest
  of the claims and code; correcting an annotation re-scores the stored answers without a call.
- ``refute|<issue>``: {"body", "main", "route", "verdict", "reason", "at"}: opinion of an admitted route on an open
  [Audit] issue, redone only when the issue text changes. Shown to humans, never published on GitHub issues.
A provider failure is not an answer: the batch stays due. An unreadable answer is retried once, then wrong.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .client import ProviderError
from .ledger import QuotaExceeded
from .panel import CHALLENGE_PROMPT, Panel, _need, _parse_verdicts
from .router import Route
from .sanitize import SYSTEM_RULES, wrap_untrusted

CASES_PATH = Path(__file__).resolve().parent.parent / "bench" / "cases.json"
PASS, PASS_SIDE, BATCH, MAX_TRIES = 24, 12, 5, 2
UNREADABLE = "illisible"
AUDIT_TITLE = "[Audit]"
ISSUE_CAP, CODE_CAP, MAX_CITED, MAX_LINES = 6000, 9000, 6, 80
_CITED = re.compile(r"(?<![\w./-])([A-Za-z0-9_.][\w./-]*\.\w+):(\d{1,6})(?:-(\d{1,6}))?")


def load_cases(path: Path = CASES_PATH) -> list:
    return json.loads(path.read_text(encoding="utf-8"))


def version(cases: list) -> str:
    return hashlib.sha256(json.dumps([[c["id"], c["claim"], c["code"]] for c in cases]).encode()).hexdigest()[:8]


def score(cases: list, entry) -> dict:
    """Good answers of a route: total, on true defects, on false alarms; ``admitted`` only once complete."""
    answers = entry.get("answers") if isinstance(entry, dict) else None
    answers = answers if isinstance(answers, dict) else {}
    good = [c["expected"] for c in cases if answers.get(c["id"]) == c["expected"]]
    true, false = good.count("upheld"), good.count("refuted")
    seen = sum(c["id"] in answers for c in cases)
    return {"seen": seen, "good": len(good), "true": true, "false": false,
            "admitted": seen == len(cases) and len(good) >= PASS and min(true, false) >= PASS_SIDE}


def _messages(parts: list) -> list:
    return [{"role": "system", "content": SYSTEM_RULES}, {"role": "user", "content": "\n\n".join([CHALLENGE_PROMPT, *parts])}]


def _part(n: int, claim: str, code: str, cap: int = ISSUE_CAP) -> str:
    return "\n\n".join([f"Constat {n}", wrap_untrusted("constat", claim, max_chars=cap),
                        wrap_untrusted("code", code, max_chars=CODE_CAP + 1000)])


def _ask(panel, route, messages, n: int, step: str) -> dict | None:
    """Verdicts of one call; {} when unreadable; None when the provider did not answer."""
    try:
        text = panel._ask(route, messages, _need(messages), step)
    except (ProviderError, QuotaExceeded):
        return None
    parsed = _parse_verdicts(text, n)
    if parsed:
        panel.router.record(route, ok=True)
    else:
        panel._unusable(route, text)
    return parsed


def sit(panel, coverage: dict, cases: list, now, out_of_time) -> None:
    """One batch for every route that still has some and quota to spare."""
    ver = version(cases)
    for k in [k for k in coverage if k.startswith("exam|") and k.split("|")[1] != ver]:
        del coverage[k]
    for route in [Route(p, m) for p in panel.router.providers.values() for m in p.models]:
        if out_of_time():
            return
        key = f"exam|{ver}|{route.key}"
        old = coverage.get(key)
        entry = old if isinstance(old, dict) and isinstance(old.get("answers"), dict) else {"answers": {}, "tries": 0}
        batch = [c for c in cases if c["id"] not in entry["answers"]][:BATCH]
        if not batch:
            continue
        messages = _messages([_part(n, c["claim"], f"{c['path']}\n{c['code']}") for n, c in enumerate(batch, 1)])
        if route.key not in {r.key for r in panel.router.candidates(_need(messages))}:
            continue
        got = _ask(panel, route, messages, len(batch), "examen")
        if got is None:
            continue
        entry["at"] = now()
        coverage[key] = entry
        if not got and entry["tries"] + 1 < MAX_TRIES:
            entry["tries"] += 1
            continue
        entry["tries"] = 0
        entry["answers"].update({c["id"]: got[n][0] if n in got else UNREADABLE for n, c in enumerate(batch, 1)})


def pending(router, coverage: dict, cases: list) -> bool:
    """An enabled route still has exam questions, or an admitted one may still contest issues."""
    head = f"exam|{version(cases)}|"
    return bool(admitted(coverage, cases)) or any(
        score(cases, coverage.get(f"{head}{p.id}/{m.id}"))["seen"] < len(cases)
        for p in router.providers.values() if not router.provider_issues(p) for m in p.models)


def admitted(coverage: dict, cases: list) -> set:
    head = f"exam|{version(cases)}|"
    return {k[len(head):] for k, v in coverage.items() if k.startswith(head) and score(cases, v)["admitted"]}


def cited_code(text: str, read_at) -> str:
    """Excerpts of the ``path:line[-line]`` cited by an issue, read in the repository, never from the issue."""
    out, size = [], 0
    for path, start, end in dict.fromkeys(m.groups() for m in _CITED.finditer(text)):
        first = int(start)
        last = min(max(int(end or start), first), first + MAX_LINES)
        body = Panel._excerpt(read_at, path, first, last)
        if not body or size + len(body) > CODE_CAP:
            continue
        out.append(f"{path}\n{body}")
        size += len(body)
        if len(out) == MAX_CITED:
            break
    return "\n…\n".join(out)


def refute(panel, repo, coverage: dict, issues: dict, cases: list, now, base: str) -> int | None:
    """One open [Audit] issue contested against ``base`` by an admitted route; its number, None when nothing was done."""
    for n, it in issues.items():
        if it.get("state", "").upper() != "OPEN":
            coverage.pop(f"refute|{n}", None)
    allowed, main = admitted(coverage, cases), repo.commit(base)
    if not allowed or not main:
        return None
    read_at = repo.read_at(main)
    for n in sorted(issues):
        it = issues[n]
        if it["kind"] != "issue" or it["state"].upper() != "OPEN" or not it["title"].startswith(AUDIT_TITLE):
            continue
        text = f"{it['title']}\n\n{it['body']}"
        digest = hashlib.sha256(text.encode()).hexdigest()[:16]
        old = coverage.get(f"refute|{n}")
        if isinstance(old, dict) and old.get("body") == digest:
            continue
        code = cited_code(text, read_at)
        if not code:
            continue
        messages = _messages([_part(1, text, code)])
        ranked = panel.router._rank([r for r in panel.router.candidates(_need(messages)) if r.key in allowed])
        if not ranked:
            return None
        got = _ask(panel, ranked[0], messages, 1, "contre-expertise")
        if got is None:
            return None
        verdict, reason = got.get(1, (UNREADABLE, ""))
        coverage[f"refute|{n}"] = {"body": digest, "main": main, "route": ranked[0].key, "verdict": verdict,
                                   "reason": reason, "at": now()}
        return n
    return None
