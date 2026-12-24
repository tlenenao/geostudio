# SPDX-License-Identifier: Apache-2.0
"""C02 (ADR 0043 § 7) : interface d'adaptation des descriptions d'UI étrangères.

Fermée par défaut : toute issue autre qu'un document traduit, borné et revalidé est un
refus typé ; aucune exception ne sort de ``translate``.
"""

from typing import Any

import pytest

from app.genui.adapter import (
    MAX_DEPTH,
    MAX_SOURCE_CHARS,
    MAX_WIDGETS,
    TRANSLATORS,
    Refusal,
    RefusedNode,
    Translation,
    TranslationRefused,
    translate,
)


def _doc(n_widgets: int = 1) -> dict[str, Any]:
    items = [
        {"id": f"w{i}", "widget": "text", "x": 0, "y": i, "w": 12, "h": 1, "props": {"text": "a"}}
        for i in range(n_widgets)
    ]
    return {"kind": "dashboard", "layout": {"type": "grid", "items": items}}


def _ok(_doc: dict[str, Any]) -> list[str]:
    return []


def _fixed(result: Any) -> dict[str, Any]:
    return {"fake": lambda _src: result}


def test_accepted_document_is_returned() -> None:
    doc = _doc(2)
    out = translate("fake", "src", validate=_ok, translators=_fixed(Translation(doc, depth=2)))
    assert out == doc


def test_unknown_format_is_refused() -> None:
    out = translate("nope", "src", validate=_ok, translators={})
    assert out == Refusal((RefusedNode("$", "nope", "unsupported_format"),))


def test_oversized_source_refused_before_translation() -> None:
    called: list[str] = []

    def spy(src: str) -> Translation:
        called.append(src)
        return Translation(_doc(), depth=1)

    out = translate("fake", "x" * (MAX_SOURCE_CHARS + 1), validate=_ok, translators={"fake": spy})
    assert isinstance(out, Refusal)
    assert out.nodes[0].reason == "limit"
    assert called == []
    # La borne elle-même est admise.
    assert (
        translate("fake", "x" * MAX_SOURCE_CHARS, validate=_ok, translators={"fake": spy}) == _doc()
    )


def test_non_string_source_refused() -> None:
    out = translate("fake", {"a": 1}, validate=_ok, translators=_fixed(Translation(_doc(), 1)))  # type: ignore[arg-type]
    assert isinstance(out, Refusal)
    assert out.nodes[0].reason == "syntax"


def test_typed_refusal_lists_every_unsupported_node_in_order() -> None:
    nodes = (
        RefusedNode("root/0", "Image", "url"),
        RefusedNode("root/1", "Button", "action"),
    )

    def refuse(_src: str) -> Translation:
        raise TranslationRefused(nodes)

    assert translate("fake", "s", validate=_ok, translators={"fake": refuse}) == Refusal(nodes)


@pytest.mark.parametrize("exc", [ValueError("boom"), KeyError("k"), RecursionError(), TypeError()])
def test_untyped_translator_error_fails_closed(exc: Exception) -> None:
    def crash(_src: str) -> Translation:
        raise exc

    out = translate("fake", "s", validate=_ok, translators={"fake": crash})
    assert out == Refusal((RefusedNode("$", "fake", "internal"),))


@pytest.mark.parametrize("bad", [None, {"kind": "dashboard"}, Translation(["x"], 1)])  # type: ignore[arg-type]
def test_malformed_translator_output_fails_closed(bad: Any) -> None:
    out = translate("fake", "s", validate=_ok, translators=_fixed(bad))
    assert out == Refusal((RefusedNode("$", "fake", "internal"),))


def test_depth_limit() -> None:
    ok = translate("fake", "s", validate=_ok, translators=_fixed(Translation(_doc(), MAX_DEPTH)))
    assert ok == _doc()
    out = translate(
        "fake", "s", validate=_ok, translators=_fixed(Translation(_doc(), MAX_DEPTH + 1))
    )
    assert isinstance(out, Refusal) and out.nodes[0].reason == "limit"


def test_widget_limit_counts_nested_widgets() -> None:
    doc = _doc(MAX_WIDGETS)
    ok = translate("fake", "s", validate=_ok, translators=_fixed(Translation(doc, 1)))
    assert ok == doc
    # Un widget imbriqué (onglets) compte aussi.
    nested = _doc(MAX_WIDGETS)
    nested["layout"]["items"][0]["props"] = {"tabs": [{"items": [{"widget": "text", "props": {}}]}]}
    out = translate("fake", "s", validate=_ok, translators=_fixed(Translation(nested, 1)))
    assert isinstance(out, Refusal) and out.nodes[0].reason == "limit"


def test_output_is_always_revalidated() -> None:
    seen: list[dict[str, Any]] = []

    def validate(doc: dict[str, Any]) -> list[str]:
        seen.append(doc)
        return ["widget 'form' has effects", "too many sources"]

    out = translate("fake", "s", validate=validate, translators=_fixed(Translation(_doc(), 1)))
    assert seen == [_doc()]
    assert out == Refusal(
        (
            RefusedNode("$", "document", "invalid_document", "widget 'form' has effects"),
            RefusedNode("$", "document", "invalid_document", "too many sources"),
        )
    )


def test_validator_crash_fails_closed() -> None:
    def validate(_doc: dict[str, Any]) -> list[str]:
        raise RuntimeError("x")

    out = translate("fake", "s", validate=validate, translators=_fixed(Translation(_doc(), 1)))
    assert out == Refusal((RefusedNode("$", "fake", "internal"),))


def test_translator_cannot_alter_the_returned_document_after_validation() -> None:
    doc = _doc()
    out = translate("fake", "s", validate=_ok, translators=_fixed(Translation(doc, 1)))
    assert out == doc and out is not doc


def test_refusal_is_deterministic() -> None:
    def refuse(_src: str) -> Translation:
        raise TranslationRefused((RefusedNode("a", "X", "unknown_node"),))

    runs = {translate("fake", "s", validate=_ok, translators={"fake": refuse}) for _ in range(5)}
    assert len(runs) == 1


# Revue finale C : le widget `text` interpole `{{var:x}}` et `{{champ}}` au rendu
# (shell builder/widgets/index.tsx). Un texte étranger qui en contient serait une liaison
# cachée : refus `binding`, quel que soit le traducteur, y compris dans un onglet.
@pytest.mark.parametrize("text", ["{{var:token}}", "a {{ var:x.y }} b", "{{nom}}", "x{{ a.b }}"])
def test_text_template_token_is_a_binding(text: str) -> None:
    item = {"id": "t", "widget": "text", "x": 0, "y": 0, "w": 12, "h": 1, "props": {"text": text}}
    tabs = {"id": "tb", "widget": "tabs", "props": {"tabs": [{"id": "a", "items": [item]}]}}
    doc = {"kind": "dashboard", "layout": {"type": "grid", "items": [tabs]}}
    out = translate("fake", "src", validate=_ok, translators=_fixed(Translation(doc, depth=2)))
    assert out == Refusal((RefusedNode("$/t", "text", "binding", "template token"),))


def test_text_without_template_token_is_kept() -> None:
    doc = _doc()
    doc["layout"]["items"][0]["props"]["text"] = "{ a } {{ } }} {{a b}}"
    out = translate("fake", "src", validate=_ok, translators=_fixed(Translation(doc, depth=1)))
    assert out == doc


def test_real_translator_refuses_template_tokens() -> None:
    import app.genui  # noqa: F401 - enregistre openui et jsonforms

    out = translate("openui", 'root = TextContent("{{var:k}}")', validate=_ok)
    assert isinstance(out, Refusal)
    assert [n.reason for n in out.nodes] == ["binding"]


def test_a2ui_is_no_longer_a_registered_format() -> None:
    # ADR 0040 (amendement 2026-12-24) : traducteur A2UI retiré ; refus typé, pas d'exception.
    import app.genui  # noqa: F401

    assert "a2ui" not in TRANSLATORS
    out = translate("a2ui", "[]", validate=_ok)
    assert isinstance(out, Refusal)
    assert [(n.type, n.reason) for n in out.nodes] == [("a2ui", "unsupported_format")]
