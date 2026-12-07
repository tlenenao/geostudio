# SPDX-License-Identifier: Apache-2.0
import dataclasses
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import routes as features_routes
from app.features.repository import FeaturePage, FilterError
from app.main import create_app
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

FEAT = {"type": "Feature", "id": 1, "geometry": None, "properties": {"titre": "a"}}

CONFORMANCE_CLASSES = [
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
    "http://www.opengis.net/spec/ogcapi-features-2/1.0/conf/crs",
    "http://www.opengis.net/spec/ogcapi-features-4/1.0/conf/create-replace-delete",
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/filter",
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/features-filter",
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/queryables",
    "http://www.opengis.net/spec/cql2/1.0/conf/cql2-text",
    "http://www.opengis.net/spec/cql2/1.0/conf/basic-cql2",
    "http://www.opengis.net/spec/cql2/1.0/conf/advanced-comparison-operators",
    "http://www.opengis.net/spec/cql2/1.0/conf/basic-spatial-functions",
    "http://www.opengis.net/spec/cql2/1.0/conf/temporal-functions",
]


def fake_introspector(session, table_name):
    if table_name != "incidents":
        raise TableNotFound(table_name)
    return INFO


def make_fake_repo(matched=3):
    calls = {}

    def select_features(
        session, info, *, limit, offset, bbox=None, filters=None, after=None, count_mode="exact"
    ):
        calls.update(limit=limit, offset=offset, bbox=bbox, filters=filters)
        if filters and "inconnu" in filters:
            raise FilterError("inconnu", "unknown filter property 'inconnu'")
        return FeaturePage(features=[FEAT], number_matched=matched, number_returned=1)

    def get_feature(session, info, *, fid):
        return FEAT if fid == "1" else None

    return SimpleNamespace(select_features=select_features, get_feature=get_feature, calls=calls)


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
    fake_repo = make_fake_repo()
    app.dependency_overrides[features_routes.get_features_repo] = lambda: fake_repo
    # SQLite ne connaît ni SET LOCAL ROLE ni set_config : neutraliser le scope.
    app.dependency_overrides[features_routes.get_rls_scope] = lambda: features_routes.null_rls_scope
    app.dependency_overrides[collections_routes.get_extent_provider] = lambda: (
        lambda session, info, tenant_id: [1.0, 45.0, 2.0, 46.0]
    )
    client = TestClient(app)
    return app, client, admin, regular, fake_repo


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _register(app, client, admin, public=False):
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": public})


def test_landing_page_wins_over_mcp_mount(env):
    _app, client, *_ = env
    r = client.get("/v1/")
    assert r.status_code == 200
    rels = {link["rel"] for link in r.json()["links"]}
    assert {"self", "conformance", "data", "service-desc"} <= rels
    assert client.get("/health").status_code == 200  # le mount MCP n'est pas cassé


def test_conformance(env):
    _app, client, *_ = env
    assert client.get("/v1/conformance").json()["conformsTo"] == CONFORMANCE_CLASSES


def test_collection_description_is_ogc(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin, public=True)
    body = client.get("/v1/collections/incidents").json()
    assert body["itemType"] == "feature"
    assert body["extent"] == {"spatial": {"bbox": [[1.0, 45.0, 2.0, 46.0]]}}
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert rels["items"].endswith("/collections/incidents/items")


def test_extent_failure_degrades_to_none(env, caplog):
    app, client, admin, _r, _repo = env
    _register(app, client, admin, public=True)

    def broken_provider(session, info, tenant_id):
        raise TableNotFound("gone")

    app.dependency_overrides[collections_routes.get_extent_provider] = lambda: broken_provider
    body = client.get("/v1/collections/incidents").json()
    assert body["extent"] is None
    assert "extent lookup failed" in caplog.text


def test_extent_code_bug_is_not_swallowed(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin, public=True)

    def buggy_provider(session, info, tenant_id):
        raise TypeError("bug")

    app.dependency_overrides[collections_routes.get_extent_provider] = lambda: buggy_provider
    # TestClient propage les exceptions non-HTTP (raise_server_exceptions=True
    # par défaut) : un bug de code doit remonter, pas être avalé en extent=None.
    with pytest.raises(TypeError):
        client.get("/v1/collections/incidents")


def test_queryables_json_schema(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin, public=True)
    r = client.get("/v1/collections/incidents/queryables")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/schema+json")
    body = r.json()
    assert body["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert body["type"] == "object"
    assert body["properties"]["titre"] == {"title": "titre", "type": "string"}
    assert body["properties"]["geometry"]["x-ogc-role"] == "primary-geometry"
    assert body["$id"].endswith("/v1/collections/incidents/queryables")


def test_queryables_404_for_unknown(env):
    _app, client, *_ = env
    assert client.get("/v1/collections/nope/queryables").status_code == 404


def test_collections_list_is_ogc_and_paginated(env):
    app, client, admin, _r, _repo = env
    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: (
        lambda session, table: dataclasses.replace(INFO, table_name=table)
    )
    _as(app, admin)
    for tn in ("incidents", "zones"):
        assert (
            client.post("/v1/collections", json={"tableName": tn, "isPublic": True}).status_code
            == 201
        )
    body = client.get("/v1/collections?limit=1").json()
    assert body["numberMatched"] == 2 and body["numberReturned"] == 1
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert "offset=1" in rels["next"] and "prev" not in rels
    col = body["collections"][0]
    assert col["itemType"] == "feature"
    assert {link["rel"] for link in col["links"]} >= {
        "self",
        "items",
        "http://www.opengis.net/def/rel/ogc/1.0/queryables",
    }
    second = client.get("/v1/collections?limit=1&offset=1").json()
    rels2 = {link["rel"]: link["href"] for link in second["links"]}
    assert "offset=0" in rels2["prev"] and "next" not in rels2
