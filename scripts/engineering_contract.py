#!/usr/bin/env python3
"""Validate and render TDD-first engineering work packets.

This module is deliberately deterministic and provider-free. LLM agents may
propose a packet, but the packet must pass this contract before implementation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REQUIRED_LISTS = ("acceptance_criteria", "test_plan", "implementation_steps", "verification_commands")
TDD_PHASES = ["red", "green", "refactor", "verify"]
AUTONOMY_LEVELS = {"observe", "propose"}


def validate_work_item(item: Any) -> list[str]:
    """Return actionable contract violations; an empty list means valid."""
    if not isinstance(item, dict):
        return ["work item must be a JSON object"]

    errors: list[str] = []
    for field in ("id", "title", "intent", "risk", "autonomy"):
        if not isinstance(item.get(field), str) or not item[field].strip():
            errors.append(f"{field} must be a non-empty string")

    for field in REQUIRED_LISTS:
        value = item.get(field)
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
            errors.append(f"{field} must be a list of non-empty strings")
        elif not value:
            errors.append(
                "test_plan must contain at least one test-first case"
                if field == "test_plan"
                else f"{field} must not be empty"
            )

    if item.get("tdd_phases") != TDD_PHASES:
        errors.append("tdd_phases must be red -> green -> refactor -> verify")
    if item.get("autonomy") not in AUTONOMY_LEVELS:
        errors.append("autonomy must be observe or propose")

    return errors


def render_work_item(item: dict[str, Any]) -> str:
    """Render a validated packet as an implementation brief for a coding agent."""
    errors = validate_work_item(item)
    if errors:
        raise ValueError("Invalid work item: " + "; ".join(errors))

    def bullets(values: list[str]) -> str:
        return "\n".join(f"- {value}" for value in values)

    return f"""# {item['id']} — {item['title']}

## Intent

{item['intent']}

## Acceptance criteria

{bullets(item['acceptance_criteria'])}

## TDD

1. **RED** — write the failing test(s) first:
{bullets(item['test_plan'])}
2. **GREEN** — implement the smallest change that makes those tests pass:
{bullets(item['implementation_steps'])}
3. **REFACTOR** — improve structure without changing observable behaviour.
4. **VERIFY** — run the complete relevant verification set:
{bullets(item['verification_commands'])}

## Risk

{item['risk']}

## Autonomy boundary

Mode: **{item['autonomy']}**.

Agents may inspect and prepare isolated proposals. They must not merge, push directly
to protected branches, alter release state, or bypass required human review.
No merge or direct push is authorized by this work packet.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON work-item file")
    parser.add_argument("--output", type=Path, default=Path("engineering-work-packet.md"))
    args = parser.parse_args()

    item = json.loads(args.input.read_text(encoding="utf-8"))
    errors = validate_work_item(item)
    if errors:
        raise SystemExit("Invalid work item:\n- " + "\n- ".join(errors))
    args.output.write_text(render_work_item(item) + "\n", encoding="utf-8")
    print(f"Validated {item['id']} -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
