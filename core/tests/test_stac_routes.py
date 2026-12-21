# SPDX-License-Identifier: Apache-2.0
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import routes as features_routes
from app.features.repository import FeaturePage
from app.main import create_app
from app.stac import routes as stac_routes
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _no_count():
    return lambda session, table_name: None


def _no_extent():
    return lambda session, info, tenant_id: None


INFO = TableInfo(
    table_name="incidents",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="titre", type="string", required=True)],
)


def fake_introspector(session, table_name):
    if table_name != "incidents":
        raise TableNotFound(table_name)
    return INFO


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        regular = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="r",
            username="regular",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: fake_introspector
    app.dependency_overrides[collections_routes.get_ddl_applier] = lambda: (
        lambda session, table, tenant_id=None: None
    )
    app.dependency_overrides[features_routes.get_rls_scope] = lambda: features_routes.null_rls_scope
    # ST_EstimatedExtent n'existe pas sur SQLite : stub d'emprise.
    app.dependency_overrides[stac_routes.get_bbox_provider] = lambda: (
        lambda session, info: [1.0, 44.0, 2.0, 45.0]
    )
    return app, TestClient(app), admin, regular, Session


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _register(app, client, admin, public=False):
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": public})


def test_landing_advertises_conformance(env):
    app, client, _admin, _regular, _Session = env
    body = client.get("/v1/stac").json()
    assert body["type"] == "Catalog"
    assert "https://api.stacspec.org/v1.0.0/item-search" in body["conformsTo"]


def test_conformance_endpoint(env):
    app, client, _admin, _regular, _Session = env
    body = client.get("/v1/stac/conformance").json()
    assert "https://api.stacspec.org/v1.0.0/core" in body["conformsTo"]


def test_collections_list_shows_registered(env):
    app, client, admin, _regular, _Session = env
    _register(app, client, admin)
    body = client.get("/v1/stac/collections").json()
    ids = [c["id"] for c in body["collections"]]
    assert "incidents" in ids
    assert body["collections"][0]["license"] == "proprietary"


def test_stac_collections_list_is_paginated(env):
    app, client, admin, _regular, _Session = env

    def introspector_for_many(session, table_name):
        return TableInfo(
            table_name=table_name,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
            columns=[],
        )

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: introspector_for_many
    _as(app, admin)
    for i in range(3):
        resp = client.post("/v1/collections", json={"tableName": f"t{i}", "isPublic": True})
        assert resp.status_code == 201

    body = client.get("/v1/stac/collections?limit=2&offset=0").json()
    assert len(body["collections"]) == 2
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert "offset=2" in rels["next"]

    body2 = client.get("/v1/stac/collections?limit=2&offset=2").json()
    assert len(body2["collections"]) == 1
    assert "next" not in {link["rel"] for link in body2["links"]}


def test_broken_collection_degrades_instead_of_failing_whole_catalog(env, caplog):
    app, client, admin, _regular, _Session = env
    _register(app, client, admin, public=True)

    info2 = TableInfo(
        table_name="incidents2",
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=[],
    )

    def introspector_with_incidents2(session, table_name):
        if table_name == "incidents2":
            return info2
        return fake_introspector(session, table_name)

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: (
        introspector_with_incidents2
    )
    _as(app, admin)
    resp = client.post("/v1/collections", json={"tableName": "incidents2", "isPublic": True})
    assert resp.status_code == 201

    def flaky_bbox_provider(session, info):
        if info.table_name == "incidents2":
            raise TableNotFound("gone")
        return [1.0, 44.0, 2.0, 45.0]

    app.dependency_overrides[stac_routes.get_bbox_provider] = lambda: flaky_bbox_provider
    with caplog.at_level("WARNING"):
        list_resp = client.get("/v1/stac/collections")
    assert list_resp.status_code == 200
    ids = [c["id"] for c in list_resp.json()["collections"]]
    assert set(ids) == {"incidents", "incidents2"}
    assert "extent lookup failed" in caplog.text


def test_broken_collection_code_bug_is_not_swallowed(env):
    app, client, admin, _regular, _Session = env
    _register(app, client, admin, public=True)

    def buggy_provider(session, info):
        raise TypeError("bug")

    app.dependency_overrides[stac_routes.get_bbox_provider] = lambda: buggy_provider
    with pytest.raises(TypeError):
        client.get("/v1/stac/collections")


def test_collection_detail_and_leakproof_404(env):
    app, client, admin, _regular, _Session = env
    _register(app, client, admin, public=False)
    _as(app, admin)
    assert client.get("/v1/stac/collections/incidents").json()["id"] == "incidents"
    assert client.get("/v1/stac/collections/nope").status_code == 404
    # Anonyme sur collection non publique → 404 non-fuyant.
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_current_user_optional)
    assert client.get("/v1/stac/collections/incidents").status_code == 404


def test_anonymous_lists_public_only(env):
    app, client, admin, _regular, _Session = env
    _register(app, client, admin, public=False)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_user_optional, None)
    assert client.get("/v1/stac/collections").json()["collections"] == []


def test_custom_role_with_collections_manage_sees_a_private_collection(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, admin, regular, Session = env
    _register(app, client, admin, public=False)

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        body = client.get("/v1/stac/collections").json()
        assert [c["id"] for c in body["collections"]] == ["incidents"]


def test_custom_role_with_collections_manage_reaches_collection_detail(env):
    # Round 2 : GET /stac/collections montrait déjà la collection privée (fix
    # précédent) mais son détail (/stac/collections/{id}) appelait encore
    # get_readable_collection() sans can_manage_collections → 404 en cliquant
    # dessus, même défaut que celui déjà fermé sur /collections/{id}/schema.
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, admin, regular, Session = env
    _register(app, client, admin, public=False)

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        resp = client.get("/v1/stac/collections/incidents")
        assert resp.status_code == 200
        assert resp.json()["id"] == "incidents"


def test_custom_role_with_collections_manage_reaches_items(env):
    # Round 3 : GET /stac/collections/{id} et /schema (déjà corrigés)
    # laissaient encore /stac/collections/{id}/items et /items/{feature_id}
    # sur l'ancien get_readable_collection() sans can_manage_collections.
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, admin, regular, Session = env
    _register(app, client, admin, public=False)
    repo = make_fake_repo()
    app.dependency_overrides[features_routes.get_features_repo] = lambda: repo

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        assert client.get("/v1/stac/collections/incidents/items").status_code == 200
        assert client.get("/v1/stac/collections/incidents/items/1").status_code == 200


FEAT = {
    "type": "Feature",
    "id": 1,
    "geometry": {"type": "Point", "coordinates": [1.0, 44.0]},
    "properties": {"titre": "a"},
}


def make_fake_repo(matched=3):
    calls = {}

    def select_features(
        session, info, *, limit, offset, bbox=None, filters=None, after=None, count_mode="exact"
    ):
        calls.update(limit=limit, offset=offset, bbox=bbox)
        return FeaturePage(features=[FEAT], number_matched=matched, number_returned=1)

    def get_feature(session, info, *, fid):
        return FEAT if fid == "1" else None

    return SimpleNamespace(select_features=select_features, get_feature=get_feature, calls=calls)


@pytest.fixture()
def env_repo(env):
    app, client, admin, _regular, _Session = env
    repo = make_fake_repo()
    app.dependency_overrides[features_routes.get_features_repo] = lambda: repo
    return app, client, admin, repo


def test_items_returns_stac_item_collection_with_next(env_repo):
    app, client, admin, repo = env_repo
    _register(app, client, admin)
    body = client.get("/v1/stac/collections/incidents/items?limit=1&offset=0").json()
    assert body["type"] == "FeatureCollection"
    it = body["features"][0]
    assert it["stac_version"] == "1.0.0" and it["collection"] == "incidents"
    assert it["properties"]["datetime"].endswith("Z")
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert "offset=1" in rels["next"]  # 1 renvoyé sur 3 → next
    assert body["numberReturned"] == 1 and body["numberMatched"] == 3  # REV-323 B
    assert repo.calls["limit"] == 1 and repo.calls["offset"] == 0


def test_items_bbox_forwarded(env_repo):
    app, client, admin, repo = env_repo
    _register(app, client, admin)
    client.get("/v1/stac/collections/incidents/items?bbox=0,40,2,46")
    assert repo.calls["bbox"] == (0.0, 40.0, 2.0, 46.0)


def test_single_item_and_404(env_repo):
    app, client, admin, repo = env_repo
    _register(app, client, admin)
    assert client.get("/v1/stac/collections/incidents/items/1").json()["id"] == "1"
    assert client.get("/v1/stac/collections/incidents/items/999").status_code == 404


def test_geojson_endpoints_use_geojson_content_type(env_repo):
    # stac-api-validator (REV-098/GAP-04) : les réponses FeatureCollection/
    # Feature doivent porter application/geo+json, pas application/json (le
    # défaut FastAPI pour un dict), sur les 4 endpoints qui en renvoient.
    app, client, admin, repo = env_repo
    _register(app, client, admin)
    assert (
        client.get("/v1/stac/collections/incidents/items").headers["content-type"]
        == "application/geo+json"
    )
    assert (
        client.get("/v1/stac/collections/incidents/items/1").headers["content-type"]
        == "application/geo+json"
    )
    assert (
        client.get("/v1/stac/search?collections=incidents").headers["content-type"]
        == "application/geo+json"
    )
    assert (
        client.post("/v1/stac/search", json={"collections": ["incidents"]}).headers["content-type"]
        == "application/geo+json"
    )


def test_stac_collection_reflects_declared_license(env):
    app, client, admin, _regular, Session = env
    _register(app, client, admin)
    _as(app, admin)
    client.patch("/v1/collections/incidents", json={"license": "cc-by-4.0"})
    res = client.get("/v1/stac/collections/incidents")
    assert res.json()["license"] == "CC-BY-4.0"


def test_stac_collection_providers_only_when_producer_declared(env):
    app, client, admin, _regular, Session = env
    _register(app, client, admin)
    res_without = client.get("/v1/stac/collections/incidents")
    assert "providers" not in res_without.json()

    _as(app, admin)
    client.patch("/v1/collections/incidents", json={"producer": "Ma Régie"})
    res_with = client.get("/v1/stac/collections/incidents")
    assert res_with.json()["providers"] == [{"name": "Ma Régie", "roles": ["producer"]}]


def test_stac_collection_temporal_start_falls_back_when_only_end_declared(env):
    # Même classe de défaut que celle corrigée côté DCAT (commit e915f9ff) :
    # vérifie que déclarer seulement temporal_end ne fait pas disparaître le
    # repli temporal_start (né de created_at) dans la réponse STAC.
    app, client, admin, _regular, Session = env
    _register(app, client, admin)
    _as(app, admin)
    client.patch("/v1/collections/incidents", json={"temporalEnd": "2026-12-31"})
    res = client.get("/v1/stac/collections/incidents").json()
    interval = res["extent"]["temporal"]["interval"][0]
    assert interval[0] is not None  # repli sur created_at, pas perdu
    assert interval[1] == "2026-12-31T23:59:59Z"


def test_stac_conformance_comes_from_the_registry(env):
    from app.features.conformance import announced

    _app, client, *_ = env
    assert client.get("/v1/stac/conformance").json()["conformsTo"] == announced("stac")
    assert client.get("/v1/stac").json()["conformsTo"] == announced("stac")


def test_item_asset_href_is_served_by_ogc_features(env_repo):
    app, client, admin, _repo = env_repo
    _register(app, client, admin)
    item = client.get("/v1/stac/collections/incidents/items/1").json()
    href = item["assets"]["data"]["href"]
    r = client.get(href.replace("http://testserver", ""))
    assert r.status_code == 200 and r.json()["id"] in (1, "1")


def test_item_hrefs_encode_the_feature_id(env_repo):
    from app.stac import serializers

    doc = serializers.item(
        base="http://t/v1",
        collection_id="c",
        feature={"id": "a b/c", "geometry": None, "properties": {}},
        datetime_value="2026-01-01T00:00:00Z",
    )
    assert doc["assets"]["data"]["href"] == "http://t/v1/collections/c/items/a%20b%2Fc"
    self_link = next(link for link in doc["links"] if link["rel"] == "self")
    assert self_link["href"] == "http://t/v1/stac/collections/c/items/a%20b%2Fc"
