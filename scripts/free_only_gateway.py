#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Free-only OpenAI-compatible inference gateway for the reviewer orchestrator.

Only provider/model combinations with published free-plan limits are enabled.
Unknown pricing, account tier, model eligibility, or quota dimensions fail closed.
"""
from __future__ import annotations

import traceback
import json
import math
import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import urllib.error
import urllib.request
import uuid
from typing import Any

try:
    from .provider_catalog import (
        CatalogCache, ModelRecord, QuotaAwareRouter, VERIFIED_FREE,
        attach_eligibility, discover_openai_compatible, discover_gemini,
    )
    from .quota_scheduler import QuotaStore
except ImportError:
    from provider_catalog import (
        CatalogCache, ModelRecord, QuotaAwareRouter, VERIFIED_FREE,
        attach_eligibility, discover_openai_compatible, discover_gemini,
    )
    from quota_scheduler import QuotaStore


class ProviderResponseError(ValueError):
    """Malformed or unsupported provider response; safe to retry on another route."""


def _dispatch_trace_event(usage, *, event: str, role: str, record: ModelRecord,
                          attempt_id: str, attempt: int, status: str,
                          http_status: int | None = None,
                          error_type: str | None = None,
                          prompt_tokens: int | None = None,
                          completion_tokens: int | None = None,
                          reserved_output_tokens: int | None = None) -> dict[str, Any]:
    """Build a complete, per-request trace record without exposing credentials."""
    context = getattr(usage, "trace_context", {})
    if not isinstance(context, dict):
        context = {}
    return {
        "mission_id": context.get("mission_id") or getattr(usage, "mission_id", None),
        "finding_id": context.get("finding_id"),
        "confrontation_id": context.get("confrontation_id"),
        "attempt_id": attempt_id,
        "role": role,
        "provider": record.provider_id,
        "model": record.model_id,
        "attempt": attempt,
        "event": event,
        "status": status,
        "http_status": http_status,
        "error_type": error_type,
        "timestamp": time.time(),
        "quota_scope": {
            "account": f"{record.provider_id}:account",
            "model": f"{record.provider_id}:{record.model_id}",
        },
        "tokens": {
            "prompt": prompt_tokens,
            "completion": completion_tokens,
            "reserved_completion": reserved_output_tokens,
        },
    }


REVIEWER_DEADLINE_RESERVE_SECONDS = 45.0


def reviewer_deadline_reserve_seconds(role: str, configured_timeout: int) -> float:
    """Hard wall-clock slice protected from specialist dispatches."""
    if role == "independent_critic":
        return 0.0
    # Keep enough wall time for the critic's primary attempt plus one alternate route.
    return max(90.0, min(180.0, float(configured_timeout) * 2.0))


def _build_request_body(record: ModelRecord, messages: list[dict], output_tokens: int) -> dict:
    """Build provider-compatible request parameters without assuming JSON-mode support."""
    body = {
        "model": record.model_id,
        "messages": messages,
        "max_tokens": output_tokens,
        "temperature": 0.1,
        "stream": False,
    }
    if (
        record.provider_id == "cloudflare"
        and record.model_id == "@cf/zai-org/glm-4.7-flash"
    ):
        # GLM-4.7-Flash enables thinking by default. The critic requires a final
        # JSON answer, not a reasoning-only completion; this documented model
        # parameter keeps the final answer in assistant content.
        body["chat_template_kwargs"] = {"enable_thinking": False}
    if (
        record.provider_id == "nvidia"
        and record.model_id == "nvidia/nemotron-3-ultra-550b-a55b"
    ):
        # NVIDIA documents this model as not supporting structured output.
        # Its hosted endpoint quickstart uses temperature=1 and top_p=0.95.
        body["temperature"] = 1.0
        # NVIDIA's documented API field maps to chat_template_kwargs internally.
        # Avoid undocumented raw chat_template_kwargs and conflicting top_p tuning.
        body["reasoning_effort"] = "none"
    elif record.capabilities.get("json_schema") is True:
        body["response_format"] = {"type": "json_object"}
    return body


# Groq Free Plan limits for these models (per model, organization scope).
# Source: https://console.groq.com/docs/rate-limits
# Deliberately excludes paid/enterprise models and every provider whose free
# account/model/token limits have not been independently established.
# Provider policies are deliberately explicit. "local_guardrails" are our own
# conservative ceilings, never claims about the upstream provider's actual quota.
FREE_POLICIES: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "source": "https://console.groq.com/docs/rate-limits",
        "mode": "allowlist",
        "account_shared_dimensions": [],
        "models": {
            "openai/gpt-oss-20b": {
                "context_length": 131072, "max_output_tokens": 65536,
                "limits": {"rpm": 10, "rpd": 100, "tpm": 8000, "tpd": 200000},
            },
            "openai/gpt-oss-120b": {
                "context_length": 131072, "max_output_tokens": 65536,
                "limits": {"rpm": 10, "rpd": 100, "tpm": 8000, "tpd": 200000},
            },
        },
        "window_seconds": {"rpm": 60, "rpd": 86400, "tpm": 60, "tpd": 86400},
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key_env": "GEMINI_API_KEY",
        "source": "https://aistudio.google.com/docs/pricing",
        "mode": "gemini_free_tier",
        "account_shared_dimensions": [],
        "models": {
            "gemini-3.8-flash": {"max_output_tokens": 8192},
            "gemini-3.6-flash": {"max_output_tokens": 8192},
            "gemini-3.5-flash-lite": {"max_output_tokens": 8192},
            "gemini-3.1-flash-lite": {"max_output_tokens": 8192},
        },
        "limits": {"rpm": 1, "rpd": 5, "tpm": 12000, "tpd": 50000},
        "window_seconds": {"rpm": 60, "rpd": 86400, "tpm": 60, "tpd": 86400},
        "local_guardrails": True,
        "requires_free_tier_confirmation": True,
        "requires_data_use_consent": True,
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "source": "https://openrouter.ai/docs/api/reference/limits",
        "mode": "openrouter_free_variant",
        "account_shared_dimensions": ["rpm", "rpd", "tpm", "tpd"],
        "limits": {"rpm": 20, "tpm": 12000, "tpd": 50000},
        "window_seconds": {"rpm": 60, "tpm": 60, "tpd": 86400},
        "local_guardrails": True,
        "account_key_endpoint": "https://openrouter.ai/api/v1/key",
        "documented_dimensions": ["rpm", "rpd"],
        "requires_data_use_consent": True,
    },
    "kilo": {
        "base_url": "https://ai-gateway.kilo.ai/api/v1",
        "api_key_env": "KILO_API_KEY",
        "source": "https://kilo.ai/docs/gateway/usage-and-billing#rate-limiting",
        "mode": "kilo_free_any_data_policy",
        "account_shared_dimensions": ["rph"],
        "limits": {"rph": 180, "tpm": 12000, "tpd": 50000},
        "window_seconds": {"rph": 3600, "tpm": 60, "tpd": 86400},
        "local_guardrails": True,
        "anonymous_inference": True,
        "documented_dimensions": [],
    },
    "cloudflare": {
        "base_url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        "api_key_env": "CLOUDFLARE_API_KEY",
        "source": "https://developers.cloudflare.com/workers-ai/platform/pricing/",
        "mode": "cloudflare_neuron_budget",
        "account_shared_dimensions": ["neurons"],
        "models": {
            "@cf/zai-org/glm-4.7-flash": {
                "context_length": 131072, "max_output_tokens": 4096,
                "neurons_per_million_input": 5500,
                "neurons_per_million_output": 36400,
            },
        },
        "limits": {"rpm": 30, "tpm": 12000, "tpd": 100000, "neurons": 10000},
        "window_seconds": {"rpm": 60, "tpm": 60, "tpd": 86400, "neurons": 86400},
        "local_guardrails": True,
        "documented_dimensions": ["neurons"],
        "requires_free_plan_confirmation": True,
    },
    "nvidia": {
        "base_url": "https://integrate.api.nvidia.com/v1",
        "api_key_env": "NVIDIA_API_KEY",
        "source": "https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b",
        "mode": "nvidia_free_endpoint_allowlist",
        "account_shared_dimensions": [],
        "models": {
            "nvidia/nemotron-3-ultra-550b-a55b": {
                "context_length": 1000000, "max_output_tokens": 16384,
            },
        },
        "limits": {"rpm": 1, "rpd": 10, "tpm": 8000, "tpd": 40000},
        "window_seconds": {"rpm": 60, "rpd": 86400, "tpm": 60, "tpd": 86400},
        "local_guardrails": True,
        "requires_data_use_consent": True,
    },
}


def _get_json(url: str, api_key: str | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": "GeoStudio-FreeOnly-Orchestrator"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read(2_000_000))
    if not isinstance(payload, dict):
        raise ValueError("provider returned a non-object JSON response")
    return payload

def _text_from_content(value: Any) -> str:
    """Extract only documented textual parts; never stringify opaque multimodal payloads."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_text_from_content(item) for item in value)
    if isinstance(value, dict):
        kind = value.get("type")
        if kind in {"text", "output_text", "input_text"}:
            text = value.get("text")
            return text if isinstance(text, str) else ""
        for key in ("text", "output_text", "content"):
            nested = value.get(key)
            if isinstance(nested, (str, list, dict)):
                extracted = _text_from_content(nested)
                if extracted:
                    return extracted
    return ""


def _chat_completion_response_shape(payload: Any) -> dict[str, Any]:
    """Return a value-free response shape for diagnosing provider incompatibilities."""
    if not isinstance(payload, dict):
        return {"payload_type": type(payload).__name__}
    summary: dict[str, Any] = {
        "top_level_keys": sorted(str(key) for key in payload.keys()),
        "choices_count": len(payload.get("choices", []))
        if isinstance(payload.get("choices"), list) else None,
        "usage_keys": sorted(str(key) for key in payload.get("usage", {}).keys())
        if isinstance(payload.get("usage"), dict) else [],
    }
    choices = payload.get("choices")
    if isinstance(choices, list):
        summary["choices"] = []
        for choice in choices[:2]:
            if not isinstance(choice, dict):
                summary["choices"].append({"type": type(choice).__name__})
                continue
            message = choice.get("message")
            item: dict[str, Any] = {
                "keys": sorted(str(key) for key in choice.keys()),
                "finish_reason": choice.get("finish_reason"),
            }
            if isinstance(message, dict):
                content = message.get("content")
                reasoning = message.get("reasoning_content")
                tool_calls = message.get("tool_calls")
                item["message_keys"] = sorted(str(key) for key in message.keys())
                item["content_type"] = type(content).__name__
                item["content_chars"] = len(content) if isinstance(content, str) else None
                item["content_nonempty"] = bool(content.strip()) if isinstance(content, str) else False
                item["reasoning_content_chars"] = len(reasoning) if isinstance(reasoning, str) else None
                item["tool_calls_count"] = len(tool_calls) if isinstance(tool_calls, list) else 0
                item["refusal_present"] = isinstance(message.get("refusal"), str) and bool(message["refusal"].strip())
            summary["choices"].append(item)
    return summary


def _extract_chat_completion(payload: Any) -> tuple[str, dict[str, Any]]:
    """Normalize supported chat/Responses-style payloads to assistant text and choice metadata."""
    if not isinstance(payload, dict):
        raise ValueError(
            f"chat completion response must be a JSON object, got {type(payload).__name__}"
        )
    error = payload.get("error")
    if isinstance(error, dict):
        error_type = error.get("type")
        error_code = error.get("code")
        if error_type or error_code:
            raise ValueError(
                f"provider returned an error object (type={error_type!r}, code={error_code!r})"
            )

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        choice = choices[0]
        if not isinstance(choice, dict):
            raise ValueError("chat completion choices[0] must be an object")
        if "message" in choice and not isinstance(choice.get("message"), dict):
            raise ValueError("chat completion choices[0].message must be an object")
        finish_reason = choice.get("finish_reason")
        if finish_reason in {"length", "tool_calls", "function_call", "content_filter", "error"}:
            raise ValueError(
                f"chat completion did not finish with assistant text (finish_reason={finish_reason!r})"
            )
        message = choice.get("message")
        if isinstance(message, dict):
            content = _text_from_content(message.get("content"))
            if not content.strip():
                content = _text_from_content(message.get("output_text"))
            if not content.strip() and isinstance(message.get("refusal"), str):
                content = message["refusal"]
        elif isinstance(choice.get("text"), str):
            content = choice["text"]
        else:
            raise ValueError("chat completion choice has neither message nor text")
        metadata = dict(choice)
        if not isinstance(content, str) or not content.strip():
            raise ValueError("provider returned no assistant text in choices[0].message.content")
        return content, metadata

    # An empty/missing choices array is accepted only for the documented
    # Responses-style envelope with actual textual output.
    if payload.get("status") in {"failed", "incomplete"}:
        raise ValueError(
            f"Responses-style provider did not complete (status={payload.get('status')!r})"
        )
    content = _text_from_content(payload.get("output_text"))
    if not content.strip():
        content = _text_from_content(payload.get("output"))
    if not content.strip():
        raise ValueError("chat completion response has no non-empty choices array")
    metadata = {
        "finish_reason": (
            payload.get("status")
            if payload.get("status") in {"incomplete", "failed"} else None
        ),
        "incomplete_details": payload.get("incomplete_details"),
    }
    return content, metadata

def _cloudflare_subscription_diagnostic(payload: dict[str, Any]) -> str:
    """Summarize only non-secret plan identifiers when the free-plan check is inconclusive."""
    result = payload.get("result")
    if not isinstance(result, list):
        return (
            f"success={payload.get('success')!r}, "
            f"result_type={type(result).__name__}"
        )
    entries = []
    for subscription in result[:10]:
        if not isinstance(subscription, dict):
            entries.append(f"entry_type={type(subscription).__name__}")
            continue
        rate_plan = subscription.get("rate_plan")
        rate_plan = rate_plan if isinstance(rate_plan, dict) else {}
        identifier = str(subscription.get("id", ""))[:80]
        plan_id = str(rate_plan.get("id", ""))[:80]
        plan_name = str(rate_plan.get("public_name", subscription.get("name", "")))[:100]
        entries.append(
            f"id={identifier or '?'},rate_plan_id={plan_id or '?'},"
            f"name={plan_name or '?'}"
        )
    return f"success={payload.get('success')!r}, subscriptions={len(result)}, [{'; '.join(entries)}]"


def _cloudflare_workers_free_plan(payload: dict[str, Any]) -> bool:
    """Return true only when the account subscription API excludes paid Workers plans."""
    if payload.get("success") is not True or not isinstance(payload.get("result"), list):
        return False
    paid_ids = {
        "WORKERS_PAID", "WORKERS_BASIC", "PARTNERS_WORKERS_ENT",
        "PARTNERS_WORKERS_BASIC", "PARTNERS_WORKERS_SS",
    }
    for subscription in payload["result"]:
        if not isinstance(subscription, dict):
            continue
        subscription_id = str(subscription.get("id", "")).upper()
        rate_plan = subscription.get("rate_plan")
        rate_plan = rate_plan if isinstance(rate_plan, dict) else {}
        public_name = str(rate_plan.get("public_name", subscription.get("name", ""))).lower()
        if subscription_id in paid_ids or "workers paid" in public_name:
            return False
        if "workers" in public_name and str(rate_plan.get("id", "")).lower() not in {"free", "partners_free"}:
            return False
    return True


def _is_zero_price(record: ModelRecord) -> bool:
    pricing = record.provider_metadata
    try:
        return float(pricing.get("pricing_prompt")) == 0 and float(pricing.get("pricing_completion")) == 0
    except (TypeError, ValueError):
        return False


def _supports_text_chat(record: ModelRecord) -> bool:
    inputs = record.modalities.get("input")
    outputs = record.modalities.get("output")
    if isinstance(inputs, list) and isinstance(outputs, list):
        return "text" in inputs and "text" in outputs
    declared = record.modalities.get("declared")
    if isinstance(declared, list) and len(declared) >= 2:
        return "text" in declared[0] and "text" in declared[-1]
    return False


def _register_quota_limits(quota_store, provider_id: str, model_id: str,
                           limits: dict[str, int], windows: dict[str, int],
                           source: str, *, local_guardrails: bool = False,
                           documented_dimensions: list[str] | None = None,
                           account_shared_dimensions: list[str] | None = None) -> None:
    documented_dimensions = documented_dimensions or []
    account_shared = set(account_shared_dimensions or [])
    for dimension, limit in limits.items():
        is_local = local_guardrails and dimension not in documented_dimensions
        scopes = [f"{provider_id}:{model_id}"]
        if dimension in account_shared:
            scopes.insert(0, f"{provider_id}:account")
        for scope in scopes:
            quota_store.set_limit(
                scope, dimension, limit, windows[dimension],
                source="local_policy" if is_local else source,
                confidence="local_guardrail" if is_local else "documented",
            )



def _json_candidate(text: str) -> str:
    """Normalize a provider's fenced JSON object to the strict wire format."""
    candidate = text.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        lines = lines[1:] if lines else lines
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        candidate = "\n".join(lines).strip()
        if candidate.lower().startswith("json\n"):
            candidate = candidate[5:].strip()
    return candidate


def _is_json_object(text: str) -> bool:
    try:
        return isinstance(json.loads(_json_candidate(text)), dict)
    except (TypeError, ValueError):
        return False


def _request_timeout(budget) -> int:
    timeout = max(1, int(budget.timeout_seconds))
    deadline = getattr(budget, "deadline_monotonic", None)
    if deadline is None:
        return timeout
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise _budget_error("mission runtime deadline exhausted")
    return max(1, min(timeout, int(remaining)))


def _reset_seconds(value: str | None) -> int | None:
    if not value:
        return None
    raw = value.strip().lower()
    try:
        if raw.endswith("ms"):
            return max(1, int(float(raw[:-2]) / 1000))
        if raw.endswith("s"):
            return max(1, int(float(raw[:-1])))
        if raw.endswith("m"):
            return max(1, int(float(raw[:-1]) * 60))
        if raw.endswith("h"):
            return max(1, int(float(raw[:-1]) * 3600))
        return max(1, int(float(raw)))
    except ValueError:
        return None


def _retry_after_seconds(value: str | None, *, now: float | None = None) -> int | None:
    """Parse Retry-After delta-seconds or HTTP-date without shortening provider waits."""
    if not value or not value.strip():
        return None
    raw = value.strip()
    try:
        seconds = float(raw)
        if seconds < 0:
            return None
        return max(1, math.ceil(seconds))
    except ValueError:
        pass
    try:
        retry_at = parsedate_to_datetime(raw)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        current = datetime.fromtimestamp(time.time() if now is None else now, tz=timezone.utc)
        return max(1, math.ceil((retry_at - current).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return None


def _capture_quota_headers(quota_store, provider_id: str, model_id: str,
                           headers, *, now: float | None = None) -> int:
    """Capture standard/OpenAI-compatible rate-limit headers as live observations."""
    current = time.time() if now is None else now
    lowered = {str(k).lower(): str(v) for k, v in headers.items()}
    captured = 0
    aliases = (
        ("rpm", ("x-ratelimit-remaining-requests", "ratelimit-remaining-requests"),
         ("x-ratelimit-limit-requests", "ratelimit-limit-requests"),
         ("x-ratelimit-reset-requests", "ratelimit-reset-requests")),
        ("tpm", ("x-ratelimit-remaining-tokens", "ratelimit-remaining-tokens"),
         ("x-ratelimit-limit-tokens", "ratelimit-limit-tokens"),
         ("x-ratelimit-reset-tokens", "ratelimit-reset-tokens")),
    )
    for dimension, remaining_keys, limit_keys, reset_keys in aliases:
        remaining_raw = next((lowered[k] for k in remaining_keys if k in lowered), None)
        limit_raw = next((lowered[k] for k in limit_keys if k in lowered), None)
        reset_raw = next((lowered[k] for k in reset_keys if k in lowered), None)
        try:
            remaining = int(remaining_raw) if remaining_raw is not None else None
            limit = int(limit_raw) if limit_raw is not None else None
        except ValueError:
            continue
        reset = _reset_seconds(reset_raw)
        if remaining is None or limit is None or limit < 1 or reset is None:
            continue
        shared_dimensions = set(
            FREE_POLICIES.get(provider_id, {}).get("account_shared_dimensions", [])
        )
        scopes = [f"{provider_id}:{model_id}"]
        if dimension in shared_dimensions:
            scopes.insert(0, f"{provider_id}:account")
        for scope in scopes:
            quota_store.observe_remaining(scope, dimension, max(0, remaining), limit,
                                          current + reset, now=current)
        captured += 1
    return captured


def _safe_http_error_message(error: urllib.error.HTTPError, api_key: str) -> str:
    """Extract a short upstream diagnostic without ever echoing credentials."""
    try:
        payload = json.loads(error.read(4096))
        detail = payload.get("error", payload)
        message = None
        if isinstance(detail, dict):
            for field in ("message", "detail", "title", "type"):
                candidate = detail.get(field)
                if isinstance(candidate, str) and candidate.strip():
                    message = candidate
                    break
        if not isinstance(message, str):
            message = "upstream rejected the request"
    except Exception:
        message = "upstream rejected the request"
    if api_key:
        message = message.replace(api_key, "[redacted]")
    message = message.replace("Bearer ", "")
    return " ".join(message.split())[:240]


def _kilo_route_enabled(record: ModelRecord, env: dict | None = None) -> bool:
    """Keep Kilo inference disabled until account, free-tier and data-use terms are verified."""
    return False


def _nvidia_route_enabled(model_policy: dict | None, env: dict | None = None) -> bool:
    """NVIDIA trial inference stays off until its upstream endpoint passes a live smoke test."""
    environment = os.environ if env is None else env
    return (
        model_policy is not None
        and environment.get("NVIDIA_FREE_DATA_USE_ACCEPTED", "").lower() == "true"
        and environment.get("NVIDIA_NIM_ENDPOINT_ENABLED", "").lower() == "true"
    )


def _provider_error(message: str):
    try:
        from .repo_orchestrator import ProviderError
    except ImportError:
        from repo_orchestrator import ProviderError
    return ProviderError(message)


def _budget_error(message: str):
    try:
        from .repo_orchestrator import BudgetExceeded
    except ImportError:
        from repo_orchestrator import BudgetExceeded
    return BudgetExceeded(message)


def _fallback_output_slice(remaining_completion: int, minimum_output: int,
                          remaining_candidates: int) -> int:
    """Partition completion headroom so an ambiguous failed attempt cannot consume
    the entire role budget and starve every subsequent fallback.

    Each remaining candidate receives at least the role minimum where possible.
    A model's own max_output_tokens and live quota may reduce this slice further.
    """
    remaining = max(0, int(remaining_completion))
    minimum = max(1, int(minimum_output))
    candidates = max(1, int(remaining_candidates))
    if remaining < minimum:
        return 0
    attempts = min(candidates, max(1, remaining // minimum))
    return min(remaining, max(minimum, remaining // attempts))


def _select_provider_input_cap(context_caps: list[int], role: str) -> int:
    """Choose a shared prompt size that leaves a real fallback route.

    Specialists may maximize context for quality. The independent critic instead
    fits the smallest viable provider TPM window: a prompt sized for Cloudflare's
    larger allowance can silently remove Groq (and other lower-TPM providers)
    from the independent fallback pool before the first request is attempted.
    """
    viable = [max(0, int(value)) for value in context_caps if int(value) > 0]
    if not viable:
        return 0
    return min(viable) if role == "independent_critic" else max(viable)


def _fit_messages_to_token_cap(messages: list[dict[str, str]], token_cap: int) -> list[dict[str, str]]:
    """Reduce repository context to the largest useful payload that fits a model's live TPM headroom."""
    fitted = [dict(message) for message in messages]
    if len(fitted) < 2 or token_cap <= 0:
        return fitted
    try:
        payload = json.loads(fitted[-1]["content"])
    except (KeyError, TypeError, json.JSONDecodeError):
        return fitted
    if not isinstance(payload, dict):
        return fitted

    inventory = payload.get("repository_file_inventory")
    if isinstance(inventory, list):
        payload["repository_file_inventory"] = inventory[:160]
        payload["repository_inventory_total"] = len(inventory)

    context = payload.get("repository_context")
    if isinstance(context, list):
        context = [dict(item) for item in context if isinstance(item, dict)]
        payload["repository_context"] = context[:8]
        for item in payload["repository_context"]:
            content = item.get("content")
            if isinstance(content, str):
                item["content"] = content[:2200]

    memory = payload.get("prior_intelligence")
    if isinstance(memory, list):
        payload["prior_intelligence"] = memory[:4]

    def encode() -> str:
        return json.dumps(payload, ensure_ascii=False)

    # Trim in deterministic stages; retain file paths and evidence before prose.
    while max(1, (len(encode()) + 3) // 4) > token_cap:
        context = payload.get("repository_context")
        if isinstance(context, list) and context:
            if len(context) > 3:
                context.pop()
            else:
                changed = False
                for item in context:
                    content = item.get("content")
                    if isinstance(content, str) and len(content) > 600:
                        item["content"] = content[:max(600, len(content) // 2)]
                        changed = True
                if not changed:
                    context.pop()
            continue
        inventory = payload.get("repository_file_inventory")
        if isinstance(inventory, list) and len(inventory) > 24:
            payload["repository_file_inventory"] = inventory[:max(24, len(inventory) // 2)]
            continue
        if payload.get("prior_intelligence"):
            payload["prior_intelligence"] = []
            continue
        break

    fitted[-1]["content"] = encode()
    return fitted


class FreeOnlyGateway:
    """Discover dynamically, but dispatch only through explicit free policies."""

    QUALIFICATION_REVIEWER_PROVIDERS = frozenset({"cloudflare", "groq"})

    def __init__(self, config: dict[str, Any], *, state_dir=None,
                 qualification_mode: bool = False,
                 qualification_reviewer_provider: str | None = None):
        from pathlib import Path
        root = Path(state_dir) if state_dir else Path(__file__).resolve().parents[1] / ".git" / "geostudio-reviewer"
        root.mkdir(parents=True, exist_ok=True)
        if qualification_reviewer_provider is not None:
            qualification_reviewer_provider = str(qualification_reviewer_provider).strip().lower()
            if not qualification_mode:
                raise ValueError("reviewer provider override requires explicit qualification_mode=True")
            if qualification_reviewer_provider not in self.QUALIFICATION_REVIEWER_PROVIDERS:
                raise ValueError("reviewer provider override is not allowlisted")
        elif qualification_mode:
            raise ValueError("qualification_mode requires an explicit reviewer provider")
        self.qualification_mode = bool(qualification_mode)
        self.qualification_reviewer_provider = qualification_reviewer_provider
        self.config = config
        self.catalog = CatalogCache(root / "provider-catalog.sqlite3")
        self.quotas = QuotaStore(root / "provider-quotas.sqlite3")
        self.router = QuotaAwareRouter(self.quotas)
        self.performance = self.router.performance
        self._records: list[ModelRecord] = []
        self._last_discovery = 0.0
        self._rate_limited_until: dict[tuple[str, str], float] = {}
        self._discovery_errors: dict[str, str] = {}
        self._discovery_status: dict[str, dict[str, Any]] = {}

    def diagnostics(self) -> dict[str, Any]:
        """Return credential-safe provider discovery diagnostics for failed missions."""
        providers = {}
        for provider_id, policy in FREE_POLICIES.items():
            status = dict(self._discovery_status.get(provider_id, {}))
            if not status:
                status = {"status": "credential_missing" if not os.getenv(policy["api_key_env"], "") else "not_attempted"}
            status.setdefault("discovered_models", 0)
            status.setdefault("eligible_models", 0)
            providers[provider_id] = status
        return {
            "policy": "free_only_fail_closed",
            "provider_count": len(providers),
            "eligible_model_count": len(self._records),
            "providers": providers,
        }

    def _discover(self, *, force: bool = False) -> list[ModelRecord]:
        now = time.time()
        if self._records and not force and now - self._last_discovery < 300:
            return self._records
        records: list[ModelRecord] = []
        for provider_id, policy in FREE_POLICIES.items():
            key_env = policy["api_key_env"]
            api_key = os.getenv(key_env, "")
            if not api_key:
                self._discovery_status[provider_id] = {"status": "credential_missing"}
                continue
            self._discovery_status[provider_id] = {"status": "discovering"}
            provider_cfg = self.config.get("providers", {}).get(provider_id, {})
            base_url = provider_cfg.get("base_url", policy["base_url"])
            if provider_id == "cloudflare":
                account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
                base_url = policy["base_url"].format(account_id=account_id)
            try:
                if provider_id == "gemini":
                    discovered = discover_gemini(key_env)
                elif provider_id == "cloudflare":
                    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
                    if not account_id:
                        continue
                    search_url = (
                        "https://api.cloudflare.com/client/v4/accounts/"
                        + account_id + "/ai/models/search?task=Text%20Generation&search=glm-4.7-flash"
                    )
                    try:
                        payload = _get_json(search_url, api_key)
                    except urllib.error.HTTPError as error:
                        raise RuntimeError(
                            f"Cloudflare model catalog requires Workers AI Read (HTTP {error.code})"
                        ) from None
                    if payload.get("success") is not True:
                        raise RuntimeError("Cloudflare model catalog request failed")
                    plan_confirmed = os.getenv("CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED", "").lower() == "true"
                    if not plan_confirmed:
                        try:
                            subscriptions = _get_json(
                                "https://api.cloudflare.com/client/v4/accounts/"
                                + account_id + "/subscriptions", api_key
                            )
                        except urllib.error.HTTPError as error:
                            raise RuntimeError(
                                f"Cloudflare plan verification requires Billing Read (HTTP {error.code})"
                            ) from None
                        plan_confirmed = _cloudflare_workers_free_plan(subscriptions)
                        if not plan_confirmed:
                            raise RuntimeError(
                                "Cloudflare Workers Free plan could not be verified from Billing API: "
                                + _cloudflare_subscription_diagnostic(subscriptions)
                                + ". Confirm the account plan or set "
                                "CLOUDFLARE_WORKERS_FREE_PLAN_CONFIRMED=true only after manual verification."
                            )
                    items = payload.get("result") if isinstance(payload.get("result"), list) else payload.get("data", [])
                    discovered = []
                    catalog_items = items if isinstance(items, list) else []
                    returned_models = []
                    for item in catalog_items:
                        if not isinstance(item, dict):
                            continue
                        # Cloudflare's search API may expose an internal UUID in
                        # "id" and the routable model identifier in "name".
                        # Admit only an exact allowlisted identifier from known
                        # model-identity fields; never treat an arbitrary UUID as a model.
                        identity_fields = {
                            key: item.get(key) for key in ("name", "model", "model_id", "slug", "id")
                            if isinstance(item.get(key), str)
                        }
                        returned_models.append({
                            key: value[:160] for key, value in identity_fields.items()
                        })
                        model_id = next(
                            (value for value in identity_fields.values()
                             if value == "@cf/zai-org/glm-4.7-flash"),
                            None,
                        )
                        if model_id == "@cf/zai-org/glm-4.7-flash":
                            model_policy = policy["models"][model_id]
                            discovered.append(ModelRecord(
                                provider_id="cloudflare", model_id=model_id,
                                context_length=model_policy["context_length"],
                                max_output_tokens=model_policy["max_output_tokens"],
                                capabilities={"chat": True},
                                modalities={"input": ["text"], "output": ["text"]},
                                provider_metadata={
                                    "neurons_per_million_input": model_policy["neurons_per_million_input"],
                                    "neurons_per_million_output": model_policy["neurons_per_million_output"],
                                },
                            ))
                    if not discovered:
                        raise RuntimeError(
                            "Cloudflare model search succeeded but did not return the exact "
                            "allowlisted GLM-4.7-Flash model; returned identity fields: "
                            + repr(returned_models[:12])
                        )
                else:
                    discovered = discover_openai_compatible(provider_id, base_url, key_env)
                account_remaining = None
                account_limit = None
                if provider_id == "openrouter":
                    account = _get_json(policy["account_key_endpoint"], api_key)
                    account_data = account.get("data") if isinstance(account.get("data"), dict) else {}
                    free_usage = account_data.get("free_model_daily_requests")
                    if not isinstance(free_usage, dict):
                        raise RuntimeError("OpenRouter account free-model quota is not exposed")
                    remaining = free_usage.get("remaining")
                    limit = free_usage.get("limit")
                    if not isinstance(remaining, int) or not isinstance(limit, int) or remaining <= 0 or limit <= 0:
                        raise RuntimeError("OpenRouter free-model daily quota is exhausted or unknown")
                    account_remaining = remaining
                    account_limit = limit
            except Exception as error:
                # Never route a stale catalog or infer free access from a failed account check.
                message = str(error).replace(api_key, "[redacted]") if api_key else str(error)
                safe_error = " ".join(message.split())[:240]
                self._discovery_errors[provider_id] = safe_error
                self._discovery_status[provider_id] = {
                    "status": "catalog_error", "error": safe_error,
                    "discovered_models": 0, "eligible_models": 0,
                }
                self.catalog.invalidate(provider_id)
                continue
            self._discovery_errors.pop(provider_id, None)
            self._discovery_status[provider_id] = {
                "status": "catalog_ok", "discovered_models": len(discovered),
                "eligible_models": 0,
            }
            self.catalog.put(provider_id, discovered, fetched_at=now)
            for record in discovered:
                metadata = record.provider_metadata
                model_policy = policy.get("models", {}).get(record.model_id)
                eligible = False
                limits = dict(policy.get("limits", {}))
                windows = dict(policy.get("window_seconds", {}))
                if policy["mode"] == "allowlist":
                    eligible = model_policy is not None
                    if provider_id == "groq":
                        # Published Free Plan limits do not prove this account is on
                        # that plan. Require explicit owner confirmation before routing.
                        eligible = (
                            eligible
                            and os.getenv("GROQ_FREE_PLAN_CONFIRMED", "").lower() == "true"
                            and os.getenv("GROQ_FREE_DATA_USE_ACCEPTED", "").lower() == "true"
                        )
                    if not eligible:
                        continue
                    limits = dict(model_policy["limits"])
                    windows = dict(policy["window_seconds"])
                elif policy["mode"] == "gemini_free_tier":
                    eligible = (
                        model_policy is not None
                        and record.capabilities.get("chat") is True
                        and os.getenv("GEMINI_FREE_TIER_CONFIRMED", "").lower() == "true"
                        and os.getenv("GEMINI_FREE_DATA_USE_ACCEPTED", "").lower() == "true"
                    )
                    if not eligible:
                        continue
                    # Google publishes $0 pricing for these Free-tier models. Exact
                    # project quotas remain account-specific, so only local guardrails
                    # are enforced until the user confirms the project is on Free tier.
                    model_policy = {
                        **model_policy,
                        "context_length": record.context_length,
                        "max_output_tokens": min(
                            record.max_output_tokens or model_policy["max_output_tokens"],
                            model_policy["max_output_tokens"],
                        ),
                    }
                elif policy["mode"] == "openrouter_free_variant":
                    eligible = (
                        record.model_id.endswith(":free")
                        and _is_zero_price(record)
                        and _supports_text_chat(record)
                        and os.getenv("OPENROUTER_FREE_DATA_USE_ACCEPTED", "").lower() == "true"
                    )
                    if not eligible:
                        continue
                    limits["rpd"] = account_limit
                    windows["rpd"] = 86400
                elif policy["mode"] == "kilo_free_any_data_policy":
                    # Kilo is opt-in because upstream providers may apply separate
                    # prompt logging/data-use terms. A discovered free model is not
                    # eligible until the owner explicitly enables ENABLE_KILO_FREE.
                    eligible = _kilo_route_enabled(record)
                    if not eligible:
                        continue
                elif policy["mode"] == "nvidia_free_endpoint_allowlist":
                    eligible = _nvidia_route_enabled(model_policy)
                    if not eligible:
                        continue
                elif policy["mode"] == "cloudflare_neuron_budget":
                    eligible = (
                        model_policy is not None
                        and plan_confirmed
                    )
                    if not eligible:
                        continue
                    remaining = os.getenv("CLOUDFLARE_FREE_NEURONS_REMAINING", "")
                    if remaining.isdigit():
                        limits["neurons"] = min(10000, int(remaining))
                    if limits["neurons"] <= 0:
                        continue
                if not limits or not windows or any(d not in windows for d in limits):
                    continue
                context_length = (
                    model_policy.get("context_length") if model_policy else None
                ) or record.context_length
                max_output = (
                    model_policy.get("max_output_tokens") if model_policy else None
                ) or record.max_output_tokens
                if not isinstance(context_length, int) or context_length < 8192:
                    continue
                if not isinstance(max_output, int) or max_output < 256:
                    continue
                evidence_scope = "account" if provider_id in {"openrouter", "gemini"} else "provider_policy"
                evidence = {
                    "source": policy["source"],
                    "checked_at": now,
                    "scope": evidence_scope,
                    "model_id": record.model_id,
                    "zero_price_verified": True,
                    "account_quota_remaining": account_remaining,
                    "quota_policy": "local_guardrail" if policy.get("local_guardrails") else "provider_documented",
                }
                record = attach_eligibility(
                    record, status=VERIFIED_FREE, evidence=evidence,
                    account_access="verified",
                )
                record = ModelRecord(**{
                    **record.__dict__,
                    "availability": "available",
                    "last_successful_health_check": now,
                    "context_length": context_length,
                    "max_output_tokens": max_output,
                    "capabilities": {**record.capabilities, "chat": True},
                    "quota_limits": limits,
                })
                _register_quota_limits(
                    self.quotas, provider_id, record.model_id, limits, windows,
                    policy["source"], local_guardrails=bool(policy.get("local_guardrails")),
                    documented_dimensions=policy.get("documented_dimensions"),
                    account_shared_dimensions=policy.get("account_shared_dimensions", []),
                )
                if provider_id == "openrouter" and account_remaining is not None and account_limit:
                    # /key reports the live account-level free-model daily
                    # allowance. Store it as an observation, not as a new
                    # quota limit, so refreshes cannot double-subtract usage.
                    reset_at = (int(now // 86400) + 1) * 86400
                    for scope in (f"{provider_id}:account", f"{provider_id}:{record.model_id}"):
                        self.quotas.observe_remaining(
                            scope, "rpd", account_remaining, account_limit, reset_at,
                            source="account_api", now=now,
                        )
                records.append(record)
                self._discovery_status[provider_id]["eligible_models"] += 1
                self._discovery_status[provider_id]["status"] = "eligible"
        for provider_id, status in self._discovery_status.items():
            if status.get("status") == "catalog_ok" and status.get("eligible_models", 0) == 0:
                status["status"] = "no_eligible_models"
        self._records = records
        self._last_discovery = now
        return records

    def reject_response(self, role: str, completion, reason: str, *,
                        usage=None, details: dict[str, Any] | None = None) -> None:
        """Quarantine a provider after its JSON violates the role's semantic contract."""
        provider_id = str(getattr(completion, "provider", "") or "")
        model_id = str(getattr(completion, "model", "") or "")
        policy = FREE_POLICIES.get(provider_id)
        if not provider_id or not model_id or not policy:
            raise ValueError("contract rejection requires a known provider and model")
        endpoint = str(policy.get("base_url", "")).rstrip("/") + "/chat/completions"
        if provider_id == "cloudflare":
            endpoint = endpoint.replace("{account_id}", os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
        provider_models = [
            record for record in self._discover()
            if record.provider_id == provider_id
        ]
        model_ids = {record.model_id for record in provider_models} | {model_id}
        for candidate_model in sorted(model_ids):
            self.quotas.block_route(
                provider_id, candidate_model, endpoint, role,
                "agent_contract_invalid", 1800,
            )
        self.performance.record(
            provider_id=provider_id, model_id=model_id, task_type=role,
            latency_ms=0.0, endpoint=endpoint, status="contract_invalid",
            json_valid=True, truncated=False, useful=False,
        )
        if usage is not None:
            event = {
                "event": "agent_contract_rejected", "task": role,
                "provider": provider_id, "model": model_id,
                "reason": reason, "quarantined_models": len(model_ids),
                "quarantine_seconds": 1800,
            }
            if details:
                event["details"] = {
                    str(key): value for key, value in details.items()
                    if key in {"findings_type", "response_keys", "response_chars", "parse_error_type"}
                    and isinstance(value, (str, int, float, bool))
                }
            usage.events.append(event)

    def _healthy_records(self, role: str | None = None):
        healthy = []
        for record in self._discover():
            if self.quotas.model_blocked(record.provider_id, record.model_id):
                continue
            if role is not None:
                policy = FREE_POLICIES.get(record.provider_id, {})
                endpoint = str(policy.get("base_url", "")).rstrip("/") + "/chat/completions"
                if record.provider_id == "cloudflare":
                    endpoint = endpoint.replace("{account_id}", os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
                if self.quotas.route_blocked(
                    record.provider_id, record.model_id, endpoint, role
                ):
                    continue
            healthy.append(record)
        return healthy

    def derive_reviewer_quota_pool(self, role: str, *, estimated_prompt_tokens: int,
                                   estimated_output_tokens: int,
                                   excluded_providers: set[str] | None = None,
                                   max_runtime_seconds: int = 300) -> dict[str, Any]:
        """Derive reviewer capacity from routes that can satisfy this role now.

        A positive provider-wide quota is not enough: the model must also fit
        the reviewer's minimum context/output contract after current usage.
        The probe reservation is released immediately and never sends inference.
        """
        requirements = dict(self.config.get("roles", {}).get(role, {}).get("requirements", {}))
        records = self._healthy_records(role=role)
        excluded_providers = {str(item).lower() for item in (excluded_providers or set())}
        excluded_pairs = {
            (record.provider_id, record.model_id)
            for record in records if record.provider_id in excluded_providers
        }
        reservation = self.router.select_and_reserve(
            records, requirements,
            estimated_prompt_tokens=max(1, int(estimated_prompt_tokens)),
            estimated_output_tokens=max(1, int(estimated_output_tokens)),
            excluded_pairs=excluded_pairs,
            task_type=role,
            remaining_seconds=max(1, int(max_runtime_seconds)),
            reviewer_reserve_seconds=0,
        )
        if reservation is None:
            raise _provider_error("no independent reviewer route has current role-sized quota capacity")
        feasible_pairs = {
            (item.get("provider_id"), item.get("model_id"))
            for item in reservation.evaluations
            if item.get("feasible_before_deadline") is True
        }
        self.router.release(reservation)
        viable_records = [
            record for record in records
            if (record.provider_id, record.model_id) in feasible_pairs
            and record.provider_id not in excluded_providers
        ]
        if not viable_records:
            raise _provider_error("no independent reviewer route remains after role-sized quota filtering")
        return self.derive_quota_pool(
            viable_records, role_count=1, max_runtime_seconds=max_runtime_seconds
        )

    def derive_quota_pool(self, records, *, role_count: int,
                          max_runtime_seconds: int = 300,
                          now: float | None = None) -> dict[str, Any]:
        """Derive a mission envelope over the runtime horizon from live quotas.

        RPM/TPM are replenishing windows; RPD/TPD and Neurons are longer-lived
        account constraints. Model scopes constrain, but never multiply, the
        provider account pool.
        """
        horizon = max(1, int(max_runtime_seconds))

        current = time.time() if now is None else now

        def capacity_for(scope: str, dimensions: tuple[str, ...]) -> int | None:
            limits = self.quotas.limits(scope)
            state = self.quotas.usage(scope, now=current)
            values = []
            for dimension in dimensions:
                if dimension not in limits or dimension not in state:
                    continue
                limit = max(1, int(limits[dimension]["limit"]))
                window = max(1, int(limits[dimension]["window_seconds"]))
                snapshot = state[dimension]
                remaining = max(0, int(snapshot["remaining"]))
                reset_at = snapshot.get("observed_resets_at")
                if reset_at is None:
                    reset_at = snapshot.get("window_resets_at")
                until_reset = max(0.0, float(reset_at or (current + window)) - current)
                # Count actual resets that fall strictly inside the mission horizon.
                replenishments = (
                    1 + int((horizon - until_reset - 1e-9) // window)
                    if until_reset < horizon else 0
                )
                values.append(remaining + replenishments * limit)
            return min(values) if values else None

        def combine(account_value: int | None, model_value: int | None) -> int:
            if account_value is not None and model_value is not None:
                return min(account_value, model_value)
            if account_value is not None:
                return account_value
            if model_value is not None:
                return model_value
            return 0

        providers = sorted({record.provider_id for record in records})
        total_calls = 0
        total_tokens = 0
        effective_providers = 0
        details = []
        for provider in providers:
            account_scope = f"{provider}:account"
            account_calls = capacity_for(account_scope, ("rpm", "rpd", "rph"))
            account_tokens = capacity_for(account_scope, ("tpm", "tpd"))
            model_call_caps = []
            model_token_caps = []
            model_reports = []
            account_neurons = capacity_for(account_scope, ("neurons",))
            account_neuron_rates = []
            for record in (item for item in records if item.provider_id == provider):
                model_scope = f"{provider}:{record.model_id}"
                model_calls = capacity_for(model_scope, ("rpm", "rpd", "rph"))
                model_tokens = capacity_for(model_scope, ("tpm", "tpd"))
                calls = combine(account_calls, model_calls)
                tokens = combine(account_tokens, model_tokens)
                neuron_input = record.provider_metadata.get("neurons_per_million_input")
                neuron_output = record.provider_metadata.get("neurons_per_million_output")
                if isinstance(neuron_input, (int, float)) and isinstance(neuron_output, (int, float)):
                    model_neurons = capacity_for(model_scope, ("neurons",))
                    neuron_rate = max(float(neuron_input), float(neuron_output))
                    if neuron_rate > 0:
                        if model_neurons is not None:
                            tokens = min(tokens, int(model_neurons * 1_000_000 / neuron_rate))
                        if account_neurons is not None:
                            account_neuron_rates.append(neuron_rate)
                if model_calls is not None and model_calls > 0:
                    model_call_caps.append(model_calls)
                if tokens > 0:
                    model_token_caps.append(tokens)
                model_reports.append({
                    "model": record.model_id,
                    "calls_remaining_over_horizon": calls,
                    "tokens_remaining_over_horizon": tokens,
                    "model_limits": self.quotas.limits(model_scope),
                })
            # Model-scoped quotas may be independent. Sum those capacities,
            # then intersect with the account-wide ceiling when one exists.
            provider_calls = combine(account_calls, sum(model_call_caps) if model_call_caps else None)
            provider_tokens = combine(account_tokens, sum(model_token_caps) if model_token_caps else None)
            if account_neurons is not None and account_neuron_rates:
                # Account-level Neurons are shared across models. Convert once
                # with the most conservative per-token rate; never multiply it.
                account_neuron_tokens = int(
                    account_neurons * 1_000_000 / max(account_neuron_rates)
                )
                provider_tokens = min(provider_tokens, account_neuron_tokens)
            has_effective_capacity = provider_calls > 0 and provider_tokens > 0
            if has_effective_capacity:
                effective_providers += 1
            total_calls += max(0, provider_calls)
            total_tokens += max(0, provider_tokens)
            details.append({
                "provider": provider,
                "has_effective_capacity": has_effective_capacity,
                "account_calls_remaining_over_horizon": combine(
                    account_calls, account_calls
                ),
                "account_tokens_remaining_over_horizon": combine(
                    account_tokens, account_tokens
                ),
                "account_limits": self.quotas.limits(account_scope),
                "best_route_calls": provider_calls,
                "best_route_tokens": provider_tokens,
                "models": model_reports,
            })
        max_calls = total_calls
        if max_calls < 1 or total_tokens < 1:
            raise _provider_error("no usable free-tier quota pool remains across eligible providers")
        return {
            "max_calls": max_calls,
            "max_tokens": total_tokens,
            # Provider diversity is a runtime capability, not a catalog count.
            # Discovered providers with no request or token headroom cannot
            # be independent reviewers and must not inflate reviewer reserves.
            "provider_count": effective_providers,
            "discovered_provider_count": len(providers),
            "eligible_provider_count": len(providers),
            "effective_provider_count": effective_providers,
            "model_count": len(records),
            "horizon_seconds": horizon,
            "policy": "derived_from_live_account_model_and_windowed_quota_headroom",
            "providers": details,
        }

    def complete(self, role: str, messages: list[dict[str, str]], budget,
                 usage, exclude: set[tuple[str, str]] | None = None):
        _request_timeout(budget)
        roles = self.config.get("roles", {})
        if not isinstance(roles, dict) or role not in roles:
            raise _provider_error(f"no configured role profile: {role}")
        profile = roles[role]
        requirements = dict(profile.get("requirements", {}))
        records = self._healthy_records(role=role)
        if (self.qualification_reviewer_provider is not None
                and role == "independent_critic"):
            origin_providers = {provider for provider, _ in set(exclude or ())}
            if self.qualification_reviewer_provider in origin_providers:
                raise _provider_error("forced reviewer must differ from the finding origin provider")
            # Apply the override only after normal discovery, free-tier eligibility,
            # role quarantine and cooldown filtering. Quota reservations remain unchanged.
            records = [record for record in records
                       if record.provider_id == self.qualification_reviewer_provider]
            usage.events.append({
                "event": "reviewer_qualification_override_applied",
                "task": role, "provider": self.qualification_reviewer_provider,
                "qualification_mode": True,
            })
        if not records:
            raise _provider_error("no verified free model with known request and token quotas")
        minimum_output = max(1, int(requirements.get("min_output_tokens", 1)))
        remaining_completion = max(0, int(budget.max_completion_tokens) - usage.completion_tokens)
        if remaining_completion < minimum_output:
            raise _budget_error("remaining mission completion capacity is below the role minimum")
        # The usable input window is the intersection of live model context,
        # provider TPM headroom and the remaining mission budget. Adapt the
        # repository payload to that window instead of failing a whole role.
        context_caps = []
        for record in records:
            if (record.capabilities.get("chat") is not True
                    or int(record.context_length or 0) < int(requirements.get("min_context_tokens", 0))):
                continue
            tpm_limit = int(record.quota_limits.get("tpm", 0) or 0)
            if tpm_limit <= 0:
                continue
            remaining = tpm_limit
            for scope in (f"{record.provider_id}:account", f"{record.provider_id}:{record.model_id}"):
                quota = self.quotas.usage(scope).get("tpm")
                if isinstance(quota, dict):
                    remaining = min(remaining, int(quota.get("remaining", 0)))
            context_caps.append(min(
                max(0, remaining - minimum_output),
                max(0, int(record.context_length or 0) - minimum_output),
            ))
        provider_input_cap = _select_provider_input_cap(context_caps, role)
        mission_input_cap = min(
            budget.max_prompt_tokens - usage.prompt_tokens,
            budget.max_total_tokens - usage.prompt_tokens - usage.completion_tokens - minimum_output,
        )
        input_cap = min(provider_input_cap, mission_input_cap)
        if input_cap > 0:
            messages = _fit_messages_to_token_cap(messages, input_cap)
        prompt_text = json.dumps(messages, ensure_ascii=False)
        estimated_prompt = max(1, (len(prompt_text) + 3) // 4)
        if usage.calls >= budget.max_calls:
            raise _budget_error("mission call budget exhausted")
        if usage.prompt_tokens + estimated_prompt > budget.max_prompt_tokens:
            raise _budget_error("mission prompt-token budget exhausted after adaptive context fitting")
        if usage.completion_tokens + minimum_output > budget.max_completion_tokens:
            raise _budget_error("mission completion-token budget exhausted")
        if usage.prompt_tokens + usage.completion_tokens + estimated_prompt + minimum_output > budget.max_total_tokens:
            raise _budget_error("mission total-token budget exhausted")

        origin_pairs = set(exclude or ())
        excluded = set(origin_pairs)
        excluded.update(
            pair for pair, until in self._rate_limited_until.items() if until > time.time()
        )
        failures: dict[str, int] = {}
        if role == "independent_critic":
            # Exclude every model from the finding's originating provider, not
            # providers that merely have a different model in cooldown.
            origin_providers = {provider for provider, _ in origin_pairs}
            excluded.update(
                (record.provider_id, record.model_id)
                for record in records if record.provider_id in origin_providers
            )
            for origin_provider in origin_providers:
                failures[origin_provider] = 100
        last_error = "no verified free model with known request and token quotas"
        # Reviewer attempts must cross provider boundaries, not merely rotate
        # through sibling models from one provider. Specialists may use four routes.
        if role == "independent_critic":
            independent_provider_count = len({
                record.provider_id for record in records
                if record.provider_id not in origin_providers
            })
            max_attempts = min(independent_provider_count, 5)
        else:
            max_attempts = min(len(records), 4)

        def exclude_failed_route(record):
            excluded.add((record.provider_id, record.model_id))
            if role == "independent_critic":
                # A failed reviewer provider is not a useful alternate for the
                # same finding; skip every sibling model and move cross-provider.
                excluded.update(
                    (candidate.provider_id, candidate.model_id)
                    for candidate in records
                    if candidate.provider_id == record.provider_id
                )
        for _ in range(max_attempts):
            request_timeout = _request_timeout(budget)
            if usage.calls >= budget.max_calls:
                raise _budget_error(f"mission call budget exhausted during provider fallback: {last_error}")
            route_requirements = dict(requirements)
            remaining_completion = max(
                0, int(budget.max_completion_tokens) - usage.completion_tokens
            )
            if remaining_completion < minimum_output:
                raise _budget_error("mission completion-token budget exhausted during provider fallback")
            remaining_candidates = sum(
                1 for candidate in records
                if (candidate.provider_id, candidate.model_id) not in excluded
            )
            attempt_output_budget = _fallback_output_slice(
                remaining_completion, minimum_output, remaining_candidates
            )
            if attempt_output_budget < minimum_output:
                raise _budget_error("no completion-token slice remains for a viable provider fallback")
            reservation = self.router.select_and_reserve(
                records, route_requirements, estimated_prompt_tokens=estimated_prompt,
                estimated_output_tokens=attempt_output_budget, excluded_pairs=excluded,
                provider_failures=failures, task_type=role,
                remaining_seconds=(max(0.0, budget.deadline_monotonic-time.monotonic())
                                   if getattr(budget, "deadline_monotonic", None) is not None else None),
                reviewer_reserve_seconds=(reviewer_deadline_reserve_seconds(role, budget.timeout_seconds)
                                          if getattr(budget, "deadline_monotonic", None) is not None else 0),
            )
            if reservation is None:
                raise _provider_error(last_error)
            record = reservation.record
            trace_context = getattr(usage, "trace_context", None)
            if not isinstance(trace_context, dict):
                trace_context = {}
                usage.trace_context = trace_context
            attempt_number = int(trace_context.get("attempt_count", 0)) + 1
            trace_context["attempt_count"] = attempt_number
            attempt_id = uuid.uuid4().hex
            trace_context["last_attempt_id"] = attempt_id
            trace_context["last_attempt"] = attempt_number
            selected_eval = next((item for item in reservation.evaluations
                                  if item["provider_id"] == record.provider_id and item["model_id"] == record.model_id), {})
            route_events = [
                {"event": "route_candidate_evaluated", "task": role,
                 "candidates": reservation.evaluations},
                *[{"event": "route_rejected", "task": role,
                   "provider": item["provider_id"], "model": item["model_id"],
                   "reason": item["decision"], "score": item["score"]}
                  for item in reservation.evaluations
                  if item["provider_id"] != record.provider_id or item["model_id"] != record.model_id],
                {"event": "route_selected", "task": role,
                 "provider": record.provider_id, "model": record.model_id,
                 "reason": "highest_adaptive_score_among_quota_and_deadline_feasible_routes",
                 "score": selected_eval.get("score"), "components": selected_eval.get("components"),
                 "quota_confidence": "observed_or_configured_policy"},
            ]
            reviewer_reserve = 0.0
            if getattr(budget, "deadline_monotonic", None) is not None:
                remaining_for_call = max(0.0, budget.deadline_monotonic-time.monotonic())
                reviewer_reserve = reviewer_deadline_reserve_seconds(role, budget.timeout_seconds)
                history = self.performance.stats(record.provider_id, record.model_id, role)
                adaptive_timeout = self.router.scorer.adaptive_timeout(
                    configured_seconds=request_timeout, remaining_seconds=remaining_for_call,
                    reviewer_reserve_seconds=reviewer_reserve,
                    latency_p95_ms=history.get("latency_p95_ms"))
                if adaptive_timeout < 1:
                    self.router.release(reservation)
                    usage.events.append({"event": "quota_reservation_released", "task": role,
                                         "provider": record.provider_id, "model": record.model_id,
                                         "reason": "deadline_or_reviewer_reserve"})
                    raise _budget_error("insufficient mission time after reviewer reserve")
                request_timeout = adaptive_timeout
            reservation_events = [
                {"event": "quota_reservation_created", "task": role,
                 "provider": record.provider_id, "model": record.model_id,
                 "reservation_count": len(reservation.reservation_ids),
                 "reserved_output_tokens": reservation.output_tokens},
                {"event": "reviewer_reserve_adjusted", "task": role,
                 "reserved_seconds": reviewer_reserve,
                 "reason": "protected_independent_critic_deadline_window"},
            ]
            policy = FREE_POLICIES[record.provider_id]
            key = os.getenv(policy["api_key_env"], "")
            request_output_limit = reservation.output_tokens
            request_body = _build_request_body(record, messages, request_output_limit)
            if record.provider_id == "openrouter":
                # Never allow OpenRouter to choose a paid route or a provider
                # whose data-collection policy is incompatible with the project.
                request_body["provider"] = {"data_collection": "allow"}
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "GeoStudio-FreeOnly-Orchestrator",
            }
            if not policy.get("anonymous_inference"):
                headers["Authorization"] = "Bearer " + key
            endpoint_base = policy["base_url"]
            if record.provider_id == "cloudflare":
                account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
                if not account_id:
                    self.router.release(reservation)
                    raise _provider_error("Cloudflare account ID is required for Workers AI inference")
                endpoint_base = endpoint_base.format(account_id=account_id)
            request = urllib.request.Request(
                endpoint_base.rstrip("/") + "/chat/completions",
                data=json.dumps(request_body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            request_started = False
            request_started_at = time.monotonic()
            usage.events.append(_dispatch_trace_event(
                usage, event="dispatch_started", role=role, record=record,
                attempt_id=attempt_id, attempt=attempt_number, status="started",
                reserved_output_tokens=request_output_limit,
            ))
            try:
                usage.calls += 1
                request_started = True
                with urllib.request.urlopen(request, timeout=request_timeout) as response:
                    response_headers = response.headers
                    response_body = response.read(4_000_000)
                try:
                    payload = json.loads(response_body)
                except json.JSONDecodeError as error:
                    raise ProviderResponseError(
                        f"provider returned invalid JSON response (line={error.lineno}, "
                        f"column={error.colno}, body_bytes={len(response_body)})"
                    ) from error
                try:
                    text, choice = _extract_chat_completion(payload)
                except ValueError as error:
                    shape = _chat_completion_response_shape(payload)
                    raise ProviderResponseError(
                        f"{error}; response_shape={json.dumps(shape, sort_keys=True)}"
                    ) from error
                token_usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
                prompt_tokens = token_usage.get("prompt_tokens")
                completion_tokens = token_usage.get("completion_tokens")
                prompt_tokens = prompt_tokens if isinstance(prompt_tokens, int) and prompt_tokens >= 0 else estimated_prompt
                completion_tokens = completion_tokens if isinstance(completion_tokens, int) and completion_tokens >= 0 else max(1, (len(text) + 3) // 4)
                self.router.settle(reservation, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
                _capture_quota_headers(self.quotas, record.provider_id, record.model_id,
                                       response_headers)
                self.quotas.clear_model_block(record.provider_id, record.model_id)
                self.quotas.clear_route_block(
                    record.provider_id, record.model_id,
                    endpoint_base.rstrip("/") + "/chat/completions", role
                )
                usage.prompt_tokens += prompt_tokens
                usage.completion_tokens += completion_tokens
                incomplete_details = choice.get("incomplete_details")
                finish_reason = choice.get("finish_reason") or (
                    "length" if (
                        isinstance(incomplete_details, dict)
                        and incomplete_details.get("reason") in {"max_output_tokens", "max_tokens"}
                    ) or choice.get("status") == "incomplete" else None
                )
                json_valid = _is_json_object(text)
                if json_valid:
                    # _is_json_object accepts fenced JSON; return the exact
                    # normalized payload that the orchestrator's strict parser consumes.
                    text = _json_candidate(text)
                self.performance.record(
                    provider_id=record.provider_id, model_id=record.model_id, task_type=role,
                    latency_ms=(time.monotonic()-request_started_at)*1000,
                    endpoint=endpoint_base.rstrip("/")+"/chat/completions", prompt_chars=len(prompt_text),
                    requested_output_tokens=request_output_limit,
                    input_tokens_actual=(prompt_tokens if isinstance(token_usage.get("prompt_tokens"), int) else None),
                    output_tokens_actual=(completion_tokens if isinstance(token_usage.get("completion_tokens"), int) else None),
                    input_tokens_estimated=(None if isinstance(token_usage.get("prompt_tokens"), int) else estimated_prompt),
                    output_tokens_estimated=(None if isinstance(token_usage.get("completion_tokens"), int) else max(1,(len(text)+3)//4)),
                    status=("success" if json_valid and finish_reason != "length" else "invalid_response"),
                    json_valid=json_valid, truncated=(finish_reason == "length"),
                    useful=(json_valid and finish_reason != "length"))
                if finish_reason == "length" or not json_valid:
                    output_status = "output_truncated" if finish_reason == "length" else "invalid_json_output"
                    usage.events.append({
                        "role": role, "provider": record.provider_id, "model": record.model_id,
                        "status": output_status, "finish_reason": finish_reason,
                        "requested_output_tokens": request_output_limit,
                        "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                    })
                    if output_status == "invalid_json_output":
                        # A role-specific prompt/response mismatch must not poison
                        # the same model for unrelated roles. Quarantine this route
                        # for this role, matching HTTP/transport failure semantics.
                        self.quotas.block_route(
                            record.provider_id, record.model_id,
                            endpoint_base.rstrip("/") + "/chat/completions",
                            role, output_status, 1800,
                        )
                        usage.events.append({
                            "event": "route_quarantined", "task": role,
                            "provider": record.provider_id, "model": record.model_id,
                            "reason": output_status, "quarantine_seconds": 1800,
                        })
                    else:
                        # Truncation is a model output-capacity issue, not a bad
                        # endpoint, so retain the model-level cooldown.
                        self.quotas.block_model(
                            record.provider_id, record.model_id, output_status, 1800
                        )
                    usage.events.append(_dispatch_trace_event(
                        usage, event="dispatch_failed", role=role, record=record,
                        attempt_id=attempt_id, attempt=attempt_number, status="failed",
                        error_type="ProviderResponseError",
                        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                        reserved_output_tokens=request_output_limit,
                    ))
                    usage.events.append({"event": "dispatch_retried", "task": role,
                                         "provider": record.provider_id, "model": record.model_id,
                                         "reason": output_status, "quarantine_seconds": 1800})
                    usage.events.extend(route_events)
                    usage.events.extend(reservation_events)
                    exclude_failed_route(record)
                    failures[record.provider_id] = failures.get(record.provider_id, 0) + 1
                    last_error = f"{record.provider_id}/{record.model_id}: {output_status}"
                    continue
                usage.events.append({
                    "role": role, "provider": record.provider_id, "model": record.model_id,
                    "status": "success", "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens, "finish_reason": finish_reason,
                    "requested_output_tokens": request_output_limit,
                })
                usage.events.append({"event": "dispatch_completed", "task": role,
                                     "provider": record.provider_id, "model": record.model_id,
                                     "latency_ms": (time.monotonic()-request_started_at)*1000})
                usage.events.extend(route_events)
                usage.events.extend(reservation_events)
                try:
                    from .repo_orchestrator import Completion
                except ImportError:
                    from repo_orchestrator import Completion
                return Completion(text, record.provider_id, record.model_id, prompt_tokens, completion_tokens)
            except urllib.error.HTTPError as error:
                usage.events.append(_dispatch_trace_event(
                    usage, event="dispatch_failed", role=role, record=record,
                    attempt_id=attempt_id, attempt=attempt_number, status="failed",
                    http_status=error.code, error_type="HTTPError",
                    prompt_tokens=(estimated_prompt if error.code >= 500 else None),
                    completion_tokens=(request_output_limit if error.code >= 500 else None),
                    reserved_output_tokens=request_output_limit,
                ))
                usage.events.extend(route_events)
                usage.events.extend(reservation_events)
                usage.events.append({"event": "dispatch_retried", "task": role,
                                     "provider": record.provider_id, "model": record.model_id,
                                     "reason": "http_error", "http_status": error.code})
                self.performance.record(provider_id=record.provider_id, model_id=record.model_id,
                    task_type=role, latency_ms=(time.monotonic()-request_started_at)*1000,
                    endpoint=endpoint_base.rstrip("/")+"/chat/completions", prompt_chars=len(prompt_text),
                    requested_output_tokens=request_output_limit, status="http_error", http_status=error.code,
                    input_tokens_estimated=estimated_prompt if request_started else None)
                retry_after = error.headers.get("Retry-After") if error.headers else None
                provider_message = _safe_http_error_message(error, key)
                if error.code == 429:
                    # Count the rejected request conservatively and cool down only
                    # this provider/model pair; sibling free models may still work.
                    self.router.settle(reservation, prompt_tokens=0, completion_tokens=0)
                    if error.headers:
                        _capture_quota_headers(self.quotas, record.provider_id, record.model_id,
                                               error.headers)
                    parsed_retry_after = _retry_after_seconds(retry_after)
                    cooldown_seconds = parsed_retry_after if parsed_retry_after is not None else 60
                    self._rate_limited_until[(record.provider_id, record.model_id)] = (
                        time.time() + cooldown_seconds
                    )
                    self.quotas.block_model(
                        record.provider_id, record.model_id, "rate_limited", cooldown_seconds
                    )
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "rate_limited",
                                         "retry_after": retry_after,
                                         "provider_message": provider_message,
                                         "cooldown_seconds": cooldown_seconds})
                elif error.code >= 500:
                    self.quotas.block_model(
                        record.provider_id, record.model_id, "upstream_5xx", 60
                    )
                    # Upstream failures can occur after inference was accepted.
                    self.router.settle(
                        reservation, prompt_tokens=estimated_prompt,
                        completion_tokens=request_output_limit,
                    )
                    if error.headers:
                        _capture_quota_headers(self.quotas, record.provider_id, record.model_id,
                                               error.headers)
                    usage.prompt_tokens += estimated_prompt
                    usage.completion_tokens += request_output_limit
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "ambiguous_provider_failure",
                                         "http_status": error.code,
                                         "provider_message": provider_message})
                else:
                    self.router.release(reservation)
                    if error.headers:
                        _capture_quota_headers(self.quotas, record.provider_id, record.model_id,
                                               error.headers)
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "provider_error",
                                         "http_status": error.code,
                                         "provider_message": provider_message})
                if error.code == 404:
                    self.quotas.block_model(
                        record.provider_id, record.model_id, "http_404_model_unavailable", 21600
                    )
                elif error.code == 400 and (
                    "requires a non-empty 'tools' array" in provider_message.lower()
                    or "can only respond with a tool choice" in provider_message.lower()
                ):
                    self.quotas.block_model(
                        record.provider_id, record.model_id, "plain_chat_unsupported", 30 * 86400
                    )
                # HTTP failures must participate in the same role-scoped route
                # quarantine as malformed bodies and transport failures. Model-level
                # cooldowns above remain useful for 429/5xx, but must not be the
                # only protection: a bad endpoint must not be retried by this role.
                http_quarantine_seconds = (
                    cooldown_seconds if error.code == 429
                    else (60 if error.code >= 500 else 300)
                )
                self.quotas.block_route(
                    record.provider_id, record.model_id,
                    endpoint_base.rstrip("/") + "/chat/completions",
                    role, f"http_{error.code}", http_quarantine_seconds,
                )
                usage.events.append({
                    "event": "route_quarantined", "task": role,
                    "provider": record.provider_id, "model": record.model_id,
                    "reason": f"http_{error.code}",
                    "quarantine_seconds": http_quarantine_seconds,
                })
                exclude_failed_route(record)
                failures[record.provider_id] = failures.get(record.provider_id, 0) + 1
                last_error = f"{record.provider_id}/{record.model_id}: HTTP {error.code} ({provider_message})"
            except Exception as error:
                usage.events.append(_dispatch_trace_event(
                    usage, event="dispatch_failed", role=role, record=record,
                    attempt_id=attempt_id, attempt=attempt_number, status="failed",
                    error_type=type(error).__name__,
                    prompt_tokens=(estimated_prompt if request_started else None),
                    completion_tokens=(request_output_limit if request_started else None),
                    reserved_output_tokens=request_output_limit,
                ))
                usage.events.extend(route_events)
                usage.events.extend(reservation_events)
                timed_out = isinstance(error, TimeoutError) or "timeout" in type(error).__name__.lower() or "timed out" in str(getattr(error, "reason", "")).lower()
                usage.events.append({
                    "event": "dispatch_timeout" if timed_out else "dispatch_retried",
                    "task": role, "provider": record.provider_id,
                    "model": record.model_id, "reason": type(error).__name__,
                    "error_message": str(error)[:500],
                    "request_started": request_started,
                    "traceback": traceback.format_exc()[-3000:],
                })
                self.performance.record(provider_id=record.provider_id, model_id=record.model_id,
                    task_type=role, latency_ms=(time.monotonic()-request_started_at)*1000,
                    endpoint=endpoint_base.rstrip("/")+"/chat/completions", prompt_chars=len(prompt_text),
                    requested_output_tokens=request_output_limit,
                    status=("timeout" if isinstance(error, TimeoutError) or "timeout" in type(error).__name__.lower() else "transport_or_response_error"),
                    input_tokens_estimated=estimated_prompt if request_started else None,
                    output_tokens_estimated=request_output_limit if request_started else None)
                # A timeout or malformed response can happen after the provider
                # has processed and billed the request. Consume the full
                # reservation conservatively rather than creating quota headroom.
                if request_started:
                    self.router.settle(
                        reservation, prompt_tokens=estimated_prompt,
                        completion_tokens=request_output_limit,
                    )
                    usage.prompt_tokens += estimated_prompt
                    usage.completion_tokens += request_output_limit
                else:
                    self.router.release(reservation)
                quarantine_seconds = (
                    3600 if isinstance(error, ProviderResponseError)
                    else (120 if timed_out else 300)
                )
                route_reason = (
                    "invalid_provider_response" if isinstance(error, ProviderResponseError)
                    else ("timeout" if timed_out else "transport_or_response_error")
                )
                self.quotas.block_route(
                    record.provider_id, record.model_id,
                    endpoint_base.rstrip("/") + "/chat/completions",
                    role, route_reason, quarantine_seconds,
                )
                if isinstance(error, ValueError) and not isinstance(error, ProviderResponseError):
                    # A programming/configuration ValueError is not a provider
                    # outage and must remain visible to the smoke test.
                    usage.events.append({
                        "event": "dispatch_software_error",
                        "task": role, "provider": record.provider_id,
                        "model": record.model_id, "error_type": type(error).__name__,
                        "error_message": str(error)[:500],
                        "traceback": traceback.format_exc()[-3000:],
                    })
                    raise
                exclude_failed_route(record)
                failures[record.provider_id] = failures.get(record.provider_id, 0) + 1
                last_error = f"{record.provider_id}/{record.model_id}: {type(error).__name__}"
                # A malformed response is a failed route, never a successful review.
                # The bounded loop above permits exactly one alternate independent route.
        raise _provider_error(last_error)
