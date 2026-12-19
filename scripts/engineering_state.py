#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic repository inventory and resumable engineering task ledger."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
STATUSES = {"queued", "running", "completed", "failed", "blocked"}
TRANSITIONS = {
    "queued": {"running"},
    "running": {"completed", "failed", "blocked"},
    "failed": {"queued"},
    "blocked": {"queued"},
    "completed": set(),
}
SOURCE_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".sql", ".sh", ".yml", ".yaml",
    ".toml", ".json", ".css", ".scss", ".html",
}
EXCLUDED_PARTS = {
    ".git", ".venv", "venv", "node_modules", "dist", "build",
    "__pycache__", "coverage", ".next", ".turbo",
}
EXCLUDED_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_path(raw: str) -> bool:
    path = Path(raw)
    return (
        not path.is_absolute()
        and ".." not in path.parts
        and not any(part in EXCLUDED_PARTS for part in path.parts)
        and path.name not in EXCLUDED_NAMES
        and not path.name.startswith(".env.")
    )


def _manifest_info(path: str, root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"path": path, "format": Path(path).name, "declared_dependencies": None}
    file_path = root / path
    try:
        if path.endswith("pyproject.toml"):
            data = tomllib.loads(file_path.read_text(encoding="utf-8"))
            deps = data.get("project", {}).get("dependencies", [])
            result["declared_dependencies"] = len(deps) if isinstance(deps, list) else None
        elif Path(path).name == "package.json":
            data = json.loads(file_path.read_text(encoding="utf-8"))
            deps = data.get("dependencies", {})
            dev = data.get("devDependencies", {})
            result["declared_dependencies"] = (
                len(deps) + len(dev) if isinstance(deps, dict) and isinstance(dev, dict) else None
            )
        elif Path(path).name == "Cargo.toml":
            data = tomllib.loads(file_path.read_text(encoding="utf-8"))
            deps = data.get("dependencies", {})
            result["declared_dependencies"] = len(deps) if isinstance(deps, dict) else None
    except (OSError, UnicodeError, json.JSONDecodeError, tomllib.TOMLDecodeError):
        result["parse_error"] = "manifest unreadable or invalid"
    return result


def build_inventory(tracked_paths: Any, root: Path = Path("."), commit: str | None = None) -> dict[str, Any]:
    """Build a stable inventory from a supplied Git-tracked path list."""
    files: dict[str, list[str]] = {
        "source": [], "tests": [], "workflows": [], "documentation": [], "manifests": []
    }
    manifest_paths: list[str] = []
    for raw in sorted({str(p).replace("\\", "/") for p in tracked_paths}):
        if not _safe_path(raw):
            continue
        path = Path(raw)
        name = path.name.lower()
        if name in {"pyproject.toml", "package.json", "cargo.toml", "go.mod", "requirements.txt", "pnpm-lock.yaml", "package-lock.json"}:
            files["manifests"].append(raw)
            manifest_paths.append(raw)
        if raw.startswith(".github/workflows/") and path.suffix.lower() in {".yml", ".yaml"}:
            files["workflows"].append(raw)
        elif raw.startswith(("docs/", "documentation/")) and path.suffix.lower() in {".md", ".mdx", ".rst", ".adoc"}:
            files["documentation"].append(raw)
        elif (
            "test" in {part.lower() for part in path.parts}
            or path.name.lower().startswith(("test_", "test.",))
            or path.name.lower().endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".spec.js", ".spec.jsx"))
        ):
            files["tests"].append(raw)
        elif name not in {"pyproject.toml", "package.json", "cargo.toml", "go.mod", "requirements.txt", "pnpm-lock.yaml", "package-lock.json"} and path.suffix.lower() in SOURCE_SUFFIXES and name not in EXCLUDED_NAMES:
            files["source"].append(raw)

    manifests = [_manifest_info(path, root) for path in manifest_paths]
    return {
        "schema_version": SCHEMA_VERSION,
        "commit": commit,
        "counts": {key: len(value) for key, value in files.items()},
        "files": files,
        "manifests": manifests,
        "limitations": [
            "Inventory reflects Git-tracked paths only.",
            "Path classification is heuristic and does not measure test coverage or code quality.",
            "Dependency counts include only supported manifest formats and declared direct dependencies.",
        ],
    }


def git_tracked_paths(root: Path = Path(".")) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True
    )
    return [path for path in result.stdout.split("\0") if path]


def repository_commit(root: Path = Path(".")) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def empty_ledger(now: str | None = None) -> dict[str, Any]:
    stamp = now or _utc_now()
    return {"schema_version": SCHEMA_VERSION, "updated_at": stamp, "tasks": {}}


def validate_ledger(state: Any) -> None:
    if not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported or invalid ledger schema")
    tasks = state.get("tasks")
    if not isinstance(tasks, dict):
        raise ValueError("ledger tasks must be an object")
    for task_id, task in tasks.items():
        if not isinstance(task_id, str) or not task_id.strip() or not isinstance(task, dict):
            raise ValueError("invalid task entry")
        if task.get("id") != task_id or not isinstance(task.get("title"), str) or not task["title"].strip():
            raise ValueError(f"invalid identity for task {task_id}")
        if task.get("status") not in STATUSES:
            raise ValueError(f"invalid status for task {task_id}")
        for field in ("created_at", "updated_at"):
            if not isinstance(task.get(field), str) or not task[field]:
                raise ValueError(f"missing {field} for task {task_id}")
        if not isinstance(task.get("evidence", {}), dict) or not isinstance(task.get("metadata", {}), dict):
            raise ValueError(f"invalid evidence or metadata for task {task_id}")


def create_task(
    state: dict[str, Any], task_id: str, title: str,
    metadata: dict[str, Any] | None = None, now: str | None = None,
) -> dict[str, Any]:
    validate_ledger(state)
    if not task_id.strip() or not title.strip():
        raise ValueError("task id and title must be non-empty")
    existing = state["tasks"].get(task_id)
    if existing:
        if existing["title"] != title:
            raise ValueError(f"task id {task_id} already exists with a different title")
        return existing
    stamp = now or _utc_now()
    task = {
        "id": task_id, "title": title, "status": "queued",
        "created_at": stamp, "updated_at": stamp,
        "metadata": metadata or {}, "evidence": {},
    }
    state["tasks"][task_id] = task
    state["updated_at"] = stamp
    return task


def transition_task(
    state: dict[str, Any], task_id: str, status: str,
    evidence: dict[str, Any] | None = None, now: str | None = None,
) -> dict[str, Any]:
    validate_ledger(state)
    if status not in STATUSES:
        raise ValueError(f"unsupported task status: {status}")
    if task_id not in state["tasks"]:
        raise KeyError(task_id)
    task = state["tasks"][task_id]
    current = task["status"]
    if status == current:
        return task
    if status not in TRANSITIONS[current]:
        raise ValueError(f"invalid task transition: {current} -> {status}")
    task["status"] = status
    task["updated_at"] = now or _utc_now()
    if evidence:
        task["evidence"].update(evidence)
    state["updated_at"] = task["updated_at"]
    return task


def load_ledger(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_ledger()
    state = json.loads(path.read_text(encoding="utf-8"))
    validate_ledger(state)
    return state


def save_ledger(path: Path, state: dict[str, Any]) -> None:
    validate_ledger(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--inventory-output", type=Path, default=Path("repository-inventory.json"))
    parser.add_argument("--ledger", type=Path, default=Path(".github/engineering-tasks.json"))
    parser.add_argument("--create-task", nargs=2, metavar=("ID", "TITLE"))
    parser.add_argument("--transition-task", nargs=2, metavar=("ID", "STATUS"))
    parser.add_argument("--evidence-json", help="JSON object merged into task evidence during a transition")
    args = parser.parse_args()
    root = args.root.resolve()
    inventory = build_inventory(git_tracked_paths(root), root=root, commit=repository_commit(root))
    args.inventory_output.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ledger = load_ledger(args.ledger)
    if args.create_task:
        create_task(ledger, args.create_task[0], args.create_task[1])
    if args.transition_task:
        evidence = json.loads(args.evidence_json) if args.evidence_json else None
        if evidence is not None and not isinstance(evidence, dict):
            raise SystemExit("--evidence-json must decode to a JSON object")
        transition_task(ledger, args.transition_task[0], args.transition_task[1], evidence=evidence)
    save_ledger(args.ledger, ledger)
    print(f"Inventory: {args.inventory_output} ({sum(inventory['counts'].values())} classified paths)")
    print(f"Task ledger: {args.ledger} ({len(ledger['tasks'])} tasks)")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
