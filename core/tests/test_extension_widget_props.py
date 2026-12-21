# SPDX-License-Identifier: Apache-2.0
"""SHELL-10 / D6 : les props d'un widget d'extension sont typées par son manifeste."""

import asyncio
import json

import pytest

from app.configs.widget_props import WIDGET_PROPS, extension_props_model, widget_json_schemas

DESCRIPTORS = [
    {"name": "initial", "type": "number", "label": "Valeur", "default": 0},
    {"name": "titre", "type": "string", "label": "Titre", "default": ""},
    {"name": "dense", "type": "boolean", "label": "Dense", "default": False},
    {"name": "source", "type": "dataSource", "label": "Source", "default": ""},
]


@pytest.mark.parametrize(
    "props",
    [
        {"initial": 3, "titre": "x", "dense": True, "source": "ds-1"},
        {"initial": {"$expr": "vars.n"}},
        {},
    ],
)
def test_declared_extension_props_pass(props):
    extension_props_model("acme.gauge", DESCRIPTORS).model_validate(props)


@pytest.mark.parametrize("props", [{"initial": "beaucoup"}, {"dense": "oui"}, {"inconnue": 1}])
def test_mistyped_or_undeclared_extension_props_fail(props):
    with pytest.raises(ValueError):
        extension_props_model("acme.gauge", DESCRIPTORS).model_validate(props)


def test_odd_prop_names_survive_as_aliases():
    model = extension_props_model(
        "acme.x", [{"name": "_private-key", "type": "string", "label": "", "default": ""}]
    )
    dumped = model.model_validate({"_private-key": "a"}).model_dump(
        by_alias=True, exclude_none=True
    )
    assert dumped == {"_private-key": "a"}


def test_catalogue_covers_builtins_and_given_extensions():
    schemas = widget_json_schemas({"acme.gauge": DESCRIPTORS})
    assert set(WIDGET_PROPS) | {"acme.gauge"} == set(schemas)
    assert schemas["acme.gauge"]["additionalProperties"] is False


def test_rest_and_mcp_publish_widget_schemas(core_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.db import make_engine, make_session_factory
    from app.main import create_app
    from app.mcp.server import create_mcp_server

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    body = TestClient(create_app()).get("/v1/schemas/widgets").json()
    assert body["widgets"]["gallery"] == widget_json_schemas()["gallery"]
    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    contents = list(asyncio.run(server.read_resource("schema://widgets")))
    assert json.loads(contents[0].content) == {"widgets": widget_json_schemas()}


def test_layout_kind_schemas_carry_widget_props():
    from app.configs.schemas import kind_json_schema

    assert "x-widgetProps" in kind_json_schema("app")
    assert "x-widgetProps" not in kind_json_schema("pipeline")
