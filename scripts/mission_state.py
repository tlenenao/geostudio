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
