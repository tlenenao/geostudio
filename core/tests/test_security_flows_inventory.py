# SPDX-License-Identifier: Apache-2.0
"""REV-439 / REV-427 (ASVS V13.1.1, V14.1.x, V15.1.3) : l'inventaire des flux réseau, la
classification des données et les budgets des fonctions coûteuses restent complets par
construction — tout nouveau réglage d'URL/egress, de délai ou groupe de débit doit y figurer."""

import pathlib
import re

from app.ratelimit.limiter import _BUDGETS
from app.settings import Settings

REPO = pathlib.Path(__file__).resolve().parents[2]
DOC = REPO / "docs/securite/flux-et-donnees.md"
FLOWS = "## Flux réseau"
CLASSES = "## Classification des données"
REQUIREMENTS = "## Exigences par niveau"
BUDGETS = "## Fonctions coûteuses et budgets de temps"


def _section(heading: str) -> str:
    text = DOC.read_text(encoding="utf-8")
    start = text.index(heading)
    nxt = text.find("\n## ", start + len(heading))
    return text[start : nxt if nxt != -1 else len(text)]


def test_doc_has_every_inventory():
    text = DOC.read_text(encoding="utf-8")
    for heading in (FLOWS, CLASSES, REQUIREMENTS, BUDGETS):
        assert heading in text, heading
    for level in ("Public", "Interne", "Confidentiel", "Secret"):
        assert f"**{level}**" in _section(CLASSES), level
        assert f"**{level}**" in _section(REQUIREMENTS), level


def test_every_network_setting_is_an_inventoried_flow():
    flows = _section(FLOWS)
    pattern = re.compile(r"(_url|_endpoint|_egress_allowlist|_origins)$")
    missing = [
        name.upper()
        for name in Settings.model_fields
        if pattern.search(name) and name.upper() not in flows
    ]
    assert not missing, missing


def test_every_rate_limit_group_has_a_budget_row():
    budgets = _section(BUDGETS)
    missing = [group for group in _BUDGETS if f"`{group}`" not in budgets]
    assert not missing, missing


def test_every_timeout_setting_is_in_the_budgets():
    budgets = _section(BUDGETS)
    missing = [
        name.upper()
        for name in Settings.model_fields
        if "timeout" in name and name.upper() not in budgets
    ]
    assert not missing, missing


def test_doc_cites_only_existing_files_and_lines():
    text = DOC.read_text(encoding="utf-8")
    cited = re.findall(
        r"`((?:core|shell|deploy|scripts|docs)/[^`:\s]+)(?::(\d+))?`|"
        r"`(docker-compose[\w.]*\.yml)(?::(\d+))?`",
        text,
    )
    assert cited
    for path_a, line_a, path_b, line_b in cited:
        path, line = path_a or path_b, line_a or line_b
        target = REPO / path
        assert target.exists(), path
        if line:
            assert 1 <= int(line) <= len(target.read_text().splitlines()), f"{path}:{line}"
