# SPDX-License-Identifier: Apache-2.0
"""B04 (spec C0 § 3) : 30 manifestes natifs générés depuis WIDGET_PROPS + fichier de capacités."""

import json
import tomllib
from pathlib import Path

from app.configs.component_manifests import CAPABILITIES_PATH, native_manifests
from app.configs.widget_props import WIDGET_PROPS
from app.configs.widget_registry import BUILTIN_WIDGET_TYPES
from app.extensions.manifest import ComponentManifest

_CAPS = json.loads(CAPABILITIES_PATH.read_text(encoding="utf-8"))
_CORE_VERSION = tomllib.loads(
    (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
)["project"]["version"]


def _strip(schema: dict) -> dict:
    props = {
        k: {kk: vv for kk, vv in v.items() if kk != "x-bindable"}
        for k, v in schema.get("properties", {}).items()
    }
    return {**{k: v for k, v in schema.items() if k != "additionalProperties"}, "properties": props}


def test_capabilities_keys_are_widget_props_keys():
    assert set(_CAPS) == set(WIDGET_PROPS)
    assert len(_CAPS) == 30


def test_builtin_types_come_from_capabilities_file():
    assert frozenset(_CAPS) == BUILTIN_WIDGET_TYPES


def test_every_native_manifest_is_valid_builtin_at_core_version():
    manifests = native_manifests()
    assert set(manifests) == set(WIDGET_PROPS)
    for t, m in manifests.items():
        ComponentManifest.model_validate(m.model_dump())
        assert m.id == t
        assert m.runtime.kind == "builtin"
        assert m.version == _CORE_VERSION


def test_props_are_widget_props_schema():
    for t, m in native_manifests().items():
        expected = WIDGET_PROPS[t].model_json_schema(by_alias=True)
        assert m.props["additionalProperties"] is False
        assert _strip(m.props) == _strip(expected), t


def test_x_bindable_derived_from_expr_binding():
    props = native_manifests()["map"].props["properties"]
    assert props["mapItemId"]["x-bindable"] is False
    assert "x-bindable" not in props["dataSourceId"]  # BStr : liable par défaut
    assert "x-bindable" not in native_manifests()["text"].props["properties"]["text"]
    assert native_manifests()["table"].props["properties"]["columns"]["x-bindable"] is False


def test_effects_exactly_for_recorded_set():
    with_effects = {t for t, m in native_manifests().items() if m.capabilities.effects}
    # button/hero : window.open d'une URL d'auteur (index.tsx, hero.tsx) → openUrl.
    assert with_effects == {"form", "analysis", "button", "hero"}
    assert native_manifests()["form"].capabilities.effects == ["writeFeatures"]
    assert native_manifests()["analysis"].capabilities.effects == ["runJob"]


def test_data_sources_follow_data_source_prop():
    for t, m in native_manifests().items():
        has = "dataSourceId" in WIDGET_PROPS[t].model_fields
        assert m.capabilities.data.sources == ("one" if has else "none"), t


def test_label_prop_is_a_declared_prop():
    for t, m in native_manifests().items():
        if m.a11y.labelProp is not None:
            assert m.a11y.labelProp in m.props["properties"], t


def test_native_manifests_is_memoized():
    assert native_manifests() is native_manifests()
