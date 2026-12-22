# SPDX-License-Identifier: Apache-2.0
"""Validateur structurel `EphemeralUi` (ADR 0043 § 1, tâche B09) : sous-ensemble d'AppConfig
rendu dans le chat. Pur (sans base) : la lisibilité des sources est vérifiée par l'outil MCP."""

import base64
import json

import pytest

from app.configs.component_manifests import manifest_v1_to_v2
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.ephemeral_ui import (
    COMPOSABLE_WIDGETS,
    MAX_UI_CHARS,
    ephemeral_ui_errors,
)
from app.configs.widget_props import extension_props_model
from app.extensions.models import Extension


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


# --- Extensions de la liste blanche du tenant (ADR 0043 § 1, § 4 ; tâche B12) ---------------

_SRI = "sha384-" + base64.b64encode(b"\x00" * 48).decode()


def _entry(**over):
    fields = {
        "id": "acme.gauge",
        "tenant_id": "t1",
        "owner_id": "u1",
        "tag": "acme-gauge",
        "label": "Jauge",
        "module_url": "https://example.com/gauge.js",
        "props": [{"name": "max", "type": "number", "label": "Max", "default": 1}],
        "events": [],
        "actions": [],
        "default_size": {"w": 4, "h": 3},
        "permissions": {"collections": "all"},
        "sdk_version": 1,
        "integrity": _SRI,
        "connect_hosts": [],
        "img_hosts": [],
        "isolation": "sandbox",
        "enabled": True,
    }
    ext = Extension(**{**fields, **over})
    return extension_props_model(ext.id, ext.props), manifest_v1_to_v2(ext)


def _ext_doc(props: dict | None = None) -> dict:
    return _doc(layout={"type": "grid", "items": [_widget(0, "acme.gauge", props or {"max": 3})]})


def test_extension_outside_the_allowlist_is_refused():
    errors = ephemeral_ui_errors(_ext_doc())
    assert any("type 'acme.gauge' is not composable" in e for e in errors), errors


def test_allowlisted_extension_is_accepted():
    assert ephemeral_ui_errors(_ext_doc(), extensions={"acme.gauge": _entry()}) == []


def test_allowlisted_extension_props_are_typed_by_its_manifest():
    errors = ephemeral_ui_errors(_ext_doc({"max": "<script>"}), extensions={"acme.gauge": _entry()})
    assert any("props.max" in e for e in errors), errors
    errors = ephemeral_ui_errors(_ext_doc({"html": "x"}), extensions={"acme.gauge": _entry()})
    assert any("props.html" in e for e in errors), errors


def test_extension_without_a_valid_manifest_or_sri_is_refused():
    no_manifest = (_entry()[0], None)
    for entry in (no_manifest, _entry(integrity=None)):
        errors = ephemeral_ui_errors(_ext_doc(), extensions={"acme.gauge": entry})
        assert any("has no valid manifest" in e for e in errors), errors


@pytest.mark.parametrize(
    ("collections", "source", "ok"),
    [
        (["col-1"], {"layer": "col-1"}, True),
        (["other"], {"layer": "col-1"}, False),
        (["col-1"], {"datasetId": "ds-1"}, False),
        ("all", {"datasetId": "ds-1"}, True),
    ],
)
def test_extension_receives_only_sources_of_its_permissions(collections, source, ok):
    doc = _ext_doc()
    doc["dataSources"][0].update(source)
    entry = _entry(permissions={"collections": collections})
    errors = ephemeral_ui_errors(doc, extensions={"acme.gauge": entry})
    assert (errors == []) is ok, errors
    if not ok:
        assert any("outside the extension's permissions" in e for e in errors), errors


def test_a_native_type_name_never_routes_through_the_extension_path():
    # Un natif à effet reste refusé même s'il figure dans `extensions` (nom réservé aux natifs).
    doc = _doc(layout={"type": "grid", "items": [_widget(0, "form")]})
    errors = ephemeral_ui_errors(doc, extensions={"form": _entry()})
    assert any("type 'form' is not composable" in e for e in errors), errors
