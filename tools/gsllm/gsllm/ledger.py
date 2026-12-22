# SPDX-License-Identifier: Apache-2.0
"""Quota ledger. One writer per run (workflow concurrency), so plain JSON state is enough.

Idea (reserve -> settle -> release) taken from archive/agent-runtime-reliability-p0-p1
scripts/quota_scheduler.py, rewritten without SQLite.

Contracts:
- amounts, limits and observed values are non-negative ints (bool refused), else ValueError.
- settle() of an unknown or already-settled token raises ValueError (never double-counts);
  release() of an unknown token is a no-op.
- settle() may count dimensions that were not reserved (e.g. real token usage).
  Reserved dimensions are charged to the window in which they were reserved.
"""
from __future__ import annotations

import copy
import threading
import time
import uuid

OBSERVATION_MAX_AGE = 900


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

    def used(self, key: str, dim: str, reset_hour_utc: int = 0) -> int:
        with self._lock:
            return self._used_locked(key, dim, reset_hour_utc, self._clock())

    def reserve(self, key: str, amounts: dict, limits: dict, reset_hour_utc: int = 0) -> str:
        for d, a in amounts.items():
            _count(a, f"amount[{d}]")
        for d, v in limits.items():
            _count(v, f"limit[{d}]")
        now = self._clock()
        with self._lock:
            for dim, amount in amounts.items():
                if dim not in limits:
                    continue
                start, _ = self.window(dim, reset_hour_utc, now)
                pending = sum(r["amounts"].get(dim, 0) for r in self._res.values()
                              if r["key"] == key and r["starts"].get(dim) == start)
                used = self._used_locked(key, dim, reset_hour_utc, now)
                if used + pending + amount > limits[dim]:
                    raise QuotaExceeded(f"{key}/{dim}: local limit {limits[dim]} reached")
                obs = self._obs.get(key, {}).get(dim)
                if (obs and obs["reset_at"] > now and now - obs["at"] <= OBSERVATION_MAX_AGE
                        and pending + amount > obs["remaining"]):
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
                if not row or row["start"] != start:
                    row = {"start": start, "used": 0}
                    self._usage[res["key"]][dim] = row
                row["used"] += amount

    def release(self, token: str) -> None:
        with self._lock:
            self._res.pop(token, None)

    def observe(self, key: str, dim: str, remaining: int, reset_at: float) -> None:
        _count(remaining, "remaining")
        if isinstance(reset_at, bool) or not isinstance(reset_at, (int, float)):
            raise ValueError(f"reset_at must be a number, got {reset_at!r}")
        with self._lock:
            self._obs.setdefault(key, {})[dim] = {"remaining": remaining, "reset_at": float(reset_at), "at": self._clock()}

    def block(self, key: str, until: float, reason: str) -> None:
        with self._lock:
            self._blocks[key] = {"until": float(until), "reason": reason}

    def blocked(self, key: str) -> str | None:
        with self._lock:
            b = self._blocks.get(key)
            return b["reason"] if b and b["until"] > self._clock() else None

    def to_state(self) -> dict:
        with self._lock:
            return copy.deepcopy({"usage": self._usage, "obs": self._obs, "blocks": self._blocks})
