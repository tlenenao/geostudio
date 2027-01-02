# SPDX-License-Identifier: Apache-2.0
"""Suivi de run en mémoire (design desktop-etl §4) : implémente le
Protocol RunTracker (app.pipelines.jobs) sans Postgres, pour le sidecar
desktop. Un process, un utilisateur — un verrou global suffit, pas besoin
d'un verrou par item_id (design §1, non-but multi-utilisateur)."""

import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from app.clock import iso_z


class RunRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, list[dict[str, Any]]] = {}

    def create(self, item_id: str) -> str:
        run_id = uuid.uuid4().hex
        record: dict[str, Any] = {
            "id": run_id,
            "status": "queued",
            "startedAt": None,
            "finishedAt": None,
            "error": None,
            "nodeStats": {},
        }
        with self._lock:
            self._records.setdefault(item_id, []).insert(0, record)
        return run_id

    def tracker_for(self, item_id: str, run_id: str) -> "InMemoryRunTracker":
        return InMemoryRunTracker(self, item_id=item_id, run_id=run_id)

    def list(self, item_id: str, *, limit: int, offset: int) -> list[dict[str, Any]]:
        with self._lock:
            records = [
                {**record, "nodeStats": dict(record["nodeStats"])}
                for record in self._records.get(item_id, [])
            ]
        return records[offset : offset + limit]

    def _update(self, item_id: str, run_id: str, **fields: object) -> None:
        with self._lock:
            for record in self._records.get(item_id, []):
                if record["id"] == run_id:
                    record.update(fields)
                    return

    def _update_if_status(self, item_id: str, run_id: str, expected: str, **fields: object) -> bool:
        with self._lock:
            for record in self._records.get(item_id, []):
                if record["id"] == run_id:
                    if record["status"] != expected:
                        return False
                    record.update(fields)
                    return True
        return False


class InMemoryRunTracker:
    def __init__(self, registry: RunRegistry, *, item_id: str, run_id: str) -> None:
        self._registry = registry
        self._item_id = item_id
        self._run_id = run_id

    def mark_running(self) -> bool:
        return self._registry._update_if_status(
            self._item_id,
            self._run_id,
            "queued",
            status="running",
            startedAt=iso_z(datetime.now(UTC)),
        )

    def mark_succeeded(self, node_stats: dict[str, Any]) -> None:
        self._registry._update(
            self._item_id,
            self._run_id,
            status="succeeded",
            finishedAt=iso_z(datetime.now(UTC)),
            nodeStats=node_stats,
        )

    def mark_failed(self, error: str, failed_node_id: str | None = None) -> None:
        self._registry._update(
            self._item_id,
            self._run_id,
            status="failed",
            finishedAt=iso_z(datetime.now(UTC)),
            error=error,
            failedNodeId=failed_node_id,
        )

    # Contrat RunTracker (t03b-009) : le sidecar n'expose pas d'annulation.
    def mark_cancelled(self) -> None:
        self._registry._update(
            self._item_id,
            self._run_id,
            status="cancelled",
            finishedAt=iso_z(datetime.now(UTC)),
        )

    def is_cancel_requested(self) -> bool:
        return False
