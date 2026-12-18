#!/usr/bin/env python3
"""Declarative, fail-closed catalogue of GeoStudio agent roles and action classes.

The registry describes responsibility boundaries. It does not claim that every
listed capability already has an execution adapter.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

ACTIONS = {
    "repository_read": {"risk": "low", "writes": False},
    "test_execution": {"risk": "medium", "writes": False},
    "external_research": {"risk": "low", "writes": False},
    "proposal": {"risk": "low", "writes": False},
    "branch_write": {"risk": "high", "writes": True},
    "issue_publish": {"risk": "medium", "writes": True},
    "merge_release": {"risk": "critical", "writes": True},
    "secrets_admin": {"risk": "critical", "writes": True},
}

ROLES: dict[str, dict[str, Any]] = {
    "repository_mapper": {
        "purpose": "Build and maintain a factual map of repository structure, ownership signals, dependencies, tests and workflows.",
        "capabilities": ["repository_read"],
        "outputs": ["repository_map", "coverage_gaps", "change_summary"],
        "enabled": True,
    },
    "bug_hunter": {
        "purpose": "Find reproducible correctness defects and trace them to code and tests.",
        "capabilities": ["repository_read", "test_execution"],
        "outputs": ["defect_observation", "reproduction_steps", "counter_evidence"],
        "enabled": True,
    },
    "test_analyst": {
        "purpose": "Assess test quality, missing behavioural cases, flaky tests and verification gaps.",
        "capabilities": ["repository_read", "test_execution"],
        "outputs": ["test_gap_observation", "test_proposal", "verification_result"],
        "enabled": True,
    },
    "security_auditor": {
        "purpose": "Review source and dependency metadata for security risks without accessing secret values.",
        "capabilities": ["repository_read", "external_research"],
        "outputs": ["security_observation", "advisory_sources", "mitigation_options"],
        "enabled": True,
    },
    "performance_analyst": {
        "purpose": "Identify performance hypotheses and request reproducible profiling evidence.",
        "capabilities": ["repository_read", "test_execution"],
        "outputs": ["performance_hypothesis", "measurement_plan", "benchmark_result"],
        "enabled": True,
    },
    "dependency_researcher": {
        "purpose": "Research dependency health, compatibility, deprecations and upgrade paths using dated sources.",
        "capabilities": ["repository_read", "external_research"],
        "outputs": ["dependency_report", "compatibility_matrix", "source_list"],
        "enabled": True,
    },
    "architecture_reviewer": {
        "purpose": "Evaluate boundaries, coupling, design alternatives and long-term maintainability.",
        "capabilities": ["repository_read", "external_research"],
        "outputs": ["architecture_review", "alternatives", "tradeoffs"],
        "enabled": True,
    },
    "independent_critic": {
        "purpose": "Challenge another agent's claim or proposed change, actively searching for counterexamples.",
        "capabilities": ["repository_read", "test_execution", "external_research"],
        "outputs": ["challenge_report", "counter_evidence", "confidence_assessment"],
        "enabled": True,
    },
    "documentation_auditor": {
        "purpose": "Detect documentation drift, missing operational guidance and broken references.",
        "capabilities": ["repository_read", "external_research"],
        "outputs": ["documentation_observation", "proposed_doc_changes"],
        "enabled": True,
    },
    "implementation_proposer": {
        "purpose": "Prepare a scoped patch proposal and test-first work packet for review; does not write to the repository.",
        "capabilities": ["repository_read", "test_execution", "proposal"],
        "outputs": ["patch_proposal", "tdd_work_packet", "verification_evidence"],
        "enabled": True,
    },
    "branch_implementation_agent": {
        "purpose": "Future isolated-branch implementation role, disabled until execution, sandbox and approval controls are separately designed.",
        "capabilities": ["repository_read", "test_execution", "proposal", "branch_write"],
        "outputs": ["isolated_branch", "pull_request_draft", "test_evidence"],
        "enabled": False,
    },
}

def get_role(name: str) -> dict[str, Any]:
    """Return a defensive copy of a known role."""
    if name not in ROLES:
        raise KeyError(f"unknown agent role: {name}")
    return deepcopy(ROLES[name])


def validate_action(role_name: str, action: str, *, enabled_only: bool = True) -> None:
    """Fail closed unless the role exists, is enabled, and declares the action."""
    role = get_role(role_name)
    if enabled_only and not role["enabled"]:
        raise PermissionError(f"agent role is disabled: {role_name}")
    if action not in ACTIONS:
        raise ValueError(f"unknown action class: {action}")
    if action not in role["capabilities"]:
        raise PermissionError(f"{role_name} is not allowed to perform {action}")
    if action in {"merge_release", "secrets_admin"}:
        raise PermissionError(f"{action} is always human-controlled")


def list_roles(*, enabled_only: bool = False) -> dict[str, dict[str, Any]]:
    names = [name for name, role in ROLES.items() if role["enabled"] or not enabled_only]
    return {name: get_role(name) for name in names}
