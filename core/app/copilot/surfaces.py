# SPDX-License-Identifier: Apache-2.0
"""Table d'autorisation par surface du copilote (ADR 0043 § 2 bis), données
seulement. Couvre exactement le `Literal` `surface` de `CopilotTurnRequest`
(garde : tests/test_copilot_surfaces.py). Activer une capacité sur une
surface = changer une valeur ici et l'attente du test, sans nouveau code."""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class SurfaceCapabilities:
    # Outil `compose_ui` (UI éphémère, ADR 0043 § 2) proposé sur la surface.
    compose_ui: bool


_ON = SurfaceCapabilities(compose_ui=True)
_OFF = SurfaceCapabilities(compose_ui=False)

SURFACES: MappingProxyType[str, SurfaceCapabilities] = MappingProxyType(
    {
        "app_builder": _ON,
        "reader": _ON,
        "sql_lab": _OFF,
        "visual_query": _OFF,
        "visible_when": _OFF,
        "computed_column": _OFF,
        "action_condition": _OFF,
        "binding": _OFF,
        "create": _OFF,
        "map_editor": _OFF,
    }
)
