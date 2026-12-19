#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Transactional, persistent quota reservations shared by concurrent missions."""
from __future__ import annotations

import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from typing import Mapping


class QuotaExceeded(RuntimeError):
    pass


class QuotaStore:
    """Track only explicitly configured limits; unknown dimensions are not guessed."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS quota_limits (
                    scope TEXT NOT NULL, dimension TEXT NOT NULL,
                    window_seconds INTEGER NOT NULL, limit_value INTEGER NOT NULL,
                    source TEXT NOT NULL, confidence TEXT NOT NULL,
                    PRIMARY KEY(scope, dimension)
                );
                CREATE TABLE IF NOT EXISTS quota_usage (
                    scope TEXT NOT NULL, dimension TEXT NOT NULL, window_start INTEGER NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(scope, dimension, window_start)
                );
                CREATE TABLE IF NOT EXISTS quota_reservations (
                    reservation_id TEXT NOT NULL, scope TEXT NOT NULL, dimension TEXT NOT NULL,
                    window_start INTEGER NOT NULL, amount INTEGER NOT NULL, expires_at REAL NOT NULL,
                    PRIMARY KEY(reservation_id, scope, dimension)
                );
                        CREATE TABLE IF NOT EXISTS quota_observations (
                scope TEXT NOT NULL, dimension TEXT NOT NULL,
                remaining INTEGER NOT NULL, limit_value INTEGER NOT NULL,
                observed_at REAL NOT NULL, reset_at REAL NOT NULL,
                source TEXT NOT NULL,
                PRIMARY KEY(scope, dimension)
            );
            CREATE TABLE IF NOT EXISTS model_health (
                provider_id TEXT NOT NULL, model_id TEXT NOT NULL,
                reason TEXT NOT NULL, updated_at REAL NOT NULL,
                blocked_until REAL NOT NULL,
                PRIMARY KEY(provider_id, model_id)
            );
            CREATE TABLE IF NOT EXISTS route_health (
                provider_id TEXT NOT NULL, model_id TEXT NOT NULL,
                endpoint TEXT NOT NULL, role TEXT NOT NULL,
                reason TEXT NOT NULL, updated_at REAL NOT NULL,
                blocked_until REAL NOT NULL,
                PRIMARY KEY(provider_id, model_id, endpoint, role)
            );
""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def set_limit(self, scope: str, dimension: str, limit_value: int,
                  window_seconds: int, *, source: str, confidence: str) -> None:
        if not scope or not dimension or limit_value < 1 or window_seconds < 1:
            raise ValueError("scope, dimension and positive limit/window are required")
        if not source.startswith("https://") and source not in {"response_header", "observed", "local_policy"}:
            raise ValueError("quota source must be an HTTPS URL or a known policy marker")
        if confidence not in {"documented", "header", "observed", "local_guardrail"}:
            raise ValueError("invalid quota confidence")
        if (source == "local_policy") != (confidence == "local_guardrail"):
            raise ValueError("local guardrails must be explicitly distinguished from provider limits")
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO quota_limits VALUES(?,?,?,?,?,?)
                ON CONFLICT(scope,dimension) DO UPDATE SET
                window_seconds=excluded.window_seconds, limit_value=excluded.limit_value,
                source=excluded.source, confidence=excluded.confidence""",
                (scope, dimension, window_seconds, limit_value, source, confidence))
            db.commit()

    def limits(self, scope: str) -> dict[str, dict]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT dimension,window_seconds,limit_value,source,confidence FROM quota_limits WHERE scope=?",
                              (scope,)).fetchall()
        return {r[0]: {"window_seconds": r[1], "limit": r[2], "source": r[3], "confidence": r[4]} for r in rows}

    def observe_remaining(self, scope: str, dimension: str, remaining: int,
                          limit_value: int, reset_at: float, *,
                          source: str = "response_header", now: float | None = None) -> None:
        """Persist a provider-reported quota snapshot without confusing it with local limits."""
        current = time.time() if now is None else now
        if (not scope or not dimension or not isinstance(remaining, int)
                or isinstance(remaining, bool) or remaining < 0
                or not isinstance(limit_value, int) or isinstance(limit_value, bool)
                or limit_value < 1 or reset_at <= current
                or source not in {"response_header", "account_api"}):
            raise ValueError("invalid observed quota snapshot")
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO quota_observations
                (scope,dimension,remaining,limit_value,observed_at,reset_at,source)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(scope,dimension) DO UPDATE SET
                remaining=excluded.remaining,limit_value=excluded.limit_value,
                observed_at=excluded.observed_at,reset_at=excluded.reset_at,source=excluded.source
                WHERE excluded.observed_at >= quota_observations.observed_at""",
                (scope, dimension, remaining, limit_value, current, reset_at, source))
            db.commit()

    def block_model(self, provider_id: str, model_id: str, reason: str,
                    ttl_seconds: int, *, now: float | None = None) -> None:
        current = time.time() if now is None else now
        if not provider_id or not model_id or not reason or ttl_seconds < 1:
            raise ValueError("provider, model, reason and positive TTL are required")
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO model_health VALUES(?,?,?,?,?)
                ON CONFLICT(provider_id,model_id) DO UPDATE SET
                reason=excluded.reason,updated_at=excluded.updated_at,
                blocked_until=MAX(model_health.blocked_until,excluded.blocked_until)""",
                (provider_id, model_id, reason, current, current + ttl_seconds))
            db.commit()

    def model_blocked(self, provider_id: str, model_id: str, *,
                      now: float | None = None) -> bool:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
            row = db.execute("""SELECT blocked_until FROM model_health
                WHERE provider_id=? AND model_id=?""", (provider_id, model_id)).fetchone()
        return bool(row and row[0] > current)

    def clear_model_block(self, provider_id: str, model_id: str) -> None:
        with closing(self._connect()) as db:
            db.execute("DELETE FROM model_health WHERE provider_id=? AND model_id=?",
                       (provider_id, model_id))
            db.commit()

    def block_route(self, provider_id: str, model_id: str, endpoint: str,
                    role: str, reason: str, ttl_seconds: int, *,
                    now: float | None = None) -> None:
        current = time.time() if now is None else now
        if not all((provider_id, model_id, endpoint, role, reason)) or ttl_seconds < 1:
            raise ValueError("provider, model, endpoint, role, reason and positive TTL are required")
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO route_health VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(provider_id,model_id,endpoint,role) DO UPDATE SET
                reason=excluded.reason,updated_at=excluded.updated_at,
                blocked_until=MAX(route_health.blocked_until,excluded.blocked_until)""",
                (provider_id, model_id, endpoint, role, reason, current, current + ttl_seconds))
            db.commit()

    def route_blocked(self, provider_id: str, model_id: str, endpoint: str,
                      role: str, *, now: float | None = None) -> bool:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
            row = db.execute("""SELECT blocked_until FROM route_health
                WHERE provider_id=? AND model_id=? AND endpoint=? AND role=?""",
                (provider_id, model_id, endpoint, role)).fetchone()
        return bool(row and row[0] > current)

    def clear_route_block(self, provider_id: str, model_id: str, endpoint: str,
                          role: str) -> None:
        with closing(self._connect()) as db:
            db.execute("""DELETE FROM route_health
                WHERE provider_id=? AND model_id=? AND endpoint=? AND role=?""",
                (provider_id, model_id, endpoint, role))
            db.commit()

    def reserve(self, scope: str, amounts: Mapping[str, int], *, ttl_seconds: int = 180,
                reservation_id: str | None = None, now: float | None = None) -> str:
        if not scope or not amounts or ttl_seconds < 1:
            raise ValueError("scope, amounts and positive TTL are required")
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in amounts.values()):
            raise ValueError("reservation amounts must be non-negative integers")
        current = time.time() if now is None else now
        reservation_id = reservation_id or uuid.uuid4().hex
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM quota_reservations WHERE expires_at<=?", (current,))
                for dimension, amount in amounts.items():
                    limit = db.execute("SELECT window_seconds,limit_value FROM quota_limits WHERE scope=? AND dimension=?",
                                       (scope, dimension)).fetchone()
                    if not limit:
                        raise QuotaExceeded(f"unknown quota limit: {scope}/{dimension}")
                    window, maximum = limit
                    start = int(current // window) * window
                    used_row = db.execute("SELECT used FROM quota_usage WHERE scope=? AND dimension=? AND window_start=?",
                                          (scope, dimension, start)).fetchone()
                    used = used_row[0] if used_row else 0
                    reserved = db.execute("""SELECT COALESCE(SUM(amount),0) FROM quota_reservations
                        WHERE scope=? AND dimension=? AND window_start=? AND expires_at>?""",
                        (scope, dimension, start, current)).fetchone()[0]
                    if used + reserved + amount > maximum:
                        raise QuotaExceeded(f"quota exhausted: {scope}/{dimension}")
                    observed = db.execute("""SELECT remaining,observed_at,reset_at
                        FROM quota_observations WHERE scope=? AND dimension=?""",
                        (scope, dimension)).fetchone()
                    if (observed and observed[2] > current
                            and current - observed[1] <= 900
                            and reserved + amount > observed[0]):
                        raise QuotaExceeded(f"provider-observed quota exhausted: {scope}/{dimension}")
                    db.execute("INSERT INTO quota_reservations VALUES(?,?,?,?,?,?)",
                               (reservation_id, scope, dimension, start, amount, current + ttl_seconds))
                db.commit()
                return reservation_id
            except BaseException:
                db.rollback()
                raise

    def settle(self, reservation_id: str, actual: Mapping[str, int], *, now: float | None = None) -> None:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                rows = db.execute("SELECT scope,dimension,window_start,amount FROM quota_reservations WHERE reservation_id=?",
                                  (reservation_id,)).fetchall()
                if not rows:
                    raise KeyError("quota reservation not found or already settled")
                for scope, dimension, start, reserved in rows:
                    value = actual.get(dimension, reserved)
                    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                        raise ValueError("actual quota usage must be non-negative integers")
                    db.execute("""INSERT INTO quota_usage VALUES(?,?,?,?)
                        ON CONFLICT(scope,dimension,window_start) DO UPDATE SET used=used+excluded.used""",
                        (scope, dimension, start, value))
                    # An upstream snapshot is already post-consumption when
                    # captured from a response. Later local settlements must
                    # decrement it until a fresher provider observation arrives.
                    db.execute("""UPDATE quota_observations
                        SET remaining=MAX(0,remaining-?)
                        WHERE scope=? AND dimension=? AND reset_at>?""",
                        (value, scope, dimension, current))
                db.execute("DELETE FROM quota_reservations WHERE reservation_id=?", (reservation_id,))
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def release(self, reservation_id: str) -> None:
        with closing(self._connect()) as db:
            db.execute("DELETE FROM quota_reservations WHERE reservation_id=?", (reservation_id,))
            db.commit()

    def usage(self, scope: str, *, now: float | None = None) -> dict[str, dict]:
        current = time.time() if now is None else now
        result = {}
        with closing(self._connect()) as db:
            limits = db.execute("SELECT dimension,window_seconds,limit_value FROM quota_limits WHERE scope=?",
                                (scope,)).fetchall()
            for dimension, window, maximum in limits:
                start = int(current // window) * window
                used = db.execute("SELECT used FROM quota_usage WHERE scope=? AND dimension=? AND window_start=?",
                                  (scope, dimension, start)).fetchone()
                reserved = db.execute("""SELECT COALESCE(SUM(amount),0) FROM quota_reservations
                    WHERE scope=? AND dimension=? AND window_start=? AND expires_at>?""",
                    (scope, dimension, start, current)).fetchone()[0]
                local_remaining = max(0, maximum-(used[0] if used else 0)-reserved)
                observed = db.execute("""SELECT remaining,limit_value,observed_at,reset_at,source
                    FROM quota_observations WHERE scope=? AND dimension=?""",
                    (scope, dimension)).fetchone()
                observed_remaining = None
                if observed and observed[3] > current and current - observed[2] <= 900:
                    observed_remaining = max(0, observed[0] - reserved)
                    local_remaining = min(local_remaining, observed_remaining)
                result[dimension] = {"limit": maximum, "used": used[0] if used else 0,
                                     "reserved": reserved, "remaining": local_remaining,
                                     "observed_remaining": observed_remaining,
                                     "observed_source": observed[4] if observed_remaining is not None else None,
                                     "window_resets_at": start + window,
                                     "observed_resets_at": observed[3] if observed_remaining is not None else None}
        return result
