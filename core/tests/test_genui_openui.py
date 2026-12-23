# SPDX-License-Identifier: Apache-2.0
"""C04 (ADR 0043 § 7) : traducteur OpenUI Lang 1.x -> sous-ensemble AppConfig.

Table de cas par nœud (spike C01 § 6), aller simple vers un document validé par le vrai
modèle ``BuilderConfig`` + ``document_warnings``, et fuzz (hypothesis) : aucune exception non
typée, aucune sortie hors bornes, refus déterministe.
"""

import json
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig
from app.genui.adapter import MAX_DEPTH, MAX_WIDGETS, TRANSLATORS, Refusal, translate


def _validate(doc: dict[str, Any]) -> list[str]:
    # Doublure du validateur EphemeralUi (couloir B, pas encore commité) : le vrai modèle d'app.
    try:
        cfg = BuilderConfig.model_validate(doc)
    except ValidationError as exc:
        return [str(e["msg"]) for e in exc.errors()]
    return document_warnings(cfg)


def _run(src: str) -> dict[str, Any] | Refusal:
    return translate("openui", src, validate=_validate)


def _reasons(out: Any) -> list[tuple[str, str, str]]:
    assert isinstance(out, Refusal), out
    return [(n.path, n.type, n.reason) for n in out.nodes]


def _items(out: Any) -> list[dict[str, Any]]:
    assert isinstance(out, dict), out
    return out["layout"]["items"]


def _geo(out: Any) -> dict[str, tuple[Any, ...]]:
    return {i["id"]: (i["widget"], i["x"], i["y"], i["w"], i["h"]) for i in _items(out)}


def test_registered() -> None:
    assert "openui" in TRANSLATORS


def test_text_root() -> None:
    out = _run('root = TextContent("Bonjour", "large")')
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


def test_stack_card_header_markdown_separator_tabs_flattened() -> None:
    src = """
// commentaire
root = Stack([header, row, Separator(), tabs], "column", "m")
header = CardHeader("Ventes *Q1*", "Bilan")
row = Stack([a, Card([MarkDownRenderer("**gras**")], "sunk")], "row")
a = TextContent('l\\'été')   # commentaire
tabs = Tabs([TabItem("un", "Un", [TextContent("un")]), deux])
deux = TabItem("deux", "Deux", [Stack([TextContent("trois")])])
"""
    out = _run(src)
    assert _geo(out) == {
        "header": ("richSection", 0, 0, 12, 2),
        "a": ("text", 0, 2, 6, 2),
        "row-children-1-children-0": ("richSection", 6, 2, 6, 2),
        "root-children-2": ("richSection", 0, 4, 12, 1),
        "tabs": ("tabs", 0, 5, 12, 3),
    }
    items = {i["id"]: i for i in _items(out)}
    assert items["header"]["props"] == {"markdown": "## Ventes \\*Q1\\*\n\nBilan"}
    assert items["a"]["props"] == {"text": "l'été"}
    assert items["row-children-1-children-0"]["props"] == {"markdown": "**gras**"}
    assert items["root-children-2"]["props"] == {"markdown": "---"}
    tabs = items["tabs"]["props"]["tabs"]
    assert [(t["id"], t["label"]) for t in tabs] == [("un", "Un"), ("deux", "Deux")]
    assert tabs[1]["items"] == [
        {
            "id": "deux-content-0-children-0",
            "widget": "text",
            "x": 0,
            "y": 0,
            "w": 12,
            "h": 2,
            "props": {"text": "trois"},
        }
    ]


def test_null_skips_optional_and_root_alias() -> None:
    out = _run('root = page\npage = Stack([TextContent("a"), TextContent("b")], null, null, null)')
    assert _geo(out) == {
        "page-children-0": ("text", 0, 0, 12, 2),
        "page-children-1": ("text", 0, 2, 12, 2),
    }


def test_every_unsupported_node_listed_in_order() -> None:
    src = (
        'root = Stack([Image("https://evil.test/a.png"), Button("Go"), Input("n"),'
        ' BarChart(["a"], []), Marquee(), Modal(), TabItem("v", "t", [])])'
    )
    assert _reasons(_run(src)) == [
        ("root/children/0", "Image", "url"),
        ("root/children/1", "Button", "action"),
        ("root/children/2", "Input", "binding"),
        ("root/children/3", "BarChart", "inline_data"),
        ("root/children/4", "Marquee", "unknown_node"),
        ("root/children/5", "Modal", "action"),
        ("root/children/6", "TabItem", "unknown_node"),
    ]


def test_statement_level_refusals() -> None:
    src = 'root = TextContent("n" + 1)\n$t = "x"\nq = Query("tool", {}, {rows: []})'
    assert _reasons(_run(src)) == [
        ("root", "expression", "binding"),
        ("$t", "state", "binding"),
    ]


def test_walk_level_refusals() -> None:
    src = """root = Stack([TextContent($t), b, d, q, Action([d])])
b = @Count([1])
d = @ToAssistant("hi")
q = Query("tool", {}, {rows: []})
"""
    assert _reasons(_run(src)) == [
        ("root/children/0/text", "TextContent", "binding"),
        ("b", "@Count", "binding"),
        ("d", "@ToAssistant", "action"),
        ("q", "Query", "binding"),
        ("root/children/4", "Action", "action"),
    ]


def test_invalid_props_refused() -> None:
    src = """root = Stack([a, b, c, d, e, f], "diagonal")
a = TextContent("A", "huge")
b = TextContent("B", "small", "extra")
c = TextContent(42)
d = Separator("vertical")
e = Stack(TextContent("x"))
f = MarkDownRenderer()
"""
    assert _reasons(_run(src)) == [
        ("root/direction", "Stack", "unsupported_prop"),
    ]
    src = src.replace(', "diagonal"', "")
    assert _reasons(_run(src)) == [
        ("a/size", "TextContent", "unsupported_prop"),
        ("b", "TextContent", "unsupported_prop"),
        ("c/text", "TextContent", "unsupported_prop"),
        ("d/orientation", "Separator", "unsupported_prop"),
        ("e/children", "Stack", "unsupported_prop"),
        ("f/textMarkdown", "MarkDownRenderer", "unsupported_prop"),
    ]


def test_structural_errors() -> None:
    assert _reasons(_run('page = TextContent("a")')) == [("$", "openui", "syntax")]
    assert _reasons(_run("root = Stack([a])\na = Card([root])")) == [
        ("a/children/0", "root", "syntax")  # cycle
    ]
    assert _reasons(_run("root = Stack([nope])")) == [("root/children/0", "nope", "syntax")]
    assert _reasons(_run('root = Stack([a, a])\na = TextContent("A")')) == [
        ("root/children/1", "a", "syntax")  # partagé
    ]
    assert _reasons(_run('root = TextContent("r")\nlost = TextContent("?")')) == [
        ("lost", "statement", "syntax")  # orphelin
    ]
    assert _reasons(_run('root = TextContent("a")\nroot = TextContent("b")')) == [
        ("root", "statement", "syntax")  # redéfinition
    ]
    assert _reasons(_run('root = TextContent("a"')) == [("root", "openui", "syntax")]
    assert _reasons(_run('root TextContent("a")')) == [("$", "openui", "syntax")]
    assert _reasons(_run('root = TextContent("a") x')) == [("root", "openui", "syntax")]
    assert _reasons(_run('root = TextContent("a;b");')) == [("$", "openui", "syntax")]
    assert _reasons(_run('root = TextContent("\\q")')) == [("root", "openui", "syntax")]
    assert _reasons(_run('```openui\nroot = TextContent("a")\n```')) == [("$", "openui", "syntax")]
    assert _reasons(_run(']]>openui:begin\nroot = TextContent("a")')) == [
        ("$", "openui", "envelope")
    ]
    assert _reasons(_run("root = 1 -2")) == [("root", "expression", "binding")]


def test_tab_errors() -> None:
    assert _reasons(_run("root = Tabs([])")) == [("root/items", "Tabs", "unsupported_prop")]
    assert _reasons(_run('root = Tabs([TextContent("x")])')) == [
        ("root/items/0", "TextContent", "unsupported_prop")
    ]
    dup = 'root = Tabs([TabItem("v", "A", []), TabItem("v", "B", [])])'
    assert _reasons(_run(dup)) == [("root/items/1/value", "TabItem", "unsupported_prop")]


def test_depth_limit_refused_without_recursing_further() -> None:
    deep = "root = " + "Stack([" * 60 + 'TextContent("fond")' + "])" * 60
    reasons = _reasons(_run(deep))
    assert len(reasons) == 1 and reasons[0][2] == "limit"
    ok = "root = " + "Stack([" * (MAX_DEPTH - 1) + 'TextContent("f")' + "])" * (MAX_DEPTH - 1)
    assert isinstance(_run(ok), dict)
    nested = "root = " + "[" * 200 + "]" * 200
    assert _reasons(_run(nested)) == [("$", "openui", "limit")]
    aliases = "root = a0\n" + "".join(f"a{i} = a{i + 1}\n" for i in range(2000))
    aliases += 'a2000 = TextContent("x")'
    assert [r[2] for r in _reasons(_run(aliases))] == ["limit"]


def test_row_narrower_than_children_refused() -> None:
    kids = ", ".join(f'TextContent("{i}")' for i in range(13))
    assert _reasons(_run(f'root = Stack([{kids}], "row")'))[0][2] == "limit"
    twelve = ", ".join(f'TextContent("{i}")' for i in range(12))
    widths = [i["w"] for i in _items(_run(f'root = Stack([{twelve}], "row")'))]
    assert widths == [1] * 12


# --- fuzz ----------------------------------------------------------------------------------

_NAMES = [
    "Stack",
    "Card",
    "CardHeader",
    "TextContent",
    "MarkDownRenderer",
    "Tabs",
    "TabItem",
    "Separator",
    "Image",
    "Zz",
]
_refs = st.sampled_from([f"n{i}" for i in range(6)] + ["root"])
_atom = st.one_of(
    _refs,
    st.sampled_from(['"row"', '"column"', "null", "true", "1", "-2.5e3", "$s", "'x'", '"\\n"']),
    st.sampled_from(['TextContent("t")', "Separator()", 'MarkDownRenderer("# m")']),
    st.text(max_size=6).map(lambda s: '"' + s.replace("\\", "").replace('"', "") + '"'),
)


def _expr(children: st.SearchStrategy[str]) -> st.SearchStrategy[str]:
    return st.one_of(
        st.lists(children, max_size=4).map(lambda xs: "[" + ", ".join(xs) + "]"),
        st.tuples(st.sampled_from(_NAMES), st.lists(children, max_size=4)).map(
            lambda t: f"{t[0]}({', '.join(t[1])})"
        ),
    )


_expression = st.recursive(_atom, _expr, max_leaves=12)
# Noms uniques avec `root` en tête : beaucoup de programmes atteignent la traduction complète.
_program = st.lists(_expression, min_size=1, max_size=7).map(
    lambda es: "\n".join(f"{'root' if i == 0 else f'n{i}'} = {e}" for i, e in enumerate(es))
)

_leaf = st.sampled_from(['TextContent("t")', "Separator()", 'MarkDownRenderer("# m")'])
# Arbres bien formés (mise en page, onglets, profondeur) : exercent le chemin d'acceptation.
_valid_tree = st.recursive(
    _leaf,
    lambda c: st.one_of(
        st.tuples(
            st.sampled_from(["Stack", "Card"]),
            st.lists(c, max_size=5),
            st.sampled_from(["", ', "row"', ', "column"', ", null"]),
        ).map(lambda t: f"{t[0]}([{', '.join(t[1])}]{t[2]})"),
        st.lists(st.lists(c, max_size=3), min_size=1, max_size=3).map(
            lambda tabs: (
                "Tabs(["
                + ", ".join(f'TabItem("v{i}", "T", [{", ".join(x)}])' for i, x in enumerate(tabs))
                + "])"
            )
        ),
    ),
    max_leaves=16,
)


def _check(src: str) -> None:
    first = translate("openui", src, validate=_validate)
    assert translate("openui", src, validate=_validate) == first  # déterministe
    if isinstance(first, Refusal):
        assert first.nodes and all(n.reason != "internal" for n in first.nodes)
        return
    assert sum(1 for _ in _walk(first)) <= MAX_WIDGETS
    for it in first["layout"]["items"]:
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
@given(st.one_of(_program, _valid_tree.map(lambda t: f"root = {t}")))
def test_fuzz_random_programs(src: str) -> None:
    _check(src)


@settings(max_examples=300, deadline=None)
@given(st.text(alphabet="root=SackT(x)[]{},:\"'$@.+-?\n #/\\0123", max_size=120))
def test_fuzz_grammar_soup(src: str) -> None:
    _check(src)


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=200))
def test_fuzz_arbitrary_text(src: str) -> None:
    _check(src)


@pytest.mark.parametrize(
    "md",
    [
        "![x](https://evil.test/p.png?d=1)",
        "[click](https://phish.test)",
        "[click] (javascript:alert(1))",
        "[click][r]\n\n[r]: https://phish.test",
        "  [r]: /relative",
        "<https://phish.test>",
        "<img src=x onerror=alert(1)>",
        "</p><a href='//phish.test'>x</a>",
        "<!-- c -->",
        "voir https://phish.test",
        "voir www.phish.test",
        "HTTP://PHISH.TEST",
        "écrire à victim@phish.test",
        "mailto:victim@phish.test",
        # marked lie un autolien après « _ » (pas de frontière de mot) ou une partie
        # locale de courriel en ponctuation : revue C04 (contournements réels).
        "_https://phish.test",
        "_www.phish.test",
        "a_www.phish.test",
        "-@phish.test",
        "+@phish.test",
        "a.@phish.test",
        "a@-phish.test",
    ],
)
def test_markdown_links_images_and_html_refused(md: str) -> None:
    src = f"root = MarkDownRenderer({json.dumps(md)})"
    assert _reasons(_run(src)) == [("root/textMarkdown", "MarkDownRenderer", "url")]


def test_card_header_bare_url_refused() -> None:
    assert _reasons(_run('root = CardHeader("https://phish.test", "sous")')) == [
        ("root/title", "CardHeader", "url")
    ]
    assert _reasons(_run('root = CardHeader("t", "www.phish.test")')) == [
        ("root/subtitle", "CardHeader", "url")
    ]


def test_plain_markdown_kept() -> None:
    md = "## Titre\n\n**gras** et *it*, a < b, [note] seule, x@ y, 2 > 1\n\n- un\n- deux"
    out = _items(_run(f"root = MarkDownRenderer({json.dumps(md)})"))
    assert out[0]["props"] == {"markdown": md}
