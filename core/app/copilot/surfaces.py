# SPDX-License-Identifier: Apache-2.0
"""Table d'autorisation par surface du copilote (ADR 0043 § 2 bis), données
seulement. Couvre exactement le `Literal` `surface` de `CopilotTurnRequest`
(garde : tests/test_copilot_surfaces.py) ; la matrice d'abus
(tests/test_copilot_surface_abuse.py) rejoue chaque couple surface x outil.
Activer une capacité sur une surface = changer une valeur ici et l'attente
des tests, sans nouveau code."""

from dataclasses import dataclass
from types import MappingProxyType

from app.copilot.tools_allowlist import ALLOWED_MCP_TOOL_NAMES


@dataclass(frozen=True)
class SurfaceCapabilities:
    # Outil `compose_ui` (UI éphémère, ADR 0043 § 2) proposé sur la surface.
    compose_ui: bool
    # Outils serveur hors `compose_ui` : seuls proposés au LLM, exécutés (lecture) ou
    # confirmables (écriture) sur la surface. Sous-ensemble de ALLOWED_MCP_TOOL_NAMES.
    server_tools: frozenset[str]


# `reader` et `map_editor` n'offrent AUCUN outil d'écriture ; `create` ajoute les deux
# créations (toujours confirmées par jeton signé, cf. COPILOT_WRITE_TOOL_NAMES).
READER_TOOLS = frozenset({"search_catalog", "list_items", "explain_dataset", "run_analytics_query"})
_ALL = ALLOWED_MCP_TOOL_NAMES - {"compose_ui"}
_CREATE = READER_TOOLS | {"create_item", "create_form_app"}

SURFACES: MappingProxyType[str, SurfaceCapabilities] = MappingProxyType(
    {
        "app_builder": SurfaceCapabilities(compose_ui=True, server_tools=_ALL),
        "reader": SurfaceCapabilities(compose_ui=True, server_tools=READER_TOOLS),
        "sql_lab": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "visual_query": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "visible_when": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "computed_column": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "action_condition": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "binding": SurfaceCapabilities(compose_ui=False, server_tools=_ALL),
        "create": SurfaceCapabilities(compose_ui=False, server_tools=_CREATE),
        "map_editor": SurfaceCapabilities(compose_ui=False, server_tools=READER_TOOLS),
    }
)
