# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path

import pytest

from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig, app_config_json_schema
from app.configs.widget_props import WIDGET_PROPS, widget_props_errors
from app.configs.widget_registry import BUILTIN_WIDGET_TYPES

ROOT = Path(__file__).resolve().parents[2]
UNSCHEMATIZED: set[str] = set()


def _app(items: list[dict]) -> BuilderConfig:
    return BuilderConfig.model_validate(
        {"version": 1, "kind": "app", "layout": {"type": "grid", "items": items}}
    )


def test_every_builtin_widget_has_a_props_schema() -> None:
    assert set(WIDGET_PROPS) == BUILTIN_WIDGET_TYPES - UNSCHEMATIZED


def test_typed_prop_is_rejected_with_widget_and_field() -> None:
    errs = widget_props_errors({"id": "g1", "widget": "gallery", "props": {"limit": "beaucoup"}})
    assert errs and "widget 'g1'" in errs[0] and "limit" in errs[0]


def test_expression_binding_is_accepted_for_a_scalar() -> None:
    assert (
        widget_props_errors({"id": "t", "widget": "text", "props": {"text": {"$expr": "vars.x"}}})
        == []
    )


def test_unknown_prop_key_is_refused_once_frozen() -> None:
    errs = widget_props_errors({"id": "t", "widget": "text", "props": {"legacy": 1}})
    assert errs and "legacy" in errs[0]


def test_extension_widget_is_not_validated_here() -> None:
    assert widget_props_errors({"id": "x", "widget": "acme.thing", "props": {"limit": "?"}}) == []


def test_nested_widget_in_modal_is_validated() -> None:
    cfg = _app(
        [
            {
                "id": "m",
                "widget": "modal",
                "x": 0,
                "y": 0,
                "w": 2,
                "h": 1,
                "props": {
                    "title": "M",
                    "items": [
                        {
                            "id": "g",
                            "widget": "gallery",
                            "x": 0,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"limit": "?"},
                        }
                    ],
                },
            }
        ]
    )
    assert any("widget 'g'" in e for e in document_warnings(cfg))


def test_templates_corpus_validates() -> None:
    """Gabarits du cœur et du shell : la forme réelle écrite aujourd'hui."""
    for path in (
        ROOT / "core/app/configs/builder_templates.json",
        ROOT / "shell/src/builder/templates.data.json",
    ):
        from app.configs.document_validation import widget_nodes

        for node in widget_nodes(json.loads(path.read_text(encoding="utf-8"))):
            assert widget_props_errors(node) == [], (path.name, node.get("id"))


def test_published_in_app_config_schema() -> None:
    schema = app_config_json_schema()
    assert "gallery" in schema["x-widgetProps"]["properties"]


def test_table_accepts_plain_string_columns() -> None:
    # suivi revue t11 : le shell écrit TableColumn = string | colonne calculée.
    ok = {"id": "t", "widget": "table", "props": {"columns": ["nom", {"label": "x", "expr": "1"}]}}
    assert widget_props_errors(ok) == []


def test_date_range_presets_are_typed() -> None:
    ok = {"id": "d1", "widget": "dateRangeFilter", "props": {"presets": ["last7"]}}
    bad = {"id": "d1", "widget": "dateRangeFilter", "props": {"presets": ["lastCentury"]}}
    assert widget_props_errors(ok) == []
    assert widget_props_errors(bad)


def test_every_scalar_prop_accepts_an_expression_binding() -> None:
    # Le BindingEditor propose la liaison sur toute prop scalaire (REV-183) : le schéma doit suivre.
    from typing import get_args

    # D13 : `map.mapItemId` refuse volontairement toute liaison (cf. MapWidgetProps).
    no_binding = {("map", "mapItemId")}
    checked = 0
    for widget, model in WIDGET_PROPS.items():
        for name, field in model.model_fields.items():
            ann = field.annotation
            members = get_args(ann) or (ann,)
            if not any(m in (str, bool, int, float) for m in members):
                continue
            key = field.alias or name
            if (widget, key) in no_binding:
                continue
            node = {"id": "w", "widget": widget, "props": {key: {"$expr": "vars.x"}}}
            assert widget_props_errors(node) == [], f"{widget}.{key} refuse une liaison"
            checked += 1
    assert checked > 50


def test_time_player_bounds_apply_when_nested_and_skip_bindings() -> None:
    from app.configs.document_validation import _layout_errors as document_errors

    def cfg(props: dict) -> BuilderConfig:
        tp = {"id": "tp", "widget": "timePlayer", "x": 0, "y": 0, "w": 1, "h": 1, "props": props}
        return _app(
            [
                {
                    "id": "m",
                    "widget": "modal",
                    "x": 0,
                    "y": 0,
                    "w": 1,
                    "h": 1,
                    "props": {"items": [tp]},
                }
            ]
        )

    assert any("stepDays" in e for e in document_errors(cfg({"stepDays": 99999})))
    assert document_errors(cfg({"stepDays": {"$expr": "vars.s"}})) == []


def test_map_item_id_refuses_an_expression_binding() -> None:
    errs = widget_props_errors(
        {"id": "m", "widget": "map", "props": {"mapItemId": {"$expr": "vars.x"}}}
    )
    assert errs and "mapItemId" in errs[0]


@pytest.mark.parametrize(
    "node",
    [
        {
            "id": "t",
            "widget": "table",
            "props": {"columns": ["nom", {"label": "Surface", "expr": "row.a * 2"}]},
        },
        {
            "id": "o",
            "widget": "tabs",
            "props": {"tabs": [{"id": "tab-1", "label": "Onglet 1", "items": []}]},
        },
        {
            "id": "f",
            "widget": "form",
            "props": {
                "fields": [
                    {
                        "name": "nom",
                        "type": "string",
                        "label": "Nom",
                        "order": 0,
                        "hidden": False,
                        "required": True,
                        "maxLength": 80,
                        "visibleWhen": "true",
                        "labels": {"en": "Name"},
                    }
                ]
            },
        },
    ],
)
def test_structured_props_accept_the_shapes_the_shell_writes(node):
    assert widget_props_errors(node) == []


@pytest.mark.parametrize(
    "node,needle",
    [
        ({"id": "t", "widget": "table", "props": {"columns": [{"label": "x"}]}}, "columns"),
        ({"id": "o", "widget": "tabs", "props": {"tabs": [{"label": "sans id"}]}}, "tabs"),
        ({"id": "f", "widget": "form", "props": {"fields": [{"type": "string"}]}}, "fields"),
        (
            {
                "id": "f",
                "widget": "form",
                "props": {"fields": [{"name": "a", "type": "string", "colour": 1}]},
            },
            "colour",
        ),
    ],
)
def test_structured_props_reject_malformed_entries(node, needle):
    errs = widget_props_errors(node)
    assert errs and needle in " ".join(errs)


def test_chart_time_series_operators_are_typed() -> None:
    """K02 : grain, agrégats, fenêtre et seuil d'anomalie du graphique sont validés."""
    ok = {
        "tsResample": "week",
        "tsResampleAgg": "mean",
        "tsWindow": 7,
        "tsWindowAgg": "max",
        "tsAnomalyZ": 2.5,
    }
    assert widget_props_errors({"id": "c", "widget": "chart", "props": ok}) == []
    assert widget_props_errors({"id": "c", "widget": "chart", "props": {"tsResample": ""}}) == []
    for bad in (
        {"tsResample": "fortnight"},
        {"tsResampleAgg": "median"},
        {"tsWindowAgg": "last"},
        {"tsWindow": -1},
        {"tsAnomalyZ": -2},
    ):
        errs = widget_props_errors({"id": "c", "widget": "chart", "props": bad})
        assert errs and next(iter(bad)) in errs[0], bad
