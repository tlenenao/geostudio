# SPDX-License-Identifier: Apache-2.0
"""UX-03 : partager une app propage le partage à ses cartes et données (additif, explicite)."""

import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import make_engine, make_session_factory, request_scoped_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.models import Tenant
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


def test_role_is_never_elevated_nor_removed(env):
    client, _factory, loaded = env
    g1 = _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    res = client.put(
        f"/v1/items/{loaded['mapItemId']}/sharing",
        json={"public": False, "groups": [{"groupId": g1, "role": "editor"}]},
    )
    assert res.status_code == 204, res.text
    _share_item(client, app_id, [g1])
    client.post(f"/v1/items/{app_id}/sharing/propagate")
    groups = client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"]
    assert [(g["groupId"], g["role"]) for g in groups] == [(g1, "editor")]


def refuse_for(app_id, refuse):
    """Refuse get_sharing_service sauf pour l'app source (dont la lecture est exigée)."""
    from app.items.service import get_sharing_service as real

    def inner(session, *, item_id, user):
        return real(session, item_id=item_id, user=user) if item_id == app_id else refuse()

    return inner


def test_unshareable_dependencies_are_skipped_and_untouched(env, monkeypatch):
    client, _factory, loaded = env
    g1 = _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    _share_item(client, app_id, [g1])

    def refuse(*_a, **_k):
        raise ApiError(403, ErrorCode.NOT_ALLOWED_TO_SHARE_THIS_ITEM, "no")

    monkeypatch.setattr("app.starter.propagation.get_sharing_service", refuse_for(app_id, refuse))
    monkeypatch.setattr("app.starter.propagation.can", lambda *_a, **_k: False)
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert report["shared"] == []
    assert {(s["type"], s["reason"]) for s in report["skipped"]} == {
        ("item", "not_shareable"),
        ("collection", "not_shareable"),
    }
    assert client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"] == []
    assert client.get(f"/v1/collections/{loaded['collectionId']}/sharing").json()["groups"] == []


def test_collection_failure_is_skipped_not_a_500(env, monkeypatch):
    client, _factory, loaded = env
    g1 = _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    _share_item(client, app_id, [g1])
    monkeypatch.setattr(
        "app.starter.propagation.collections_repo.set_collection_sharing", lambda *_a, **_k: False
    )
    res = client.post(f"/v1/items/{app_id}/sharing/propagate")
    assert res.status_code == 200
    report = res.json()
    assert ("collection", "not_shareable") in {(s["type"], s["reason"]) for s in report["skipped"]}
    assert ("item", loaded["mapItemId"]) in {(t["type"], t["id"]) for t in report["shared"]}


def test_dependency_of_another_tenant_is_never_read_nor_touched(env):
    client, factory, loaded = env
    app_id = _app(client, loaded)
    with factory() as s:
        rec = configs_repo.get_config_by_item(s, loaded["mapItemId"])
        raw = rec.config.model_dump_json(by_alias=True)
        map_cfg = json.loads(raw.replace(loaded["collectionId"], "foreign-col"))
        s.add(Tenant(id="other", slug="other", name="Other"))
        s.flush()
        bob = get_or_create_user(
            s, tenant_id="other", oidc_sub="b", username="bob", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        foreign = items_repo.create_item(
            s, tenant_id="other", owner_id=bob.id, resource_type="map", title="Étrangère"
        )
        configs_repo.create_config(
            s, BuilderConfig.model_validate(map_cfg), item_id=foreign.id, tenant_id="other"
        )
        s.commit()
        foreign_id = foreign.id
    with factory() as s:
        rec = configs_repo.get_config_by_item(s, app_id)
        app_cfg = json.loads(rec.config.model_dump_json(by_alias=True))
        app_cfg["layout"]["items"][0].setdefault("props", {})["datasetId"] = foreign_id
        configs_repo.update_config(
            s, rec.id, BuilderConfig.model_validate(app_cfg), tenant_id="default"
        )
        s.commit()
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert {"type": "item", "id": foreign_id, "reason": "not_found"} in report["skipped"]
    assert all("foreign-col" not in (s["id"]) for s in report["skipped"])
    assert foreign_id not in {t["id"] for t in report["shared"]}


def test_non_manager_on_dependencies_gets_not_shareable_without_patches(env):
    """Gardes réelles, sans patch : propriétaire de l'app seulement, rien d'écrit en dépendance."""
    from sqlalchemy import text

    client, factory, loaded = env
    g1 = _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    _share_item(client, app_id, [g1])
    with factory() as s:
        alice = get_or_create_user(
            s,
            tenant_id=get_or_create_default_tenant(s).id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        bob = get_or_create_user(
            s,
            tenant_id=alice.tenant_id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        s.execute(text("UPDATE items SET owner_id = :b WHERE id = :i"), {"b": bob.id, "i": app_id})
        s.commit()
    client.app.dependency_overrides[get_current_user] = lambda: bob
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert report["shared"] == []
    assert {(x["type"], x["reason"]) for x in report["skipped"]} == {
        ("item", "not_shareable"),
        ("collection", "not_shareable"),
    }
    client.app.dependency_overrides[get_current_user] = lambda: alice
    assert client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"] == []


# Re-revue finale v0.5-F (I-B) : l'aperçu du formulaire de partage demande au cœur le
# rapport exact (même fonction), sans rien écrire, pour un partage pas encore enregistré.
def _audit_count(factory) -> int:
    from sqlalchemy import func, select

    from app.audit.models import AuditLog

    with factory() as s:
        return s.scalar(select(func.count()).select_from(AuditLog)) or 0


def test_dry_run_reports_exactly_and_writes_nothing(env):
    client, factory, loaded = env
    g1 = _mk_group(client, "Équipe")
    app_id = _app(client, loaded)
    map_url = f"/v1/items/{loaded['mapItemId']}/sharing"
    col_url = f"/v1/collections/{loaded['collectionId']}/sharing"
    before = (client.get(map_url).json(), client.get(col_url).json(), _audit_count(factory))

    proposed = {"public": False, "groups": [{"groupId": g1, "role": "viewer"}]}
    dry = client.post(f"/v1/items/{app_id}/sharing/propagate?dryRun=true", json=proposed)

    assert dry.status_code == 200, dry.text
    assert (client.get(map_url).json(), client.get(col_url).json(), _audit_count(factory)) == before
    assert client.get(f"/v1/items/{app_id}/sharing").json()["groups"] == []
    _share_item(client, app_id, [g1])
    real = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert dry.json() == real
    assert {(t["type"], t["id"]) for t in real["shared"]} >= {
        ("item", loaded["mapItemId"]),
        ("collection", loaded["collectionId"]),
    }
