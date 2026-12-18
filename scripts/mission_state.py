#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Durable, idempotent mission checkpoints backed by SQLite."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


class MissionStore:
    """Persist mission snapshots and an append-only event journal transactionally."""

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
