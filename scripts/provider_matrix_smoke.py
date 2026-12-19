#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded sequential real-inference matrix for the five required free providers."""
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

# Keep the requested providers first; OpenRouter remains optional and is not
# counted toward the five-provider acceptance gate.
# Both live validation phases intentionally share one SQLite quota ledger.
REQUIRED_PROVIDER_ORDER = ("groq", "kilo", "nvidia", "gemini", "cloudflare")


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
        for provider in REQUIRED_PROVIDER_ORDER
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
        "concurrency_mode": "sequential",
        "max_parallel_probes": 1,
        "eligible_before_inference": {
            provider: [record.model_id for record in by_provider[provider]]
            for provider in REQUIRED_PROVIDER_ORDER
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
            for provider in REQUIRED_PROVIDER_ORDER
        },
        "discovery_errors": discovery_gateway._discovery_errors,
        "quarantined_before_probe": quarantined_before_probe,
        "probes": [],
        "paid_fallback_enabled": False,
    }

    # Create isolated gateway instances sequentially (sharing the transactional
    # SQLite quota ledger), then dispatch all eligible providers concurrently.
    # Each instance is restricted to one provider so no cross-provider fallback
    # can disguise a broken endpoint.
    probe_gateways = {}
    probe_results = {}
    for provider in REQUIRED_PROVIDER_ORDER:
        provider_records = by_provider[provider]
        if not provider_records:
            probe_results[provider] = {
                "provider": provider,
                "status": "blocked_not_free_eligible_or_not_discovered",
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
    # Run one provider at a time; the campaign itself remains sequential too.
    for provider in REQUIRED_PROVIDER_ORDER:
        probe_gateway = probe_gateways.get(provider)
        if probe_gateway is not None:
            probe_results[provider] = _probe_provider(provider, probe_gateway)

    matrix["probes"] = [probe_results[provider] for provider in REQUIRED_PROVIDER_ORDER]
    successful = [
        item["provider"] for item in matrix["probes"]
        if item.get("status") == "success"
    ]
    matrix["successful_providers"] = successful
    matrix["successful_provider_count"] = len(successful)
    matrix["all_five_functional"] = len(successful) == len(REQUIRED_PROVIDER_ORDER)
    matrix["timestamp_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    output = json.dumps(matrix, indent=2)
    print(output, flush=True)
    result_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-provider-matrix.json"
    result_path.write_text(output + "\n", encoding="utf-8")
    if not matrix["all_five_functional"]:
        raise RuntimeError(
            "five-provider concurrent free-inference matrix failed: "
            + ", ".join(
                item["provider"] + "=" + item["status"]
                for item in matrix["probes"]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
