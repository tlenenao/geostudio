#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded real-inference matrix for the five required free providers."""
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
REQUIRED_PROVIDER_ORDER = ("groq", "kilo", "nvidia", "gemini", "cloudflare")


def main() -> int:
    config = runtime.load_config()
    config["roles"]["independent_critic"]["max_completion_tokens"] = 600
    state_dir = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-provider-matrix"
    state_dir.mkdir(parents=True, exist_ok=True)
    gateway = FreeOnlyGateway(config, state_dir=state_dir)
    candidates = gateway._discover(force=True)
    by_provider = {
        provider: [record for record in candidates if record.provider_id == provider]
        for provider in REQUIRED_PROVIDER_ORDER
    }

    matrix = {
        "required_providers": list(REQUIRED_PROVIDER_ORDER),
        "eligible_before_inference": {
            provider: [record.model_id for record in by_provider[provider]]
            for provider in REQUIRED_PROVIDER_ORDER
        },
        "discovery_errors": gateway._discovery_errors,
        "probes": [],
        "paid_fallback_enabled": False,
    }

    # Probe every eligible provider even if another provider is blocked, so the
    # report distinguishes a working subset from a missing account-level gate.
    for provider in REQUIRED_PROVIDER_ORDER:
        provider_records = by_provider[provider]
        if not provider_records:
            matrix["probes"].append({
                "provider": provider,
                "status": "blocked_not_free_eligible_or_not_discovered",
                "detail": (
                    "No currently verified free route; check the explicit account-tier "
                    "confirmation and the provider discovery diagnostics."
                ),
            })
            continue

        excluded = {
            (record.provider_id, record.model_id)
            for record in candidates if record.provider_id != provider
        }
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
                        + provider + '","check":"free-inference-matrix"}'
                    )},
                ],
                budget,
                usage,
                exclude=excluded,
            )
            parsed = runtime.parse_json_object(completion.text)
            if parsed.get("status") != "ok":
                raise ValueError("provider response did not satisfy the JSON status contract")
            matrix["probes"].append({
                "provider": provider,
                "model": completion.model,
                "status": "success",
                "calls": usage.calls,
                "prompt_tokens": completion.prompt_tokens,
                "completion_tokens": completion.completion_tokens,
                "json_valid": True,
            })
        except Exception as error:
            matrix["probes"].append({
                "provider": provider,
                "status": "inference_failed",
                "error_type": type(error).__name__,
                "detail": " ".join(str(error).split())[:240],
                "provider_events": usage.events,
            })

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
            "five-provider free-inference matrix failed: "
            + ", ".join(
                item["provider"] + "=" + item["status"]
                for item in matrix["probes"]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
