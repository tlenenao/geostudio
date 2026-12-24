# SPDX-License-Identifier: Apache-2.0
"""ADR 0042 § 1 : modèle ComponentManifest (manifeste de composant v2)."""

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from app.extensions.manifest import ComponentManifest

_SRI = "sha384-" + "A" * 64


def _builtin() -> dict[str, Any]:
    # Exemple de l'ADR 0042 § 1.
    return {
        "manifestVersion": 2,
        "id": "indicator",
        "version": "1.0.0",
        "label": {"fr": "Indicateur", "en": "Indicator"},
        "props": {
            "type": "object",
            "properties": {"label": {"type": "string"}},
            "additionalProperties": False,
        },
        "defaultSize": {"w": 2, "h": 2},
        "capabilities": {
            "data": {"sources": "one", "kinds": ["features", "analytics"]},
            "selection": {"emits": False, "consumes": True},
            "events": [{"name": "click", "payload": None}],
            "actions": [{"name": "reset", "payload": None}],
            "variables": {"writes": False},
            "effects": [],
        },
        "rendering": {"minSize": {"w": 1, "h": 1}, "printable": True, "offline": False},
        "a11y": {"role": "region", "labelProp": "label", "keyboard": True},
        "runtime": {"kind": "builtin"},
    }


def _wc_runtime(**over: Any) -> dict[str, Any]:
    rt: dict[str, Any] = {
        "kind": "webComponent",
        "tag": "acme-gauge",
        "moduleUrl": "https://cdn.example.org/gauge.js",
        "integrity": _SRI,
        "isolation": "sandbox",
        "connectHosts": [],
        "imgHosts": [],
        "permissions": {"collections": "all"},
        "domContract": 1,
    }
    rt.update(over)
    return rt


def _with(path: str, value: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    doc = copy.deepcopy(base or _builtin())
    *parents, leaf = path.split(".")
    node = doc
    for p in parents:
        node = node[p]
    node[leaf] = value
    return doc


def test_adr_example_is_valid() -> None:
    m = ComponentManifest.model_validate(_builtin())
    assert m.runtime.kind == "builtin"
    assert m.label.fr == "Indicateur"


@pytest.mark.parametrize(
    "doc",
    [
        _with("manifestVersion", 1),
        _with("label", {"fr": "Indicateur"}),
        _with("label.fr", ""),
        _with("a11y.role", ""),
        _with("props", {"type": "object", "properties": {}}),
        _with("props", {"type": "array", "additionalProperties": False}),
        _with("capabilities.effects", ["deleteAll"]),
        _with("capabilities.effects", ["runJob", "runJob"]),
        _with("capabilities.events", [{"name": "click"}, {"name": "click"}]),
        _with("unknown", 1),
        _with("version", "1.0"),
    ],
    ids=[
        "manifestVersion-1",
        "label-sans-en",
        "label-fr-vide",
        "role-vide",
        "props-sans-additionalProperties",
        "props-non-objet",
        "effet-inconnu",
        "effet-duplique",
        "evenement-duplique",
        "champ-inconnu",
        "version-non-semver",
    ],
)
def test_rejects(doc: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ComponentManifest.model_validate(doc)


def test_rejects_missing_a11y_role() -> None:
    doc = _builtin()
    del doc["a11y"]["role"]
    with pytest.raises(ValidationError):
        ComponentManifest.model_validate(doc)


def test_web_component_runtime_valid_and_integrity_nullable() -> None:
    m = ComponentManifest.model_validate(_with("runtime", _wc_runtime()))
    assert m.runtime.kind == "webComponent"
    m = ComponentManifest.model_validate(_with("runtime", _wc_runtime(integrity=None)))
    assert m.runtime.kind == "webComponent" and m.runtime.integrity is None


@pytest.mark.parametrize(
    "runtime",
    [
        _wc_runtime(domContract=3),
        _wc_runtime(integrity="sha384-xx"),
        _wc_runtime(moduleUrl="http://cdn.example.org/gauge.js"),
        _wc_runtime(tag="Pas-Valide"),
        _wc_runtime(connectHosts=["https://x.org/path"]),
        _wc_runtime(isolation="none"),
    ],
    ids=["domContract-3", "integrity-mal-formee", "moduleUrl-http", "tag", "origin", "isolation"],
)
def test_web_component_rejects(runtime: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ComponentManifest.model_validate(_with("runtime", runtime))


def test_web_component_integrity_key_required() -> None:
    rt = _wc_runtime()
    del rt["integrity"]
    with pytest.raises(ValidationError):
        ComponentManifest.model_validate(_with("runtime", rt))


_PAYLOAD_OK = {
    "type": "object",
    "properties": {"id": {"type": "string"}},
    "required": ["id"],
    "additionalProperties": False,
}


def test_payload_subset_accepted() -> None:
    doc = _with("capabilities.events", [{"name": "click", "payload": _PAYLOAD_OK}])
    m = ComponentManifest.model_validate(doc)
    assert m.capabilities.events[0].payload == _PAYLOAD_OK


@pytest.mark.parametrize(
    "payload",
    [
        {**_PAYLOAD_OK, "properties": {"id": {"type": "object"}}},
        {**_PAYLOAD_OK, "properties": {"id": {"type": "array"}}},
        {**_PAYLOAD_OK, "properties": {"id": {"$ref": "#/$defs/X"}}},
        {k: v for k, v in _PAYLOAD_OK.items() if k != "additionalProperties"},
        {**_PAYLOAD_OK, "type": "array"},
        {**_PAYLOAD_OK, "required": ["missing"]},
        {**_PAYLOAD_OK, "$ref": "#/$defs/X"},
        {**_PAYLOAD_OK, "properties": {"id": {"type": ["string", "null"]}}},
        {**_PAYLOAD_OK, "properties": {"id": {"type": {}}}},
        {**_PAYLOAD_OK, "required": [{}]},
    ],
    ids=[
        "object",
        "array",
        "ref-prop",
        "sans-additionalProperties",
        "non-objet",
        "required",
        "ref",
        "type-liste",
        "type-objet",
        "required-non-chaine",
    ],
)
def test_payload_outside_subset_rejected(payload: dict[str, Any]) -> None:
    doc = _with("capabilities.actions", [{"name": "reset", "payload": payload}])
    with pytest.raises(ValidationError):
        ComponentManifest.model_validate(doc)


def test_json_schema_has_localized_label_def() -> None:
    schema = ComponentManifest.model_json_schema()
    assert "LocalizedLabel" in schema["$defs"]
