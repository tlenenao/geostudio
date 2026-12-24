# SPDX-License-Identifier: Apache-2.0
"""GEO-04 : les documents déclaratifs portent schemaVersion, migrés à toute lecture/écriture."""

import copy
import json
import pathlib

import pytest
from pydantic import ValidationError

from app.configs.document_migrations import (
    CURRENT_SCHEMA_VERSION,
    LEGACY_SCHEMA_VERSION,
    STEPS,
    SchemaVersionError,
    upgrade_document,
)
from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig
from app.configs.widget_props import WIDGET_PROPS

MAP = {
    "basemap": {"style": "https://example.org/style.json"},
    "view": {"center": [2.0, 46.0], "zoom": 5},
}


def test_every_step_up_to_current_is_registered():
    assert sorted(STEPS) == list(range(LEGACY_SCHEMA_VERSION, CURRENT_SCHEMA_VERSION))


def test_legacy_document_is_upgraded_and_stamped():
    cfg = BuilderConfig.model_validate({"version": 1, "kind": "map", "map": MAP})
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION
    dumped = cfg.model_dump(by_alias=True)
    assert dumped["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert "version" not in dumped


def test_document_without_any_version_is_legacy():
    assert upgrade_document({"kind": "map", "map": MAP})["schemaVersion"] == CURRENT_SCHEMA_VERSION


def test_unknown_key_is_still_rejected_after_upgrade():
    with pytest.raises(ValidationError, match="unknown keys: nope"):
        BuilderConfig.model_validate({"kind": "map", "map": MAP, "nope": 1})


def test_lenient_read_upgrades_too():
    cfg = BuilderConfig.model_validate(
        {"version": 1, "kind": "map", "map": MAP, "retired": True}, context={"lenient": True}
    )
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION


def test_keyword_construction_upgrades_too():
    # Constructeurs Python (MCP, jobs, importeur) : même validateur `before`.
    assert BuilderConfig(kind="map", map=MAP).schemaVersion == CURRENT_SCHEMA_VERSION


@pytest.mark.parametrize("bad", [CURRENT_SCHEMA_VERSION + 1, 0, "2", True])
def test_unsupported_schema_version_is_refused(bad):
    with pytest.raises(SchemaVersionError):
        upgrade_document({"schemaVersion": bad, "kind": "map", "map": MAP})
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate({"schemaVersion": bad, "kind": "map", "map": MAP})


def test_newer_document_is_refused_even_on_lenient_read():
    # Un document plus récent que le cœur n'est jamais réinterprété en silence (ADR 0030).
    with pytest.raises(ValidationError, match="newer than the supported"):
        BuilderConfig.model_validate(
            {"schemaVersion": CURRENT_SCHEMA_VERSION + 1, "kind": "map", "map": MAP},
            context={"lenient": True},
        )


def test_upgrade_never_mutates_the_stored_dict():
    stored = {"version": 1, "kind": "map", "map": copy.deepcopy(MAP)}
    snapshot = copy.deepcopy(stored)
    upgrade_document(stored)
    assert stored == snapshot


def test_upgrade_is_idempotent():
    once = upgrade_document({"version": 1, "kind": "map", "map": MAP})
    assert upgrade_document(once) == once
    # Un document courant sans tampon (client fautif) n'est pas abîmé par les étapes.
    unstamped = {k: v for k, v in once.items() if k != "schemaVersion"}
    assert upgrade_document(unstamped) == once


def test_current_document_is_returned_unchanged():
    current = {"schemaVersion": CURRENT_SCHEMA_VERSION, "kind": "map", "map": MAP}
    assert upgrade_document(current) is current


SNAPSHOT = (
    pathlib.Path(__file__).resolve().parents[1]
    / "app/configs/document_migrations_v2_widget_keys.json"
)


def _app(props: dict, **top) -> dict:
    return {
        **top,
        "kind": "app",
        "layout": {
            "type": "grid",
            "items": [
                {"id": "t1", "widget": "text", "x": 0, "y": 0, "w": 2, "h": 2, "props": props},
                {
                    "id": "d1",
                    "widget": "drawer",
                    "x": 2,
                    "y": 0,
                    "w": 2,
                    "h": 2,
                    "props": {
                        "title": "Tiroir",
                        "items": [
                            {
                                "id": "t2",
                                "widget": "text",
                                "x": 0,
                                "y": 0,
                                "w": 1,
                                "h": 1,
                                "props": {"text": "x", "obsolete": True},
                            }
                        ],
                    },
                },
            ],
        },
    }


def test_legacy_dead_widget_keys_are_dropped_nested_included():
    cfg = BuilderConfig.model_validate(_app({"text": "a", "obsolete": True}))
    dumped = cfg.model_dump(by_alias=True)
    text, drawer = dumped["layout"]["items"]
    assert "obsolete" not in text["props"]
    assert "obsolete" not in drawer["props"]["items"][0]["props"]
    assert document_warnings(cfg) == []


def test_current_document_with_unknown_prop_is_reported():
    cfg = BuilderConfig.model_validate(
        _app({"text": "a", "obsolete": True}, schemaVersion=CURRENT_SCHEMA_VERSION)
    )
    assert any("obsolete" in w for w in document_warnings(cfg))


def test_frozen_snapshot_never_names_a_prop_the_models_dropped():
    """Retirer une prop d'un modèle après le gel exige une étape 2→3, pas une retouche."""
    snapshot = json.loads(SNAPSHOT.read_text())
    for widget, keys in snapshot.items():
        model = WIDGET_PROPS[widget]
        declared = set(model.model_fields) | {
            f.alias for f in model.model_fields.values() if f.alias
        }
        assert set(keys) <= declared, widget


def test_free_dicts_shaped_like_widgets_are_not_pruned():
    free = {"widget": "text", "props": {"x": 1}}
    doc = upgrade_document(
        {
            "kind": "app",
            "layout": {
                "type": "grid",
                "items": [{"id": "a", "widget": "text", "props": {"dead": 1}}],
            },
            "params": free,
            "extension": {"props": {"nested": dict(free)}},
        }
    )
    assert doc["layout"]["items"][0]["props"] == {}
    assert doc["params"] == free and doc["extension"]["props"]["nested"] == free


def test_legacy_dead_subform_keys_are_dropped():
    """REV-530 : FormField/CalculatedColumn/Tab/option à extra=forbid, clés mortes retirées."""
    layout = {
        "type": "grid",
        "items": [
            {
                "id": "f1",
                "widget": "form",
                "x": 0,
                "y": 0,
                "w": 2,
                "h": 2,
                "props": {
                    "fields": [
                        {
                            "name": "a",
                            "type": "text",
                            "legacy": 1,
                            "options": [{"value": "x", "label": "X", "old": 1}],
                        }
                    ]
                },
            },
            {
                "id": "t1",
                "widget": "table",
                "x": 0,
                "y": 2,
                "w": 2,
                "h": 2,
                "props": {"columns": ["c", {"label": "L", "expr": "1", "old": 1}]},
            },
            {
                "id": "k1",
                "widget": "tabs",
                "x": 0,
                "y": 4,
                "w": 2,
                "h": 2,
                "props": {"tabs": [{"id": "a", "label": "A", "items": [], "old": 1}]},
            },
        ],
    }
    out = upgrade_document({"kind": "app", "layout": layout})
    f, t, k = out["layout"]["items"]
    assert f["props"]["fields"] == [
        {"name": "a", "type": "text", "options": [{"value": "x", "label": "X"}]}
    ]
    assert t["props"]["columns"] == ["c", {"label": "L", "expr": "1"}]
    assert k["props"]["tabs"] == [{"id": "a", "label": "A", "items": []}]
    BuilderConfig.model_validate(out)
