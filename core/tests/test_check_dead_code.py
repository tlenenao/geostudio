# SPDX-License-Identifier: Apache-2.0
"""M04 (#276) : seuls fonctions/classes/méthodes mortes de `app/` sont bloquantes."""

from types import SimpleNamespace

from scripts.check_dead_code import ROOT, dead


def _item(filename: str, typ: str, name: str = "x") -> SimpleNamespace:
    return SimpleNamespace(filename=ROOT / filename, typ=typ, name=name, first_lineno=3)


def test_dead_function_in_app_is_reported() -> None:
    assert dead([_item("app/a.py", "function", "orphan")]) == ["app/a.py:3: function orphan"]


def test_classes_methods_and_properties_are_gated() -> None:
    items = [_item("app/a.py", t) for t in ("class", "method", "property")]
    assert len(dead(items)) == 3


def test_fields_imports_and_test_code_are_not_gated() -> None:
    # Champs pydantic/SQLAlchemy (variable, attribute) = faux positifs massifs ;
    # imports et variables locales déjà couverts par ruff F401/F841.
    items = [
        _item("app/a.py", "variable"),
        _item("app/a.py", "attribute"),
        _item("app/a.py", "import"),
        _item("tests/test_a.py", "function"),
        _item("scripts/s.py", "function"),
    ]
    assert dead(items) == []
