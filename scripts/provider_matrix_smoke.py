#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded sequential real-inference matrix for active free providers."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import repo_orchestrator as runtime
from scripts.free_only_gateway import FreeOnlyGateway

# Three provider routes are required only when a maintainer explicitly opts into the live matrix.
# FreeOnlyGateway still enforces account-specific free-tier eligibility before every probe.
# OpenRouter remains optional; Kilo is excluded because free inference eligibility is unproven.
# NVIDIA remains disabled after its NIM function returned HTTP 400 DEGRADED.
REQUIRED_PROVIDER_ORDER = ("groq", "gemini", "cloudflare")
OPTIONAL_PROVIDER_ORDER = ("openrouter",)
PROBE_PROVIDER_ORDER = REQUIRED_PROVIDER_ORDER + OPTIONAL_PROVIDER_ORDER
DISABLED_PROVIDER_REASONS = {
    "kilo": "Disabled: free-tier inference eligibility is not demonstrated; no Kilo inference probe is permitted.",
    "nvidia": "Temporarily disabled: NVIDIA NIM returned HTTP 400, Function DEGRADED; re-enable only after a successful manual smoke test."
}


def _probe_provider(provider: str, gateway: FreeOnlyGateway) -> dict:
    usage = runtime.Usage()
    budget = runtime.Budget(
        max_calls=2, max_prompt_tokens=256, max_completion_tokens=600,
        max_total_tokens=856, timeout_seconds=45,
    )
    try:
        completion = gateway.complete(
            "independent_critic",
            [
                {"role": "system", "content": "Return one JSON object only. Do not use markdown."},
                {"role": "user", "content": (
                    'Return {"status":"ok","provider":"'
                    + provider + '","check":"sequential-free-inference-matrix"}'
                )},
            ],
            budget,
            usage,
        )
        parsed = runtime.parse_json_object(completion.text)
        if parsed.get("status") != "ok":
            raise ValueError("provider response did not satisfy the JSON status contract")
        return {
            "provider": provider,
            "model": completion.model,
            "status": "success",
            "calls": usage.calls,
            "prompt_tokens": completion.prompt_tokens,
            "completion_tokens": completion.completion_tokens,
            "json_valid": True,
        }
    except Exception as error:
        return {
            "provider": provider,
            "status": "inference_failed",
            "error_type": type(error).__name__,
            "detail": " ".join(str(error).split())[:240],
            "provider_events": usage.events,
        }


def _run_probes_sequential(providers, probe_gateways):
    """Run one provider probe at a time, preserving the requested order."""
    results = {}
    for provider in providers:
        gateway = probe_gateways.get(provider)
        if gateway is not None:
            results[provider] = _probe_provider(provider, gateway)
    return results


def main() -> int:
    config = runtime.load_config()
    config["roles"]["independent_critic"]["max_completion_tokens"] = 600
    state_dir = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-live-validation"
    state_dir.mkdir(parents=True, exist_ok=True)
    discovery_gateway = FreeOnlyGateway(config, state_dir=state_dir)
    candidates = discovery_gateway._discover(force=True)
    by_provider = {
        provider: [record for record in candidates if record.provider_id == provider]
        for provider in PROBE_PROVIDER_ORDER
    }
    # This is an isolated connectivity acceptance run, not a continuation of
    # a previous mission. Clear stale per-model cooldowns in its private ledger
    # so the probe can verify current provider availability independently.
    quarantined_before_probe = {}
    for provider, provider_records in by_provider.items():
        quarantined_before_probe[provider] = [
            record.model_id for record in provider_records
            if discovery_gateway.quotas.model_blocked(provider, record.model_id)
        ]
        for record in provider_records:
            discovery_gateway.quotas.clear_model_block(provider, record.model_id)

    matrix = {
        "required_providers": list(REQUIRED_PROVIDER_ORDER),
        "optional_providers": list(OPTIONAL_PROVIDER_ORDER),
        "disabled_providers": DISABLED_PROVIDER_REASONS,
        "concurrency_mode": "sequential",
        "max_parallel_probes": 1,
        "eligible_before_inference": {
            provider: [record.model_id for record in by_provider[provider]]
            for provider in PROBE_PROVIDER_ORDER
        },
        "quota_registration": {
            provider: {
                "account_limits": discovery_gateway.quotas.limits(f"{provider}:account"),
                "first_model_limits": (
                    discovery_gateway.quotas.limits(
                        f"{provider}:{by_provider[provider][0].model_id}"
                    ) if by_provider[provider] else {}
                ),
            }
            for provider in PROBE_PROVIDER_ORDER
        },
        "discovery_errors": discovery_gateway._discovery_errors,
        "quarantined_before_probe": quarantined_before_probe,
        "probes": [],
        "paid_fallback_enabled": False,
    }

    # Create isolated gateway instances and probe providers one at a time,
    # sharing the transactional SQLite quota ledger without quota competition.
    # Each instance is restricted to one provider so no cross-provider fallback
    # can disguise a broken endpoint.
    probe_gateways = {}
    probe_results = {}
    for provider in PROBE_PROVIDER_ORDER:
        provider_records = by_provider[provider]
        if not provider_records:
            probe_results[provider] = {
                "provider": provider,
                "status": "skipped",
                "skip_reason": "No currently verified free route or provider credentials; no inference request was attempted.",
                "detail": (
                    "No currently verified free route; check the explicit account-tier "
                    "confirmation and the provider discovery diagnostics."
                ),
            }
            continue
        probe_gateway = FreeOnlyGateway(config, state_dir=state_dir)
        probe_gateway._records = provider_records
        probe_gateway._last_discovery = time.time()
        probe_gateways[provider] = probe_gateway

    # Provider probes share one account quota ledger and must never compete.
    probe_results.update(_run_probes_sequential(PROBE_PROVIDER_ORDER, probe_gateways))

    matrix["probes"] = [probe_results[provider] for provider in PROBE_PROVIDER_ORDER]
    successful = [
        item["provider"] for item in matrix["probes"]
        if item.get("status") == "success"
    ]
    successful_required = [p for p in successful if p in REQUIRED_PROVIDER_ORDER]
    successful_optional = [p for p in successful if p in OPTIONAL_PROVIDER_ORDER]
    matrix["successful_providers"] = successful
    matrix["successful_provider_count"] = len(successful)
    matrix["successful_required_providers"] = successful_required
    matrix["successful_optional_providers"] = successful_optional
    matrix["all_required_functional"] = len(successful_required) == len(REQUIRED_PROVIDER_ORDER)
    matrix["timestamp_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    output = json.dumps(matrix, indent=2)
    print(output, flush=True)
    result_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-provider-matrix.json"
    result_path.write_text(output + "\n", encoding="utf-8")
    if not matrix["all_required_functional"]:
        raise RuntimeError(
            "required free-inference provider matrix failed: "
            + ", ".join(
                item["provider"] + "=" + item["status"]
                for item in matrix["probes"] if item["provider"] in REQUIRED_PROVIDER_ORDER
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
