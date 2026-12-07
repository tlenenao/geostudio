# SPDX-License-Identifier: Apache-2.0
"""UX-03 : une carte → un tableau de bord qui la référence (D13)."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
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
