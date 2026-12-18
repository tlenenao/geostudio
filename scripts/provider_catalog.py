#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Fail-closed provider catalog discovery and free-tier eligibility policy.

Catalog presence is discovery evidence only. A model is routable only when
free-tier eligibility, account access, endpoint health and capability evidence
are independently established for the current account.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from contextlib import closing
from typing import Any


UNKNOWN = "unknown"
VERIFIED_FREE = "verified_free"
CONDITIONAL = "conditional"
NOT_FREE = "not_free"


@dataclass(frozen=True)
class ModelRecord:
    provider_id: str
    model_id: str
    display_name: str | None = None
    context_length: int | None = None
    max_output_tokens: int | None = None
    capabilities: dict[str, bool | None] = field(default_factory=dict)
    modalities: dict[str, list[str] | None] = field(default_factory=dict)
    free_tier_eligibility: str = UNKNOWN
    eligibility_evidence: dict[str, Any] | None = None
    discovered_at: float = 0.0
    availability: str = UNKNOWN
    last_successful_health_check: float | None = None
    account_access: str = UNKNOWN
    quota_limits: dict[str, int | None] = field(default_factory=dict)


def _positive_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def normalize_openai_models(provider_id: str, payload: Any, *, now: float | None = None) -> list[ModelRecord]:
    """Normalize /models. It intentionally does not infer price or capabilities."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("OpenAI-compatible model catalog must contain a data array")
    timestamp = time.time() if now is None else now
    records = []
    for item in payload["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            continue
        records.append(ModelRecord(
            provider_id=provider_id,
            model_id=item["id"],
            display_name=item.get("name") if isinstance(item.get("name"), str) else None,
            context_length=_positive_int(item.get("context_length")),
            capabilities={},
            modalities={},
            discovered_at=timestamp,
        ))
    return records


def normalize_gemini_models(payload: Any, *, now: float | None = None) -> list[ModelRecord]:
    """Normalize Gemini ListModels; supportedGenerationMethods are not free-tier proof."""
    if not isinstance(payload, dict) or not isinstance(payload.get("models", []), list):
        raise ValueError("Gemini catalog must contain a models array")
    timestamp = time.time() if now is None else now
    records = []
    for item in payload.get("models", []):
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        methods = item.get("supportedGenerationMethods")
        methods = methods if isinstance(methods, list) else []
        records.append(ModelRecord(
            provider_id="gemini",
            model_id=item["name"].removeprefix("models/"),
            display_name=item.get("displayName") if isinstance(item.get("displayName"), str) else None,
            context_length=_positive_int(item.get("inputTokenLimit")),
            max_output_tokens=_positive_int(item.get("outputTokenLimit")),
            capabilities={
                "chat": "generateContent" in methods,
                "streaming": "streamGenerateContent" in methods,
                "tools": None,
                "json_schema": None,
                "vision": None,
                "reasoning": None,
            },
            discovered_at=timestamp,
        ))
    return records


def attach_eligibility(record: ModelRecord, *, status: str, evidence: dict[str, Any] | None,
                       account_access: str) -> ModelRecord:
    """Apply explicit policy evidence; missing/conditional evidence never passes."""
    if status not in {UNKNOWN, VERIFIED_FREE, CONDITIONAL, NOT_FREE}:
        raise ValueError("invalid free-tier eligibility status")
    valid_evidence = (
        isinstance(evidence, dict)
        and isinstance(evidence.get("source"), str) and evidence["source"].startswith("https://")
        and isinstance(evidence.get("checked_at"), (int, float))
        and evidence.get("scope") in {"provider_policy", "account"}
    )
    if status == VERIFIED_FREE and not valid_evidence:
        status = UNKNOWN
    if account_access not in {"verified", "denied", UNKNOWN}:
        raise ValueError("invalid account access status")
    return ModelRecord(**{
        **asdict(record),
        "free_tier_eligibility": status,
        "eligibility_evidence": evidence if valid_evidence else None,
        "account_access": account_access,
    })


def is_routable(record: ModelRecord, *, health_max_age_seconds: int = 300,
                now: float | None = None) -> bool:
    current = time.time() if now is None else now
    return bool(
        record.free_tier_eligibility == VERIFIED_FREE
        and record.eligibility_evidence
        and record.account_access == "verified"
        and record.availability == "available"
        and record.last_successful_health_check is not None
        and 0 <= current - record.last_successful_health_check <= health_max_age_seconds
    )


def select_candidate(records: list[ModelRecord], requirements: dict[str, Any], *,
                     excluded_pairs: set[tuple[str, str]] | None = None,
                     now: float | None = None) -> ModelRecord | None:
    """Select only verified, healthy candidates satisfying known requirements."""
    excluded_pairs = excluded_pairs or set()
    eligible = []
    for record in records:
        if not is_routable(record, now=now):
            continue
        if (record.provider_id, record.model_id) in excluded_pairs:
            continue
        minimum = requirements.get("min_context_tokens", 0)
        if minimum and (record.context_length is None or record.context_length < minimum):
            continue
        failed = False
        for capability, required in requirements.items():
            if capability in {"min_context_tokens", "min_output_tokens"} or not required:
                continue
            if record.capabilities.get(capability) is not True:
                failed = True
                break
        if failed:
            continue
        min_output = requirements.get("min_output_tokens", 0)
        if min_output and (record.max_output_tokens is None or record.max_output_tokens < min_output):
            continue
        eligible.append(record)
    return sorted(eligible, key=lambda x: (x.provider_id, x.model_id))[0] if eligible else None


def _request_json(url: str, *, api_key: str | None = None, timeout: int = 15) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "GeoStudio-Provider-Catalog"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(4_000_000))
    except urllib.error.HTTPError as error:
        # Never include response body or request headers: either may contain secrets.
        raise RuntimeError(f"catalog request failed with HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"catalog request failed: {type(error).__name__}") from None


def discover_openai_compatible(provider_id: str, base_url: str, api_key_env: str) -> list[ModelRecord]:
    key = os.getenv(api_key_env, "")
    if not key:
        raise RuntimeError(f"{provider_id}: credential not configured")
    payload = _request_json(base_url.rstrip("/") + "/models", api_key=key)
    return normalize_openai_models(provider_id, payload)


def discover_gemini(api_key_env: str = "GEMINI_API_KEY") -> list[ModelRecord]:
    key = os.getenv(api_key_env, "")
    if not key:
        raise RuntimeError("gemini: credential not configured")
    url = "https://generativelanguage.googleapis.com/v1beta/models?" + urllib.parse.urlencode({"key": key})
    payload = _request_json(url)
    return normalize_gemini_models(payload)

class CatalogCache:
    """SQLite-backed catalog cache; cached entries never imply current health."""
    def __init__(self, path):
        import sqlite3
        from pathlib import Path
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._sqlite3 = sqlite3
        with closing(self._connect()) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS provider_catalog_cache (
                provider_id TEXT PRIMARY KEY, records_json TEXT NOT NULL,
                fetched_at REAL NOT NULL, etag TEXT
            )""")
            db.commit()

    def _connect(self):
        db = self._sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def put(self, provider_id: str, records: list[ModelRecord], *,
            fetched_at: float | None = None, etag: str | None = None) -> None:
        payload = json.dumps([asdict(item) for item in records], sort_keys=True)
        with self._connect() as db:
            db.execute("""INSERT INTO provider_catalog_cache VALUES(?,?,?,?)
                ON CONFLICT(provider_id) DO UPDATE SET records_json=excluded.records_json,
                fetched_at=excluded.fetched_at, etag=excluded.etag""",
                (provider_id, payload, time.time() if fetched_at is None else fetched_at, etag))
            db.commit()

    def get(self, provider_id: str, *, ttl_seconds: int,
            now: float | None = None, allow_stale: bool = False) -> tuple[list[ModelRecord], float] | None:
        current = time.time() if now is None else now
        with self._connect() as db:
            row = db.execute("SELECT records_json,fetched_at FROM provider_catalog_cache WHERE provider_id=?",
                             (provider_id,)).fetchone()
        if not row:
            return None
        age = max(0.0, current - row[1])
        if age > ttl_seconds and not allow_stale:
            return None
        records = [ModelRecord(**item) for item in json.loads(row[0])]
        # A stale cache is useful for diagnostics/planning, never for routing.
        if age > ttl_seconds:
            records = [ModelRecord(**{**asdict(item), "availability": UNKNOWN,
                                      "last_successful_health_check": None}) for item in records]
        return records, age

    def invalidate(self, provider_id: str | None = None) -> None:
        with self._connect() as db:
            if provider_id is None:
                db.execute("DELETE FROM provider_catalog_cache")
            else:
                db.execute("DELETE FROM provider_catalog_cache WHERE provider_id=?", (provider_id,))
            db.commit()

