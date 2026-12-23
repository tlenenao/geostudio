# SPDX-License-Identifier: Apache-2.0
"""C15 : le guide d'écriture d'un traducteur GenUI ne dérive pas du code (piège 12)."""

import pathlib
import typing

from app.genui import adapter
from app.genui.adapter import TRANSLATORS, RefusalReason

REPO = pathlib.Path(__file__).resolve().parents[2]
GUIDE = (REPO / "docs/guides/ecrire-un-traducteur-genui.md").read_text(encoding="utf-8")


def test_every_refusal_reason_is_documented() -> None:
    missing = [r for r in typing.get_args(RefusalReason) if f"`{r}`" not in GUIDE]
    assert not missing, missing


def test_bounds_match_the_adapter() -> None:
    for value in (adapter.MAX_SOURCE_CHARS, adapter.MAX_DEPTH, adapter.MAX_WIDGETS):
        assert f"{value:_}".replace("_", " ") in GUIDE, value


def test_every_registered_format_is_documented() -> None:
    missing = [f for f in TRANSLATORS if f'`TRANSLATORS["{f}"]`' not in GUIDE]
    assert not missing, missing


# Docs utilisateur et runbook de l'UI éphémère (ADR 0043) : mêmes bornes, mêmes listes que le code.
USER_DOC = (REPO / "docs/guides/copilote-reponses-interactives.md").read_text(encoding="utf-8")
RUNBOOK = (REPO / "docs/runbooks/2026-12-23-ui-generative-ephemere.md").read_text(encoding="utf-8")


def test_ephemeral_bounds_match_the_validator() -> None:
    from app.configs import ephemeral_ui as ui

    for doc in (USER_DOC, RUNBOOK):
        for value in (ui.MAX_UI_CHARS, ui.MAX_WIDGETS, ui.MAX_SOURCES, ui.MAX_VARIABLES):
            assert f"{value:_}".replace("_", " ") in doc, value


def test_composable_and_excluded_widgets_are_listed() -> None:
    from app.configs.component_manifests import native_manifests
    from app.configs.ephemeral_ui import COMPOSABLE_WIDGETS

    excluded = set(native_manifests()) - COMPOSABLE_WIDGETS
    missing = [w for w in sorted(COMPOSABLE_WIDGETS | excluded) if f"`{w}`" not in USER_DOC]
    assert not missing, missing


def test_runbook_surface_table_matches_the_core() -> None:
    from app.copilot.surfaces import SURFACES

    for name, caps in SURFACES.items():
        assert f"| `{name}` | {'oui' if caps.compose_ui else 'non'} |" in RUNBOOK, name
