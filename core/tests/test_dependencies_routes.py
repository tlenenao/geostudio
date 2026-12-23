# SPDX-License-Identifier: Apache-2.0
"""DEPS : routes REST de l'analyse et des correctifs (mêmes règles que le service)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items.models import Item
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role


@pytest.fixture()
def w(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session}
        for key, slug in (("alice", "creator"), ("bob", "reader")):
            u = get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=key,
                username=key,
                email=None,
                first_name="",
                last_name="",
            )
            set_user_role(
                s, tenant_id=tenant.id, user_id=u.id, role_id=roles[slug].id, role_slug=slug
            )
            ids[key] = u.id
        s.add(
            Collection(
                id="parcelles",
                tenant_id=tenant.id,
                owner_id=ids["alice"],
                table_name="parcelles",
                title="Parcelles",
                pk_column="id",
            )
        )
        data = {"kind": "map", "map": {"layers": [{"id": "l", "collectionId": "parcelles"}]}}
        ids["map"] = uuid.uuid4().hex
        s.add(
            Item(
                id=ids["map"],
                tenant_id=tenant.id,
                owner_id=ids["alice"],
                resource_type="map",
                title="Carte",
                is_public=True,
            )
        )
        s.flush()
        cfg = uuid.uuid4().hex
        s.add(
            Config(id=cfg, tenant_id=tenant.id, kind="map", item_id=ids["map"], current_version=1)
        )
        s.add(ConfigRevision(tenant_id=tenant.id, config_id=cfg, version=1, data=data))
        s.commit()
    yield ids
    engine.dispose()


def client(w, who):
    app = create_app()

    def override_session():
        with request_scoped_session(w["Session"]) as session:
            yield session

    with w["Session"]() as s:
        user = s.get(User, w[who])
    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    return TestClient(app)


def test_get_dependencies_reports_issue_and_lineage(w):
    body = client(w, "alice").get(f"/v1/items/{w['map']}/dependencies").json()
    assert body["sharingChecked"] is True and body["truncated"] is False
    assert [n["id"] for n in body["nodes"]] == ["parcelles"]
    (issue,) = body["issues"]
    assert issue["code"] == "missing_access" and issue["audience"]["type"] == "tenant"
    assert (
        issue["fix"]["id"] == "grant:collection:parcelles:tenant"
        and issue["fix"]["broader"] is True
    )


def test_post_fixes_applies_and_reports(w):
    c = client(w, "alice")
    r = c.post(
        f"/v1/items/{w['map']}/dependencies/fixes",
        json={"fixIds": ["grant:collection:parcelles:tenant", "nope"]},
    )
    assert r.status_code == 200
    assert r.json() == {
        "applied": ["grant:collection:parcelles:tenant"],
        "skipped": [{"fixId": "nope", "reason": "not_offered"}],
    }
    assert c.get(f"/v1/items/{w['map']}/dependencies").json()["issues"] == []


def test_unreadable_item_is_404_and_body_is_bounded(w):
    with w["Session"]() as s:
        s.get(Item, w["map"]).is_public = False
        s.commit()
    bob = client(w, "bob")
    assert bob.get(f"/v1/items/{w['map']}/dependencies").status_code == 404
    assert (
        bob.post(f"/v1/items/{w['map']}/dependencies/fixes", json={"fixIds": ["x"]}).status_code
        == 404
    )
    alice = client(w, "alice")
    assert (
        alice.post(f"/v1/items/{w['map']}/dependencies/fixes", json={"fixIds": []}).status_code
        == 422
    )
    too_many = {"fixIds": [str(i) for i in range(101)]}
    assert alice.post(f"/v1/items/{w['map']}/dependencies/fixes", json=too_many).status_code == 422


def test_get_dependencies_simulates_anonymous_audience(w):
    """REV-500 : « et si je publiais ? » — l'audience anonyme est simulée sans publier."""
    alice = client(w, "alice")
    body = alice.get(f"/v1/items/{w['map']}/dependencies?audience=anonymous").json()
    assert body["sharingChecked"] is True
    (issue,) = body["issues"]
    assert issue["audience"]["type"] == "anonymous"
    assert issue["fix"]["id"] == "grant:collection:parcelles:anonymous"
    assert alice.get(f"/v1/items/{w['map']}/dependencies?audience=tenant").status_code == 422
    # Rien n'a été publié par la simulation.
    with w["Session"]() as s:
        assert s.get(Item, w["map"]).is_published is False
