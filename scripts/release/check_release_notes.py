#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Notes d'une version majeure complètes par construction (feuille de route 2026-12-06 § 3).

Vérifie : (1) la section CHANGELOG [X.Y.Z] a ses 4 sous-sections ; (2) chaque rupture
(« - **…** » sous un « ### Breaking… » ou « ### Upgrade notes… ») des versions publiées après
0.2.0 est recopiée dans « Breaking changes since 0.2.0 » ; (3) chaque route x-experimental de
core/openapi.json et chaque surface gelée
(ALWAYS_PREVIEW) est citée dans « Preview » et dans la page française ; (4) la page française
docs/guides/notes-de-version-X.Y.md a ses 4 sections et autant de ruptures que le CHANGELOG.

Usage : check_release_notes.py vX.Y.Z"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLOOR = "0.2.0"  # D14 : montée supportée depuis la 0.2.0
HEADINGS_EN = (
    "### Breaking changes since 0.2.0",
    "### Assumed boundaries",
    "### Preview (outside the 1.0 contract)",
    "### Security (self-assessed)",
)
HEADINGS_FR = (
    "## Ruptures depuis la 0.2",
    "## Frontières assumées",
    "## Ce qui reste en préversion",
    "## Sécurité auto-évaluée",
)
ALWAYS_PREVIEW = ("desktop-etl", "create_sidecar_app")
_VERSION = re.compile(r"^## \[(\d+\.\d+\.\d+)\][^\n]*$", re.M)
_LEAD = re.compile(r"^- \*\*(.+?)\*\*", re.M)
_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def _bodies(changelog: str) -> dict[str, str]:
    marks = list(_VERSION.finditer(changelog))
    return {
        m.group(1): changelog[
            m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(changelog)
        ]
        for i, m in enumerate(marks)
    }


def versions(changelog: str) -> list[str]:
    return list(_bodies(changelog))


def subsections(body: str) -> dict[str, str]:
    parts = re.split(r"^(### .+)$", body, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def breaking_leads(changelog: str, *, floor: str, target: str) -> list[str]:
    leads = []
    for version, body in sorted(_bodies(changelog).items(), key=lambda kv: _key(kv[0])):
        if not _key(floor) < _key(version) < _key(target):
            continue
        for title, text in subsections(body).items():
            if title.startswith(("### Breaking", "### Upgrade notes")):
                leads += _LEAD.findall(text)
    return leads


def _cites(text: str, surface: str) -> bool:
    """Jeton exact : `/v1/export` n'est pas cité par `/v1/export/{id}` (pas de sous-chaîne)."""
    return re.search(rf"(?<![\w/{{}}.-]){re.escape(surface)}(?![\w/{{}}-])", text) is not None


def experimental_paths(openapi: dict) -> list[str]:
    return sorted(
        path
        for path, ops in openapi.get("paths", {}).items()
        if any(
            m in _METHODS and isinstance(op, dict) and op.get("x-experimental")
            for m, op in ops.items()
        )
    )


def _fr_section(page: str, heading: str) -> str:
    start = page.find(heading)
    if start == -1:
        return ""
    nxt = page.find("\n## ", start + len(heading))
    return page[start : nxt if nxt != -1 else len(page)]


def problems(changelog: str, openapi: dict, fr_page: str, tag: str) -> list[str]:
    target = tag.removeprefix("v")
    body = _bodies(changelog).get(target)
    if body is None:
        return [f"CHANGELOG.md : section [{target}] absente"]
    subs = subsections(body)
    found = [
        f"CHANGELOG [{target}] : sous-section « {h} » absente" for h in HEADINGS_EN if h not in subs
    ]
    found += [f"page FR : section « {h} » absente" for h in HEADINGS_FR if h not in fr_page]
    leads = breaking_leads(changelog, floor=FLOOR, target=target)
    breaking = subs.get(HEADINGS_EN[0], "")
    found += [
        f"CHANGELOG [{target}] : rupture non recopiée : {lead}"
        for lead in leads
        if lead not in breaking
    ]
    fr_breaking = _fr_section(fr_page, HEADINGS_FR[0])
    n_fr = len(re.findall(r"^- ", fr_breaking, re.M))
    if n_fr != len(leads):
        found.append(
            f"page FR : {n_fr} ruptures listées, {len(leads)} attendues (CHANGELOG depuis {FLOOR})"
        )
    preview_en = subs.get(HEADINGS_EN[2], "")
    preview_fr = _fr_section(fr_page, HEADINGS_FR[2])
    for surface in [*experimental_paths(openapi), *ALWAYS_PREVIEW]:
        if not _cites(preview_en, surface):
            found.append(f"CHANGELOG [{target}] Preview : {surface} non cité")
        if not _cites(preview_fr, surface):
            found.append(f"page FR « Ce qui reste en préversion » : {surface} non cité")
    return found


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not re.fullmatch(r"v\d+\.\d+\.\d+", argv[0]):
        print("usage : check_release_notes.py vX.Y.Z")
        return 2
    tag = argv[0]
    major_minor = ".".join(tag.removeprefix("v").split(".")[:2])
    fr = ROOT / f"docs/guides/notes-de-version-{major_minor}.md"
    errors = problems(
        (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"),
        json.loads((ROOT / "core/openapi.json").read_text(encoding="utf-8")),
        fr.read_text(encoding="utf-8") if fr.exists() else "",
        tag,
    )
    for error in errors:
        print(f"::error::{error}")
    if not errors:
        print(f"notes de version {tag} complètes")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
