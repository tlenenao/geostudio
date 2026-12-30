# SPDX-License-Identifier: Apache-2.0
"""Adversarial pipeline: propose -> verify mechanically -> challenge by another family -> verdicts.

Contracts:
- ``task`` and ``theme`` are trusted (job definitions); ``context``, file excerpts and the
  proposer's finding are untrusted and only enter a prompt through ``wrap_untrusted``.
- The challenger sees code read through ``read_file`` (the real file), never the proposer's quote.
- Call budget per run: propose <= 2 calls (route fallback OR format retry, never both);
  challenge <= MAX_CHALLENGED calls + 1 fallback for the whole phase. ``calls_made`` counts attempts.
- A call that returned is always settled (with the reserved amounts if its usage is unparseable).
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
- Sizing: each prompt's context is cut (visible notice inside the untrusted block) so the request fits
  the largest current route, ``Router.max_input_tokens`` (min(context, tpm) - output); the challenger's
  is fitted to the other families. ``json_mode`` is requested from the provider when the model supports
  it but never required for routing.
- ``Verdict.notes`` holds verify reasons and the challenger's reason: model text, to defang
  before publishing (Task 12).
"""
from __future__ import annotations

import json
import re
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
MAX_CONTEXT_CHARS = 48000  # upper bound only: the context is fitted to the best route (see _fit)
BASE_TOKENS = 500  # _need's fixed overhead
RETRY_SLACK_TOKENS = 100  # room for FIX_PROMPT on a format retry
MAX_REASON = 500
BLOCK_SECONDS = {"gone": 86400, "auth": 21600}
DEFAULT_BLOCK = 300
REFUSED = ("rate_limit", "auth", "gone")  # turned down before any model ran: nothing spent
QUOTA_BLOCK = 60
VERDICTS = {"upheld": "confirmed", "refuted": "refuted", "unclear": "unverified"}

SCHEMA_HINT = ('Schéma : {"findings":[{"kind":"bug|security|test-gap|doc-drift|stale-issue",'
               '"severity":"low|medium|high","claim":"...","reproduction":"commande ou test",'
               '"confidence":0.0-1.0,"evidence":[{"path":"...","line_start":1,"line_end":1,"quote":"extrait exact"}]}]}')
PROPOSE_PROMPT = ("Tâche : {task}. Thème : {theme}. Relève uniquement des constats vérifiables dans le code fourni, "
                  "chacun avec au moins une citation exacte (chemin, lignes, extrait). Aucun constat sûr : "
                  '{{"findings":[]}}.')
FIX_PROMPT = "Ta réponse précédente n'était pas exploitable. Corrige ta sortie : JSON valide uniquement, conforme au schéma."
CHALLENGE_PROMPT = ("Un autre relecteur affirme les constats numérotés ci-dessous. Tente de réfuter chacun, séparément, à partir du "
                    "code réel fourni (extraits lus dans le dépôt, avec numéros de ligne). Réponds uniquement "
                    '{"verdicts":[{"id":1,"verdict":"upheld|refuted|unclear","reason":"..."}]}, un verdict par constat : '
                    "upheld si le constat tient, refuted s'il est faux, unclear si le code fourni ne permet pas de trancher.")


@dataclass(frozen=True)
class Verdict:
    finding: Finding
    fingerprint: str
    status: str
    models: tuple
    notes: tuple


def _need(messages: list) -> Need:
    chars = sum(len(m["content"]) for m in messages)
    # json_mode is a preference (client.chat adds response_format only when the model supports it),
    # never a routing requirement: prompts demand JSON-only output and a format retry follows.
    return Need(est_input=chars // 3 + BASE_TOKENS, est_output=EST_OUTPUT, json_mode=False)


_FENCED = re.compile(r"\A\s*```[A-Za-z]*\s*(\{.*\})\s*```\s*\Z", re.S)  # the whole answer in one Markdown fence


def _parse_verdicts(text: str, n: int) -> dict:
    """{finding number: (verdict, reason)}; a missing or malformed entry is simply absent."""
    if len(text) > MAX_VERDICT_CHARS:
        return {}
    try:
        doc = json.loads(_FENCED.sub(r"\1", text))
    except (ValueError, RecursionError):
        return {}
    if not isinstance(doc, dict):
        return {}
    rows = doc.get("verdicts")
    if rows is None and n == 1:  # a lone verdict is unambiguous
        rows = [{**doc, "id": 1}]
    out, twice = {}, set()
    for r in rows if isinstance(rows, list) else []:
        if (isinstance(r, dict) and type(r.get("id")) is int and 1 <= r["id"] <= n
                and isinstance(r.get("verdict"), str) and r["verdict"] in VERDICTS and isinstance(r.get("reason"), str)):
            twice |= {r["id"]} & set(out)
            out[r["id"]] = (r["verdict"], r["reason"][:MAX_REASON])
    return {k: v for k, v in out.items() if k not in twice}  # contradictory answers settle nothing


class Panel:
    def __init__(self, router, ledger, env, read_file, call=_client.chat):
        self.router, self.ledger, self.env, self.read_file, self.call = router, ledger, env, read_file, call
        self.calls_made = 0
        self.calls: list = []  # [route, step, outcome] of every attempt, for the report of the tick
        self.kept = 0  # chars of context really sent by the last _fit
        self.errors: list = []  # "route : kind detail" (detail already scrubbed by client.chat)
        self.aborted, self.abort_reason = False, None

    # -- metered call ----------------------------------------------------
    def _ask(self, route, messages, need: Need, step: str = "sonde") -> str:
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
            self.calls.append([route.key, step, "ok"])
            try:
                got = self.call(p, m, self.env, messages, max_tokens=est_out, json_mode=True)
            except ProviderError as e:
                self.calls[-1][2] = e.kind
                self._block(route, e)
                if e.kind not in REFUSED:  # the provider may have spent it: charge it, never assume it was free
                    self.ledger.settle(token, {"rpm": 1, "rpd": 1, "tpm": tokens, "tpd": tokens})
                raise
            try:
                used = max(0, int(got.usage.get("input", 0))) + max(0, int(got.usage.get("output", 0)))
            except (AttributeError, TypeError, ValueError):
                used = tokens  # the call really happened: charge the reservation, never release it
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
        self.ledger.block(route.key, self.router.clock() + seconds, e.kind, failed=e.kind != "rate_limit")
        self.router.record(route, ok=False)
        self.errors.append(f"{route.key} : {e.kind} {e}"[:300])

    def _unusable(self, route, text: str) -> None:
        """The answer came but cannot be read: a failure in a row, without a pause before the format retry."""
        self.calls[-1][2] = "illisible"
        self.ledger.block(route.key, self.router.clock(), "format", failed=True)
        self.router.record(route, ok=False)
        self.errors.append(f"{route.key} : réponse illisible ({len(text)} car.) {text[:100]!r} … {text[-100:]!r}")

    @staticmethod
    def _excerpt(read_file, path: str, start: int, end: int) -> str | None:
        text = read_file(path)
        if text is None:
            return None
        lines = text.splitlines()
        lo = max(1, start - SLACK)
        return "\n".join(f"{n}: {lines[n - 1]}" for n in range(lo, min(len(lines), end + SLACK) + 1))

    def _fit(self, context: str, fixed_chars: int, exclude: frozenset = frozenset()) -> str:
        """Wrapped context, cut so fixed_chars + wrapped fits the largest route (other families than exclude).

        The cut is visible to the model (notice inside the untrusted block), never silent.
        """
        budget = self.router.max_input_tokens(EST_OUTPUT, exclude_families=exclude)
        allowed = max(0, (budget - BASE_TOKENS - RETRY_SLACK_TOKENS) * 3)
        keep = max(0, min(len(context), MAX_CONTEXT_CHARS, allowed - fixed_chars - 200))
        for _ in range(4):  # wrapping may add a few chars (angle runs): shrink until it fits
            body = context if keep >= len(context) else (
                context[:keep] + f"\n[contexte tronqué : {len(context) - keep} caractères omis]\n")
            wrapped = wrap_untrusted("contexte", body, max_chars=MAX_CONTEXT_CHARS + 200)
            excess = fixed_chars + len(wrapped) - allowed
            if excess <= 0 or keep == 0:
                break
            keep = max(0, keep - excess - 50)
        self.kept = min(keep, len(context))
        return wrapped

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
                text = self._ask(route, messages, need, "relecture")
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
                self._unusable(route, text)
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

    def run(self, task: str, context: str, theme: str, *, read_file=None, required: int = 0) -> list:
        """``read_file``: version of the code the quotes are checked against (default: the checkout).
        ``required``: leading chars of context without which the run is pointless (abort "no-route")."""
        read_file = read_file or self.read_file
        self.aborted, self.abort_reason = False, None
        head = [PROPOSE_PROMPT.format(task=task, theme=theme), SCHEMA_HINT]
        fixed = len(SYSTEM_RULES) + sum(len(h) + 2 for h in head)
        user = "\n\n".join([*head, self._fit(context, fixed)])
        if self.kept < min(required, len(context)):  # never claim to have read a cut diff
            self.aborted, self.abort_reason = True, "no-route"
            return []
        proposer, found = self._propose([{"role": "system", "content": SYSTEM_RULES}, {"role": "user", "content": user}])
        if proposer is None:
            self.aborted = True
            return []
        out: list = []
        todo: list = []  # (index in out, finding, fingerprint, prompt part): contested together, in one call
        base = (proposer.key,)
        for f in found:
            fp = fingerprint(f)
            check = verify(f, read_file)
            notes = check.reasons
            if check.ok:
                excerpts = [self._excerpt(read_file, e.path, e.line_start, e.line_end) for e in f.evidence]
                if any(x is None for x in excerpts):  # file vanished between verify and challenge
                    notes = ("fichier illisible pour la contestation",)
                elif len(todo) >= MAX_CHALLENGED:
                    notes = ("non contesté : plafond de contestations atteint",)
                else:
                    claim = json.dumps({"kind": f.kind, "severity": f.severity, "claim": f.claim,
                                        "reproduction": f.reproduction}, ensure_ascii=False)
                    todo.append((len(out), f, fp, "\n\n".join(
                        [f"Constat {len(todo) + 1}", wrap_untrusted("constat", claim),
                         *(wrap_untrusted("code", f"{e.path}\n{x}") for e, x in zip(f.evidence, excerpts))])))
            out.append(Verdict(f, fp, "unverified", base, notes))
        if todo:
            for (i, f, fp, _), (status, models, note) in zip(todo, self._challenge(proposer, [t[3] for t in todo], context)):
                if status == "refuted":
                    self.router.record(proposer, ok=None, accepted=False)
                out[i] = Verdict(f, fp, status, models, (note,))
        return out

    def _challenge(self, proposer, parts: list, context: str) -> list:
        """[(status, models, note)] of every part. At most 2 calls."""
        exclude = frozenset({proposer.model.family})
        head = [CHALLENGE_PROMPT, *parts]
        fixed = len(SYSTEM_RULES) + sum(len(h) + 2 for h in head)
        messages = [{"role": "system", "content": SYSTEM_RULES},
                    {"role": "user", "content": "\n\n".join([*head, self._fit(context, fixed, exclude)])}]
        need, base = _need(messages), (proposer.key,)
        challenger = self.router.pick(need, exclude_families=exclude)
        if challenger is None:
            # "configured at all" (minimal need): a challenge too large for every other family stays unverified
            if self.router.has_other_family(Need(0, EST_OUTPUT), proposer.model.family):
                return [("unverified", base, "contestataire indisponible (bloqué ou épuisé)")] * len(parts)
            return [("single-family", base, "aucun contestataire d'une autre famille")] * len(parts)
        text, fallback_used = None, False
        while text is None:
            try:
                text = self._ask(challenger, messages, need, "contestation")
            except (ProviderError, QuotaExceeded):
                nxt = None if fallback_used else self.router.pick(need, exclude_families=exclude)
                fallback_used = True
                if nxt is None or nxt.key == challenger.key:
                    break
                challenger = nxt
        models = (proposer.key, challenger.key)
        if text is None:
            return [("unverified", models, "contestation impossible (fournisseur)")] * len(parts)
        parsed = _parse_verdicts(text, len(parts))
        if parsed:
            self.router.record(challenger, ok=True)
        else:
            self._unusable(challenger, text)
        return [(VERDICTS[parsed[n][0]], models, parsed[n][1]) if n in parsed
                else ("unverified", models, "verdict du contestataire illisible") for n in range(1, len(parts) + 1)]
