# SPDX-License-Identifier: Apache-2.0
"""Adversarial pipeline: propose -> verify mechanically -> challenge by another family -> verdicts.

Contracts:
- ``task`` and ``theme`` are trusted (job definitions); ``context``, file excerpts and the
  proposer's finding are untrusted and only enter a prompt through ``wrap_untrusted``.
- The challenger sees code read through ``read_file`` (the real file), never the proposer's quote.
- Call budget per run: propose <= 2 calls (route fallback OR format retry, never both);
  challenge <= MAX_CHALLENGED calls + 1 fallback for the whole phase. ``calls_made`` counts attempts.
- Every reservation is settled or released, whatever is raised (``finally: release``; release
  after settle is a no-op). A ProviderError blocks the route and records one failure.
- Statuses: confirmed | refuted | unverified | single-family. Only an ``upheld`` verdict from a
  different family confirms; anything unparseable stays unverified. ``single-family`` only when
  NO usable provider of another family is configured (``Router.has_other_family``); another family
  that is blocked, exhausted or failing leaves the finding ``unverified`` (retried later).
- QuotaExceeded at reservation blocks the route for QUOTA_BLOCK seconds (no call, no failure recorded).
- Router bookkeeping: exactly one ok/fail per provider call. A refuted finding records
  ``accepted=False`` for the proposer (weak negative signal, machine-judged); an LLM ``upheld``
  never records ``accepted=True`` (precision gains stay human-feedback driven).
- ``aborted``/``abort_reason`` (no-route | provider | format) say why run() returned [] without
  a genuine answer; reset at each run.
- ``Verdict.notes`` holds verify reasons and the challenger's reason: model text, to defang
  before publishing (Task 12).
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from . import client as _client
from .client import ProviderError
from .findings import Finding, fingerprint, parse_findings
from .ledger import QuotaExceeded
from .router import Need
from .sanitize import SYSTEM_RULES, wrap_untrusted
from .verify import SLACK, verify

MAX_CHALLENGED = 5
EST_OUTPUT = 1500
MAX_VERDICT_CHARS = 20000
MAX_CONTEXT_CHARS = 48000  # jobs cap their context below this (wrap_untrusted defaults to 6000)
MAX_REASON = 500
BLOCK_SECONDS = {"gone": 86400, "auth": 21600}
DEFAULT_BLOCK = 300
QUOTA_BLOCK = 60
VERDICTS = {"upheld": "confirmed", "refuted": "refuted", "unclear": "unverified"}

SCHEMA_HINT = ('Schéma : {"findings":[{"kind":"bug|security|test-gap|doc-drift|stale-issue",'
               '"severity":"low|medium|high","claim":"...","reproduction":"commande ou test",'
               '"confidence":0.0-1.0,"evidence":[{"path":"...","line_start":1,"line_end":1,"quote":"extrait exact"}]}]}')
PROPOSE_PROMPT = ("Tâche : {task}. Thème : {theme}. Relève uniquement des constats vérifiables dans le code fourni, "
                  "chacun avec au moins une citation exacte (chemin, lignes, extrait). Aucun constat sûr : "
                  '{{"findings":[]}}.')
FIX_PROMPT = "Ta réponse précédente n'était pas exploitable. Corrige ta sortie : JSON valide uniquement, conforme au schéma."
CHALLENGE_PROMPT = ("Un autre relecteur affirme le constat ci-dessous. Tente de le réfuter à partir du code réel fourni "
                    "(extraits lus dans le dépôt, avec numéros de ligne). Réponds uniquement "
                    '{"verdict":"upheld|refuted|unclear","reason":"..."} : upheld si le constat tient, refuted s\'il '
                    "est faux, unclear si le code fourni ne permet pas de trancher.")


@dataclass(frozen=True)
class Verdict:
    finding: Finding
    fingerprint: str
    status: str
    models: tuple
    notes: tuple


def _need(messages: list) -> Need:
    chars = sum(len(m["content"]) for m in messages)
    return Need(est_input=chars // 3 + 500, est_output=EST_OUTPUT, json_mode=True)


def _parse_verdict(text: str):
    if len(text) > MAX_VERDICT_CHARS:
        return None
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or doc.get("verdict") not in VERDICTS or not isinstance(doc.get("reason"), str):
        return None
    return doc["verdict"], doc["reason"][:MAX_REASON]


class Panel:
    def __init__(self, router, ledger, env, read_file, call=_client.chat):
        self.router, self.ledger, self.env, self.read_file, self.call = router, ledger, env, read_file, call
        self.calls_made = 0
        self.aborted, self.abort_reason = False, None

    # -- metered call ----------------------------------------------------
    def _ask(self, route, messages, need: Need) -> str:
        """One metered call. Raises QuotaExceeded (no call made) or ProviderError (ledger updated)."""
        p, m = route.provider, route.model
        est_out = min(need.est_output, m.max_output)
        tokens = need.est_input + est_out
        try:
            token = self.ledger.reserve(route.key, {"rpm": 1, "rpd": 1, "tpm": tokens, "tpd": tokens}, m.limits, p.reset_hour_utc)
        except QuotaExceeded:
            self.ledger.block(route.key, self.router.clock() + QUOTA_BLOCK, "quota")
            raise
        try:
            self.calls_made += 1
            try:
                got = self.call(p, m, self.env, messages, max_tokens=est_out, json_mode=True)
            except ProviderError as e:
                self._block(route, e)
                raise
            used = max(0, int(got.usage.get("input", 0))) + max(0, int(got.usage.get("output", 0)))
            self.ledger.settle(token, {"rpm": 1, "rpd": 1, "tpm": used, "tpd": used})
            now = self.router.clock()
            for dim, v in got.quota.items():
                if isinstance(v, dict):  # "retry_after" is a bare float
                    try:
                        self.ledger.observe(route.key, dim, v["remaining"], now + v["reset_in"])
                    except (KeyError, TypeError, ValueError):
                        pass
            return got.text
        finally:
            self.ledger.release(token)  # no-op once settled

    def _block(self, route, e: ProviderError) -> None:
        seconds = max(e.retry_after or 0, 60) if e.kind == "rate_limit" else BLOCK_SECONDS.get(e.kind, DEFAULT_BLOCK)
        self.ledger.block(route.key, self.router.clock() + seconds, e.kind)
        self.router.record(route, ok=False)

    def _excerpt(self, path: str, start: int, end: int) -> str | None:
        text = self.read_file(path)
        if text is None:
            return None
        lines = text.splitlines()
        lo = max(1, start - SLACK)
        return "\n".join(f"{n}: {lines[n - 1]}" for n in range(lo, min(len(lines), end + SLACK) + 1))

    # -- phases ----------------------------------------------------------
    def _propose(self, messages: list):
        """Returns (route, findings) or (None, []) with abort_reason set. At most 2 calls."""
        need = _need(messages)
        route = self.router.pick(need)
        self.abort_reason = "no-route"
        attempts, fallback_used, retry_used = 0, False, False
        while route is not None and attempts < 2:
            attempts += 1
            try:
                text = self._ask(route, messages, need)
            except (ProviderError, QuotaExceeded):
                self.abort_reason = "provider"
                if fallback_used:
                    break
                fallback_used = True
                nxt = self.router.pick(need)
                route = nxt if nxt is not None and nxt.key != route.key else None
                continue
            try:
                found = parse_findings(text)
            except ValueError:
                self.abort_reason = "format"
                self.router.record(route, ok=False)
                if retry_used:
                    break
                retry_used = True
                messages = messages + [{"role": "user", "content": FIX_PROMPT}]
                need = _need(messages)
                continue
            self.router.record(route, ok=True)
            self.abort_reason = None
            return route, found
        return None, []

    def run(self, task: str, context: str, theme: str) -> list:
        self.aborted, self.abort_reason = False, None
        wrapped_context = wrap_untrusted("contexte", context, max_chars=MAX_CONTEXT_CHARS)
        user = "\n\n".join([PROPOSE_PROMPT.format(task=task, theme=theme), SCHEMA_HINT, wrapped_context])
        proposer, found = self._propose([{"role": "system", "content": SYSTEM_RULES}, {"role": "user", "content": user}])
        if proposer is None:
            self.aborted = True
            return []
        out, challenged, fallback_used = [], 0, False
        for f in found:
            fp, base = fingerprint(f), (proposer.key,)
            check = verify(f, self.read_file)
            if not check.ok:
                out.append(Verdict(f, fp, "unverified", base, check.reasons))
                continue
            if challenged >= MAX_CHALLENGED:
                out.append(Verdict(f, fp, "unverified", base, ("non contesté : plafond de contestations atteint",)))
                continue
            excerpts = [self._excerpt(e.path, e.line_start, e.line_end) for e in f.evidence]
            if any(x is None for x in excerpts):  # file vanished between verify and challenge
                out.append(Verdict(f, fp, "unverified", base, ("fichier illisible pour la contestation",)))
                continue
            claim = json.dumps({"kind": f.kind, "severity": f.severity, "claim": f.claim,
                                "reproduction": f.reproduction}, ensure_ascii=False)
            code = "\n\n".join(wrap_untrusted("code", f"{e.path}\n{x}") for e, x in zip(f.evidence, excerpts))
            messages = [{"role": "system", "content": SYSTEM_RULES},
                        {"role": "user", "content": "\n\n".join([CHALLENGE_PROMPT, wrap_untrusted("constat", claim),
                                                                 code, wrapped_context])}]
            need = _need(messages)
            exclude = frozenset({proposer.model.family})
            challenger = self.router.pick(need, exclude_families=exclude)
            if challenger is None:
                if self.router.has_other_family(need, proposer.model.family):
                    out.append(Verdict(f, fp, "unverified", base, ("contestataire indisponible (bloqué ou épuisé)",)))
                else:
                    out.append(Verdict(f, fp, "single-family", base, ("aucun contestataire d'une autre famille",)))
                continue
            challenged += 1
            text = None
            while text is None:
                try:
                    text = self._ask(challenger, messages, need)
                except (ProviderError, QuotaExceeded):
                    nxt = None if fallback_used else self.router.pick(need, exclude_families=exclude)
                    fallback_used = True
                    if nxt is None or nxt.key == challenger.key:
                        break
                    challenger = nxt
            models = (proposer.key, challenger.key)
            if text is None:
                out.append(Verdict(f, fp, "unverified", models, ("contestation impossible (fournisseur)",)))
                continue
            parsed = _parse_verdict(text)
            self.router.record(challenger, ok=parsed is not None)
            if parsed is None:
                out.append(Verdict(f, fp, "unverified", models, ("verdict du contestataire illisible",)))
                continue
            status = VERDICTS[parsed[0]]
            if status == "refuted":
                self.router.record(proposer, ok=None, accepted=False)
            out.append(Verdict(f, fp, status, models, (parsed[1],)))
        return out
