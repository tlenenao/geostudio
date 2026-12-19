#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Durable, idempotent mission checkpoints backed by SQLite."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any


class MissionStore:
    """Persist mission snapshots, leases and an append-only event journal."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS missions (
                    mission_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS mission_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mission_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS mission_leases (
                    mission_id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    expires_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mission_budget_state (
                    mission_id TEXT PRIMARY KEY,
                    max_calls INTEGER NOT NULL,
                    max_prompt_tokens INTEGER NOT NULL,
                    max_completion_tokens INTEGER NOT NULL,
                    max_total_tokens INTEGER NOT NULL,
                    baseline_calls INTEGER NOT NULL,
                    baseline_prompt_tokens INTEGER NOT NULL,
                    baseline_completion_tokens INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mission_budget_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    reserved_calls INTEGER NOT NULL,
                    reserved_prompt_tokens INTEGER NOT NULL,
                    reserved_completion_tokens INTEGER NOT NULL,
                    actual_calls INTEGER NOT NULL DEFAULT 0,
                    actual_prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    actual_completion_tokens INTEGER NOT NULL DEFAULT 0,
                    state TEXT NOT NULL CHECK(state IN ('reserved','settled','released','ambiguous')),
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def load(self, mission_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT state_json FROM missions WHERE mission_id=?", (mission_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def checkpoint(self, mission_id: str, state: dict[str, Any], *, event: str,
                   idempotency_key: str) -> None:
        if not mission_id or not event or not idempotency_key:
            raise ValueError("mission_id, event and idempotency_key are required")
        encoded = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        payload = json.dumps(
            {"status": state.get("status"), "completed_roles": state.get("completed_roles", [])},
            sort_keys=True,
        )
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT INTO missions(mission_id,state_json) VALUES(?,?) "
                    "ON CONFLICT(mission_id) DO UPDATE SET state_json=excluded.state_json, "
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                    (mission_id, encoded),
                )
                db.execute(
                    "INSERT OR IGNORE INTO mission_events(mission_id,event,idempotency_key,payload_json) "
                    "VALUES(?,?,?,?)",
                    (mission_id, event, idempotency_key, payload),
                )
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def reserve_budget(self, mission_id: str, reservation_id: str, task_id: str, *,
                       limits: dict[str, int], baseline_usage: dict[str, int]) -> bool:
        """Atomically reserve a disjoint mission budget slice.

        Returns False when the idempotency key already exists; callers must not
        dispatch that task again. Settled and ambiguous reservations remain
        charged, while released reservations restore their capacity.
        """
        fields = ("max_calls", "max_prompt_tokens", "max_completion_tokens", "max_total_tokens")
        values = {key: int(limits[key]) for key in fields}
        calls = int(baseline_usage.get("calls", 0))
        prompt = int(baseline_usage.get("prompt_tokens", 0))
        completion = int(baseline_usage.get("completion_tokens", 0))
        reserved_calls = int(limits.get("reserve_calls", 0))
        reserved_prompt = int(limits.get("reserve_prompt_tokens", 0))
        reserved_completion = int(limits.get("reserve_completion_tokens", 0))
        if (not mission_id or not reservation_id or not task_id
                or min(*values.values(), calls, prompt, completion,
                       reserved_calls, reserved_prompt, reserved_completion) < 0):
            raise ValueError("mission budget reservation values must be non-negative")
        now = time.time()
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute(
                    "SELECT mission_id,task_id FROM mission_budget_reservations WHERE reservation_id=?",
                    (reservation_id,),
                ).fetchone()
                if existing:
                    if existing != (mission_id, task_id):
                        raise RuntimeError("budget reservation idempotency key collision")
                    db.commit()
                    return False
                state = db.execute(
                    "SELECT max_calls,max_prompt_tokens,max_completion_tokens,max_total_tokens,"
                    "baseline_calls,baseline_prompt_tokens,baseline_completion_tokens "
                    "FROM mission_budget_state WHERE mission_id=?", (mission_id,)
                ).fetchone()
                if state is None:
                    db.execute(
                        "INSERT INTO mission_budget_state VALUES(?,?,?,?,?,?,?,?)",
                        (mission_id, values["max_calls"], values["max_prompt_tokens"],
                         values["max_completion_tokens"], values["max_total_tokens"],
                         calls, prompt, completion),
                    )
                    state = (values["max_calls"], values["max_prompt_tokens"],
                             values["max_completion_tokens"], values["max_total_tokens"],
                             calls, prompt, completion)
                else:
                    # A resumed run may discover a smaller live envelope. Never
                    # enlarge a previously established mission budget.
                    effective = tuple(min(int(state[i]), values[field])
                                      for i, field in enumerate(fields))
                    db.execute(
                        "UPDATE mission_budget_state SET max_calls=?,max_prompt_tokens=?,"
                        "max_completion_tokens=?,max_total_tokens=? WHERE mission_id=?",
                        (*effective, mission_id),
                    )
                    state = (*effective, *state[4:])
                used = db.execute(
                    "SELECT COALESCE(SUM(CASE WHEN state='reserved' THEN reserved_calls "
                    "WHEN state IN ('settled','ambiguous') THEN actual_calls ELSE 0 END),0),"
                    "COALESCE(SUM(CASE WHEN state='reserved' THEN reserved_prompt_tokens "
                    "WHEN state IN ('settled','ambiguous') THEN actual_prompt_tokens ELSE 0 END),0),"
                    "COALESCE(SUM(CASE WHEN state='reserved' THEN reserved_completion_tokens "
                    "WHEN state IN ('settled','ambiguous') THEN actual_completion_tokens ELSE 0 END),0) "
                    "FROM mission_budget_reservations WHERE mission_id=?", (mission_id,)
                ).fetchone()
                total_calls = int(state[4]) + int(used[0]) + reserved_calls
                total_prompt = int(state[5]) + int(used[1]) + reserved_prompt
                total_completion = int(state[6]) + int(used[2]) + reserved_completion
                if (total_calls > int(state[0]) or total_prompt > int(state[1])
                        or total_completion > int(state[2])
                        or total_prompt + total_completion > int(state[3])):
                    raise RuntimeError("mission budget reservation would exceed the global envelope")
                db.execute(
                    "INSERT INTO mission_budget_reservations("
                    "reservation_id,mission_id,task_id,reserved_calls,reserved_prompt_tokens,"
                    "reserved_completion_tokens,state,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,'reserved',?,?)",
                    (reservation_id, mission_id, task_id, reserved_calls,
                     reserved_prompt, reserved_completion, now, now),
                )
                db.commit()
                return True
            except BaseException:
                db.rollback()
                raise

    def settle_budget(self, reservation_id: str, *, calls: int, prompt_tokens: int,
                      completion_tokens: int, ambiguous: bool = False) -> bool:
        """Settle a reservation exactly once; ambiguous work stays conservatively charged."""
        actual = (int(calls), int(prompt_tokens), int(completion_tokens))
        if min(actual) < 0:
            raise ValueError("actual budget usage must be non-negative")
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT state,reserved_calls,reserved_prompt_tokens,reserved_completion_tokens "
                    "FROM mission_budget_reservations WHERE reservation_id=?", (reservation_id,)
                ).fetchone()
                if row is None:
                    raise KeyError(reservation_id)
                if row[0] != "reserved":
                    db.commit()
                    return False
                if ambiguous:
                    actual = (int(row[1]), int(row[2]), int(row[3]))
                db.execute(
                    "UPDATE mission_budget_reservations SET state=?,actual_calls=?,"
                    "actual_prompt_tokens=?,actual_completion_tokens=?,updated_at=? "
                    "WHERE reservation_id=? AND state='reserved'",
                    ("ambiguous" if ambiguous else "settled", *actual, time.time(), reservation_id),
                )
                db.commit()
                return True
            except BaseException:
                db.rollback()
                raise

    def release_budget(self, reservation_id: str) -> bool:
        """Release only a reservation known not to have been consumed."""
        with closing(self._connect()) as db:
            cursor = db.execute(
                "UPDATE mission_budget_reservations SET state='released',updated_at=? "
                "WHERE reservation_id=? AND state='reserved'",
                (time.time(), reservation_id),
            )
            db.commit()
            return cursor.rowcount == 1

    def recover_abandoned_budget_reservations(self, mission_id: str) -> int:
        """Charge in-flight reservations fully after a process interruption."""
        with closing(self._connect()) as db:
            cursor = db.execute(
                "UPDATE mission_budget_reservations SET state='ambiguous',"
                "actual_calls=reserved_calls,actual_prompt_tokens=reserved_prompt_tokens,"
                "actual_completion_tokens=reserved_completion_tokens,updated_at=? "
                "WHERE mission_id=? AND state='reserved'",
                (time.time(), mission_id),
            )
            db.commit()
            return cursor.rowcount

    def acquire_lease(self, mission_id: str, owner: str, ttl_seconds: int = 3600) -> None:
        """Atomically acquire an exclusive mission lease; expired leases are reclaimable."""
        if not mission_id or not owner or ttl_seconds < 1:
            raise ValueError("mission_id, owner and positive ttl_seconds are required")
        now = time.time()
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT owner, expires_at FROM mission_leases WHERE mission_id=?",
                    (mission_id,),
                ).fetchone()
                if row and row[1] > now and row[0] != owner:
                    raise RuntimeError(f"mission {mission_id!r} is already leased by another worker")
                db.execute(
                    "INSERT INTO mission_leases(mission_id,owner,expires_at) VALUES(?,?,?) "
                    "ON CONFLICT(mission_id) DO UPDATE SET owner=excluded.owner, expires_at=excluded.expires_at",
                    (mission_id, owner, now + ttl_seconds),
                )
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def renew_lease(self, mission_id: str, owner: str, ttl_seconds: int = 3600) -> None:
        if not mission_id or not owner or ttl_seconds < 1:
            raise ValueError("mission_id, owner and positive ttl_seconds are required")
        with closing(self._connect()) as db:
            cursor = db.execute(
                "UPDATE mission_leases SET expires_at=? WHERE mission_id=? AND owner=? AND expires_at>?",
                (time.time() + ttl_seconds, mission_id, owner, time.time()),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"mission lease lost for {mission_id!r}")
            db.commit()

    def release_lease(self, mission_id: str, owner: str) -> None:
        with closing(self._connect()) as db:
            db.execute("DELETE FROM mission_leases WHERE mission_id=? AND owner=?", (mission_id, owner))
            db.commit()

    def export_to(self, destination: Path) -> None:
        """Create a consistent, standalone SQLite snapshot suitable for CI artifacts."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        temporary.unlink(missing_ok=True)
        with closing(self._connect()) as source, closing(sqlite3.connect(temporary)) as target:
            source.backup(target)
            target.execute("PRAGMA integrity_check")
        os.replace(temporary, destination)

    @classmethod
    def import_from(cls, source_path: Path, destination_path: Path) -> "MissionStore":
        """Validate and atomically import a previously exported mission database."""
        source_path, destination_path = Path(source_path), Path(destination_path)
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination_path.with_name(destination_path.name + ".importing")
        temporary.unlink(missing_ok=True)
        with closing(sqlite3.connect(f"file:{source_path.resolve()}?mode=ro", uri=True)) as source:
            check = source.execute("PRAGMA integrity_check").fetchone()
            tables = {row[0] for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            if not check or check[0] != "ok" or not {"missions", "mission_events"}.issubset(tables):
                raise ValueError("checkpoint database failed integrity/schema validation")
            with closing(sqlite3.connect(temporary)) as target:
                source.backup(target)
        os.replace(temporary, destination_path)
        return cls(destination_path)

    def events(self, mission_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT event,idempotency_key,payload_json,created_at FROM mission_events "
                "WHERE mission_id=? ORDER BY event_id",
                (mission_id,),
            ).fetchall()
        return [
            {"event": row[0], "idempotency_key": row[1],
             "payload": json.loads(row[2]), "created_at": row[3]}
            for row in rows
        ]
