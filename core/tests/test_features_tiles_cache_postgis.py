# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : le cache de tuiles ne sert jamais une tuile d'une autre visibilité (PostGIS réel)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import repository as collections_repo
from app.collections.ddl import apply_collection_ddl, ensure_geo_limit_policy
from app.configs.geo_limits_dep import get_request_geo_limits
from app.db import Base, make_session_factory, request_scoped_session
from app.features import tile_cache
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis
T = "cache_demo_pts"  # sans « salary » (le nom de couche apparaît dans le protobuf)
TILE = f"/v1/collections/{T}/tiles/0/0/0.mvt"


@pytest.fixture(autouse=True)
def _cache_on(monkeypatch):
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")
    monkeypatch.setenv("CORE_OWS_ENABLED", "true")  # lu à create_app() : routes OGC Tiles montées
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", str(8 * 1024 * 1024))
    monkeypatch.setenv("CORE_TILE_CACHE_SHARED_BYTES", str(8 * 1024 * 1024))
    tile_cache.clear()
    yield
    tile_cache.clear()


@pytest.fixture()
def stack(pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(
            text(
                f"CREATE TABLE {T} (id serial PRIMARY KEY, titre text NOT NULL, "
                "salary integer, geom geometry(Point, 4326))"
            )
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="cache-admin",
            username="cache-admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        regular = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="cache-reg",
            username="cache-reg",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        apply_collection_ddl(s, T)
        ensure_geo_limit_policy(s, T)
        collections_repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=admin.id,
            table_name=T,
            title="Cache",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        s.execute(
            text(
                f"INSERT INTO {T} (tenant_id, titre, salary, geom) VALUES "
                "(:t, 'paris', 5000, ST_SetSRID(ST_MakePoint(2.35, 48.85), 4326)), "
                "(:t, 'rio', 7000, ST_SetSRID(ST_MakePoint(-43.2, -22.9), 4326))"
            ),
            {"t": tenant.id},
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    who = {"u": admin}
    app.dependency_overrides[get_current_user] = lambda: who["u"]
    app.dependency_overrides[get_current_user_optional] = lambda: who["u"]
    client = TestClient(app)
    assert (
        client.patch(f"/v1/collections/{T}", json={"sensitiveFields": ["salary"]}).status_code
        == 200
    )
    yield client, app, who, admin, regular
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(
            text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE")
        )
        conn.execute(text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": T})
        conn.execute(text("DELETE FROM tile_cache_entries"))


def test_second_identical_request_is_a_hit_with_the_same_bytes(stack):
    client, *_ = stack
    a, b = client.get(TILE), client.get(TILE)
    assert a.headers["x-tile-cache"] == "miss" and b.headers["x-tile-cache"] == "hit"
    assert a.content == b.content and a.headers["etag"] == b.headers["etag"]


def test_a_write_invalidates(stack):
    client, *_ = stack
    before = client.get(TILE).content
    r = client.post(
        f"/v1/collections/{T}/items",
        json={
            "type": "Feature",
            "properties": {"titre": "tokyo"},
            "geometry": {"type": "Point", "coordinates": [139.7, 35.7]},
        },
    )
    assert r.status_code == 201, r.text
    after = client.get(TILE)
    assert after.headers["x-tile-cache"] == "miss" and after.content != before


def test_masked_reader_never_gets_the_unmasked_tile_cached_by_an_admin(stack):
    client, _app, who, admin, regular = stack
    assert b"salary" in client.get(TILE).content  # admin d'abord : tuile non masquée en cache
    who["u"] = regular
    for _ in range(2):
        r = client.get(TILE)
        assert r.status_code == 200 and b"salary" not in r.content and b"titre" in r.content
    who["u"] = admin
    assert b"salary" in client.get(TILE).content


def test_geo_limited_reader_never_gets_the_unlimited_tile(stack):
    client, app, who, _admin, regular = stack
    who["u"] = regular
    full = client.get(TILE)
    assert full.status_code == 200
    box = {"type": "Polygon", "coordinates": [[[0, 40], [10, 40], [10, 55], [0, 55], [0, 40]]]}
    app.dependency_overrides[get_request_geo_limits] = lambda: {T: [box]}
    limited = client.get(TILE)
    assert limited.headers["x-tile-cache"] == "miss"
    assert (
        limited.content != full.content
        and b"paris" in limited.content
        and b"rio" not in limited.content
    )
    app.dependency_overrides[get_request_geo_limits] = lambda: {}
    assert client.get(TILE).content == full.content


def test_ogc_tiles_delegation_shares_the_same_visibility_key(stack):
    client, app, who, _admin, regular = stack
    assert client.patch(f"/v1/collections/{T}", json={"owsEnabled": True}).status_code == 200
    who["u"] = regular
    box = {"type": "Polygon", "coordinates": [[[0, 40], [10, 40], [10, 55], [0, 55], [0, 40]]]}
    app.dependency_overrides[get_request_geo_limits] = lambda: {T: [box]}
    ogc = client.get(f"/v1/collections/{T}/tiles/WebMercatorQuad/0/0/0")
    assert ogc.status_code == 200 and b"rio" not in ogc.content and b"salary" not in ogc.content


def test_another_process_is_served_from_the_shared_cache(stack, pg_engine):
    """O06 / REV-494 : un autre processus (cache mémoire vide) lit la tuile dans Postgres."""
    client, *_ = stack
    a = client.get(TILE)
    assert a.headers["x-tile-cache"] == "miss"
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM tile_cache_entries")).scalar() == 1
    tile_cache.clear()  # nouveau processus : mémoire locale vide
    b = client.get(TILE)
    assert b.headers["x-tile-cache"] == "hit" and b.content == a.content
    assert b.headers["etag"] == a.headers["etag"]


def test_the_shared_cache_stays_within_its_budget(stack, pg_engine, monkeypatch):
    client, *_ = stack
    monkeypatch.setenv("CORE_TILE_CACHE_SHARED_BYTES", "1")  # aucune tuile n'y tient
    assert client.get(TILE).status_code == 200
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM tile_cache_entries")).scalar() == 0
    tenant = stack[3].tenant_id
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tile_cache_entries (key, tenant_id, content, aggregated, truncated, "
                "created_at) SELECT md5(g::text), :t, '\\x00', false, false, "
                "now() - make_interval(secs => 1000 - g) FROM generate_series(1, 100) g"
            ),
            {"t": tenant},
        )
    monkeypatch.setenv("CORE_TILE_CACHE_SHARED_BYTES", str(10 * 1024))
    with pg_engine.begin() as conn:
        tile_cache.trim_shared(conn)
        left = conn.execute(text("SELECT count(*) FROM tile_cache_entries")).scalar()
        newest = conn.execute(
            text("SELECT count(*) FROM tile_cache_entries WHERE key = md5('100')")
        ).scalar()
    assert 0 < left * (1 + tile_cache._ENTRY_OVERHEAD) <= 10 * 1024 < 100 * 201
    assert newest == 1  # les plus anciennes partent d'abord


def test_a_broken_shared_cache_never_breaks_a_tile(stack, pg_engine):
    client, *_ = stack
    with pg_engine.begin() as conn:
        conn.execute(text("ALTER TABLE tile_cache_entries RENAME TO tile_cache_entries_off"))
    try:
        a, b = client.get(TILE), client.get(TILE)
        assert a.status_code == b.status_code == 200
        assert a.headers["x-tile-cache"] == "miss" and b.headers["x-tile-cache"] == "hit"
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("ALTER TABLE tile_cache_entries_off RENAME TO tile_cache_entries"))
