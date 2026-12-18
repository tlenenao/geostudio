#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic contract checks for repository-reviewer GitHub Actions workflows."""
from __future__ import annotations

import re
import sys
from pathlib import Path

SCRIPT_REFERENCE = re.compile(r"\bpython3\s+(scripts/[A-Za-z0-9_./-]+\.py)\b")
ACTION_REFERENCE = re.compile(r"^\s*(?:-\s*)?uses:\s*([^\s]+)", re.MULTILINE)
ENV_KEY = re.compile(r"^(\s+)([A-Za-z_][A-Za-z0-9_]*):(?:\s|$)")
JOB_HEADER = re.compile(r"^  ([a-z][a-z0-9-]*):\s*$")
REQUIRED_WORKFLOWS = (
    Path(".github/workflows/repo-reviewer.yml"),
    Path(".github/workflows/provider-check.yml"),
    Path(".github/workflows/repo-reviewer-ci.yml"),
)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def validate_workflow(path: Path, content: str, root: Path) -> list[str]:
    errors: list[str] = []
    lines = content.splitlines()

    for match in SCRIPT_REFERENCE.finditer(content):
        if not (root / match.group(1)).is_file():
            errors.append(f"{path}: referenced script does not exist: {match.group(1)}")

    if chr(92) + chr(36) + "{{" in content:
        errors.append(f"{path}: escaped GitHub expression prevents interpolation")

    for index, line in enumerate(lines):
        if not re.match(r"^\s*(?:-\s*)?env:\s*$", line):
            continue
        level = _indent(line) + (2 if line.lstrip().startswith("- ") else 0)
        following = next((x for x in lines[index + 1:] if x.strip()), "")
        if not following or _indent(following) <= level:
            errors.append(f"{path}:{index + 1}: empty env mapping")

    index = 0
    while index < len(lines):
        if not re.match(r"^\s*(?:-\s*)?env:\s*$", lines[index]):
            index += 1
            continue
        level = _indent(lines[index]) + (2 if lines[index].lstrip().startswith("- ") else 0)
        keys: set[str] = set()
        cursor = index + 1
        while cursor < len(lines):
            candidate = lines[cursor]
            if candidate.strip() and _indent(candidate) <= level:
                break
            match = ENV_KEY.match(candidate)
            if match and len(match.group(1)) == level + 2:
                key = match.group(2)
                if key in keys:
                    errors.append(f"{path}:{cursor + 1}: duplicate env key {key}")
                keys.add(key)
            cursor += 1
        index = cursor

    for action in ACTION_REFERENCE.findall(content):
        if action.startswith(("./", "docker://")):
            continue
        if not re.search(r"@[0-9a-fA-F]{40}$", action):
            errors.append(f"{path}: action is not pinned to a full commit SHA: {action}")

    jobs: dict[str, str] = {}
    current = None
    for line in lines:
        header = JOB_HEADER.match(line)
        if header:
            current = header.group(1)
            jobs[current] = line + "\n"
        elif current is not None:
            jobs[current] += line + "\n"

    token_mapping = "GITHUB_TOKEN: " + chr(36) + "{{ secrets.GITHUB_TOKEN }}"
    for job in ("publish", "publish-digest", "persist-state"):
        if job in jobs and token_mapping not in jobs[job]:
            errors.append(f"{path}: job '{job}' uses authenticated GitHub APIs but has no GITHUB_TOKEN mapping")

    if path.name == "repo-reviewer.yml":
        for step in ("Upload engineering task state", "Upload coverage state"):
            marker = f"- name: {step}"
            start = content.find(marker)
            if start < 0:
                errors.append(f"{path}: missing step '{step}'")
                continue
            end = content.find("\n      - name:", start + len(marker))
            block = content[start:] if end < 0 else content[start:end]
            if "include-hidden-files: true" not in block:
                errors.append(f"{path}: '{step}' must include hidden .github state files")
        audit = jobs.get("audit", "")
        if "issues: write" in audit or "contents: write" in audit:
            errors.append(f"{path}: audit job must remain read-only")

    return errors


def validate_repository(root: Path) -> list[str]:
    errors: list[str] = []
    for relative in REQUIRED_WORKFLOWS:
        path = root / relative
        if not path.is_file():
            errors.append(f"required workflow is missing: {relative}")
            continue
        errors.extend(validate_workflow(relative, path.read_text(encoding="utf-8"), root))
    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    errors = validate_repository(root)
    if errors:
        print("\n".join(f"ERROR: {item}" for item in errors), file=sys.stderr)
        return 1
    print("Repository reviewer workflow contracts: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
