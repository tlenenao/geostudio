#!/usr/bin/env python3
"""Versioned evidence ledger for repository observations and agent handoffs.

Observations are not tasks. Only the primary agent or human owner may triage
or accept/reject an observation. This module is deterministic and provider-free.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tempfile
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ROLES = {
    "repository_mapper", "bug_hunter", "test_analyst", "security_auditor",
    "performance_analyst", "dependency_researcher", "architecture_reviewer",
    "independent_critic", "documentation_auditor", "implementation_proposer",
}
STATUSES = {"observed", "triaged", "accepted", "rejected", "stale"}
ACTORS = {"secondary_agent", "primary_agent", "human"}
SHA40 = re.compile(r"^[0-9a-f]{40}$")
FINGERPRINT = re.compile(r"^[0-9a-f]{24}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def empty_ledger(now: str | None = None, commit: str | None = None) -> dict[str, Any]:
    ledger = {"schema_version": SCHEMA_VERSION, "updated_at": now or utc_now(), "observations": {}}
    if commit is not None:
        if not SHA40.fullmatch(commit):
            raise ValueError("head commit must be a full 40-character Git SHA")
        ledger["head_commit"] = commit
    return ledger


def observation_fingerprint(role: str, category: str, subject: str, path: str = "") -> str:
    canonical = "\n".join(x.strip().casefold() for x in (role, category, subject, path))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def validate_observation(item: Any) -> None:
    if not isinstance(item, dict):
        raise ValueError("observation must be an object")
    for field in ("id", "role", "category", "subject", "summary", "commit", "created_at", "updated_at", "status"):
        if not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    if item["role"] not in ROLES:
        raise ValueError("unknown agent role")
    if item["status"] not in STATUSES:
        raise ValueError("invalid observation status")
    if not SHA40.fullmatch(item["commit"]):
        raise ValueError("commit must be a full 40-character Git SHA")
    if not isinstance(item.get("evidence"), list) or not item["evidence"]:
        raise ValueError("at least one evidence reference is required")
    for evidence in item["evidence"]:
        if not isinstance(evidence, dict) or not isinstance(evidence.get("kind"), str) or not evidence["kind"]:
            raise ValueError("invalid evidence reference")
        if evidence["kind"] == "repository":
            if not isinstance(evidence.get("path"), str) or not evidence["path"] or Path(evidence["path"]).is_absolute() or ".." in Path(evidence["path"]).parts:
                raise ValueError("repository evidence needs a safe relative path")
            for field in ("line_start", "line_end"):
                if field in evidence and (not isinstance(evidence[field], int) or evidence[field] < 1):
                    raise ValueError("line numbers must be positive integers")
            if "line_start" in evidence and "line_end" in evidence and evidence["line_end"] < evidence["line_start"]:
                raise ValueError("line_end cannot precede line_start")
        elif evidence["kind"] == "external":
            if not isinstance(evidence.get("url"), str) or not evidence["url"].startswith(("https://", "http://")):
                raise ValueError("external evidence needs an HTTP(S) URL")
            if not isinstance(evidence.get("retrieved_at"), str) or not evidence["retrieved_at"]:
                raise ValueError("external evidence needs retrieved_at")
        elif evidence["kind"] == "test":
            if not isinstance(evidence.get("command"), str) or not evidence["command"]:
                raise ValueError("test evidence needs the exact command")
            if evidence.get("exit_code") not in (0, 1, 2, 127):
                raise ValueError("test evidence needs a captured exit code")
        else:
            raise ValueError(f"unsupported evidence kind: {evidence['kind']}")
    if not isinstance(item.get("confidence"), str) or item["confidence"] not in {"low", "medium", "high"}:
        raise ValueError("confidence must be low, medium or high")
    for field in ("counter_evidence", "uncertainties"):
        values = item.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f"{field} must be a list of non-empty strings")
    for field in ("corroborations", "contradictions"):
        values = item.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, dict) for value in values):
            raise ValueError(f"{field} must be a list of objects")
        for value in values:
            if value.get("role") not in ROLES:
                raise ValueError(f"{field} entries need a known role")
            for key in ("provider", "model"):
                if not isinstance(value.get(key), str) or not value[key].strip():
                    raise ValueError(f"{field} entries need {key}")
            if field == "contradictions" and (not isinstance(value.get("summary"), str) or not value["summary"].strip()):
                raise ValueError("contradictions need a summary")
 

def validate_ledger(ledger: Any) -> None:
    if not isinstance(ledger, dict) or ledger.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported or invalid intelligence ledger schema")
    observations = ledger.get("observations")
    if not isinstance(observations, dict):
        raise ValueError("observations must be an object")
    head_commit = ledger.get("head_commit")
    if head_commit is not None and (not isinstance(head_commit, str) or not SHA40.fullmatch(head_commit)):
        raise ValueError("head_commit must be a full 40-character Git SHA")
    repository_map = ledger.get("repository_map")
    if repository_map is not None:
        if not isinstance(repository_map, dict) or not isinstance(repository_map.get("commit"), str) or not SHA40.fullmatch(repository_map["commit"]) or not isinstance(repository_map.get("data"), dict):
            raise ValueError("repository_map needs a commit SHA and data object")
    for key, item in observations.items():
        validate_observation(item)
        if key != item["id"]:
            raise ValueError("observation key must match its id")


def record_observation(
    ledger: dict[str, Any], *, role: str, category: str, subject: str, summary: str,
    commit: str, evidence: list[dict[str, Any]], confidence: str = "medium",
    counter_evidence: list[str] | None = None, uncertainties: list[str] | None = None,
    corroborations: list[dict[str, Any]] | None = None,
    contradictions: list[dict[str, Any]] | None = None,
    now: str | None = None,
) -> dict[str, Any]:
    validate_ledger(ledger)
    if role not in ROLES:
        raise ValueError("unknown agent role")
    stamp = now or utc_now()
    repository_path = next(
        (entry.get("path", "") for entry in evidence if isinstance(entry, dict) and entry.get("kind") == "repository"),
        "",
    )
    oid = observation_fingerprint(role, category, subject, repository_path)
    candidate = {
        "id": oid, "role": role, "category": category, "subject": subject,
        "summary": summary, "commit": commit, "evidence": evidence,
        "confidence": confidence, "counter_evidence": counter_evidence or [],
        "uncertainties": uncertainties or [], "corroborations": corroborations or [],
        "contradictions": contradictions or [], "status": "observed",
        "created_at": stamp, "updated_at": stamp, "occurrences": 1,
    }
    validate_observation(candidate)
    existing = ledger["observations"].get(oid)
    if existing is None:
        ledger["observations"][oid] = candidate
        result = candidate
    else:
        # Keep history and never erase a human/primary decision on repeat sightings.
        same_observation = (
            existing.get("latest_commit", existing.get("commit")) == commit
            and existing.get("latest_evidence", existing.get("evidence")) == evidence
        )
        if not same_observation:
            existing["occurrences"] = int(existing.get("occurrences", 1)) + 1
            existing["last_seen_at"] = stamp
        existing["latest_commit"] = commit
        existing["latest_evidence"] = evidence
        existing["latest_summary"] = summary
        for field, values in (("corroborations", corroborations or []), ("contradictions", contradictions or [])):
            known = {json.dumps(value, sort_keys=True) for value in existing.get(field, [])}
            for value in values:
                marker = json.dumps(value, sort_keys=True)
                if marker not in known:
                    existing.setdefault(field, []).append(value)
                    known.add(marker)
        existing["updated_at"] = stamp
        result = existing
    ledger["updated_at"] = stamp
    return result


def transition_observation(
    ledger: dict[str, Any], observation_id: str, status: str, *,
    actor: str, rationale: str, now: str | None = None,
) -> dict[str, Any]:
    validate_ledger(ledger)
    if actor not in ACTORS:
        raise ValueError("unknown decision actor")
    if actor == "secondary_agent":
        raise PermissionError("secondary agents cannot triage or accept/reject observations")
    if status not in STATUSES - {"observed"}:
        raise ValueError("invalid target status")
    item = ledger["observations"].get(observation_id)
    if item is None:
        raise KeyError(observation_id)
    allowed = {
        "observed": {"triaged", "rejected", "stale"},
        "triaged": {"accepted", "rejected", "stale"},
        "stale": {"triaged", "rejected"},
        "accepted": set(),
        "rejected": set(),
    }
    if status not in allowed[item["status"]]:
        raise ValueError(f"invalid observation transition: {item['status']} -> {status}")
    stamp = now or utc_now()
    item["status"] = status
    item["decision"] = {"actor": actor, "rationale": rationale, "at": stamp}
    item["updated_at"] = stamp
    ledger["updated_at"] = stamp
    return item


def load_ledger(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_ledger()
    ledger = json.loads(path.read_text(encoding="utf-8"))
    validate_ledger(ledger)
    return ledger


def save_ledger(path: Path, ledger: dict[str, Any]) -> None:
    validate_ledger(ledger)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(ledger, stream, ensure_ascii=False, indent=2, sort_keys=True)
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
    parser.add_argument("--ledger", type=Path, default=Path(".github/intelligence-ledger.json"))
    parser.add_argument("--validate-or-create", action="store_true")
    parser.add_argument("--commit", default=None)
    args = parser.parse_args()
    if args.commit and not SHA40.fullmatch(args.commit):
        raise SystemExit("--commit must be a full Git SHA")
    ledger = load_ledger(args.ledger)
    if args.commit and ledger.get("head_commit") != args.commit:
        ledger["head_commit"] = args.commit
        ledger["updated_at"] = utc_now()
    if args.validate_or_create:
        save_ledger(args.ledger, ledger)
    print(f"Intelligence ledger: {args.ledger} ({len(ledger['observations'])} observations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
