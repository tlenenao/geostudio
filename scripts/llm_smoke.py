#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""One-call live smoke test for the verified free-only GeoStudio gateway."""
from __future__ import annotations

import json
import os
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import repo_orchestrator as runtime
from scripts.free_only_gateway import FreeOnlyGateway


def main() -> int:
    config = runtime.load_config()
    gateway = FreeOnlyGateway(config)
    # repository_mapper requires at least 1,000 output tokens. Keep two
    # bounded attempts so an ambiguous failed free route cannot starve fallback.
    budget = runtime.Budget(
        max_calls=2, max_prompt_tokens=256, max_completion_tokens=2400,
        max_total_tokens=3000, timeout_seconds=45,
    )
    usage = runtime.Usage()
    candidates = gateway._discover()
    print(json.dumps({
        "discovered_free_policy_candidates": [
            {"provider": item.provider_id, "model": item.model_id}
            for item in candidates
        ]
    }))
    completion = gateway.complete(
        "repository_mapper",
        [
            {"role": "system", "content": "Return exactly one JSON object. No markdown."},
            {"role": "user", "content": 'Return {"findings":[],"map":{"modules":["smoke-ok"]}}'},
        ],
        budget,
        usage,
    )
    parsed = runtime.parse_json_object(completion.text)
    if not isinstance(parsed.get("findings"), list):
        raise RuntimeError("live smoke response did not satisfy the JSON contract")
    result = {
        "status": "success",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "provider": completion.provider,
        "model": completion.model,
        "calls": usage.calls,
        "prompt_tokens": completion.prompt_tokens,
        "completion_tokens": completion.completion_tokens,
        "response_schema_valid": True,
        "paid_fallback_enabled": False,
    }
    result_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "llm-smoke-result.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    result["artifact_path"] = str(result_path)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
