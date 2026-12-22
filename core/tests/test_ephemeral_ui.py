# SPDX-License-Identifier: Apache-2.0
"""Validateur structurel `EphemeralUi` (ADR 0043 § 1, tâche B09) : sous-ensemble d'AppConfig
rendu dans le chat. Pur (sans base) : la lisibilité des sources est vérifiée par l'outil MCP."""

import json

import pytest

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.ephemeral_ui import (
    COMPOSABLE_WIDGETS,
    MAX_UI_CHARS,
    ephemeral_ui_errors,
)


def _widget(i: int, widget: str = "text", props: dict | None = None) -> dict:
    return {"id": f"w{i}", "widget": widget, "x": 0, "y": i, "w": 4, "h": 2, "props": props or {}}


def _doc(**over) -> dict:
    doc = {
        # Sans schemaVersion, le document est migré depuis la 0.2 (props inconnues nettoyées).
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "kind": "dashboard",
        "dataSources": [
            {"id": "s1", "type": "features", "service": "core", "layer": "col-1", "query": {}}
        ],
        "layout": {"type": "grid", "items": [_widget(0, "table", {"dataSourceId": "s1"})]},
    }
    doc.update(over)
    return doc


def test_accepts_a_minimal_dashboard():
    assert ephemeral_ui_errors(_doc()) == []


def test_composable_widgets_exclude_effectful_natives_and_map():
    # Natifs à effet (manifeste v2) + map/swipe (références hors sources, ADR 0043 § 1).
    for t in ("form", "analysis", "button", "hero", "map", "swipe"):
        assert t not in COMPOSABLE_WIDGETS
    assert {"text", "table", "chart", "indicator"} <= COMPOSABLE_WIDGETS


@pytest.mark.parametrize(
    ("over", "fragment"),
    [
        ({"kind": "app"}, "kind"),
        ({"itemId": "it-1"}, "itemId"),
        (
            {
                "pages": [
                    {"id": "p1", "name": "P", "layout": {"type": "grid", "items": []}},
                ]
            },
            "page",
        ),
        ({"variables": [{"id": f"v{i}", "name": f"v{i}"} for i in range(9)]}, "8 variables"),
        (
            {
                "dataSources": [
                    {"id": f"s{i}", "type": "features", "service": "core", "layer": "c"}
                    for i in range(5)
                ]
            },
            "4 data sources",
        ),
        (
            {"layout": {"type": "grid", "items": [_widget(i) for i in range(13)]}},
            "12 widgets",
        ),
        ({"layout": {"type": "grid", "items": [_widget(0, "form")]}}, "not composable"),
        ({"layout": {"type": "grid", "items": [_widget(0, "map")]}}, "not composable"),
        ({"layout": {"type": "grid", "items": [_widget(0, "acme.chart")]}}, "not composable"),
        (
            {"dataSources": [{"id": "s1", "type": "static", "service": "core", "layer": ""}]},
            "type",
        ),
        (
            {
                "dataSources": [
                    {"id": "s1", "type": "features", "service": "https://evil", "layer": "c"}
                ]
            },
            "service",
        ),
        ({"dataSources": [{"id": "s1", "type": "features", "service": "core", "layer": ""}]}, "s1"),
        (
            {
                "map": {
                    "basemap": {"style": "x"},
                    "view": {"center": [0, 0], "zoom": 1},
                }
            },
            "map",
        ),
        ({"layout": {"type": "grid", "items": [_widget(0, "text", {"nope": 1})]}}, "nope"),
        ({"unknownKey": 1}, "unknownKey"),
    ],
)
def test_refuses_out_of_subset_documents(over, fragment):
    errors = ephemeral_ui_errors(_doc(**over))
    assert errors, over
    assert any(fragment in e for e in errors), errors


def test_nested_widgets_are_counted_and_typed():
    tabs = {
        "id": "t",
        "widget": "tabs",
        "x": 0,
        "y": 0,
        "w": 12,
        "h": 6,
        "props": {"tabs": [{"id": "a", "label": "A", "items": [_widget(1, "form")]}]},
    }
    errors = ephemeral_ui_errors(_doc(layout={"type": "grid", "items": [tabs]}))
    assert any("not composable" in e and "form" in e for e in errors), errors


def test_size_bound_applies_before_parsing():
    big = _doc(theme={"pad": "x" * MAX_UI_CHARS})
    assert len(json.dumps(big)) > MAX_UI_CHARS
    errors = ephemeral_ui_errors(big)
    assert errors == [f"document exceeds {MAX_UI_CHARS} characters"]


def test_non_object_is_refused():
    assert ephemeral_ui_errors([]) == ["document must be a JSON object"]  # type: ignore[arg-type]
