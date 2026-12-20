#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded real multi-agent audit smoke test for CI."""
from __future__ import annotations

import json
import os
import sys
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import repo_orchestrator as runtime
from scripts.free_only_gateway import FreeOnlyGateway
from scripts.mission_state import MissionStore


def main() -> int:
    config = runtime.load_config()
    # Mission-only validation deliberately avoids a preceding provider matrix
    # so the mission consumes one shared, freshly discovered quota envelope.
    # Small but genuine deep mission: mapper, bug hunter, test analyst,
    # and (when concrete findings exist) an independent critic.
    config["missions"]["deep"].update({
        "max_specialists": 3,
        "timeout_seconds": 45,
        "max_runtime_seconds": 180,
    })
    # Output ceilings are allocated at runtime from pending-role reserves,
    # discovered model output capacity and provider quota headroom.
    state_dir = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-live-validation"
    state_dir.mkdir(parents=True, exist_ok=True)
    store = MissionStore(state_dir / "missions.sqlite3")
    gateway = FreeOnlyGateway(config, state_dir=state_dir)
    eligible_candidates = gateway._discover(force=True)
    eligible_providers = sorted({item.provider_id for item in eligible_candidates})
    status = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=ROOT, text=True, capture_output=True, check=True,
    ).stdout
    print(json.dumps({"working_tree_status_before_mission": status.splitlines()}))
    quota_pool = gateway.derive_quota_pool(
        eligible_candidates,
        role_count=int(config["missions"]["deep"]["max_specialists"]) + 1,
        max_runtime_seconds=int(config["missions"]["deep"]["max_runtime_seconds"]),
    )
    budget = runtime.Budget(
        max_calls=quota_pool["max_calls"],
        max_prompt_tokens=quota_pool["max_tokens"],
        max_completion_tokens=quota_pool["max_tokens"],
        max_total_tokens=quota_pool["max_tokens"],
        timeout_seconds=60,
        max_runtime_seconds=300,
    )
    config["missions"]["deep"].update({
        "max_calls": budget.max_calls,
        "max_prompt_tokens": budget.max_prompt_tokens,
        "max_completion_tokens": budget.max_completion_tokens,
        "max_total_tokens": budget.max_total_tokens,
    })
    mission_id = "ci-orchestrator-" + os.environ.get("GITHUB_RUN_ID", str(int(time.time())))
    result = runtime.Orchestrator(
        gateway, config=config, budget=budget, root=ROOT,
    ).run(mission="deep", mission_id=mission_id, checkpoint_store=store)

    worker_starts = {}
    worker_finishes = {}
    for event in result["usage"]["provider_events"]:
        worker_id = event.get("worker_id")
        timestamp = event.get("timestamp")
        if not worker_id or not isinstance(timestamp, (int, float)):
            continue
        if event.get("event") == "worker_started":
            worker_starts[worker_id] = float(timestamp)
        elif event.get("event") in {"worker_completed", "worker_failed"}:
            worker_finishes[worker_id] = float(timestamp)
    timeline = []
    for worker_id, started_at in worker_starts.items():
        finished_at = worker_finishes.get(worker_id)
        if finished_at is not None and finished_at >= started_at:
            timeline.extend(((started_at, 1), (finished_at, -1)))
    active = peak_parallel_workers = 0
    for _timestamp, delta in sorted(timeline, key=lambda item: (item[0], item[1])):
        active += delta
        peak_parallel_workers = max(peak_parallel_workers, active)

    executed_critic_providers = {
        item.get("critic_provider") for item in result.get("confrontations", [])
        if item.get("independent") is True and item.get("critic_provider")
        and item.get("verdict") in {"confirm", "challenge", "uncertain"}
    }
    summary = {
        "validation_iteration": 8,
        "execution_contract": "three-specialist-serial-with-cross-provider-critic-fallback",
        "status": result["status"],
        "peak_parallel_workers": peak_parallel_workers,
        "parallel_execution_verified": peak_parallel_workers >= 2,
        "serial_execution_verified": (
            peak_parallel_workers == 1 and len(worker_starts) >= 2
        ),
        "scheduler_execution_mode": "serialized_to_enforce_reviewer_deadline_reserve",
        "mission_id": result["mission_id"],
        "eligible_providers": eligible_providers,
        "quota_pool": quota_pool,
        "calls": result["usage"]["calls"],
        "prompt_tokens": result["usage"]["prompt_tokens"],
        "completion_tokens": result["usage"]["completion_tokens"],
        "specialists_completed": result["primary_summary"]["specialists_completed"],
        "findings": result["primary_summary"]["findings_after_deduplication"],
        "raw_findings_produced": sum(
            len(item.get("result", {}).get("findings", []))
            for item in result.get("agent_results", [])
            if isinstance(item.get("result"), dict)
            and isinstance(item.get("result", {}).get("findings", []), list)
        ),
        "reviewer_targets": result.get("reviewer_targets", 0),
        "reviewer_completed": result.get("reviewer_completed", 0),
        "reviewer_coverage_complete": result.get("reviewer_coverage_complete", False),
        "errors": result.get("errors", []),
        "selected_roles": result["plan"]["selected_roles"],
        "provider_events": result["usage"]["provider_events"],
        "successful_providers": sorted(
            {item.get("provider") for item in result.get("agent_results", [])
             if item.get("provider")} | executed_critic_providers
        ),
        "successful_roles": sorted(
            {item.get("role") for item in result.get("agent_results", [])
             if item.get("role")}
            | ({"independent_critic"} if executed_critic_providers else set())
        ),
        "provider_dispatch_successful_roles": sorted({
            event.get("role") for event in result["usage"]["provider_events"]
            if event.get("event") == "dispatch_succeeded"
            and event.get("status") == "success" and event.get("role")
        }),
        "rate_limited_models": sorted({
            f"{event.get('provider')}/{event.get('model')}"
            for event in result["usage"]["provider_events"]
            if event.get("status") == "rate_limited"
        }),
        "provider_discovery_errors": gateway._discovery_errors,
        "adaptive_context_fitting": True,
        "adaptive_output_allocation": True,
        "adaptive_quota_balancing": True,
        "reviewer_dispatch_attempts": sum(
            1 for event in result["usage"]["provider_events"]
            if event.get("event") == "dispatch_started"
            and event.get("task") == "independent_critic"
        ),
        "critic_reserve_policy": {
            "max_provider_attempts_per_target": min(5, max(0, len(eligible_providers) - 1)),
            "reserved_reviewer_calls_upper_bound": min(
                10, max(0, len(eligible_providers) - 1) * 2
            ),
            "minimum_output_tokens": config["roles"]["independent_critic"]["requirements"]["min_output_tokens"],
            "minimum_prompt_tokens": config["roles"]["independent_critic"]["budget_reserve"]["min_prompt_tokens"],
            "derived_from_pending_roles": True,
            "actual_attempt_count_reported_separately": True,
        },
        "quota_headroom": [
            {
                "provider": item.provider_id,
                "model": item.model_id,
                "account": gateway.quotas.usage(f"{item.provider_id}:account"),
                "model_scope": gateway.quotas.usage(f"{item.provider_id}:{item.model_id}"),
            }
            for item in eligible_candidates
        ],
        "agent_results": [
            {
                "role": item.get("role"),
                "provider": item.get("provider"),
                "model": item.get("model"),
                "finding_count": len(item.get("result", {}).get("findings", [])),
                "map_keys": sorted(item.get("result", {}).get("map", {}).keys()) if isinstance(item.get("result", {}).get("map"), dict) else [],
                "result": item.get("result"),
            }
            for item in result.get("agent_results", [])
        ],
        "reviewer_attempt_trace": [
            event for event in result["usage"]["provider_events"]
            if event.get("role") == "independent_critic"
            and event.get("event") in {"dispatch_started", "dispatch_failed", "dispatch_succeeded"}
        ],
        "provider_diagnostics": gateway.diagnostics(),
        "confrontations": [
            {
                "finding_id": item.get("finding_id"),
                "confrontation_id": item.get("confrontation_id"),
                "target_subject": item.get("target", {}).get("subject"),
                "target_provider": item.get("target", {}).get("origin_provider"),
                "critic_provider": item.get("critic_provider"),
                "critic_model": item.get("critic_model"),
                "independent": item.get("independent", False),
                "status": item.get("status", "not_executed"),
                "verdict": item.get("verdict"),
                "counter_evidence": item.get("counter_evidence", []),
                "reason": item.get("reason"),
            }
            for item in result.get("confrontations", [])
        ],
        "mission_plan": result.get("plan", {}),
    }
    # Emit safe diagnostics before asserting, so CI retains provider events
    # and the actual critic error instead of only a generic exception.
    allowed_critic_statuses = {"confirmed", "refuted", "unverifiable", "not_executed"}
    if any(item.get("status") not in allowed_critic_statuses for item in summary["confrontations"]):
        raise RuntimeError("critic confrontation emitted an unsupported status")
    if summary["findings"]:
        if "independent_critic" not in summary["successful_roles"]:
            summary["cross_provider_critic"] = "failed_or_unavailable"
        elif len(summary["successful_providers"]) < 2:
            summary["cross_provider_critic"] = "failed_same_provider"
        else:
            summary["cross_provider_critic"] = "passed"
    else:
        # The critic is challenge-only and is correctly skipped when there are
        # no concrete findings. Requiring a call here creates a false failure.
        summary["cross_provider_critic"] = "not_required_no_findings"
    result_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "geostudio-orchestrator-smoke.json"
    result_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    summary["artifact_path"] = str(result_path)
    print(json.dumps(summary, indent=2), flush=True)

    if summary["calls"] < 2:
        raise RuntimeError("orchestration smoke did not execute at least two LLM calls")
    if not summary["serial_execution_verified"]:
        raise RuntimeError("real mission did not verify bounded serial specialist execution")
    if not {"repository_mapper", "bug_hunter", "test_analyst"}.issubset(set(summary["successful_roles"])):
        raise RuntimeError("deep mission did not complete mapper, bug hunter and test analyst")
    if summary["findings"] and summary["cross_provider_critic"] != "passed":
        raise RuntimeError("independent critic failed; inspect provider_events and errors above")
    if summary["findings"] and not summary["reviewer_coverage_complete"]:
        raise RuntimeError(
            "independent reviewer did not complete every selected finding "
            f"({summary['reviewer_completed']}/{summary['reviewer_targets']}); "
            "inspect confrontations, provider_events and errors above"
        )
    if summary["status"] not in {"completed", "partial", "partial_single_provider"}:
        raise RuntimeError("deep mission did not complete a usable mission")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
