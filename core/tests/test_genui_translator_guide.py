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
