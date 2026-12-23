# SPDX-License-Identifier: Apache-2.0
import duckdb
import geopandas as gpd
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import analytics_routes
from app.features import routes as features_routes
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _no_count():
    return lambda session, table_name: None


def _no_extent():
    return lambda session, info, tenant_id: None


INFO = TableInfo(
    table_name="villes",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="region", type="string", required=True),
        ColumnInfo(name="pop", type="integer", required=True),
    ],
)


def fake_introspector(session, table_name):
    if table_name != "villes":
        raise TableNotFound(table_name)
    return INFO


def _write_partition(base_dir, *, tenant_id, collection_id, rows):
    partition_dir = (
        base_dir / f"tenant_id={tenant_id}" / f"collection_id={collection_id}" / "dt=2026-07-18"
    )
    partition_dir.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    gdf.to_parquet(partition_dir / "part-1.parquet")


@pytest.fixture()
def env(core_db, tmp_path):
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
        tenant_id = tenant.id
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

    def fake_duckdb_factory():
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        return conn

    app.dependency_overrides[features_routes.get_duckdb_connection_factory] = lambda: (
        fake_duckdb_factory
    )
    monkeypatch_base_uri = str(tmp_path)
    app.dependency_overrides[features_routes.get_analytics_base_uri] = lambda: monkeypatch_base_uri

    client = TestClient(app)
    return app, client, admin, regular, tmp_path, tenant_id


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _register(app, client, admin, public=False):
    _as(app, admin)
    return client.post("/v1/collections", json={"tableName": "villes", "isPublic": public}).json()


def test_aggregate_returns_wide_rows_for_a_readable_collection(env):
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(0, 0),
            },
            {
                "id": 2,
                "region": "Sud",
                "pop": 5,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(1, 1),
            },
        ],
    )

    response = client.post(
        f"/v1/collections/{col['id']}/aggregate",
        json={"groupBy": "region", "agg": "sum", "field": "pop"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["categoryKey"] == "region"
    assert sorted(body["rows"], key=lambda r: r["region"]) == [
        {"region": "Nord", "value": 10},
        {"region": "Sud", "value": 5},
    ]


def test_aggregate_saturated_tenant_gets_429_with_retry_after(env, monkeypatch):
    """AUD-099 : tous les créneaux du tenant occupés -> 429 réessayable, jamais 500."""
    from app.analytics import aggregate as agg

    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(0, 0),
            }
        ],
    )
    monkeypatch.setattr(agg, "_TENANT_SLOTS", 1)
    monkeypatch.setattr(agg, "_SLOT_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(agg, "_slots", {})
    with agg._tenant_slot(tenant_id):  # le seul créneau est pris
        response = client.post(
            f"/v1/collections/{col['id']}/aggregate",
            json={"groupBy": "region", "agg": "count"},
        )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "5"
    assert response.json()["code"] == "too_many_concurrent_aggregates"
    # créneau rendu : la même requête passe
    ok = client.post(
        f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "region", "agg": "count"}
    )
    assert ok.status_code == 200


def test_aggregate_on_unregistered_collection_returns_404(env):
    _app, client, _admin, regular, _tmp_path, _tenant_id = env
    _as(_app, regular)
    response = client.post("/v1/collections/does-not-exist/aggregate", json={"groupBy": "region"})
    assert response.status_code == 404


def test_aggregate_on_private_collection_by_non_owner_returns_404(env):
    app, client, admin, regular, _tmp_path, _tenant_id = env
    col = _register(app, client, admin, public=False)
    _as(app, regular)
    response = client.post(f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "region"})
    assert response.status_code == 404  # cohérent avec GET /collections/{id}/items


def test_aggregate_unknown_group_by_field_returns_400(env):
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(0, 0),
            },
        ],
    )
    response = client.post(f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "inconnu"})
    assert response.status_code == 400


def test_aggregate_rejects_sensitive_field_for_user_without_privilege(env):
    """GAP-22 Task 12 : `pop` marqué sensible sur la collection — `regular`
    (rôle Créateur par défaut, sans data.view_sensitive) ne peut pas
    l'utiliser comme groupBy, même si la validation Python (Task 11) est
    indistinguable d'un champ réellement inexistant."""
    app, client, admin, regular, _tmp_path, _tenant_id = env
    col = _register(app, client, admin, public=True)
    assert (
        client.patch(f"/v1/collections/{col['id']}", json={"sensitiveFields": ["pop"]}).status_code
        == 200
    )

    _as(app, regular)
    response = client.post(f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "pop"})

    assert response.status_code == 400
    body = response.json()
    assert body["errors"][0]["code"] == "unknown_field"
    assert body["errors"][0]["field"] == "groupBy"

    # l'admin (data.view_sensitive) n'est pas masqué
    _as(app, admin)
    response = client.post(f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "pop"})
    assert response.status_code == 200


def test_aggregate_sample_returns_bare_values(env):
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin, public=True)
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 42,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(0, 0),
            },
        ],
    )

    response = client.post(
        f"/v1/collections/{col['id']}/aggregate", json={"field": "pop", "sample": 10}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["categoryKey"] == "value"
    assert body["rows"] == [{"value": 42.0}]


def test_aggregate_reports_lake_freshness_and_pending(env):
    """P25.10/11 : asOf (dernier flush) ; pending tant que le lac est vide."""
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    body = {"agg": "count"}
    empty = client.post(f"/v1/collections/{col['id']}/aggregate", json=body).json()
    assert empty["pending"] is True and empty["asOf"] is None
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 5.0,
                "geometry": Point(0, 0),
            }
        ],
    )
    full = client.post(f"/v1/collections/{col['id']}/aggregate", json=body).json()
    assert full["pending"] is False and full["asOf"].startswith("1970-01-01T00:00:05")
    assert full["rows"][0]["value"] == 1
    # REV-280f : champ additif, None sans slot CDC ; asOf/pending inchangés.
    assert "lagBytes" in full and full["lagBytes"] is None  # sqlite de test : pas de slot


def test_aggregate_lag_bytes_reserved_to_privileged_users(env, monkeypatch):
    """REV-280f : le retard du slot est global a l'instance, pas expose a un anonyme."""
    app, client, admin, regular, _tmp, _t = env
    monkeypatch.setattr(analytics_routes, "lake_lag_bytes", lambda session: 123)  # Q03
    col = _register(app, client, admin, public=True)
    url = f"/v1/collections/{col['id']}/aggregate"
    assert client.post(url, json={"agg": "count"}).json()["lagBytes"] == 123  # admin
    _as(app, regular)
    assert client.post(url, json={"agg": "count"}).json()["lagBytes"] is None
    app.dependency_overrides[get_current_user_optional] = lambda: None  # anonyme
    assert client.post(url, json={"agg": "count"}).json()["lagBytes"] is None


def test_aggregate_invalid_filter_value_is_400_and_empty_export_has_header(env):
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=col["id"],
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(0, 0),
            }
        ],
    )
    url = f"/v1/collections/{col['id']}/aggregate"
    assert (
        client.post(url, json={"agg": "count", "filters": {"pop__gte": "abc"}}).status_code == 400
    )
    export = client.post(
        f"/v1/collections/{col['id']}/export?format=csv",
        json={"groupBy": "region", "agg": "count", "filters": {"region": "zz"}},
    )
    assert export.status_code == 200 and export.text.strip() == "region,value"


def test_aggregate_sensitive_field_is_readable_by_the_collection_owner_rev276(env):
    """Décision 2026-10-11 (REV-276/j07-016) : le propriétaire de la collection
    lit ses propres champs sensibles ; un tiers sans privilège reste masqué."""
    from app.collections.models import Collection

    app, client, admin, regular, _tmp_path, _tenant_id = env
    col = _register(app, client, admin, public=True)
    client.patch(f"/v1/collections/{col['id']}", json={"sensitiveFields": ["pop"]})
    with next(app.dependency_overrides[db.get_session]()) as s:
        s.get(Collection, col["id"]).owner_id = regular.id
        s.commit()

    _as(app, regular)
    response = client.post(f"/v1/collections/{col['id']}/aggregate", json={"groupBy": "pop"})
    assert response.status_code == 200


def test_aggregate_unresolved_metric_is_refused_not_counted(env):
    """REV-119 : sans contexte dataset, {metric} est un 400 (jamais un count silencieux)."""
    app, client, admin, _r, tmp_path, tenant_id = env
    col = _register(app, client, admin)
    response = client.post(
        f"/v1/collections/{col['id']}/aggregate", json={"measures": [{"metric": "nb"}]}
    )
    assert response.status_code == 400
    assert "metric requires a dataset context" in response.text
