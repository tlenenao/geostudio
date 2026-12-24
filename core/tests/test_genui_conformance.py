# SPDX-License-Identifier: Apache-2.0
"""P04 (ADR 0043 § 7) : corpus de conformité des traducteurs OpenUI et A2UI.

Le corpus ``fixtures/genui_conformance.json`` est une donnée, pas du code : chaque cas porte une
source étrangère et sa sortie attendue (document exact, ou refus exact ``[chemin, type, motif]``).
Il est rejoué contre le **vrai** validateur ``ephemeral_ui_errors`` (celui de ``compose_ui``), pas
une doublure. Trois familles :

- conformité : chaque ligne des tables du spike C01 (§ 5 A2UI, § 6 OpenUI) a au moins un cas, et
  chaque motif de refus d'un traducteur est atteint dans chaque format (porte de complétude) ;
- bascule : une même UI écrite dans les deux formats donne le même document ; une source donnée
  sous le mauvais format est refusée, jamais traduite à moitié ;
- rejet : refus déterministe, jamais ``internal``.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from app.configs.ephemeral_ui import ephemeral_ui_errors
from app.genui.a2ui import BASIC_CATALOG_ID
from app.genui.adapter import Refusal, translate

CORPUS = json.loads(
    (Path(__file__).parent / "fixtures" / "genui_conformance.json").read_text(encoding="utf-8")
)
FORMATS = ("a2ui", "openui")

# Noms de nœuds des tables du spike C01 (§ 5 et § 6) : tous doivent figurer dans le corpus.
SPIKE_NODES = {
    "a2ui": [
        "Text", "Column", "Row", "List", "Card", "Tabs", "Divider", "Modal", "Button", "Image",
        "Video", "AudioPlayer", "Icon", "TextField", "CheckBox", "ChoicePicker", "Slider",
        "DateTimeInput",
    ],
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
    if fmt == "a2ui" and "components" in case:
        create = {"surfaceId": "s", "catalogId": BASIC_CATALOG_ID, "components": case["components"]}
        return json.dumps([{"version": "1.0", "createSurface": create}])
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
        if fmt == "a2ui":
            return f'"component": "{name}"' in src
        return re.search(rf"(?<![\w@]){name}\(", src) is not None

    missing = [n for n in SPIKE_NODES[fmt] if not any(mentions(c, n) for c in CORPUS[fmt])]
    assert missing == []


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_translator_reason_is_reached(fmt: str) -> None:
    reached = {r[2] for c in CORPUS[fmt] for r in c.get("refusal", [])}
    assert reached >= TRANSLATOR_REASONS, TRANSLATOR_REASONS - reached


@pytest.mark.parametrize("pair", CORPUS["equivalences"], ids=lambda p: "=".join(p))
def test_same_ui_in_both_formats_gives_the_same_document(pair: list[str]) -> None:
    a2ui_id, openui_id = pair
    a2ui = next(c for c in CORPUS["a2ui"] if c["id"] == a2ui_id)
    openui = next(c for c in CORPUS["openui"] if c["id"] == openui_id)
    a = _translate("a2ui", _source("a2ui", a2ui))
    o = _translate("openui", _source("openui", openui))
    assert isinstance(a, dict) and a == o


def test_equivalences_cover_every_accepted_openui_structure() -> None:
    # Les deux formats partagent tout le sous-ensemble natif de présentation (text, tabs, ---).
    widgets = {
        i["widget"]
        for pair in CORPUS["equivalences"]
        for c in CORPUS["a2ui"]
        if c["id"] == pair[0]
        for i in c["document"]["layout"]["items"]
    }
    assert widgets >= {"text", "richSection", "tabs"}


@pytest.mark.parametrize(("fmt", "case"), CASES, ids=[f"{f}-{c['id']}" for f, c in CASES])
def test_source_under_the_other_format_is_refused(fmt: str, case: dict[str, Any]) -> None:
    other = "openui" if fmt == "a2ui" else "a2ui"
    out = _translate(other, _source(fmt, case))
    assert isinstance(out, Refusal), out
    assert {n.reason for n in out.nodes} <= {"syntax", "envelope"}
