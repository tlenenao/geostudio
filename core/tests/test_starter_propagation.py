# SPDX-License-Identifier: Apache-2.0
"""UX-03 : partager une app propage le partage à ses cartes et données (additif, explicite)."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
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


def _mk_group(client, name):
    res = client.post("/v1/groups", json={"name": name})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _share_item(client, item_id, groups, public=False):
    res = client.put(
        f"/v1/items/{item_id}/sharing",
        json={"public": public, "groups": [{"groupId": g, "role": "viewer"} for g in groups]},
    )
    assert res.status_code == 204, res.text


def _app(client, loaded):
    return client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()[
        "itemId"
    ]


def test_sharing_an_app_reaches_its_map_and_collection(env):
    client, _factory, loaded = env
    g0, g1 = _mk_group(client, "Avant"), _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    _share_item(client, loaded["mapItemId"], [g0])  # partage préexistant : doit survivre
    _share_item(client, app_id, [g1])
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    shared = {(t["type"], t["id"]) for t in report["shared"]}
    assert ("item", loaded["mapItemId"]) in shared
    assert ("collection", loaded["collectionId"]) in shared
    map_groups = client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"]
    assert {g["groupId"] for g in map_groups} == {g0, g1}
    assert {g["role"] for g in map_groups} == {"viewer"}
    col_url = f"/v1/collections/{loaded['collectionId']}/sharing"
    assert [g["groupId"] for g in client.get(col_url).json()["groups"]] == [g1]
    # idempotent : un second appel ne duplique rien
    client.post(f"/v1/items/{app_id}/sharing/propagate")
    assert len(client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"]) == 2
    assert len(client.get(col_url).json()["groups"]) == 1


def test_public_app_without_publish_right_skips_public(env, monkeypatch):
    client, _factory, loaded = env
    app_id = _app(client, loaded)
    _share_item(client, app_id, [], public=True)
    monkeypatch.setattr("app.starter.propagation.has_privilege", lambda *_a, **_k: False)
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert {s["reason"] for s in report["skipped"]} == {"publish_rights_required"}
    assert client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["public"] is False


def test_propagation_requires_share_access_on_the_app(env):
    client, _factory, loaded = env
    assert client.post("/v1/items/nope/sharing/propagate").status_code == 404
