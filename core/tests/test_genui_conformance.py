# SPDX-License-Identifier: Apache-2.0
"""P04 (ADR 0043 § 7) : corpus de conformité des traducteur OpenUI.

Le corpus ``fixtures/genui_conformance.json`` est une donnée, pas du code : chaque cas porte une
source étrangère et sa sortie attendue (document exact, ou refus exact ``[chemin, type, motif]``).
Il est rejoué contre le **vrai** validateur ``ephemeral_ui_errors`` (celui de ``compose_ui``), pas
une doublure. Deux familles :

- conformité : chaque ligne des tables du spike C01 (§ 6 OpenUI) a au moins un cas, et
  chaque motif de refus du traducteur est atteint (porte de complétude) ;
- rejet : refus déterministe, jamais ``internal``.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from app.configs.ephemeral_ui import ephemeral_ui_errors
from app.genui.adapter import Refusal, translate

CORPUS = json.loads(
    (Path(__file__).parent / "fixtures" / "genui_conformance.json").read_text(encoding="utf-8")
)
FORMATS = ("openui",)

# Noms de nœuds des tables du spike C01 (§ 5 et § 6) : tous doivent figurer dans le corpus.
SPIKE_NODES = {
    "openui": [
        "Stack", "Card", "CardHeader", "TextContent", "MarkDownRenderer", "Tabs", "TabItem",
        "Separator", "Table", "Col", "BarChart", "LineChart", "PieChart", "Series", "Slice",
        "Image", "ImageBlock", "ImageGallery", "Button", "Buttons", "IconButton", "Form", "Input",
        "TextArea", "Select", "DatePicker", "Slider", "EditableTable", "Modal", "Accordion",
        "Carousel", "Steps", "Callout", "CodeBlock", "Tag", "Icon", "Query", "Mutation", "Action",
    ],
}  # fmt: skip
# Motifs propres aux traducteurs (spike § 7) ; ceux de l'adaptateur sont testés à part.
TRANSLATOR_REASONS = {
    "unknown_node",
    "unsupported_prop",
    "binding",
    "action",
    "url",
    "inline_data",
    "limit",
    "syntax",
    "envelope",
}


def _source(fmt: str, case: dict[str, Any]) -> str:
    src = case["source"]
    return src if isinstance(src, str) else json.dumps(src)


def _translate(fmt: str, src: str) -> dict[str, Any] | Refusal:
    return translate(fmt, src, validate=ephemeral_ui_errors)


def _triples(out: Refusal) -> list[list[str]]:
    return [[n.path, n.type, n.reason] for n in out.nodes]


CASES = [(fmt, case) for fmt in FORMATS for case in CORPUS[fmt]]


@pytest.mark.parametrize(("fmt", "case"), CASES, ids=[f"{f}-{c['id']}" for f, c in CASES])
def test_corpus_case(fmt: str, case: dict[str, Any]) -> None:
    src = _source(fmt, case)
    out = _translate(fmt, src)
    assert _translate(fmt, src) == out  # déterministe
    if "document" in case:
        assert out == case["document"]
    else:
        assert isinstance(out, Refusal), out
        assert _triples(out) == case["refusal"]


def test_case_ids_are_unique_and_named_after_their_outcome() -> None:
    for fmt in FORMATS:
        ids = [c["id"] for c in CORPUS[fmt]]
        assert len(ids) == len(set(ids)), fmt
        for c in CORPUS[fmt]:
            assert c["id"].startswith("reject-") == ("refusal" in c), c["id"]
            assert ("refusal" in c) != ("document" in c), c["id"]


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_spike_node_has_a_case(fmt: str) -> None:
    def mentions(case: dict[str, Any], name: str) -> bool:
        src = _source(fmt, case)
        return re.search(rf"(?<![\w@]){name}\(", src) is not None

    missing = [n for n in SPIKE_NODES[fmt] if not any(mentions(c, n) for c in CORPUS[fmt])]
    assert missing == []


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_translator_reason_is_reached(fmt: str) -> None:
    reached = {r[2] for c in CORPUS[fmt] for r in c.get("refusal", [])}
    assert reached >= TRANSLATOR_REASONS, TRANSLATOR_REASONS - reached


def test_an_a2ui_source_is_refused_with_a_typed_error() -> None:
    out = _translate("a2ui", "[]")
    assert isinstance(out, Refusal), out
    assert _triples(out) == [["$", "a2ui", "unsupported_format"]]
