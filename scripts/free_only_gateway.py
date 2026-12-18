#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Free-only OpenAI-compatible inference gateway for the reviewer orchestrator.

Only provider/model combinations with published free-plan limits are enabled.
Unknown pricing, account tier, model eligibility, or quota dimensions fail closed.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

try:
    from .provider_catalog import (
        CatalogCache, ModelRecord, QuotaAwareRouter, VERIFIED_FREE,
        attach_eligibility, discover_openai_compatible,
    )
    from .quota_scheduler import QuotaStore
except ImportError:
    from provider_catalog import (
        CatalogCache, ModelRecord, QuotaAwareRouter, VERIFIED_FREE,
        attach_eligibility, discover_openai_compatible,
    )
    from quota_scheduler import QuotaStore


# Groq Free Plan limits for these models (per model, organization scope).
# Source: https://console.groq.com/docs/rate-limits
# Deliberately excludes paid/enterprise models and every provider whose free
# account/model/token limits have not been independently established.
FREE_POLICIES: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "source": "https://console.groq.com/docs/rate-limits",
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
}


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


class FreeOnlyGateway:
    """Discover dynamically, but dispatch only through explicit free policies."""

    def __init__(self, config: dict[str, Any], *, state_dir=None):
        from pathlib import Path
        root = Path(state_dir) if state_dir else Path(__file__).resolve().parents[1] / ".git" / "geostudio-reviewer"
        root.mkdir(parents=True, exist_ok=True)
        self.config = config
        self.catalog = CatalogCache(root / "provider-catalog.sqlite3")
        self.quotas = QuotaStore(root / "provider-quotas.sqlite3")
        self.router = QuotaAwareRouter(self.quotas)
        self._records: list[ModelRecord] = []
        self._last_discovery = 0.0

    def _discover(self, *, force: bool = False) -> list[ModelRecord]:
        now = time.time()
        if self._records and not force and now - self._last_discovery < 300:
            return self._records
        records: list[ModelRecord] = []
        for provider_id, policy in FREE_POLICIES.items():
            key_env = policy["api_key_env"]
            if not os.getenv(key_env):
                continue
            provider_cfg = self.config.get("providers", {}).get(provider_id, {})
            base_url = provider_cfg.get("base_url", policy["base_url"])
            try:
                discovered = discover_openai_compatible(provider_id, base_url, key_env)
            except Exception:
                # A failed catalogue must never cause a stale route to be used.
                self.catalog.invalidate(provider_id)
                continue
            self.catalog.put(provider_id, discovered, fetched_at=now)
            for record in discovered:
                model_policy = policy["models"].get(record.model_id)
                if not model_policy:
                    continue
                limits = model_policy["limits"]
                evidence = {
                    "source": policy["source"],
                    "checked_at": now,
                    "scope": "provider_policy",
                    "account_payment_method": "not_configured_by_user",
                    "model_id": record.model_id,
                }
                record = attach_eligibility(
                    record, status=VERIFIED_FREE, evidence=evidence,
                    account_access="verified",
                )
                record = ModelRecord(**{
                    **record.__dict__,
                    "availability": "available",
                    "last_successful_health_check": now,
                    "context_length": model_policy["context_length"],
                    "max_output_tokens": model_policy["max_output_tokens"],
                    "capabilities": {**record.capabilities, "chat": True},
                    "quota_limits": limits,
                })
                account_scope = f"{provider_id}:account"
                model_scope = f"{provider_id}:{record.model_id}"
                for scope in (account_scope, model_scope):
                    for dimension, limit in limits.items():
                        self.quotas.set_limit(
                            scope, dimension, limit,
                            policy["window_seconds"][dimension],
                            source=policy["source"], confidence="documented",
                        )
                records.append(record)
        self._records = records
        self._last_discovery = now
        return records

    def complete(self, role: str, messages: list[dict[str, str]], budget,
                 usage, exclude: set[tuple[str, str]] | None = None):
        roles = self.config.get("roles", {})
        if not isinstance(roles, dict) or role not in roles:
            raise _provider_error(f"no configured role profile: {role}")
        profile = roles[role]
        requirements = dict(profile.get("requirements", {}))
        output_limit = min(
            int(profile.get("max_completion_tokens", budget.max_completion_tokens)),
            int(budget.max_completion_tokens),
        )
        prompt_text = json.dumps(messages, ensure_ascii=False)
        estimated_prompt = max(1, (len(prompt_text) + 3) // 4)
        if usage.calls >= budget.max_calls:
            raise _budget_error("mission call budget exhausted")
        if usage.prompt_tokens + estimated_prompt > budget.max_prompt_tokens:
            raise _budget_error("mission prompt-token budget exhausted")
        if usage.completion_tokens + output_limit > budget.max_completion_tokens:
            raise _budget_error("mission completion-token budget exhausted")
        if usage.prompt_tokens + usage.completion_tokens + estimated_prompt + output_limit > budget.max_total_tokens:
            raise _budget_error("mission total-token budget exhausted")

        records = self._discover()
        excluded = set(exclude or ())
        failures: dict[str, int] = {}
        last_error = "no verified free model with known request and token quotas"
        for _ in range(len(records)):
            if usage.calls >= budget.max_calls:
                raise _budget_error("mission call budget exhausted during provider fallback")
            reservation = self.router.select_and_reserve(
                records, requirements, estimated_prompt_tokens=estimated_prompt,
                estimated_output_tokens=output_limit, excluded_pairs=excluded,
                provider_failures=failures,
            )
            if reservation is None:
                raise _provider_error(last_error)
            record = reservation.record
            policy = FREE_POLICIES[record.provider_id]
            key = os.getenv(policy["api_key_env"], "")
            request_body = {
                "model": record.model_id,
                "messages": messages,
                "max_tokens": output_limit,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "stream": False,
            }
            request = urllib.request.Request(
                policy["base_url"].rstrip("/") + "/chat/completions",
                data=json.dumps(request_body).encode("utf-8"),
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "GeoStudio-FreeOnly-Orchestrator",
                },
                method="POST",
            )
            request_started = False
            try:
                usage.calls += 1
                request_started = True
                with urllib.request.urlopen(request, timeout=budget.timeout_seconds) as response:
                    payload = json.loads(response.read(4_000_000))
                choice = payload.get("choices", [{}])[0]
                text = choice.get("message", {}).get("content")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("provider returned no assistant text")
                token_usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
                prompt_tokens = token_usage.get("prompt_tokens")
                completion_tokens = token_usage.get("completion_tokens")
                prompt_tokens = prompt_tokens if isinstance(prompt_tokens, int) and prompt_tokens >= 0 else estimated_prompt
                completion_tokens = completion_tokens if isinstance(completion_tokens, int) and completion_tokens >= 0 else max(1, (len(text) + 3) // 4)
                self.router.settle(reservation, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
                usage.prompt_tokens += prompt_tokens
                usage.completion_tokens += completion_tokens
                usage.events.append({
                    "role": role, "provider": record.provider_id, "model": record.model_id,
                    "status": "success", "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                })
                try:
                    from .repo_orchestrator import Completion
                except ImportError:
                    from repo_orchestrator import Completion
                return Completion(text, record.provider_id, record.model_id, prompt_tokens, completion_tokens)
            except urllib.error.HTTPError as error:
                retry_after = error.headers.get("Retry-After") if error.headers else None
                if error.code == 429:
                    # Count the rejected request conservatively; do not assume 429s
                    # are free of request-quota impact.
                    self.router.settle(reservation, prompt_tokens=0, completion_tokens=0)
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "rate_limited",
                                         "retry_after": retry_after})
                elif error.code >= 500:
                    # Upstream failures can occur after inference was accepted.
                    self.router.settle(
                        reservation, prompt_tokens=estimated_prompt,
                        completion_tokens=output_limit,
                    )
                    usage.prompt_tokens += estimated_prompt
                    usage.completion_tokens += output_limit
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "ambiguous_provider_failure",
                                         "http_status": error.code})
                else:
                    self.router.release(reservation)
                    usage.events.append({"role": role, "provider": record.provider_id,
                                         "model": record.model_id, "status": "provider_error",
                                         "http_status": error.code})
                excluded.add((record.provider_id, record.model_id))
                failures[record.provider_id] = failures.get(record.provider_id, 0) + 1
                last_error = f"{record.provider_id}/{record.model_id}: HTTP {error.code}"
            except Exception as error:
                # A timeout or malformed response can happen after the provider
                # has processed and billed the request. Consume the full
                # reservation conservatively rather than creating quota headroom.
                if request_started:
                    self.router.settle(
                        reservation, prompt_tokens=estimated_prompt,
                        completion_tokens=output_limit,
                    )
                    usage.prompt_tokens += estimated_prompt
                    usage.completion_tokens += output_limit
                else:
                    self.router.release(reservation)
                excluded.add((record.provider_id, record.model_id))
                failures[record.provider_id] = failures.get(record.provider_id, 0) + 1
                last_error = f"{record.provider_id}/{record.model_id}: {type(error).__name__}"
        raise _provider_error(last_error)
