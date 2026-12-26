# SPDX-License-Identifier: Apache-2.0
"""Quota ledger. One writer per run (workflow concurrency), so plain JSON state is enough.

Idea (reserve -> settle -> release) taken from archive/agent-runtime-reliability-p0-p1
scripts/quota_scheduler.py, rewritten without SQLite.

Contracts:
- amounts, limits and observed values are non-negative ints (bool refused), else ValueError.
- settle() of an unknown or already-settled token raises ValueError (never double-counts);
  release() of an unknown token is a no-op.
- Callers must call settle() THEN observe(): settle decrements fresh provider observations
  by the settled amount, observe() overrides that estimate with the provider's value.
- settle() may count dimensions that were not reserved (e.g. real token usage).
  Reserved dimensions are charged to the window in which they were reserved.
"""
from __future__ import annotations

import copy
import threading
import time
import uuid

OBSERVATION_MAX_AGE = 900
BREAKER_FAILS = 3


class QuotaExceeded(RuntimeError):
    pass


def _count(value, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{what} must be a non-negative int, got {value!r}")
    return value


class Ledger:
    def __init__(self, state: dict | None = None, clock=time.time):
        s = state or {}
        self._clock = clock
        self._usage = {k: {d: dict(v) for d, v in dims.items()} for k, dims in s.get("usage", {}).items()}
        self._obs = {k: {d: dict(v) for d, v in dims.items()} for k, dims in s.get("obs", {}).items()}
        self._blocks = {k: dict(v) for k, v in s.get("blocks", {}).items()}
        self._res: dict[str, dict] = {}
        self._lock = threading.Lock()

    @staticmethod
    def window(dim: str, reset_hour_utc: int, now: float) -> tuple:
        if dim in ("rpm", "tpm"):
            start = int(now // 60) * 60
            return start, start + 60
        shifted = now - reset_hour_utc * 3600
        start = int(shifted // 86400) * 86400 + reset_hour_utc * 3600
        return start, start + 86400

    def _used_locked(self, key: str, dim: str, reset_hour_utc: int, now: float) -> int:
        start, _ = self.window(dim, reset_hour_utc, now)
        row = self._usage.get(key, {}).get(dim)
        return row["used"] if row and row["start"] == start else 0

    @staticmethod
    def _fresh(obs: dict, now: float) -> bool:
        return obs["reset_at"] > now and now - obs["at"] <= OBSERVATION_MAX_AGE

    def used(self, key: str, dim: str, reset_hour_utc: int = 0) -> int:
        with self._lock:
            return self._used_locked(key, dim, reset_hour_utc, self._clock())

    def reserve(self, key: str, amounts: dict, limits: dict, reset_hour_utc: int = 0) -> str:
        for d, a in amounts.items():
            _count(a, f"amount[{d}]")
        for d, v in limits.items():
            _count(v, f"limit[{d}]")
        if isinstance(reset_hour_utc, bool) or not isinstance(reset_hour_utc, int) or not 0 <= reset_hour_utc <= 23:
            raise ValueError(f"reset_hour_utc must be an int in [0, 23], got {reset_hour_utc!r}")
        now = self._clock()
        with self._lock:
            for dim, amount in amounts.items():
                start, _ = self.window(dim, reset_hour_utc, now)
                pending = sum(r["amounts"].get(dim, 0) for r in self._res.values()
                              if r["key"] == key and r["starts"].get(dim) == start)
                if dim in limits:
                    used = self._used_locked(key, dim, reset_hour_utc, now)
                    if used + pending + amount > limits[dim]:
                        raise QuotaExceeded(f"{key}/{dim}: local limit {limits[dim]} reached")
                obs = self._obs.get(key, {}).get(dim)
                if (obs and self._fresh(obs, now) and pending + amount > obs["remaining"]):
                    raise QuotaExceeded(f"{key}/{dim}: provider reports {obs['remaining']} remaining")
            token = uuid.uuid4().hex
            self._res[token] = {"key": key, "amounts": dict(amounts), "reset": reset_hour_utc,
                                "starts": {d: self.window(d, reset_hour_utc, now)[0] for d in amounts}}
            return token

    def settle(self, token: str, actual: dict) -> None:
        for d, a in actual.items():
            _count(a, f"actual[{d}]")
        now = self._clock()
        with self._lock:
            res = self._res.pop(token, None)
            if res is None:
                raise ValueError(f"unknown or already settled token {token!r}")
            for dim, amount in actual.items():
                start = res["starts"].get(dim)
                if start is None:
                    start, _ = self.window(dim, res["reset"], now)
                row = self._usage.setdefault(res["key"], {}).get(dim)
                if row and row["start"] > start:
                    pass  # late settle from an expired window: do not wipe newer usage
                else:
                    if not row or row["start"] < start:
                        row = {"start": start, "used": 0}
                        self._usage[res["key"]][dim] = row
                    row["used"] += amount
                obs = self._obs.get(res["key"], {}).get(dim)
                if obs and self._fresh(obs, now):
                    obs["remaining"] = max(0, obs["remaining"] - amount)

    def pending_count(self) -> int:
        """Number of in-flight reservations (read-only, for callers and tests)."""
        with self._lock:
            return len(self._res)

    def release(self, token: str) -> None:
        with self._lock:
            self._res.pop(token, None)

    def observe(self, key: str, dim: str, remaining: int, reset_at: float) -> None:
        _count(remaining, "remaining")
        if isinstance(reset_at, bool) or not isinstance(reset_at, (int, float)):
            raise ValueError(f"reset_at must be a number, got {reset_at!r}")
        with self._lock:
            self._obs.setdefault(key, {})[dim] = {"remaining": remaining, "reset_at": float(reset_at), "at": self._clock()}

    def block(self, key: str, until: float, reason: str, failed: bool = False) -> None:
        """``failed``: the route itself is at fault. From BREAKER_FAILS in a row, one try per day."""
        with self._lock:
            fails = self._blocks.get(key, {}).get("fails", 0) + failed
            if failed and fails >= BREAKER_FAILS:
                until = max(until, self._clock() + 86400)
            self._blocks[key] = {"until": float(until), "reason": reason, "fails": fails}

    def fails(self, key: str) -> int:
        """Failures in a row (unusable answers included); 0 after a success."""
        with self._lock:
            return self._blocks.get(key, {}).get("fails", 0)

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._blocks.pop(key, None)

    def blocked(self, key: str) -> str | None:
        with self._lock:
            b = self._blocks.get(key)
            return b["reason"] if b and b["until"] > self._clock() else None

    def to_state(self) -> dict:
        with self._lock:
            return copy.deepcopy({"usage": self._usage, "obs": self._obs, "blocks": self._blocks})
