# SPDX-License-Identifier: Apache-2.0
"""Notes de version 1.0 : chaque rupture publiée depuis 0.2, chaque route x-experimental et chaque
surface gelée en préversion sont citées, en anglais (CHANGELOG) et en français (page publiée)."""

import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
N = runpy.run_path(str(REPO / "scripts/release/check_release_notes.py"))

OPENAPI = {
    "paths": {
        "/v1/items": {"get": {}},
        "/v1/lab/thing": {"post": {"x-experimental": True}},
    }
}

CHANGELOG = """# Changelog

## [1.0.0] - 2027-03-15

### Breaking changes since 0.2.0

- **`If-Match` mandatory**: see 0.6.0.
- **Distance units**: see 0.6.0.

### Assumed boundaries

One dedicated instance per organisation; security is self-assessed; no support commitment.

### Preview (outside the 1.0 contract)

- `POST /v1/lab/thing`, desktop-etl, `create_sidecar_app`.

### Security (self-assessed)

See docs/securite/auto-evaluation-1.0.md.

## [0.6.0] - 2027-02-01

### Breaking

- **`If-Match` mandatory**: 428 without the header.
- **Distance units**: `meters` by default.

### Added

- **Not a break**: x.

## [0.2.0] - 2026-12-05

### Upgrade notes for 0.2.0 (breaking changes since 0.1.0, consolidated)

- **Old break**: before the floor.
"""

FR = """# Notes de version 1.0

## Ruptures depuis la 0.2

- `If-Match` obligatoire.
- Unités de distance.

## Frontières assumées

Instance dédiée.

## Ce qui reste en préversion

- `POST /v1/lab/thing`, desktop-etl, `create_sidecar_app`.

## Sécurité auto-évaluée

Voir l'auto-évaluation.
"""


def test_complete_notes_pass():
    assert N["problems"](CHANGELOG, OPENAPI, FR, "v1.0.0") == []


def test_breaking_leads_start_after_the_floor_and_skip_the_target():
    assert N["breaking_leads"](CHANGELOG, floor="0.2.0", target="1.0.0") == [
        "`If-Match` mandatory",
        "Distance units",
    ]


def test_missing_breaking_change_is_reported():
    broken = CHANGELOG.replace("- **Distance units**: see 0.6.0.\n", "")
    assert any("Distance units" in p for p in N["problems"](broken, OPENAPI, FR, "v1.0.0"))


def test_missing_experimental_route_is_reported_in_both_languages():
    openapi = {"paths": {**OPENAPI["paths"], "/v1/lab/other": {"get": {"x-experimental": True}}}}
    found = N["problems"](CHANGELOG, openapi, FR, "v1.0.0")
    assert sum("/v1/lab/other" in p for p in found) == 2


def test_a_short_path_is_not_cited_by_a_longer_one_with_the_same_prefix():
    openapi = {
        "paths": {
            "/v1/lab/thing": {"post": {"x-experimental": True}},
            "/v1/lab": {"get": {"x-experimental": True}},
        }
    }
    found = N["problems"](CHANGELOG, openapi, FR, "v1.0.0")
    assert sum("/v1/lab non cité" in p for p in found) == 2  # EN + FR
    assert not any("/v1/lab/thing non cité" in p for p in found)


def test_missing_section_and_frozen_surfaces_are_reported():
    no_sec = CHANGELOG.replace("### Security (self-assessed)", "### Security")
    assert any(
        "Security (self-assessed)" in p for p in N["problems"](no_sec, OPENAPI, FR, "v1.0.0")
    )
    no_desk = FR.replace("desktop-etl, ", "")
    assert any("desktop-etl" in p for p in N["problems"](CHANGELOG, OPENAPI, no_desk, "v1.0.0"))


def test_french_page_must_list_as_many_breaking_changes():
    short = FR.replace("- Unités de distance.\n", "")
    assert any("ruptures" in p for p in N["problems"](CHANGELOG, OPENAPI, short, "v1.0.0"))


def test_published_french_page_has_the_sections():
    page = (REPO / "docs/guides/notes-de-version-1.0.md").read_text(encoding="utf-8")
    for heading in N["HEADINGS_FR"]:
        assert heading in page
    for surface in N["ALWAYS_PREVIEW"]:
        assert surface in page
    assert "guides/notes-de-version-1.0.md" in (REPO / "mkdocs.yml").read_text(encoding="utf-8")
