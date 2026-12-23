# SPDX-License-Identifier: Apache-2.0
"""Table d'autorisation par surface du copilote (ADR 0043 § 2 bis)."""

from typing import get_args

import pytest

from app.copilot.routes import CopilotTurnRequest
from app.copilot.surfaces import SURFACES

# Valeurs décidées (ADR 0043, 2026-12-22) : activer une surface = changer la
# table ET cette attente, sans nouveau code.
EXPECTED_COMPOSE_UI = {
    "app_builder": True,
    "reader": True,
    "sql_lab": False,
    "visual_query": False,
    "visible_when": False,
    "computed_column": False,
    "action_condition": False,
    "binding": False,
    "create": False,
    "map_editor": False,
}


def test_table_covers_exactly_the_surface_literal() -> None:
    literal = set(get_args(CopilotTurnRequest.model_fields["surface"].annotation))
    assert set(SURFACES) == literal


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_compose_ui_per_surface(surface: str) -> None:
    assert SURFACES[surface].compose_ui is EXPECTED_COMPOSE_UI[surface]


def test_table_is_read_only() -> None:
    with pytest.raises(TypeError):
        SURFACES["sql_lab"] = SURFACES["reader"]  # type: ignore[index]
