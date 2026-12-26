# SPDX-License-Identifier: Apache-2.0
"""Routing: eligibility is fail-closed; ordering spends free quota before it resets.

Fail-closed details:
- a model with no usable limit (empty ``limits``, or only zero limits) is NOT routable:
  its budget cannot be known, so it is never assumed unlimited;
- a limit of 0 means "no quota", never "unlimited";
- empty / blank env values count as missing; empty entries in GSLLM_DATA_USE_ACCEPTED
  never match a provider.
Per-minute dimensions use no reserve (the reserve protects the daily budget only).
Routable means reservable now: a candidate's room (``_room``) is min(context, tpm - used this minute,
tpd - used today), and a route with no rpm/rpd request left has no room. ``candidates`` and
``max_input_tokens`` both use it, so Panel never picks a route the ledger would refuse (QuotaExceeded).
``has_other_family`` ("configured at all") ignores usage: min(context, tpm).
``Router.perf`` is the dict given by the caller, mutated in place by ``record``
(plain ints, JSON-serializable) so the caller can persist it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from .ledger import Ledger
from .manifest import Model, Provider

SWEEP_HOURS = 2.0
MIN_HOURS = 0.25
DAILY = ("rpd", "tpd")
MINUTE = ("rpm", "tpm")
# Minute budgets regenerate: nothing is lost by not spending them, so a minute-only route ranks
# below any daily route. Fresh daily score >= (1 - reserve) / 24; minute-only <= 1 / 48,
# hence daily wins whenever reserve < 0.5 (the brief's 24.0 would lose at 00:00 with reserve 0.1).
MINUTE_ONLY_HOURS = 48.0


@dataclass(frozen=True)
class Need:
    est_input: int
    est_output: int
    json_mode: bool = False


@dataclass(frozen=True)
class Route:
    provider: Provider
    model: Model

    @property
    def key(self) -> str:
        return f"{self.provider.id}/{self.model.id}"


class Router:
    def __init__(self, providers: dict, ledger: Ledger, env, perf: dict | None = None, clock=time.time):
        self.providers, self.ledger, self.env, self.clock = providers, ledger, env, clock
        self.perf = perf if perf is not None else {}
        self.floor = 0.0  # share of the daily budget kept for reviews while a background job runs

    # -- eligibility -------------------------------------------------------
    def _set(self, name: str) -> bool:
        return bool((self.env.get(name) or "").strip())

    def _accepted(self, provider: Provider) -> bool:
        if provider.data_use == "none":
            return True
        accepted = {p.strip() for p in (self.env.get("GSLLM_DATA_USE_ACCEPTED") or "").split(",")} - {""}
        return provider.id in accepted

    def provider_issues(self, provider: Provider, consent: bool = True) -> list:
        """Why the provider is not usable (empty = usable). Names env vars, never their values.

        ``consent=False`` skips the data_use check (catalog listing sends no repository data)."""
        out = [] if provider.enabled else ["désactivé"]
        out += [f"clé absente ({n})" for n in (provider.key_env, *provider.extra_env) if not self._set(n)]
        if consent and not self._accepted(provider):
            out.append(f"consentement data_use manquant (GSLLM_DATA_USE_ACCEPTED sans « {provider.id} »)")
        out += [f"porte non confirmée ({n} != true)" for n in provider.requires_env_true
                if (self.env.get(n) or "").strip().lower() != "true"]
        return out

    def _usable(self, provider: Provider) -> bool:
        return not self.provider_issues(provider)

    def route_issue(self, route: Route) -> str | None:
        """Why the route is not routable right now, ignoring request size; None = routable."""
        issues = self.provider_issues(route.provider)
        return " ; ".join(issues) if issues else self.quota_issue(route)

    def quota_issue(self, route: Route) -> str | None:
        """route_issue from the ledger alone (no env, no consent): what the dashboard can publish."""
        blocked = self.ledger.blocked(route.key)
        if blocked:
            return f"bloqué ({blocked})"
        budget = self._budget(route, DAILY + MINUTE)
        if budget is None:
            return "aucune limite exploitable"
        return "budget épuisé" if budget == 0.0 else None

    def _budget(self, route: Route, dims: tuple) -> float | None:
        """None: no limit applies to dims. 0.0: exhausted. Else tightest remaining fraction (per hour left for daily dims)."""
        now, p, m = self.clock(), route.provider, route.model
        worst = None
        for dim in dims:
            limit = m.limits.get(dim)
            if limit is None:
                continue
            score = 0.0
            if limit > 0:
                daily = dim in DAILY
                hours = 1.0
                if daily:
                    _, end = self.ledger.window(dim, p.reset_hour_utc, now)
                    hours = max((end - now) / 3600, MIN_HOURS)
                reserve = max(p.reserve, self.floor) if daily and hours >= SWEEP_HOURS else 0.0
                spendable = limit * (1 - reserve) - self.ledger.used(route.key, dim, p.reset_hour_utc)
                score = max(spendable, 0) / limit / hours
            worst = score if worst is None else min(worst, score)
            if worst == 0.0:
                return 0.0
        return worst

    @staticmethod
    def _window(m: Model) -> int:
        """Largest single request (input + output tokens): the context, or the tpm limit when lower."""
        tpm = m.limits.get("tpm")
        return m.context if tpm is None else min(m.context, tpm)

    def _room(self, route: Route) -> int:
        """Largest single request the ledger accepts right now (local limits, no reserve: same rule as reserve)."""
        m, p = route.model, route.provider
        room = m.context
        for dim in ("rpm", "rpd", "tpm", "tpd"):
            limit = m.limits.get(dim)
            if limit is None:
                continue
            left = limit - self.ledger.used(route.key, dim, p.reset_hour_utc)
            if dim in ("rpm", "rpd") and left < 1:
                return 0
            if dim in ("tpm", "tpd"):
                room = min(room, left)
        return max(room, 0)

    def _fits(self, m: Model, need: Need, room: int | None = None) -> bool:
        room = self._window(m) if room is None else room
        return need.est_input + need.est_output <= room and (m.json_mode or not need.json_mode)

    def max_input_tokens(self, need_output: int, json_mode: bool = False,
                         exclude_families: frozenset = frozenset()) -> int:
        """Largest est_input some current candidate accepts with ``need_output``; 0 if none."""
        routes = [r for r in self.candidates(Need(0, need_output, json_mode)) if r.model.family not in exclude_families]
        return max((self._room(r) - need_output for r in routes), default=0)

    def has_other_family(self, need: Need, family: str) -> bool:
        """A usable, budgetable model of another family is configured, ignoring blocks and remaining budget."""
        return any(m.family != family and self._fits(m, need) and any(v > 0 for v in m.limits.values())
                   for p in self.providers.values() if self._usable(p) for m in p.models)

    def candidates(self, need: Need) -> list:
        # route_issue: usable, not blocked, budget neither None (no limit) nor 0.0 (exhausted)
        return [r for p in self.providers.values() for m in p.models
                if self._fits(m, need, self._room(r := Route(p, m))) and self.route_issue(r) is None]

    # -- ordering ----------------------------------------------------------
    def pressure(self, route: Route) -> float:
        """0 when exhausted or unbudgetable; else unused daily budget per hour left (minute-only routes: remaining fraction)."""
        # Routes with both daily and minute limits are ordered by the daily dimension only;
        # minute dims gate eligibility (candidates) but never the ranking.
        base = self._budget(route, DAILY)
        if base is None:
            base = self._budget(route, MINUTE)
            base = None if base is None else base / MINUTE_ONLY_HOURS
        return base or 0.0

    def _quality(self, route: Route) -> float:
        s = self.perf.get(route.key, {})
        # Failures in a row, not the lifetime count: a repaired route must get its chance back.
        reliability = 1 / (1 + self.ledger.fails(route.key))
        precision = (s.get("accepted", 0) + 1) / (s.get("accepted", 0) + s.get("rejected", 0) + 2)
        return reliability * precision

    def _rank(self, routes: list) -> list:
        return sorted(routes, key=lambda r: (-(self.pressure(r) * self._quality(r)), r.key))

    def pick(self, need: Need, exclude_families: frozenset = frozenset()):
        ranked = self._rank([r for r in self.candidates(need) if r.model.family not in exclude_families])
        return ranked[0] if ranked else None

    def pick_panel(self, need: Need, n: int) -> list:
        panel, used = [], set()
        if n <= 0:
            return panel
        for r in self._rank(self.candidates(need)):
            if r.model.family not in used:
                panel.append(r)
                used.add(r.model.family)
            if len(panel) == n:
                break
        return panel

    def record(self, route: Route, ok: bool | None, accepted: bool | None = None) -> None:
        """ok=None leaves reliability untouched (feedback-only record)."""
        s = self.perf.setdefault(route.key, {"ok": 0, "fail": 0, "accepted": 0, "rejected": 0})
        if ok is not None:
            s["ok" if ok else "fail"] += 1
        if ok:
            self.ledger.succeeded(route.key)
        if accepted is True:
            s["accepted"] += 1
        elif accepted is False:
            s["rejected"] += 1
