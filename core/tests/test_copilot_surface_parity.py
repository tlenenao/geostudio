# SPDX-License-Identifier: Apache-2.0
"""REV-471 : le Literal `surface` de la requête copilote, SURFACES (cœur) et `CopilotSurface`
(shell/src/api/types/services.ts) énumèrent les mêmes surfaces."""

import re
import typing
from pathlib import Path

from app.copilot.routes import CopilotTurnRequest
from app.copilot.surfaces import SURFACES

_SERVICES_TS = Path(__file__).resolve().parents[2] / "shell/src/api/types/services.ts"


def test_copilot_surfaces_match_between_core_and_shell():
    literal = set(typing.get_args(CopilotTurnRequest.model_fields["surface"].annotation))
    block = re.search(r"export type CopilotSurface =([^;]+);", _SERVICES_TS.read_text())
    assert block, "CopilotSurface introuvable dans services.ts"
    shell = set(re.findall(r'"([a-z_]+)"', block.group(1)))
    assert literal and shell == literal == set(SURFACES)
