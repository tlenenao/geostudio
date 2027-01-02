# SPDX-License-Identifier: Apache-2.0
"""#471 : tout horodatage émis par le cœur passe par `app.clock.iso_z`."""

import ast
import pathlib
import re
from datetime import UTC, datetime, timedelta, timezone

from app.clock import iso_z

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
# Nom d'un horodatage par convention du dépôt (les dates seules sont `*_start`/`*_end`).
_TIMESTAMP = re.compile(r"(_at|At|_dt|\bts)$|^datetime\.(now|fromtimestamp)\([^.]*\)$")
_LOCAL_HELPERS = {"_iso", "_rfc3339", "iso_utc"}
# Journaux : précision à la milliseconde, déjà suffixée Z (REV-429).
_EXEMPT = {"clock.py", "observability.py"}


def test_iso_z_is_rfc3339_utc_whatever_the_input():
    expected = "2027-01-02T03:04:05Z"
    assert iso_z(datetime(2027, 1, 2, 3, 4, 5)) == expected
    assert iso_z(datetime(2027, 1, 2, 3, 4, 5, tzinfo=UTC)) == expected
    plus2 = timezone(timedelta(hours=2))
    assert iso_z(datetime(2027, 1, 2, 5, 4, 5, tzinfo=plus2)) == expected
    assert iso_z(None) is None


def test_no_timestamp_is_serialised_outside_iso_z():
    offenders = []
    for path in sorted(APP.rglob("*.py")):
        if path.name in _EXEMPT:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef) and node.name in _LOCAL_HELPERS:
                offenders.append(f"{path.relative_to(APP)}:{node.lineno} def {node.name}")
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "isoformat"
                and _TIMESTAMP.search(ast.unparse(node.func.value))
            ):
                offenders.append(f"{path.relative_to(APP)}:{node.lineno} {ast.unparse(node)}")
    assert not offenders, "\n".join(offenders)
