# SPDX-License-Identifier: Apache-2.0
"""M04 (#276) : porte de code mort du cœur (vulture).

Bloquant : fonction, classe, méthode ou propriété de `app/` que rien n'appelle
(ni `app/`, ni `alembic/`, ni `tests/`, ni `scripts/`). Les champs de modèles
(pydantic, SQLAlchemy, TypedDict) sont des faux positifs massifs (~300) et ne
sont pas jugés ; imports et variables locales relèvent déjà de ruff F401/F841.
Arbitrage et liste de suppression : docs/revue/2026-12-23-code-mort-m04.md.

Usage (cwd = core/, sans toucher uv.lock) :
    uv run --with vulture==2.14 python scripts/check_dead_code.py
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GATED = {"function", "class", "method", "property"}
SOURCES = ["app", "alembic", "tests", "scripts"]
# Enregistrement par décorateur : la fonction est appelée par le framework.
_REGISTERING = [
    "get", "post", "put", "patch", "delete", "head", "options", "api_route",
    "websocket", "middleware", "exception_handler", "on_event", "task",
    "periodic", "listens_for", "field_validator", "model_validator",
    "field_serializer", "model_serializer", "validator", "setter", "tool",
    "write_tool", "read_post", "resource", "prompt", "fixture", "property",
    "cached_property", "computed_field",
]  # fmt: skip
IGNORE_DECORATORS = [p for d in _REGISTERING for p in (f"@{d}", f"@*.{d}")]
# Appelés par une bibliothèque (surcharge) ou cités en annotation chaîne.
IGNORE_NAMES = [
    "handle_starttag",  # html.parser.HTMLParser
    "handle_endtag",
    "handle_data",
    "settings_customise_sources",  # pydantic-settings
    "HttpGet",  # Protocol cité en annotation "HttpGet" (harvest/connectors/base.py)
]


def dead(items: Iterable[Any]) -> list[str]:
    return sorted(
        f"{Path(i.filename).resolve().relative_to(ROOT)}:{i.first_lineno}: {i.typ} {i.name}"
        for i in items
        if i.typ in GATED and Path(i.filename).resolve().relative_to(ROOT).parts[0] == "app"
    )


def main() -> int:
    import vulture  # type: ignore[import-not-found,unused-ignore]

    v = vulture.Vulture(ignore_names=IGNORE_NAMES, ignore_decorators=IGNORE_DECORATORS)
    v.scavenge([ROOT / s for s in SOURCES])
    found = dead(v.get_unused_code(min_confidence=60))
    for line in found:
        print(line)
    if found:
        print(
            f"{len(found)} élément(s) mort(s) : supprimer, ou justifier dans IGNORE_NAMES.",
            file=sys.stderr,
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
