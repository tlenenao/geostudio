# SPDX-License-Identifier: Apache-2.0
"""UX-03 : une carte → un tableau de bord qui la référence (D13)."""

import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.collections.introspection_pg import introspect_table
from app.collections.models import Collection
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.db import make_engine, make_session_factory, request_scoped_session
from app.ingestion.importer import run_import
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis


@pytest.fixture
def env(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    loaded = client.post("/v1/samples/chantiers/load").json()
    return client, factory, loaded


def test_derived_dashboard_references_the_map(env):
    client, factory, loaded = env
    res = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={})
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "dashboard"
    with factory() as s:
        config = configs_repo.get_config_by_item(s, res.json()["itemId"]).config
        nodes = {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}
    assert config.dataSources[0].layer == loaded["collectionId"]
    assert nodes["map"]["props"]["mapItemId"] == loaded["mapItemId"]
    assert {"kpi-count", "kpi-sum", "filter", "chart", "table"} <= set(nodes)
    assert nodes["filter"]["widget"] == "selectFilter"


def test_derive_refuses_a_non_map_and_an_unknown_item(env):
    client, _factory, loaded = env
    other = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()[
        "itemId"
    ]
    assert client.post(f"/v1/items/{other}/derived-dashboard", json={}).status_code == 422
    assert client.post("/v1/items/nope/derived-dashboard", json={}).status_code == 404


@pytest.fixture
def multi(core_db):
    """Comme `env`, avec un créateur admin, un second créateur et un Lecteur."""
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        users = {
            name: get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=name,
                username=name,
                email=None,
                first_name="",
                last_name="",
                **kw,
            )
            for name, kw in (("creator", {"bootstrap_admin": True}), ("other", {}), ("reader", {}))
        }
        users["reader"].role_id = ensure_built_in_roles(s, tenant_id=tenant.id)["reader"].id
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)

    def as_user(name):
        app.dependency_overrides[get_current_user] = lambda: users[name]

    as_user("creator")
    loaded = client.post("/v1/samples/chantiers/load").json()
    return client, as_user, factory, loaded, users["creator"]


def _widgets(client, factory, item_id):
    with factory() as s:
        config = configs_repo.get_config_by_item(s, item_id).config
    return {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}


def _fields(widgets):
    return {
        v
        for n in widgets.values()
        for k, v in (n["props"] or {}).items()
        if k in ("field", "categoryField", "valueField") and v
    }


def test_sensitive_fields_and_pk_are_never_proposed(multi):
    client, _as_user, factory, loaded, _creator = multi
    first = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()
    before = _widgets(client, factory, first["itemId"])
    assert {"kpi-sum", "filter", "chart"} <= set(before)
    used = _fields(before)
    with factory() as s:
        col = s.get(Collection, loaded["collectionId"])
        pk = introspect_table(s, col.table_name).pk_column
        col.sensitive_fields = sorted(used)
        s.commit()
    second = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()
    after = _widgets(client, factory, second["itemId"])
    assert not (_fields(after) & used) and pk not in _fields(after)


def test_derive_403_for_a_reader_who_can_read_the_map(multi):
    client, as_user, _factory, loaded, _creator = multi
    for url in (f"/v1/items/{loaded['mapItemId']}", f"/v1/collections/{loaded['collectionId']}"):
        body = client.get(f"{url}/sharing").json()
        res = client.put(f"{url}/sharing", json={"public": True, "groups": body["groups"]})
        assert res.status_code in (200, 204), res.text
    as_user("reader")
    res = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={})
    assert res.status_code == 403, res.text


def test_derive_404_on_an_unreadable_map(multi):
    client, as_user, _factory, loaded, _creator = multi
    as_user("other")
    res = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={})
    assert res.status_code == 404, res.text


def test_derive_422_when_the_map_has_no_collection(multi):
    client, _as_user, _factory, _loaded, _creator = multi
    config = {
        "version": 1,
        "kind": "map",
        "dataSources": [],
        "layout": {"type": "grid", "breakpoints": {}, "items": []},
        "map": {
            "basemap": {"style": "osm"},
            "view": {"center": [2.0, 46.0], "zoom": 5},
            "layers": [],
        },
    }
    created = client.post("/v1/configs", json={"config": config, "title": "Vide"})
    assert created.status_code == 201, created.text
    item_id = created.json()["itemId"]
    res = client.post(f"/v1/items/{item_id}/derived-dashboard", json={})
    assert res.status_code == 422, res.text


def test_derive_without_numeric_or_text_column_keeps_count_map_table(multi):
    client, _as_user, factory, _loaded, creator = multi
    content = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [2.0, 46.0]},
                    "properties": {"actif": True},
                }
            ],
        }
    ).encode()
    with factory() as s:
        result = run_import(
            s,
            tenant_id=creator.tenant_id,
            created_by=creator.id,
            filename="flags.geojson",
            content=content,
            collection_title="Flags",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
    res = client.post(f"/v1/items/{result.item_id}/derived-dashboard", json={})
    assert res.status_code == 201, res.text
    widgets = _widgets(client, factory, res.json()["itemId"])
    assert set(widgets) == {"kpi-count", "map", "table"}
