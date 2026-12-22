# SPDX-License-Identifier: Apache-2.0
"""C03 (ADR 0043 § 7) : traducteur A2UI 1.0 (catalogue de base) -> sous-ensemble AppConfig.

Table de cas par nœud (spike C01 § 5), aller simple vers un document validé par le vrai
modèle ``BuilderConfig`` + ``document_warnings``, et fuzz (hypothesis) : aucune exception non
typée, aucune sortie hors bornes, refus déterministe.
"""

import json
from typing import Any

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig
from app.genui.a2ui import BASIC_CATALOG_ID
from app.genui.adapter import MAX_DEPTH, MAX_WIDGETS, TRANSLATORS, Refusal, translate


def _validate(doc: dict[str, Any]) -> list[str]:
    # Doublure du validateur EphemeralUi (couloir B, pas encore commité) : le vrai modèle d'app.
    try:
        cfg = BuilderConfig.model_validate(doc)
    except ValidationError as exc:
        return [str(e["msg"]) for e in exc.errors()]
    return document_warnings(cfg)


def _msgs(*components: dict[str, Any], **surface: Any) -> list[dict[str, Any]]:
    create = {"surfaceId": "s", "catalogId": BASIC_CATALOG_ID, "components": list(components)}
    create.update(surface)
    return [{"version": "1.0", "createSurface": create}]


def _run(messages: Any) -> dict[str, Any] | Refusal:
    src = messages if isinstance(messages, str) else json.dumps(messages)
    return translate("a2ui", src, validate=_validate)


def _reasons(out: Any) -> list[tuple[str, str, str]]:
    assert isinstance(out, Refusal), out
    return [(n.path, n.type, n.reason) for n in out.nodes]


def _items(out: Any) -> list[dict[str, Any]]:
    assert isinstance(out, dict), out
    return out["layout"]["items"]


def test_registered() -> None:
    assert "a2ui" in TRANSLATORS


def test_text_root() -> None:
    out = _run(_msgs({"id": "root", "component": "Text", "text": "Bonjour", "variant": "body"}))
    assert out == {
        "kind": "dashboard",
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "root",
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


def test_column_row_card_divider_tabs_flattened() -> None:
    out = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["title", "row", "sep", "tabs"]},
            {"id": "title", "component": "Text", "text": "Titre"},
            {"id": "row", "component": "Row", "children": ["a", "card"]},
            {"id": "a", "component": "Text", "text": "A", "weight": 1},
            {"id": "card", "component": "Card", "child": "b", "weight": 2},
            {"id": "b", "component": "Text", "text": "B"},
            {"id": "sep", "component": "Divider"},
            {
                "id": "tabs",
                "component": "Tabs",
                "tabs": [{"title": "Un", "child": "t1"}, {"title": "Deux", "child": "t2"}],
            },
            {"id": "t1", "component": "Text", "text": "un"},
            {"id": "t2", "component": "List", "direction": "vertical", "children": ["t3"]},
            {"id": "t3", "component": "Text", "text": "trois"},
        )
    )
    items = _items(out)
    geo = {i["id"]: (i["widget"], i["x"], i["y"], i["w"], i["h"]) for i in items}
    assert geo == {
        "title": ("text", 0, 0, 12, 2),
        "a": ("text", 0, 2, 4, 2),
        "b": ("text", 4, 2, 8, 2),
        "sep": ("richSection", 0, 4, 12, 1),
        "tabs": ("tabs", 0, 5, 12, 3),
    }
    tabs = next(i for i in items if i["id"] == "tabs")["props"]["tabs"]
    assert [(t["id"], t["label"]) for t in tabs] == [("t1", "Un"), ("t2", "Deux")]
    assert tabs[1]["items"] == [
        {"id": "t3", "widget": "text", "x": 0, "y": 0, "w": 12, "h": 2, "props": {"text": "trois"}}
    ]
    assert next(i for i in items if i["id"] == "sep")["props"] == {"markdown": "---"}


def test_update_components_upserts_in_order() -> None:
    msgs = _msgs({"id": "root", "component": "Text", "text": "v1"})
    msgs.append(
        {
            "version": "1.0",
            "updateComponents": {
                "surfaceId": "s",
                "components": [{"id": "root", "component": "Text", "text": "v2"}],
            },
        }
    )
    assert _items(_run(msgs))[0]["props"] == {"text": "v2"}


def test_horizontal_list_splits_columns() -> None:
    out = _run(
        _msgs(
            {"id": "root", "component": "List", "direction": "horizontal", "children": ["a", "b"]},
            {"id": "a", "component": "Text", "text": "A"},
            {"id": "b", "component": "Text", "text": "B"},
        )
    )
    assert [(i["x"], i["w"]) for i in _items(out)] == [(0, 6), (6, 6)]


def test_every_unsupported_node_listed_in_order() -> None:
    out = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["img", "btn", "in", "x", "m", "ic"]},
            {"id": "img", "component": "Image", "url": "https://evil.test/a.png"},
            {"id": "btn", "component": "Button", "child": "img", "action": {}},
            {"id": "in", "component": "TextField", "label": "n", "value": {"@path": "/n"}},
            {"id": "x", "component": "Marquee"},
            {"id": "m", "component": "Modal", "trigger": "a", "content": "b"},
            {"id": "ic", "component": "Icon", "name": "home"},
        )
    )
    assert _reasons(out) == [
        ("root/img", "Image", "url"),
        ("root/btn", "Button", "action"),
        ("root/in", "TextField", "binding"),
        ("root/x", "Marquee", "unknown_node"),
        ("root/m", "Modal", "action"),
        ("root/ic", "Icon", "unknown_node"),
    ]


def test_bindings_refused() -> None:
    out = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["a", "b", "c"]},
            {"id": "a", "component": "Text", "text": {"@path": "/x"}},
            {"id": "b", "component": "Row", "children": {"componentId": "a", "path": "/l"}},
            {"id": "c", "component": "Tabs", "tabs": [{"title": {"@call": "f"}, "child": "d"}]},
            {"id": "d", "component": "Text", "text": "D"},
        )
    )
    assert _reasons(out) == [
        ("root/a/text", "Text", "binding"),
        ("root/b/children", "Row", "binding"),
        ("root/c/tabs/0/title", "Tabs", "binding"),
    ]


def test_unknown_and_invalid_props_refused() -> None:
    out = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["a", "b", "c"], "onClick": "x"},
            {"id": "a", "component": "Text", "text": "A", "@metadata": {}},
            {"id": "b", "component": "Divider", "axis": "vertical"},
            {"id": "c", "component": "Text", "text": "C", "variant": "h1"},
        )
    )
    assert _reasons(out) == [
        ("root/onClick", "Column", "unsupported_prop"),
        ("root/a/@metadata", "Text", "unsupported_prop"),
        ("root/b/axis", "Divider", "unsupported_prop"),
        ("root/c/variant", "Text", "unsupported_prop"),
    ]


def test_accessibility_absorbed_on_presentation_only() -> None:
    acc = {"label": "titre"}
    ok = _run(_msgs({"id": "root", "component": "Text", "text": "T", "@accessibility": acc}))
    assert _items(ok)[0]["props"] == {"text": "T"}
    out = _run(_msgs({"id": "root", "component": "Column", "children": [], "@accessibility": acc}))
    assert _reasons(out) == [("root/@accessibility", "Column", "unsupported_prop")]


def test_envelope_refusals() -> None:
    assert _reasons(
        _run(_msgs({"id": "root", "component": "Text", "text": "a"}, dataModel={"a": 1}))
    ) == [("$/0/createSurface/dataModel", "createSurface", "inline_data")]
    assert _reasons(
        _run(_msgs({"id": "root", "component": "Text", "text": "a"}, sendDataModel=True))
    ) == [("$/0/createSurface/sendDataModel", "createSurface", "unsupported_prop")]
    assert _reasons(
        _run(_msgs({"id": "root", "component": "Text", "text": "a"}, catalogId="x:y"))
    ) == [("$/0/createSurface/catalogId", "createSurface", "envelope")]
    msgs = _msgs({"id": "root", "component": "Text", "text": "a"})
    msgs[0]["version"] = "0.9"
    assert _reasons(_run(msgs)) == [("$/0/version", "createSurface", "envelope")]
    msgs = _msgs({"id": "root", "component": "Text", "text": "a"})
    msgs.append({"version": "1.0", "deleteSurface": {"surfaceId": "s"}})
    assert _reasons(_run(msgs)) == [("$/1", "deleteSurface", "envelope")]
    msgs = _msgs({"id": "root", "component": "Text", "text": "a"})
    msgs.append({"version": "1.0", "updateComponents": {"surfaceId": "t", "components": []}})
    assert _reasons(_run(msgs)) == [
        ("$/1/updateComponents/surfaceId", "updateComponents", "envelope")
    ]
    assert _reasons(
        _run([{"version": "1.0", "updateComponents": {"surfaceId": "s", "components": []}}])
    ) == [("$/0", "updateComponents", "envelope")]
    assert _reasons(_run({"version": "1.0"})) == [("$", "a2ui", "syntax")]
    assert _reasons(_run("[")) == [("$", "a2ui", "syntax")]
    assert _reasons(_run([])) == [("$", "a2ui", "envelope")]


def test_structural_errors() -> None:
    assert _reasons(_run(_msgs({"id": "a", "component": "Text", "text": "a"}))) == [
        ("$", "a2ui", "syntax")  # pas de racine
    ]
    cyc = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["a"]},
            {"id": "a", "component": "Card", "child": "root"},
        )
    )
    assert _reasons(cyc) == [("root/a/root", "Column", "syntax")]
    dangling = _run(_msgs({"id": "root", "component": "Card", "child": "nope"}))
    assert _reasons(dangling) == [("root/nope", "nope", "syntax")]
    shared = _run(
        _msgs(
            {"id": "root", "component": "Column", "children": ["a", "a"]},
            {"id": "a", "component": "Text", "text": "A"},
        )
    )
    assert _reasons(shared) == [("root/a", "Text", "syntax")]
    orphan = _run(
        _msgs(
            {"id": "root", "component": "Text", "text": "r"},
            {"id": "lost", "component": "Text", "text": "?"},
        )
    )
    assert _reasons(orphan) == [("lost", "Text", "syntax")]


def test_depth_limit_refused_without_recursing_further() -> None:
    comps = [{"id": f"c{i}", "component": "Column", "children": [f"c{i + 1}"]} for i in range(200)]
    comps[0]["id"] = "root"
    comps.append({"id": "c200", "component": "Text", "text": "fond"})
    out = _run(_msgs(*comps))
    reasons = _reasons(out)
    assert len(reasons) == 1 and reasons[0][2] == "limit"
    # La borne elle-même est admise.
    ok = [
        {"id": f"c{i}", "component": "Column", "children": [f"c{i + 1}"]}
        for i in range(MAX_DEPTH - 1)
    ]
    ok[0]["id"] = "root"
    ok.append({"id": f"c{MAX_DEPTH - 1}", "component": "Text", "text": "fond"})
    assert isinstance(_run(_msgs(*ok)), dict)


def test_row_narrower_than_children_refused() -> None:
    kids = [f"t{i}" for i in range(13)]
    out = _run(
        _msgs(
            {"id": "root", "component": "Row", "children": kids},
            *({"id": k, "component": "Text", "text": k} for k in kids),
        )
    )
    assert _reasons(out)[0][2] == "limit"


def test_extreme_weights_do_not_crash() -> None:
    # 1e308 + 1e308 = inf -> NaN ; 1e400 entier -> OverflowError : refus typé, jamais `internal`.
    for weights in ([1e308, 1e308], [1e308], [10**400, 1]):
        kids = [f"t{i}" for i in range(len(weights))]
        msgs = _msgs(
            {"id": "root", "component": "Row", "children": kids},
            *(
                {"id": k, "component": "Text", "text": k, "weight": w}
                for k, w in zip(kids, weights, strict=True)
            ),
        )
        out = translate("a2ui", json.dumps(msgs), validate=lambda d: [])
        assert {r[2] for r in _reasons(out)} == {"unsupported_prop"}
    ok = _msgs(
        {"id": "root", "component": "Row", "children": ["a", "b"]},
        {"id": "a", "component": "Text", "text": "a", "weight": 1e6},
        {"id": "b", "component": "Text", "text": "b", "weight": 1},
    )
    assert [(i["x"], i["w"]) for i in _items(_run(ok))] == [(0, 11), (11, 1)]


# --- fuzz ----------------------------------------------------------------------------------

_NAMES = ["Text", "Column", "Row", "List", "Card", "Tabs", "Divider", "Image", "Button", "Zz"]
_ids = st.sampled_from([f"n{i}" for i in range(8)] + ["root"])
_scalar = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-3, 20),
    st.integers(),
    st.floats(allow_nan=True),
    st.text(max_size=5),
)
_val = st.one_of(
    _scalar,
    _ids,
    st.lists(_ids, max_size=4),
    st.fixed_dictionaries({"@path": st.text(max_size=3)}),
    st.lists(
        st.fixed_dictionaries(
            {"title": st.one_of(st.text(max_size=3), st.integers()), "child": _ids}
        ),
        max_size=3,
    ),
)
_component = st.fixed_dictionaries(
    {"id": _ids, "component": st.sampled_from(_NAMES)},
    optional={
        k: _val
        for k in [
            "text",
            "children",
            "child",
            "tabs",
            "weight",
            "axis",
            "direction",
            "variant",
            "url",
            "@accessibility",
        ]
    },
)
_messages = st.lists(_component, min_size=1, max_size=14).map(lambda cs: _msgs(*cs))


def _check(src: str) -> None:
    first = translate("a2ui", src, validate=_validate)
    assert translate("a2ui", src, validate=_validate) == first  # déterministe
    if isinstance(first, Refusal):
        assert first.nodes and all(n.reason != "internal" for n in first.nodes)
        return
    items = first["layout"]["items"]
    assert sum(1 for _ in _walk(first)) <= MAX_WIDGETS
    for it in items:
        assert 0 <= it["x"] and it["w"] >= 1 and it["x"] + it["w"] <= 12


def _walk(node: Any) -> Any:
    if isinstance(node, dict):
        if isinstance(node.get("widget"), str):
            yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(_messages)
def test_fuzz_random_trees(messages: list[dict[str, Any]]) -> None:
    _check(json.dumps(messages))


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
