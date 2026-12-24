# SPDX-License-Identifier: Apache-2.0
"""Adaptateur v1 → v2 des extensions (ADR 0042 § 2, spec C0 § 4) : fonction pure, sans migration."""

import base64
import copy

import pytest
from pydantic import ValidationError

from app.configs.component_manifests import manifest_v1_to_v2
from app.configs.widget_props import extension_props_model
from app.extensions.manifest import ComponentManifest
from app.extensions.models import Extension
from app.settings import reset_settings

VALID_SRI = "sha384-" + base64.b64encode(b"\x00" * 48).decode()
PROPS = [
    {"name": "title", "type": "string", "label": "Titre", "default": None},
    {"name": "max", "type": "number", "label": "Max", "default": 100},
]


def _row(**overrides) -> Extension:
    fields = {
        "id": "acme.gauge",
        "tenant_id": "t1",
        "owner_id": "u1",
        "tag": "acme-gauge",
        "label": "Jauge",
        "module_url": "https://example.com/gauge.js",
        "props": copy.deepcopy(PROPS),
        "events": ["clicked"],
        "actions": ["refresh"],
        "default_size": {"w": 4, "h": 3},
        "permissions": {"collections": ["roads"]},
        "sdk_version": 1,
        "integrity": VALID_SRI,
        "connect_hosts": ["https://api.example.com"],
        "img_hosts": ["https://img.example.com"],
        "isolation": "sandbox",
        "enabled": True,
    }
    return Extension(**{**fields, **overrides})


def _operator_trusts(monkeypatch, origins: str) -> None:
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", origins)
    reset_settings()


@pytest.fixture(autouse=True)
def _reset_settings_after():
    yield
    reset_settings()


def test_minimal_v1_row_becomes_a_valid_v2_manifest():
    m = manifest_v1_to_v2(_row())
    assert isinstance(m, ComponentManifest)
    ComponentManifest.model_validate(m.model_dump())
    assert m.manifestVersion == 2 and m.id == "acme.gauge"
    assert m.label.fr == m.label.en == "Jauge"
    assert m.defaultSize.w == 4 and m.defaultSize.h == 3
    caps = m.capabilities
    assert caps.effects == []
    assert not caps.selection.emits and not caps.selection.consumes
    assert [(e.name, e.payload) for e in caps.events] == [("clicked", None)]
    assert [(a.name, a.payload) for a in caps.actions] == [("refresh", None)]
    assert m.a11y.role == "region" and m.a11y.labelProp is None and not m.a11y.keyboard
    rt = m.runtime
    assert rt.kind == "webComponent"
    assert rt.domContract == 1
    assert rt.tag == "acme-gauge"
    assert rt.moduleUrl == "https://example.com/gauge.js"
    assert rt.connectHosts == ["https://api.example.com"]
    assert rt.imgHosts == ["https://img.example.com"]
    assert rt.permissions.collections == ["roads"]


def test_null_events_and_actions_become_empty_lists():
    m = manifest_v1_to_v2(_row(events=None, actions=None, props=[]))
    assert m.capabilities.events == [] and m.capabilities.actions == []


@pytest.mark.parametrize("legacy", [None, "sha384-AAAA"])
def test_legacy_integrity_is_normalized_to_null(legacy):
    assert manifest_v1_to_v2(_row(integrity=legacy)).runtime.integrity is None


def test_valid_integrity_is_copied():
    assert manifest_v1_to_v2(_row(integrity=VALID_SRI)).runtime.integrity == VALID_SRI


def test_trusted_without_operator_allowlist_is_served_as_sandbox(monkeypatch):
    _operator_trusts(monkeypatch, "https://cdn.other.org")
    assert manifest_v1_to_v2(_row(isolation="trusted")).runtime.isolation == "sandbox"


def test_trusted_with_operator_allowlist_stays_trusted(monkeypatch):
    _operator_trusts(monkeypatch, "https://example.com")
    assert manifest_v1_to_v2(_row(isolation="trusted")).runtime.isolation == "trusted"


def test_other_invalid_legacy_field_raises():
    with pytest.raises(ValidationError):
        manifest_v1_to_v2(_row(tag="Pas-Valide"))


def test_props_schema_is_the_validation_model_schema():
    m = manifest_v1_to_v2(_row())
    expected = extension_props_model("acme.gauge", PROPS).model_json_schema(by_alias=True)
    assert m.props == expected
    assert m.props["additionalProperties"] is False


@pytest.mark.parametrize(
    ("props", "sources"),
    [
        (PROPS, "none"),
        ([*PROPS, {"name": "src", "type": "dataSource", "label": "Source"}], "one"),
    ],
)
def test_data_sources_follow_the_data_source_prop(props, sources):
    assert manifest_v1_to_v2(_row(props=props)).capabilities.data.sources == sources


def test_adapter_is_pure():
    row = _row()
    before = {c: copy.deepcopy(getattr(row, c)) for c in Extension.__table__.columns.keys()}
    assert manifest_v1_to_v2(row) == manifest_v1_to_v2(row)
    assert {c: getattr(row, c) for c in before} == before


# P08 : contrat DOM v2 — sélection et payloads typés servis aux extensions qui les déclarent.
CLICK_PAYLOAD = {
    "type": "object",
    "properties": {"id": {"type": "string"}},
    "required": ["id"],
    "additionalProperties": False,
}
V2_CAPS = {
    "selection": {"emits": True, "consumes": True},
    "eventPayloads": {"clicked": CLICK_PAYLOAD},
    "actionPayloads": {"refresh": CLICK_PAYLOAD},
}


def test_v2_row_serves_selection_payloads_and_dom_contract_2():
    m = manifest_v1_to_v2(_row(sdk_version=2, capabilities=copy.deepcopy(V2_CAPS)))
    assert m.runtime.kind == "webComponent" and m.runtime.domContract == 2
    assert m.capabilities.selection.emits and m.capabilities.selection.consumes
    assert [(e.name, e.payload) for e in m.capabilities.events] == [("clicked", CLICK_PAYLOAD)]
    assert [(a.name, a.payload) for a in m.capabilities.actions] == [("refresh", CLICK_PAYLOAD)]


def test_v2_row_without_capabilities_stays_closed():
    m = manifest_v1_to_v2(_row(sdk_version=2, capabilities=None))
    assert m.runtime.domContract == 2
    assert not m.capabilities.selection.emits and not m.capabilities.selection.consumes
    assert m.capabilities.events[0].payload is None


def test_v1_row_never_serves_v2_capabilities():
    # Défense en profondeur : une ligne v1 garde le contrat gelé, même avec des capacités en base.
    m = manifest_v1_to_v2(_row(sdk_version=1, capabilities=copy.deepcopy(V2_CAPS)))
    assert m.runtime.domContract == 1
    assert not m.capabilities.selection.emits
    assert m.capabilities.events[0].payload is None
