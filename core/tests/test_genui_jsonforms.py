# SPDX-License-Identifier: Apache-2.0
"""I08 (ADR 0043 § 7) : traducteur JSON Forms (UI schema) -> sous-ensemble AppConfig.

Table de cas par élément (spike ``2026-12-23-spike-jsonforms.md``), aller simple vers un document
validé par le vrai validateur ``EphemeralUi``, et fuzz : aucune exception non typée, aucune
sortie hors bornes, refus déterministe.
"""

import json
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.configs.ephemeral_ui import ephemeral_ui_errors
from app.genui.adapter import MAX_DEPTH, MAX_WIDGETS, TRANSLATORS, Refusal, translate


def _validate(doc: dict[str, Any]) -> list[str]:
    return ephemeral_ui_errors(doc, extensions={})


def _run(source: Any) -> dict[str, Any] | Refusal:
    src = source if isinstance(source, str) else json.dumps(source)
    return translate("jsonforms", src, validate=_validate)


def _ui(uischema: Any, **extra: Any) -> dict[str, Any]:
    return {"uischema": uischema, **extra}


def _reasons(out: Any) -> list[tuple[str, str, str]]:
    assert isinstance(out, Refusal), out
    return [(n.path, n.type, n.reason) for n in out.nodes]


def _items(out: Any) -> list[dict[str, Any]]:
    assert isinstance(out, dict), out
    return out["layout"]["items"]


def test_registered() -> None:
    assert "jsonforms" in TRANSLATORS


def test_label_root() -> None:
    out = _run(_ui({"type": "Label", "text": "Bonjour"}))
    assert out == {
        "kind": "dashboard",
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "jf",
                    "widget": "text",
                    "x": 0,
                    "y": 0,
                    "w": 12,
                    "h": 2,
                    "props": {"text": "Bonjour"},
                }
            ],
        },
    }


def test_layouts_group_and_categorization_flattened() -> None:
    out = _run(
        _ui(
            {
                "type": "VerticalLayout",
                "elements": [
                    {
                        "type": "Group",
                        "label": "Synthèse",
                        "elements": [{"type": "Label", "text": "A"}],
                    },
                    {
                        "type": "HorizontalLayout",
                        "elements": [
                            {"type": "Label", "text": "g"},
                            {"type": "Label", "text": "m"},
                            {"type": "Label", "text": "d"},
                        ],
                    },
                    {
                        "type": "Categorization",
                        "label": "Détail",
                        "elements": [
                            {
                                "type": "Category",
                                "label": "Un",
                                "elements": [{"type": "Label", "text": "1"}],
                            },
                            {"type": "Category", "label": "Deux", "elements": []},
                        ],
                    },
                ],
            },
            schema={"type": "object"},
            data={},
        )
    )
    items = _items(out)
    assert [(i["id"], i["widget"], i["x"], i["y"], i["w"], i["h"]) for i in items] == [
        ("jf-0", "richSection", 0, 0, 12, 1),
        ("jf-0-0", "text", 0, 1, 12, 2),
        ("jf-1-0", "text", 0, 3, 4, 2),
        ("jf-1-1", "text", 4, 3, 4, 2),
        ("jf-1-2", "text", 8, 3, 4, 2),
        ("jf-2", "richSection", 0, 5, 12, 1),
        ("jf-2-tabs", "tabs", 0, 6, 12, 3),
    ]
    assert items[0]["props"] == {"markdown": "## Synthèse"}
    tabs = items[-1]["props"]["tabs"]
    assert [(t["id"], t["label"]) for t in tabs] == [("jf-2-0", "Un"), ("jf-2-1", "Deux")]
    assert tabs[0]["items"][0]["props"] == {"text": "1"} and tabs[1]["items"] == []


def test_group_label_is_escaped_markdown() -> None:
    out = _run(_ui({"type": "Group", "label": "# *gras*", "elements": []}))
    assert _items(out)[0]["props"] == {"markdown": "## \\# \\*gras\\*"}


@pytest.mark.parametrize(
    ("uischema", "expected"),
    [
        ({"type": "Control", "scope": "#/properties/x"}, [("$/uischema", "Control", "binding")]),
        ({"type": "ListWithDetail"}, [("$/uischema", "ListWithDetail", "unknown_node")]),
        (
            {"type": "Category", "label": "x", "elements": []},
            [("$/uischema", "Category", "syntax")],
        ),
        (
            {"type": "Label", "text": "x", "rule": {"effect": "HIDE", "condition": {}}},
            [("$/uischema/rule", "Label", "binding")],
        ),
        (
            {"type": "Label", "text": "x", "options": {"a": 1}},
            [("$/uischema/options", "Label", "unsupported_prop")],
        ),
        (
            {"type": "Label", "text": "x", "i18n": "k"},
            [("$/uischema/i18n", "Label", "unsupported_prop")],
        ),
        ({"type": "Label", "text": 3}, [("$/uischema/text", "Label", "unsupported_prop")]),
        ({"type": "Label"}, [("$/uischema/text", "Label", "unsupported_prop")]),
        (
            {"type": "Group", "label": "voir https://x.org", "elements": []},
            [("$/uischema/label", "Group", "url")],
        ),
        (
            {"type": "VerticalLayout", "elements": [{"type": "Label", "text": "a"}, "x"]},
            [("$/uischema/elements/1", "element", "syntax")],
        ),
        (
            {"type": "VerticalLayout"},
            [("$/uischema/elements", "VerticalLayout", "unsupported_prop")],
        ),
        (
            {
                "type": "Categorization",
                "label": "c",
                "elements": [{"type": "Categorization", "label": "n", "elements": []}],
            },
            [("$/uischema/elements/0", "Categorization", "unknown_node")],
        ),
        (
            {"type": "Categorization", "label": "c", "elements": [{"type": "Label", "text": "a"}]},
            [("$/uischema/elements/0", "Label", "unsupported_prop")],
        ),
        (
            {"type": "Categorization", "label": "c", "elements": []},
            [("$/uischema/elements", "Categorization", "unsupported_prop")],
        ),
        (
            {
                "type": "VerticalLayout",
                "elements": [
                    {"type": "Control", "scope": "#/properties/a"},
                    {"type": "Label", "text": "ok"},
                    {"type": "Button"},
                ],
            },
            [
                ("$/uischema/elements/0", "Control", "binding"),
                ("$/uischema/elements/2", "Button", "unknown_node"),
            ],
        ),
    ],
)
def test_element_refusals(uischema: dict[str, Any], expected: list[tuple[str, str, str]]) -> None:
    assert _reasons(_run(_ui(uischema))) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("{", [("$", "jsonforms", "syntax")]),
        ("[" * 20_000, [("$", "jsonforms", "syntax")]),  # RecursionError de json.loads
        ([], [("$", "jsonforms", "syntax")]),
        ({}, [("$/uischema", "jsonforms", "envelope")]),
        ({"uischema": "x"}, [("$/uischema", "jsonforms", "syntax")]),
        (
            _ui({"type": "Label", "text": "a"}, data={"x": 1}),
            [("$/data", "jsonforms", "inline_data")],
        ),
        (_ui({"type": "Label", "text": "a"}, schema=[]), [("$/schema", "jsonforms", "syntax")]),
        (
            _ui({"type": "Label", "text": "a"}, renderers=[]),
            [("$/renderers", "jsonforms", "envelope")],
        ),
        ({"uischema": {"text": "a"}}, [("$/uischema/type", "element", "syntax")]),
    ],
)
def test_envelope_refusals(source: Any, expected: list[tuple[str, str, str]]) -> None:
    assert _reasons(_run(source)) == expected


def test_depth_at_limit_accepted_and_above_refused() -> None:
    def nested(levels: int) -> dict[str, Any]:
        node: dict[str, Any] = {"type": "Label", "text": "x"}
        for _ in range(levels - 1):
            node = {"type": "VerticalLayout", "elements": [node]}
        return node

    assert isinstance(_run(_ui(nested(MAX_DEPTH))), dict)
    # Refus levé par le traducteur au premier niveau de trop, pas a posteriori par l'adaptateur.
    deepest = "$/uischema" + "/elements/0" * MAX_DEPTH
    assert _reasons(_run(_ui(nested(MAX_DEPTH + 1)))) == [(deepest, "Label", "limit")]


def test_row_narrower_than_children_refused() -> None:
    labels = [{"type": "Label", "text": str(i)} for i in range(13)]
    out = _run(_ui({"type": "HorizontalLayout", "elements": labels}))
    assert _reasons(out) == [("$/uischema", "HorizontalLayout", "limit")]


def test_too_many_widgets_refused_by_adapter() -> None:
    labels = [{"type": "Label", "text": str(i)} for i in range(MAX_WIDGETS + 1)]
    out = _run(_ui({"type": "VerticalLayout", "elements": labels}))
    assert _reasons(out) == [("$", "jsonforms", "limit")]


# --- fuzz ----------------------------------------------------------------------------------

_TYPES = [
    "VerticalLayout",
    "HorizontalLayout",
    "Group",
    "Categorization",
    "Category",
    "Label",
    "Control",
    "Other",
]
_scalar = st.one_of(st.none(), st.booleans(), st.integers(), st.floats(), st.text(max_size=5))
_element = st.recursive(
    st.fixed_dictionaries(
        {"type": st.sampled_from(_TYPES)},
        optional={"text": _scalar, "label": _scalar, "scope": st.text(max_size=3)},
    ),
    lambda c: st.fixed_dictionaries(
        {"type": st.sampled_from(_TYPES), "elements": st.lists(c, max_size=4)},
        optional={"label": _scalar, "options": st.just({})},
    ),
    max_leaves=16,
)


def _walk(node: Any) -> Any:
    if isinstance(node, dict):
        if isinstance(node.get("widget"), str):
            yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _check(src: str) -> None:
    first = translate("jsonforms", src, validate=_validate)
    assert translate("jsonforms", src, validate=_validate) == first  # déterministe
    if isinstance(first, Refusal):
        assert first.nodes and all(n.reason != "internal" for n in first.nodes)
        return
    assert sum(1 for _ in _walk(first)) <= MAX_WIDGETS
    for it in first["layout"]["items"]:
        assert 0 <= it["x"] and it["w"] >= 1 and it["x"] + it["w"] <= 12


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(_element)
def test_fuzz_random_trees(element: dict[str, Any]) -> None:
    _check(json.dumps(_ui(element)))


@settings(max_examples=300, deadline=None)
@given(
    st.recursive(
        _scalar,
        lambda c: st.lists(c, max_size=4) | st.dictionaries(st.text(max_size=8), c, max_size=4),
    )
)
def test_fuzz_arbitrary_json(value: Any) -> None:
    _check(json.dumps(value))


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=200))
def test_fuzz_arbitrary_text(src: str) -> None:
    _check(src)
