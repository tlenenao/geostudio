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
import uuid
from dataclasses import asdict, dataclass, field
from contextlib import closing

try:
    from .quota_scheduler import QuotaExceeded
    from .adaptive_scheduler import AdaptiveRouteScorer, RoutePerformanceStore
except ImportError:
    from quota_scheduler import QuotaExceeded
    from adaptive_scheduler import AdaptiveRouteScorer, RoutePerformanceStore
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
    provider_metadata: dict[str, Any] = field(default_factory=dict)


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
        architecture = item.get("architecture") if isinstance(item.get("architecture"), dict) else {}
        top_provider = item.get("top_provider") if isinstance(item.get("top_provider"), dict) else {}
        supported = item.get("supported_parameters")
        capabilities: dict[str, bool | None] = {}
        if isinstance(supported, list):
            capabilities["tools"] = "tools" in supported
            capabilities["json_schema"] = "response_format" in supported or "structured_outputs" in supported
            capabilities["reasoning"] = "reasoning" in supported or "include_reasoning" in supported
        input_modalities = architecture.get("input_modalities")
        output_modalities = architecture.get("output_modalities")
        modality = architecture.get("modality")
        modalities = {
            "input": input_modalities if isinstance(input_modalities, list) else None,
            "output": output_modalities if isinstance(output_modalities, list) else None,
        }
        if isinstance(input_modalities, list):
            capabilities["vision"] = "image" in input_modalities
        if isinstance(modality, str):
            modalities["declared"] = modality.split("->")
        pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
        free_status = UNKNOWN
        try:
            if pricing and float(pricing.get("prompt", -1)) == 0 and float(pricing.get("completion", -1)) == 0:
                # Zero listed price is not proof of account eligibility or a free-tier grant.
                free_status = CONDITIONAL
            elif provider_id == "openrouter" and pricing:
                free_status = NOT_FREE
        except (TypeError, ValueError):
            pass
        records.append(ModelRecord(
            provider_id=provider_id,
            model_id=item["id"],
            display_name=item.get("name") if isinstance(item.get("name"), str) else None,
            context_length=_positive_int(item.get("context_length")),
            max_output_tokens=_positive_int(top_provider.get("max_completion_tokens") or item.get("max_output_tokens")),
            capabilities=capabilities,
            modalities=modalities,
            free_tier_eligibility=free_status,
            discovered_at=timestamp,
            provider_metadata={
                "pricing_present": bool(pricing),
                "pricing_prompt": pricing.get("prompt"),
                "pricing_completion": pricing.get("completion"),
                "is_free": item.get("isFree") is True,
                "may_train_on_prompts": item.get("mayTrainOnYourPrompts") if isinstance(item.get("mayTrainOnYourPrompts"), bool) else None,
                "per_request_limits": item.get("per_request_limits"),
                "inference_provider_ids": item.get("inference_provider_ids"),
                "supported_parameters_present": isinstance(supported, list),
            },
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
                eligibility_max_age_seconds: int = 30 * 86400,
                now: float | None = None) -> bool:
    current = time.time() if now is None else now
    evidence = record.eligibility_evidence
    evidence_valid = (
        isinstance(evidence, dict)
        and isinstance(evidence.get("source"), str) and evidence["source"].startswith("https://")
        and isinstance(evidence.get("checked_at"), (int, float))
        and evidence.get("scope") in {"provider_policy", "account"}
        and 0 <= current - evidence["checked_at"] <= eligibility_max_age_seconds
    )
    return bool(
        record.free_tier_eligibility == VERIFIED_FREE
        and evidence_valid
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
        if any(record.provider_id == provider and record.model_id == model for provider, model in excluded_pairs):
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


def _request_json(url: str, *, api_key: str | None = None,
                  api_key_header: str = "Authorization",
                  extra_headers: dict[str, str] | None = None,
                  timeout: int = 15) -> Any:
    headers = {"Accept": "application/json", "User-Agent": "GeoStudio-Provider-Catalog"}
    if api_key:
        headers[api_key_header] = ("Bearer " + api_key) if api_key_header.lower() == "authorization" else api_key
    headers.update(extra_headers or {})
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(4_000_000))
    except urllib.error.HTTPError as error:
        # Keep diagnostics useful without ever logging keys, response bodies or headers.
        detail = f"catalog request failed with HTTP {error.code}"
        if "generativelanguage.googleapis.com" in url:
            try:
                payload = json.loads(error.read(65536))
                info = payload.get("error", {}) if isinstance(payload, dict) else {}
                status = info.get("status")
                reasons = info.get("errors", [])
                reason = next((item.get("reason") for item in reasons
                               if isinstance(item, dict) and isinstance(item.get("reason"), str)), None)
                safe_parts = [f"status={status}" for status in (status,) if status]
                safe_parts.extend([f"reason={reason}" for reason in [reason] if reason])
                if safe_parts:
                    detail += " (" + ", ".join(safe_parts) + ")"
            except (ValueError, OSError, AttributeError):
                pass
        raise RuntimeError(detail) from None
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
    # Google recommends x-goog-api-key. Do not place credentials in URLs/logs.
    url = "https://generativelanguage.googleapis.com/v1beta/models"
    payload = _request_json(url, api_key=key, api_key_header="x-goog-api-key")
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
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO provider_catalog_cache VALUES(?,?,?,?)
                ON CONFLICT(provider_id) DO UPDATE SET records_json=excluded.records_json,
                fetched_at=excluded.fetched_at, etag=excluded.etag""",
                (provider_id, payload, time.time() if fetched_at is None else fetched_at, etag))
            db.commit()

    def get(self, provider_id: str, *, ttl_seconds: int,
            now: float | None = None, allow_stale: bool = False) -> tuple[list[ModelRecord], float] | None:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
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
        with closing(self._connect()) as db:
            if provider_id is None:
                db.execute("DELETE FROM provider_catalog_cache")
            else:
                db.execute("DELETE FROM provider_catalog_cache WHERE provider_id=?", (provider_id,))
            db.commit()


@dataclass(frozen=True)
class RouteReservation:
    record: ModelRecord
    reservation_ids: tuple[str, ...]
    output_tokens: int
    # Snapshot belongs to this reservation; a shared router's mutable
    # last_evaluations is not safe when multiple specialist workers dispatch.
    evaluations: tuple[dict[str, Any], ...] = ()


class QuotaAwareRouter:
    """Select only eligible, healthy models with known request and token capacity."""
    def __init__(self, quota_store):
        self.quota_store = quota_store
        from pathlib import Path
        self.performance = RoutePerformanceStore(Path(quota_store.path).with_name("route-performance.sqlite3"))
        self.scorer = AdaptiveRouteScorer(self.performance)
        self.last_evaluations = []

    def select_and_reserve(self, records: list[ModelRecord], requirements: dict[str, Any], *,
                           estimated_prompt_tokens: int, estimated_output_tokens: int,
                           excluded_pairs: set[tuple[str, str]] | None = None,
                           provider_failures: dict[str, int] | None = None,
                           task_type: str = "unknown", remaining_seconds: float | None = None,
                           reviewer_reserve_seconds: float = 0,
                           now: float | None = None) -> RouteReservation | None:
        excluded_pairs = excluded_pairs or set()
        provider_failures = provider_failures or {}
        minimum_output = max(1, int(requirements.get("min_output_tokens", 1)))

        def capacity(record: ModelRecord):
            """Compute this model's output from its own API/model quota headroom."""
            output_cap = min(
                max(1, estimated_output_tokens),
                int(record.max_output_tokens or estimated_output_tokens),
            )
            ratios: list[float] = []
            token_headroom: list[int] = []
            request_covered = False
            token_covered = False
            neuron_input = record.provider_metadata.get("neurons_per_million_input")
            neuron_output = record.provider_metadata.get("neurons_per_million_output")
            for scope in (f"{record.provider_id}:account", f"{record.provider_id}:{record.model_id}"):
                limits = self.quota_store.limits(scope)
                snapshot = self.quota_store.usage(scope, now=now)
                request_dims = [d for d in ("rpm", "rpd", "rph") if d in limits]
                token_dims = [d for d in ("tpm", "tpd") if d in limits]
                request_covered = request_covered or bool(request_dims)
                token_covered = token_covered or bool(token_dims)
                for dimension in request_dims:
                    state = snapshot.get(dimension, {})
                    remaining = int(state.get("remaining", 0))
                    maximum = max(1, int(limits[dimension]["limit"]))
                    if remaining < 1:
                        return None
                    ratios.append(remaining / maximum)
                for dimension in token_dims:
                    state = snapshot.get(dimension, {})
                    remaining = int(state.get("remaining", 0))
                    maximum = max(1, int(limits[dimension]["limit"]))
                    token_headroom.append(remaining)
                    ratios.append(remaining / maximum)
                    output_cap = min(output_cap, max(0, remaining - estimated_prompt_tokens))
                if ("neurons" in limits and isinstance(neuron_input, int)
                        and isinstance(neuron_output, int) and neuron_output > 0):
                    token_covered = True
                    state = snapshot.get("neurons", {})
                    remaining = int(state.get("remaining", 0))
                    maximum = max(1, int(limits["neurons"]["limit"]))
                    input_neurons = (
                        estimated_prompt_tokens * neuron_input + 999_999
                    ) // 1_000_000
                    output_capacity = max(0, remaining - input_neurons) * 1_000_000 // neuron_output
                    output_cap = min(output_cap, output_capacity)
                    ratios.append(remaining / maximum)
            if not request_covered or not token_covered:
                return None
            output_cap = min(
                max(0, int(output_cap)),
                max(0, int(record.context_length or 0) - estimated_prompt_tokens),
            )
            if output_cap < minimum_output:
                return None
            required_context = max(
                int(requirements.get("min_context_tokens", 0)),
                estimated_prompt_tokens + output_cap,
            )
            if record.context_length is None or record.context_length < required_context:
                return None
            return (
                output_cap,
                min(ratios, default=0.0),
                min(token_headroom, default=0),
            )

        candidates = []
        for record in records:
            if not select_candidate(
                [record], requirements, excluded_pairs=excluded_pairs, now=now
            ):
                continue
            available = capacity(record)
            if available is not None:
                candidates.append((record, available))

        provider_count = max(1, len({item[0].provider_id for item in candidates}))
        scored = self.scorer.evaluate([
            {"provider_id": record.provider_id, "model_id": record.model_id,
             "quota_fit": headroom, "output_tokens": output}
            for record, (output, headroom, _tokens_left) in candidates
        ], task_type=task_type, remaining_seconds=remaining_seconds,
           reviewer_reserve_seconds=reviewer_reserve_seconds, now=now)
        by_pair = {(record.provider_id, record.model_id): (record, available)
                   for record, available in candidates}
        self.last_evaluations = scored
        candidates = [by_pair[(item["provider_id"], item["model_id"])] for item in scored
                      if item["feasible_before_deadline"]]
        candidates.sort(key=lambda item: (
            provider_failures.get(item[0].provider_id, 0),
            -next((entry["score"] for entry in scored
                   if entry["provider_id"] == item[0].provider_id
                   and entry["model_id"] == item[0].model_id), 0),
            item[0].provider_id, item[0].model_id))
        for record, (request_output, _headroom, _tokens_left) in candidates:
            token_estimate = max(1, estimated_prompt_tokens + request_output)
            scopes = [f"{record.provider_id}:account", f"{record.provider_id}:{record.model_id}"]
            reservation_ids = []
            request_covered = False
            token_covered = False
            try:
                for scope in scopes:
                    limits = self.quota_store.limits(scope)
                    if not limits:
                        continue
                    request_dims = [d for d in ("rpm", "rpd", "rph") if d in limits]
                    token_dims = [d for d in ("tpm", "tpd") if d in limits]
                    amounts = {d: 1 for d in request_dims}
                    amounts.update({d: token_estimate for d in token_dims})
                    if "concurrency" in limits:
                        amounts["concurrency"] = 1
                    neuron_input = record.provider_metadata.get("neurons_per_million_input")
                    neuron_output = record.provider_metadata.get("neurons_per_million_output")
                    if ("neurons" in limits and isinstance(neuron_input, int)
                            and isinstance(neuron_output, int)):
                        neuron_estimate = (
                            estimated_prompt_tokens * neuron_input
                            + request_output * neuron_output + 999_999
                        ) // 1_000_000
                        amounts["neurons"] = max(1, neuron_estimate)
                    request_covered = request_covered or bool(request_dims)
                    token_covered = token_covered or bool(token_dims)
                    if amounts:
                        reservation_ids.append(self.quota_store.reserve(scope, amounts, now=now))
                if not request_covered or not token_covered or not reservation_ids:
                    raise RuntimeError("request and token quotas must both be known")
                return RouteReservation(record, tuple(reservation_ids), request_output,
                                         tuple(dict(item) for item in scored))
            except (QuotaExceeded, RuntimeError):
                for reservation_id in reservation_ids:
                    self.quota_store.release(reservation_id)
                continue
        return None

    def settle(self, reservation: RouteReservation, *, prompt_tokens: int,
               completion_tokens: int) -> None:
        actual = {"rpm": 1, "rpd": 1, "rph": 1,
                  "tpm": prompt_tokens + completion_tokens,
                  "tpd": prompt_tokens + completion_tokens, "concurrency": 0}
        neuron_input = reservation.record.provider_metadata.get("neurons_per_million_input")
        neuron_output = reservation.record.provider_metadata.get("neurons_per_million_output")
        if isinstance(neuron_input, int) and isinstance(neuron_output, int):
            actual["neurons"] = max(1, (
                prompt_tokens * neuron_input + completion_tokens * neuron_output + 999_999
            ) // 1_000_000)
        for reservation_id in reservation.reservation_ids:
            self.quota_store.settle(reservation_id, actual)

    def release(self, reservation: RouteReservation) -> None:
        for reservation_id in reservation.reservation_ids:
            self.quota_store.release(reservation_id)

