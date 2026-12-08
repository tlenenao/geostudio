# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
import typing

import pytest
from fastapi.testclient import TestClient

from app import db
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import (
    CONFIG_KINDS,
    KIND_PAYLOAD_FIELD,
    BuilderConfig,
    kind_json_schema,
)
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.schemas_routes import router as schemas_router


def test_schema_http_endpoint_returns_builder_config_json_schema(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)

    response = client.get("/v1/schemas/app-config")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "BuilderConfig"
    assert "properties" in body
    engine.dispose()


def test_rest_and_mcp_schema_never_diverge():
    from app.configs.schemas import app_config_json_schema
    from app.schemas_routes import get_app_config_schema

    # La ressource MCP (app/mcp/tools/__init__.py::app_config_schema) et la
    # route REST doivent appeler la même fonction — ce test compare leurs
    # sorties directement, sans dépendre du protocole MCP.
    assert get_app_config_schema() == app_config_json_schema()


def test_app_config_route_is_declared_before_the_kind_wildcard():
    """`/schemas/app-config` doit être servi par sa route dédiée (schéma + x-widgetProps),
    pas par `/schemas/{kind}` : l'ordre de déclaration décide."""
    paths = [r.path for r in schemas_router.routes]
    assert paths.index("/schemas/app-config") < paths.index("/schemas/{kind}")
    assert paths.index("/schemas/widgets") < paths.index("/schemas/{kind}")


def test_kind_table_covers_the_kind_literal():
    assert set(typing.get_args(BuilderConfig.model_fields["kind"].annotation)) == set(
        KIND_PAYLOAD_FIELD
    )


@pytest.mark.parametrize("kind", CONFIG_KINDS)
def test_kind_schema_pins_kind_and_requires_its_payload(kind):
    schema = kind_json_schema(kind)
    assert schema["properties"]["kind"] == {"const": kind, "type": "string"}
    assert {"kind", KIND_PAYLOAD_FIELD[kind]} <= set(schema["required"])
    others = set(KIND_PAYLOAD_FIELD.values()) - {KIND_PAYLOAD_FIELD[kind]}
    assert not others & set(schema["properties"])
    assert schema["properties"]["schemaVersion"]["default"] == CURRENT_SCHEMA_VERSION


def test_unknown_kind_raises():
    with pytest.raises(KeyError):
        kind_json_schema("spreadsheet")


def _client(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    return TestClient(create_app())


def test_rest_schema_index_and_per_kind(core_db, monkeypatch):
    client = _client(core_db, monkeypatch)
    index = client.get("/v1/schemas").json()
    assert index["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert [k["kind"] for k in index["kinds"]] == list(CONFIG_KINDS)
    assert index["kinds"][0]["href"] == f"/v1/schemas/{CONFIG_KINDS[0]}"
    assert client.get("/v1/schemas/map").json() == kind_json_schema("map")
    assert client.get("/v1/schemas/app-config").json()["title"] == "BuilderConfig"


def test_rest_unknown_kind_is_a_catalogued_404(core_db, monkeypatch):
    response = _client(core_db, monkeypatch).get("/v1/schemas/spreadsheet")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_mcp_exposes_one_schema_resource_per_kind(core_db):
    from app.mcp.server import create_mcp_server

    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    uris = {str(r.uri) for r in asyncio.run(server.list_resources())}
    assert {f"schema://config/{k}" for k in CONFIG_KINDS} | {
        "schema://config",
        "schema://app-config",
    } <= uris
    contents = list(asyncio.run(server.read_resource("schema://config/pipeline")))
    assert json.loads(contents[0].content) == kind_json_schema("pipeline")


def _unresolved_refs(root: dict) -> list[str]:
    """`$ref` locaux (`#/…`) qui ne se résolvent pas depuis la racine du document."""
    missing: list[str] = []

    def resolve(ref: str) -> bool:
        node: object = root
        for part in ref.removeprefix("#/").split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if not isinstance(node, dict) or part not in node:
                return False
            node = node[part]
        return True

    def walk(node: object) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#") and not resolve(ref):
                missing.append(ref)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(root)
    return missing


def test_every_ref_resolves_from_the_document_root(core_db, monkeypatch):
    # Revue finale m2 : les `$ref` de `x-widgetProps` pointaient vers `#/$defs/…` de la racine.
    client = _client(core_db, monkeypatch)
    from app.mcp.server import create_mcp_server

    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    documents = {"/v1/schemas/app-config": client.get("/v1/schemas/app-config").json()}
    for kind in CONFIG_KINDS:
        documents[f"/v1/schemas/{kind}"] = client.get(f"/v1/schemas/{kind}").json()
    for uri in ["schema://app-config", *(f"schema://config/{k}" for k in CONFIG_KINDS)]:
        contents = list(asyncio.run(server.read_resource(uri)))
        documents[uri] = json.loads(contents[0].content)
    assert "x-widgetProps" in documents["schema://config/app"]
    assert {name: refs for name, doc in documents.items() if (refs := _unresolved_refs(doc))} == {}
