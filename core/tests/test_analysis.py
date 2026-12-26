# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501
"""ARC-25 : widget « Analyse » — outils d'analyse spatiale = op de pipeline sur un dataset."""

import dataclasses
import time

import geopandas as gpd
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point, box
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound
from app.configs.geo_limits_dep import get_request_geo_limits
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import routes as features_routes
from app.main import create_app
from app.pipelines import analysis, runtime
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

VILLES = TableInfo(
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
ZONES = TableInfo(
    table_name="zones",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Polygon",
    srid=4326,
    columns=[ColumnInfo(name="nom", type="string", required=True)],
)
INFOS = {"villes": VILLES, "zones": ZONES}


def _no_count():
    return lambda session, table_name: None


def _no_extent():
    return lambda session, info, tenant_id: None


def fake_introspector(session, table_name):
    if table_name not in INFOS:
        raise TableNotFound(table_name)
    return INFOS[table_name]


def _write_partition(base_dir, *, tenant_id, collection_id, rows):
    d = base_dir / f"tenant_id={tenant_id}" / f"collection_id={collection_id}" / "dt=2026-10-12"
    d.mkdir(parents=True, exist_ok=True)
    gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326").to_parquet(d / "part-1.parquet")


def _ville(i, region, pop, x, y):
    return {
        "id": i,
        "region": region,
        "pop": pop,
        "_op": "insert",
        "_lsn": 1,
        "_ts": 1.0,
        "geometry": Point(x, y),
    }


@pytest.fixture()
def env(core_db, tmp_path, monkeypatch):
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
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
        s.commit()
        tenant_id = tenant.id
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    # Introspecteur factice (table absente de la base) : pas de comptage ni d'emprise.
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: fake_introspector
    app.dependency_overrides[collections_routes.get_ddl_applier] = lambda: (
        lambda session, table, tenant_id=None: None
    )
    app.dependency_overrides[features_routes.get_analytics_base_uri] = lambda: str(tmp_path)
    # le runtime de pipeline introspecte lui-même la table (pg_catalog réel) : même substitut
    monkeypatch.setattr(
        runtime,
        "_table_info_for_collection",
        lambda session, table_name: dataclasses.replace(INFOS[table_name], table_name=table_name),
    )
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    client = TestClient(app)
    cols = {}
    for table in ("villes", "zones"):
        r = client.post("/v1/collections", json={"tableName": table})
        assert r.status_code == 201, r.text
        cols[table] = r.json()["id"]
    return app, client, tmp_path, tenant_id, cols


def _seed(env):
    _app, _client, tmp_path, tenant_id, cols = env
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=cols["villes"],
        rows=[
            _ville(1, "Nord", 10, 0.5, 0.5),
            _ville(2, "Sud", 5, 5.5, 5.5),
            _ville(3, "Nord", 7, 0.6, 0.4),
        ],
    )
    zones = [
        {
            "id": 1,
            "nom": "Z1",
            "_op": "insert",
            "_lsn": 1,
            "_ts": 1.0,
            "geometry": box(0, 0, 1, 1),
        }
    ]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["zones"], rows=zones)


def _post(env, body, source="villes"):
    _app, client, _p, _t, cols = env
    return client.post(f"/v1/collections/{cols[source]}/analysis", json=body)


# --- catalogue ---------------------------------------------------------------------------------------


def test_catalog_tools_each_have_schema_help_and_a_real_pipeline_op():
    from app.pipelines.ops.contracts import OPERATIONS

    tools = analysis.tool_catalog()
    assert {"nearest", "density", "cluster"} <= {t["name"] for t in tools}
    for t in tools:
        assert t["help"] and t["label"]
        assert t["paramsSchema"]["type"] == "object"
    # chaque outil est une op du registre OperationContract, jamais du SQL propre à l'analyse
    assert all(tool.op in OPERATIONS for tool in analysis.TOOLS.values())


def test_catalog_route(env):
    _app, client, *_ = env
    r = client.get("/v1/analysis/tools")
    assert r.status_code == 200
    assert {t["name"] for t in r.json()["tools"]} == {
        n for n, t in analysis.TOOLS.items() if t.enabled()
    }


# --- statistiques raster par zone (ARC-33 × ARC-25) ---------------------------------------------------


def _raster_item(env, tmp_path, monkeypatch):
    """Item raster lisible par l'admin + COG local (ouverture S3 remplacée)."""
    from contextlib import contextmanager

    import rasterio

    from app.items import repository as items_repo
    from app.pipelines.ops import raster as raster_op
    from app.raster.models import RasterAsset
    from tests.raster_fixtures import write_tif

    app, _client, _p, tenant_id, cols = env
    tif = str(tmp_path / "r.tif")
    write_tif(tif)

    @contextmanager
    def opener(asset):
        with rasterio.open(tif) as ds:
            yield ds

    monkeypatch.setattr(raster_op, "open_asset", opener)
    admin = app.dependency_overrides[get_current_user]()
    gen = app.dependency_overrides[db.get_session]()
    s = next(gen)
    item = items_repo.create_item(
        s, tenant_id=tenant_id, owner_id=admin.id, resource_type="raster", title="R"
    )
    s.add(
        RasterAsset(
            item_id=item.id,
            tenant_id=tenant_id,
            source_key="k",
            srid=4326,
            bounds=[2.0, 48.36, 2.64, 49.0],
            width=64,
            height=64,
            dtype="float32",
            nodata=-9999.0,
            bands=[],
            size_bytes=1,
        )
    )
    s.commit()
    item_id = item.id
    gen.close()
    _write_partition(
        tmp_path,
        tenant_id=tenant_id,
        collection_id=cols["zones"],
        rows=[
            {
                "id": 1,
                "nom": "Z1",
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": box(2.1, 48.7, 2.3, 48.9),
            }
        ],
    )
    return item_id


def test_zonal_stats_tool_hidden_and_refused_when_raster_is_off(env, monkeypatch):
    monkeypatch.delenv("CORE_RASTER_ENABLED", raising=False)
    assert "zonalStats" not in {t["name"] for t in analysis.tool_catalog()}
    r = _post(env, {"tool": "zonalStats", "params": {"rasterItemId": "x"}}, source="zones")
    assert r.status_code == 422


def test_zonal_stats_tool_runs_on_polygons(env, tmp_path, monkeypatch):
    monkeypatch.setenv("CORE_RASTER_ENABLED", "true")
    item_id = _raster_item(env, tmp_path, monkeypatch)
    assert "zonalStats" in {t["name"] for t in analysis.tool_catalog()}
    r = _post(
        env,
        {"tool": "zonalStats", "params": {"rasterItemId": item_id, "stats": ["count", "mean"]}},
        source="zones",
    )
    assert r.status_code == 200, r.text
    (feat,) = r.json()["featureCollection"]["features"]
    assert feat["properties"]["nom"] == "Z1"
    assert feat["properties"]["zonal_count"] == 400 and feat["properties"]["zonal_mean"] > 0


def test_zonal_stats_tool_refuses_an_unreadable_raster(env, tmp_path, monkeypatch):
    monkeypatch.setenv("CORE_RASTER_ENABLED", "true")
    _raster_item(env, tmp_path, monkeypatch)
    r = _post(env, {"tool": "zonalStats", "params": {"rasterItemId": "inconnu"}}, source="zones")
    assert r.status_code == 422 and "not found" in r.text


# --- sortie éphémère ---------------------------------------------------------------------------------


def test_buffer_ephemeral_returns_polygons(env):
    _seed(env)
    r = _post(env, {"tool": "buffer", "params": {"distance": 500}})
    assert r.status_code == 200, r.text
    body = r.json()
    feats = body["featureCollection"]["features"]
    assert len(feats) == 3 and body["truncated"] is False and body["srid"] == 4326
    assert {f["geometry"]["type"] for f in feats} == {"Polygon"}
    assert {f["properties"]["region"] for f in feats} == {"Nord", "Sud"}


def test_count_within_and_spatial_selection_use_the_other_collection(env):
    _seed(env)
    _app, _c, _p, _t, cols = env
    r = _post(env, {"tool": "countWithin", "otherCollectionId": cols["villes"]}, source="zones")
    assert r.status_code == 200, r.text
    (feat,) = r.json()["featureCollection"]["features"]
    assert feat["properties"]["count"] == 2  # 2 villes dans Z1
    r = _post(env, {"tool": "spatialJoin", "otherCollectionId": cols["zones"]})
    feats = r.json()["featureCollection"]["features"]
    assert sorted(f["properties"]["pop"] for f in feats) == [7, 10]


def test_dissolve_groups_and_keeps_only_group_fields(env):
    _seed(env)
    r = _post(env, {"tool": "dissolve", "params": {"groupBy": ["region"]}})
    assert r.status_code == 200, r.text
    feats = r.json()["featureCollection"]["features"]
    assert {f["properties"]["region"] for f in feats} == {"Nord", "Sud"}
    assert all(set(f["properties"]) == {"region"} for f in feats)


def test_limit_truncates(env):
    _seed(env)
    r = _post(env, {"tool": "centroid", "limit": 2})
    body = r.json()
    assert len(body["featureCollection"]["features"]) == 2 and body["truncated"] is True


def test_validation_errors_are_422_not_500(env):
    _seed(env)
    _app, _c, _p, _t, cols = env
    for body in (
        {"tool": "nope"},
        {"tool": "buffer", "params": {"distance": -1}},
        {"tool": "countWithin"},  # second jeu manquant
        {"tool": "buffer", "params": {"distance": 1}, "otherCollectionId": cols["zones"]},
        {"tool": "dissolve", "params": {"groupBy": ["inconnu"]}},
        {
            "tool": "countWithin",
            "otherCollectionId": cols["zones"],
            "params": {"countColumn": "pop; drop"},
        },
        {"tool": "buffer", "params": {"distance": 1}, "output": "collection"},  # sans title
    ):
        assert _post(env, body).status_code == 422, body


def test_masked_fields_are_never_readable_through_analysis(env, monkeypatch):
    """GAP-22 : même masquage que /aggregate — le champ n'est ni rendu ni utilisable pour regrouper."""
    _seed(env)
    monkeypatch.setattr(
        "app.pipelines.analysis_routes.masked_fields_for", lambda *a, **k: frozenset({"pop"})
    )
    monkeypatch.setattr(runtime, "_masked_fields", lambda *a, **k: frozenset({"pop"}))
    r = _post(env, {"tool": "centroid"})
    assert r.status_code == 200, r.text
    props = [f["properties"] for f in r.json()["featureCollection"]["features"]]
    assert props and all("pop" not in p for p in props)
    assert _post(env, {"tool": "dissolve", "params": {"groupBy": ["pop"]}}).status_code == 422


def _ids(r):
    assert r.status_code == 200, r.text
    return {f["properties"]["id"] for f in r.json()["featureCollection"]["features"]}


def test_filters_limit_the_analysis_to_the_selection(env):
    _seed(env)
    assert _ids(_post(env, {"tool": "centroid", "filters": {"id__in": "1,3"}})) == {1, 3}
    assert _ids(_post(env, {"tool": "centroid", "filters": {"pop__gte": "7"}})) == {1, 3}
    assert _ids(_post(env, {"tool": "centroid", "bbox": [5, 5, 6, 6]})) == {2}
    around = {"type": "Polygon", "coordinates": [[[0, 0], [0.55, 0], [0.55, 1], [0, 1], [0, 0]]]}
    assert _ids(_post(env, {"tool": "centroid", "geomIntersects": around})) == {1}


def test_filter_value_is_a_literal_never_sql(env):
    _seed(env)
    for value in ("x' OR '1'='1", "?", "Nord') OR ('1'='1", "\\' OR 1=1 --"):
        assert _ids(_post(env, {"tool": "centroid", "filters": {"region": value}})) == set()
    # deux valeurs dont l'une contient un point d'interrogation : pas de décalage
    f = {"region__ne": "a?b", "id__in": "1"}
    assert _ids(_post(env, {"tool": "centroid", "filters": f})) == {1}


def test_invalid_filters_are_422(env):
    _seed(env)
    for extra in (
        {"filters": {"inconnu": "1"}},
        {"filters": {"tenant_id": "1"}},
        {"filters": {'id" OR 1=1 --': "1"}},
        {"filters": {"id": "abc"}},
        {"filters": {"region": "a\x00b"}},
        {"filters": {"id__in": ",".join(map(str, range(1001)))}},
        {"geomIntersects": {"type": "Rien"}},
    ):
        assert _post(env, {"tool": "centroid", **extra}).status_code == 422, extra
    ok = {
        "id__in": ",".join(map(str, [1, 2, 3, *range(100_000, 100_997)]))
    }  # près de 7 000 caractères
    assert _ids(_post(env, {"tool": "centroid", "filters": ok})) == {1, 2, 3}


def test_a_masked_field_filter_looks_like_an_unknown_one(env, monkeypatch):
    _seed(env)
    unknown = _post(env, {"tool": "centroid", "filters": {"nope": "1"}})
    monkeypatch.setattr(
        "app.pipelines.analysis_routes.masked_fields_for", lambda *a, **k: frozenset({"pop"})
    )
    monkeypatch.setattr(runtime, "_masked_fields", lambda *a, **k: frozenset({"pop"}))
    masked = _post(env, {"tool": "centroid", "filters": {"pop": "1"}})
    assert masked.status_code == unknown.status_code == 422
    assert masked.text.replace("pop", "nope") == unknown.text


def test_pipeline_is_unchanged_without_filter():
    req = analysis.AnalysisRequest(tool="centroid")
    kw = {"source_id": "c", "out_srid": 4326, "keep_columns": None, "target_collection_id": None}
    payload, _ = analysis._payload(analysis.TOOLS["centroid"], {}, req, **kw)
    assert [n.id for n in payload.nodes] == ["r1", "t1", "w0"]
    payload, _ = analysis._payload(analysis.TOOLS["centroid"], {}, req, where="true", **kw)
    assert [n.id for n in payload.nodes] == ["r1", "f1", "t1", "w0"]


def test_a_non_finite_bbox_is_refused():
    from app.analytics.aggregate import UnknownAggregateField, inline_where

    with pytest.raises(UnknownAggregateField, match="finite"):
        inline_where(VILLES, filters={}, bbox=(float("nan"), 0, 1, 1))


def test_spatial_filters_are_wgs84_whatever_the_collection_crs():
    import duckdb

    from app.analytics.aggregate import inline_where

    info = dataclasses.replace(VILLES, srid=2154)
    c = duckdb.connect()
    c.execute("INSTALL spatial; LOAD spatial;")
    # Tour Eiffel en Lambert-93
    c.execute("CREATE TABLE t AS SELECT 1 AS id, ST_Point(648237, 6862271) AS geometry")
    for bbox, n in (((2, 48, 3, 49), 1), ((3, 48, 4, 49), 0)):
        where = inline_where(info, filters={}, bbox=bbox)
        assert c.execute(f"SELECT count(*) FROM t WHERE {where}").fetchone() == (n,)


def test_geo_limited_collection_is_refused_fail_closed(env):
    _seed(env)
    app, *_ = env
    app.dependency_overrides[get_request_geo_limits] = lambda: {"villes": [{"any": "limit"}]}
    r = _post(env, {"tool": "centroid"})
    assert r.status_code in (403, 422) and r.status_code != 200


def test_a_collection_not_replicated_yet_says_to_retry(env):
    # Lac vide (pas de _seed) : l'état normal d'une collection créée il y a quelques secondes.
    r = _post(env, {"tool": "centroid", "params": {}})
    assert r.status_code == 422, r.text
    error = r.json()["errors"][0]
    assert error["code"] == "data_not_ready" and "réessayez" in error["message"]


def test_unreadable_collection_is_404(env):
    _seed(env)
    _app, client, *_ = env
    assert (
        client.post("/v1/collections/inconnue/analysis", json={"tool": "centroid"}).status_code
        == 404
    )


def test_analysis_shares_the_tenant_slots_with_aggregates(env, monkeypatch):
    from app.analytics import aggregate as agg

    _seed(env)
    monkeypatch.setattr(agg, "_TENANT_SLOTS", 1)
    monkeypatch.setattr(agg, "_SLOT_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(agg, "_slots", {})
    assert _post(env, {"tool": "centroid"}).status_code == 200  # crée la file du tenant
    (slot,) = agg._slots.values()
    with slot:
        r = _post(env, {"tool": "centroid"})
    assert r.status_code == 429 and r.headers["retry-after"] == "5"
    assert _post(env, {"tool": "centroid"}).status_code == 200  # créneau rendu


# --- bornes ------------------------------------------------------------------------------------------


def test_too_large_collection_is_refused(env, monkeypatch):
    _seed(env)
    monkeypatch.setenv("CORE_ANALYSIS_MAX_FEATURES", "5")
    app, client, _p, _t, cols = env
    # feature_count = None (comptage neutralisé, table factice) : on le pose comme le ferait le comptage PG
    Session = None
    for dep, fn in app.dependency_overrides.items():
        if dep is db.get_session:
            Session = fn
    gen = Session()
    session = next(gen)
    session.execute(
        text("UPDATE collections SET feature_count = 50 WHERE id = :i"), {"i": cols["villes"]}
    )
    session.commit()
    gen.close()
    r = _post(env, {"tool": "centroid"})
    assert r.status_code == 422 and "trop volumineuse" in r.text


def test_buffer_500m_on_10000_points_under_10s(env):
    """Critère d'acceptation ARC-25 n°1, MESURÉ (lac GeoParquet local, DuckDB réel)."""
    _app, _c, tmp_path, tenant_id, cols = env
    import numpy as np

    rng = np.random.default_rng(1)
    xs, ys = rng.uniform(-5, 9, 10_000), rng.uniform(41, 51, 10_000)
    rows = [
        _ville(i, "R", i, float(x), float(y)) for i, (x, y) in enumerate(zip(xs, ys, strict=True))
    ]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["villes"], rows=rows)
    t0 = time.perf_counter()
    r = _post(env, {"tool": "buffer", "params": {"distance": 500}, "limit": 5000})
    elapsed = time.perf_counter() - t0
    print(f"\nARC-25 buffer 500 m x 10000 points : {elapsed:.2f} s")
    assert r.status_code == 200, r.text
    assert len(r.json()["featureCollection"]["features"]) == 5000 and r.json()["truncated"] is True
    assert elapsed < 10


# --- sortie collection (PostGIS réel) ----------------------------------------------------------------


@pytest.mark.postgis
@pytest.mark.usefixtures("core_db")  # REV-588 : propre avant et après, même en échec
def test_output_collection_creates_a_writable_collection_with_rows(
    pg_engine, monkeypatch, tmp_path
):
    from app.collections.ddl import apply_collection_ddl
    from app.collections.introspection_pg import introspect_table
    from app.collections.provisioning import create_empty_collection
    from app.collections.schemas import EmptyCollectionColumn
    from app.db import Base

    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        src = create_empty_collection(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            title="Villes",
            columns=[
                EmptyCollectionColumn(name="region", sqlType="text"),
                EmptyCollectionColumn(name="pop", sqlType="integer"),
            ],
            geometry_type="Point",
            srid=4326,
            introspect=introspect_table,
            apply_ddl=apply_collection_ddl,
        )
        s.commit()
        _write_partition(
            tmp_path,
            tenant_id=tenant.id,
            collection_id=src.id,
            rows=[_ville(1, "Nord", 10, 0.5, 0.5), _ville(2, "Sud", 5, 5.5, 5.5)],
        )
        out = analysis.run_analysis(
            s,
            user=user,
            source=src,
            other=None,
            req=analysis.AnalysisRequest(
                tool="buffer",
                params={"distance": 500},
                output="collection",
                title="Tampons",
                filters={"region": "Nord"},
            ),
            introspect=introspect_table,
            masked_source=frozenset(),
            masked_other=frozenset(),
            endpoint_url="http://localhost:9000",
            access_key="x",
            secret_key="y",
            base_uri=str(tmp_path),
            apply_ddl=apply_collection_ddl,
        )
        s.commit()
        assert out["rowCount"] == 1 and out["srid"] == 4326  # filtre : Nord seulement
        table = s.execute(
            text("SELECT table_name, feature_count FROM collections WHERE id = :i"),
            {"i": out["collectionId"]},
        ).one()
        assert table.feature_count == 1
        n, gtypes = s.execute(
            text(
                f"SELECT count(*), array_agg(DISTINCT ST_GeometryType(geom)) FROM {table.table_name}"
            )
        ).one()
        assert n == 1 and gtypes == ["ST_MultiPolygon"]
        audit = s.execute(
            text("SELECT count(*) FROM audit_log WHERE action = 'analysis.run' AND object_id = :i"),
            {"i": out["collectionId"]},
        ).scalar()
        assert audit == 1
        # borne de durée propre à la voie synchrone, bien en deçà des 6 h d'un run
        monkeypatch.setattr(analysis, "COLLECTION_TIMEOUT_S", 1e-6)
        with pytest.raises(analysis.PipelineRuntimeError, match="durée maximale"):
            analysis.run_analysis(
                s,
                user=user,
                source=src,
                other=None,
                req=analysis.AnalysisRequest(tool="centroid", output="collection", title="Trop"),
                introspect=introspect_table,
                masked_source=frozenset(),
                masked_other=frozenset(),
                endpoint_url="http://localhost:9000",
                access_key="x",
                secret_key="y",
                base_uri=str(tmp_path),
                apply_ddl=apply_collection_ddl,
            )
        # un lecteur sans data.manage ne peut pas créer de collection de sortie
        reader = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="r",
            username="reader",
            email=None,
            first_name="",
            last_name="",
        )
        from app.roles.repository import ensure_built_in_roles
        from app.users.repository import set_user_role

        reader_role = ensure_built_in_roles(s, tenant_id=tenant.id)["reader"]
        reader = set_user_role(
            s, tenant_id=tenant.id, user_id=reader.id, role_id=reader_role.id, role_slug="reader"
        )
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc:
            analysis.run_analysis(
                s,
                user=reader,
                source=src,
                other=None,
                req=analysis.AnalysisRequest(tool="centroid", output="collection", title="Centres"),
                introspect=introspect_table,
                masked_source=frozenset(),
                masked_other=frozenset(),
                endpoint_url="http://localhost:9000",
                access_key="x",
                secret_key="y",
                base_uri=str(tmp_path),
                apply_ddl=apply_collection_ddl,
            )
        assert exc.value.status_code in (401, 403)
        s.rollback()
    with pg_engine.begin() as conn:
        for (t,) in conn.execute(text("SELECT table_name FROM collections")).all():
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
        conn.execute(
            text(
                "TRUNCATE items, configs, config_revisions, collections, audit_log, users, tenants CASCADE"
            )
        )


# --- K03 : analyse spatiale guidée (jointure spatiale avec attributs, isochrones) ---------------------


def test_join_attributes_brings_the_other_dataset_fields(env):
    _seed(env)
    _app, _c, _p, _t, cols = env
    r = _post(env, {"tool": "joinAttributes", "otherCollectionId": cols["zones"]})
    assert r.status_code == 200, r.text
    props = {
        f["properties"]["pop"]: f["properties"] for f in r.json()["featureCollection"]["features"]
    }
    # how=left par défaut : la ville hors zone est gardée, attribut NULL
    assert {p: v.get("join_nom") for p, v in props.items()} == {10: "Z1", 7: "Z1", 5: None}
    r = _post(
        env,
        {
            "tool": "joinAttributes",
            "otherCollectionId": cols["zones"],
            "params": {"how": "inner", "prefix": "zone_"},
        },
    )
    feats = r.json()["featureCollection"]["features"]
    assert sorted(f["properties"]["pop"] for f in feats) == [7, 10]
    assert {f["properties"]["zone_nom"] for f in feats} == {"Z1"}


def test_join_attributes_never_brings_a_masked_field_of_the_other_dataset(env, monkeypatch):
    _seed(env)
    _app, _c, _p, _t, cols = env
    monkeypatch.setattr(
        "app.pipelines.analysis_routes.masked_fields_for", lambda *a, **k: frozenset({"nom"})
    )
    monkeypatch.setattr(runtime, "_masked_fields", lambda *a, **k: frozenset({"nom"}))
    r = _post(env, {"tool": "joinAttributes", "otherCollectionId": cols["zones"]})
    assert r.status_code == 200, r.text
    props = [f["properties"] for f in r.json()["featureCollection"]["features"]]
    assert props and all("join_nom" not in p for p in props)


def test_join_attributes_validation_is_422(env):
    _seed(env)
    _app, _c, _p, _t, cols = env
    other = cols["zones"]
    for params in (
        {"predicate": "dwithin"},  # distance manquante
        {"predicate": "intersects", "distance": 10},  # distance hors dwithin
        {"prefix": "x; drop"},
        {"match": "best"},
    ):
        body = {"tool": "joinAttributes", "otherCollectionId": other, "params": params}
        assert _post(env, body).status_code == 422, params


def test_join_attributes_refuses_an_added_column_clashing_with_the_source_before_running():
    source = dataclasses.replace(
        VILLES,
        columns=[*VILLES.columns, ColumnInfo(name="join_nom", type="string", required=False)],
    )
    req = analysis.AnalysisRequest(tool="joinAttributes", otherCollectionId="z")
    with pytest.raises(analysis.AnalysisError, match="join_nom"):
        analysis._validate(req, source, ZONES, None)
    tool, args = analysis._validate(req, VILLES, ZONES, None)
    assert tool.added(args, ZONES) == [("join_nom", "text")]


def test_isochrone_tool_hidden_and_refused_when_routing_is_off(env, monkeypatch):
    monkeypatch.setenv("CORE_ROUTING_URL", "")
    assert "isochrone" not in {t["name"] for t in analysis.tool_catalog()}
    assert _post(env, {"tool": "isochrone", "params": {"minutes": [5]}}).status_code == 422


def test_isochrone_tool_returns_one_polygon_per_contour(env, monkeypatch):
    import httpx

    from app.routing import client as rc
    from tests.test_routing import fake_valhalla

    monkeypatch.setenv("CORE_ROUTING_URL", "http://valhalla:8002")
    seen: list = []
    transport = httpx.MockTransport(fake_valhalla(seen))
    monkeypatch.setattr(
        "app.pipelines.ops.routing.get_routing",
        lambda throttle=None: rc.Valhalla(
            "http://valhalla:8002", lambda: httpx.Client(transport=transport), throttle=throttle
        ),
    )
    monkeypatch.setattr("app.pipelines.ops.routing.rate_window", rc._Window())
    _seed(env)
    assert "isochrone" in {t["name"] for t in analysis.tool_catalog()}
    # saisie no-code : le widget envoie les durées en texte (« 5, 10 »)
    r = _post(env, {"tool": "isochrone", "params": {"minutes": ["5", "10"]}})
    assert r.status_code == 200, r.text
    body = r.json()
    feats = body["featureCollection"]["features"]
    assert len(feats) == 6 and len(seen) == 3  # 3 villes x 2 contours, 1 appel par ville
    assert {f["properties"]["contour_minutes"] for f in feats} == {5, 10}
    assert {f["geometry"]["type"] for f in feats} == {"Polygon"}
    assert {f["properties"]["region"] for f in feats} == {"Nord", "Sud"}
    assert body["truncated"] is False  # 3 entités : toutes routées
    # au-delà du plafond d'aperçu : signalé, sauf si la sélection tient dedans
    monkeypatch.setattr("app.pipelines.ops.routing.PREVIEW_ROWS", 2)
    capped = dataclasses.replace(analysis.TOOLS["isochrone"], preview_cap=2)
    monkeypatch.setitem(analysis.TOOLS, "isochrone", capped)
    iso = {"tool": "isochrone", "params": {"minutes": [5]}}
    assert _post(env, iso).json()["truncated"] is True
    assert _post(env, {**iso, "filters": {"id__in": "1,3"}}).json()["truncated"] is False
    assert _post(env, {**iso, "filters": {"id__in": "1,2,3"}}).json()["truncated"] is True
    for params in ({"minutes": []}, {"minutes": [5, 10, 15, 20, 25]}, {"minutes": [90]}):
        assert _post(env, {"tool": "isochrone", "params": params}).status_code == 422, params


# --- plus proche équipement, densité, regroupement -----------------------------------------------------


def _props(r):
    assert r.status_code == 200, r.text
    return [f["properties"] for f in r.json()["featureCollection"]["features"]]


def test_nearest_brings_the_closest_features_of_the_other_dataset(env):
    _seed(env)
    zones = env[-1]["zones"]
    body = {"tool": "nearest", "otherCollectionId": zones, "params": {"maxDistance": 5000}}
    rows = {p["id"]: p for p in _props(_post(env, body))}
    assert (rows[1]["near_nom"], rows[1]["nearest_distance"], rows[1]["nearest_rank"]) == (
        "Z1",
        0,
        1,
    )
    assert (rows[2]["near_nom"], rows[2]["nearest_distance"]) == (None, None) and len(rows) == 3
    # combiné au filtre : une seule entité analysée
    assert _ids(_post(env, {**body, "filters": {"id": "2"}})) == {2}
    for bad in (
        {**body, "params": {"count": 0}},
        {**body, "params": {"maxDistance": 1e9}},
        {"tool": "nearest"},
    ):
        assert _post(env, bad).status_code == 422, bad


def test_nearest_refuses_a_dense_case_with_a_usable_message(env, monkeypatch):
    _seed(env)
    monkeypatch.setattr("app.pipelines.ops.proximity.MAX_NEAREST_PAIRS", 1)
    body = {"tool": "nearest", "otherCollectionId": env[-1]["zones"]}
    r = _post(env, {**body, "params": {"maxDistance": 1_000_000}})
    assert r.status_code == 422, r.text
    assert "réduire la distance maximale" in r.text


def test_nearest_never_brings_a_masked_field_of_the_other_dataset(env, monkeypatch):
    _seed(env)
    monkeypatch.setattr(
        "app.pipelines.analysis_routes.masked_fields_for", lambda *a, **k: frozenset({"nom"})
    )
    monkeypatch.setattr(runtime, "_masked_fields", lambda *a, **k: frozenset({"nom"}))
    rows = _props(_post(env, {"tool": "nearest", "otherCollectionId": env[-1]["zones"]}))
    assert rows and all("near_nom" not in p for p in rows)


def test_density_counts_the_features_of_each_hexagon(env):
    _app, _c, tmp_path, tenant_id, cols = env
    rows = [_ville(1, "R", 1, 2, 48), _ville(2, "R", 1, 2.001, 48), _ville(3, "R", 1, 5, 48)]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["villes"], rows=rows)
    r = _post(env, {"tool": "density", "params": {"resolution": 4}})
    rows = _props(r)
    assert sorted(p["count"] for p in rows) == [1, 2]
    assert all(set(p) == {"h3Cell", "count"} for p in rows)
    # identifiant sur 64 bits : en texte, un nombre JSON perdrait ses derniers chiffres
    assert all(isinstance(p["h3Cell"], str) and int(p["h3Cell"]) > 2**53 for p in rows)
    assert {f["geometry"]["type"] for f in r.json()["featureCollection"]["features"]} == {"Polygon"}
    for resolution in (3, 11):
        body = {"tool": "density", "params": {"resolution": resolution}}
        assert _post(env, body).status_code == 422


def test_density_of_a_projected_source_gives_the_same_cells(env, monkeypatch):
    _app, _c, tmp_path, tenant_id, cols = env
    rows = [_ville(i, "R", i, 2 + i * 0.3, 48) for i in range(4)]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["villes"], rows=rows)
    want = {p["h3Cell"]: p["count"] for p in _props(_post(env, {"tool": "density"}))}
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326").to_crs(2154)
    projected = [{**row, "geometry": g} for row, g in zip(rows, gdf.geometry, strict=True)]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["villes"], rows=projected)
    monkeypatch.setitem(INFOS, "villes", dataclasses.replace(VILLES, srid=2154))
    assert len(want) == 4
    assert {p["h3Cell"]: p["count"] for p in _props(_post(env, {"tool": "density"}))} == want


def test_density_ignores_features_without_geometry(env):
    _app, _c, tmp_path, tenant_id, cols = env
    rows = [_ville(1, "R", 1, 2, 48), {**_ville(2, "R", 1, 2, 48), "geometry": None}]
    _write_partition(tmp_path, tenant_id=tenant_id, collection_id=cols["villes"], rows=rows)
    assert [p["count"] for p in _props(_post(env, {"tool": "density"}))] == [1]


def test_density_accepts_a_source_that_already_has_a_count_field(env, monkeypatch):
    """Les champs de la source ne sont pas gardés : aucun conflit avec `count`."""
    _seed(env)
    info = dataclasses.replace(
        VILLES, columns=[*VILLES.columns, ColumnInfo(name="count", type="integer", required=False)]
    )
    monkeypatch.setitem(INFOS, "villes", info)
    monkeypatch.setattr(
        runtime,
        "_table_info_for_collection",
        lambda session, table: dataclasses.replace(VILLES, table_name=table),
    )
    assert _post(env, {"tool": "density"}).status_code == 200
    assert _post(env, {"tool": "nearest"}).status_code == 422


def test_cluster_labels_close_features(env):
    _seed(env)
    body = {"tool": "cluster", "params": {"distance": 20_000, "minPoints": 2}}
    assert {p["id"]: p["cluster_id"] for p in _props(_post(env, body))} == {1: 1, 2: None, 3: 1}
    assert _post(env, {"tool": "cluster"}).status_code == 422  # distance obligatoire


@pytest.mark.postgis
@pytest.mark.usefixtures("core_db")  # REV-588 : propre avant et après, même en échec
def test_join_attributes_and_isochrone_write_an_output_collection(pg_engine, monkeypatch, tmp_path):
    """K03 : les colonnes rapportées du second jeu et celles du routage sont créées puis écrites."""
    import httpx

    from app.collections.ddl import apply_collection_ddl
    from app.collections.introspection_pg import introspect_table
    from app.collections.provisioning import create_empty_collection
    from app.collections.schemas import EmptyCollectionColumn
    from app.db import Base
    from app.routing import client as rc
    from tests.test_routing import fake_valhalla

    monkeypatch.setenv("CORE_ROUTING_URL", "http://valhalla:8002")
    transport = httpx.MockTransport(fake_valhalla([]))
    monkeypatch.setattr(
        "app.pipelines.ops.routing.get_routing",
        lambda throttle=None: rc.Valhalla(
            "http://valhalla:8002", lambda: httpx.Client(transport=transport), throttle=throttle
        ),
    )
    monkeypatch.setattr("app.pipelines.ops.routing.rate_window", rc._Window())
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )

        def make(title, columns, gtype):
            return create_empty_collection(
                s,
                tenant_id=tenant.id,
                owner_id=user.id,
                title=title,
                columns=columns,
                geometry_type=gtype,
                srid=4326,
                introspect=introspect_table,
                apply_ddl=apply_collection_ddl,
            )

        src = make(
            "Villes",
            [
                EmptyCollectionColumn(name="region", sqlType="text"),
                EmptyCollectionColumn(name="pop", sqlType="integer"),
            ],
            "Point",
        )
        zones = make("Zones", [EmptyCollectionColumn(name="nom", sqlType="text")], "Polygon")
        s.commit()
        _write_partition(
            tmp_path,
            tenant_id=tenant.id,
            collection_id=src.id,
            rows=[_ville(1, "Nord", 10, 0.5, 0.5), _ville(2, "Sud", 5, 5.5, 5.5)],
        )
        _write_partition(
            tmp_path,
            tenant_id=tenant.id,
            collection_id=zones.id,
            rows=[
                {
                    "id": 1,
                    "nom": "Z1",
                    "_op": "insert",
                    "_lsn": 1,
                    "_ts": 1.0,
                    "geometry": box(0, 0, 1, 1),
                }
            ],
        )

        def run(req, other=None):
            out = analysis.run_analysis(
                s,
                user=user,
                source=src,
                other=other,
                req=req,
                introspect=introspect_table,
                masked_source=frozenset(),
                masked_other=frozenset(),
                endpoint_url="http://localhost:9000",
                access_key="x",
                secret_key="y",
                base_uri=str(tmp_path),
                apply_ddl=apply_collection_ddl,
            )
            s.commit()
            return s.execute(
                text("SELECT table_name FROM collections WHERE id = :i"), {"i": out["collectionId"]}
            ).scalar_one()

        table = run(
            analysis.AnalysisRequest(
                tool="joinAttributes",
                otherCollectionId=zones.id,
                output="collection",
                title="Villes et zones",
            ),
            other=zones,
        )
        rows = s.execute(text(f"SELECT pop, join_nom FROM {table} ORDER BY pop")).all()
        assert [tuple(r) for r in rows] == [(5, None), (10, "Z1")]
        table = run(
            analysis.AnalysisRequest(
                tool="isochrone",
                params={"minutes": [5, 10]},
                output="collection",
                title="Isochrones",
            )
        )
        rows = s.execute(
            text(
                f"SELECT pop, contour_minutes, routing_status, ST_GeometryType(geom) FROM {table} "
                "ORDER BY pop, contour_minutes"
            )
        ).all()
        assert [tuple(r) for r in rows] == [
            (5, 5.0, "ok", "ST_MultiPolygon"),
            (5, 10.0, "ok", "ST_MultiPolygon"),
            (10, 5.0, "ok", "ST_MultiPolygon"),
            (10, 10.0, "ok", "ST_MultiPolygon"),
        ]
        out = {
            tool: run(
                analysis.AnalysisRequest(
                    tool=tool,
                    params=params,
                    otherCollectionId=other.id if other else None,
                    output="collection",
                    title=tool,
                ),
                other=other,
            )
            for tool, params, other in (
                ("nearest", {}, zones),
                ("density", {"resolution": 4}, None),
                ("cluster", {"distance": 1_000_000, "minPoints": 2}, None),
            )
        }
        rows = s.execute(
            text(
                f"SELECT pop, near_nom, nearest_distance, nearest_rank FROM {out['nearest']} ORDER BY pop"
            )
        ).all()
        assert [tuple(r) for r in rows] == [(5, None, None, None), (10, "Z1", 0.0, 1)]
        monkeypatch.setattr("app.pipelines.ops.proximity.MAX_NEAREST_PAIRS", 0)  # #367
        dense = analysis.AnalysisRequest(
            tool="nearest", otherCollectionId=zones.id, output="collection", title="Dense"
        )
        with pytest.raises(analysis.PipelineRuntimeError, match="réduire la distance maximale"):
            run(dense, other=zones)
        rows = s.execute(
            text(f"""SELECT "h3Cell", count, ST_GeometryType(geom) FROM {out["density"]}""")
        ).all()
        assert len({r[0] for r in rows}) == 2 and min(r[0] for r in rows) > 2**53
        assert {tuple(r[1:]) for r in rows} == {(1, "ST_MultiPolygon")}
        rows = s.execute(text(f"SELECT pop, cluster_id FROM {out['cluster']} ORDER BY pop")).all()
        assert [tuple(r) for r in rows] == [(5, 1), (10, 1)]
    with pg_engine.begin() as conn:
        for (t,) in conn.execute(text("SELECT table_name FROM collections")).all():
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
        conn.execute(
            text(
                "TRUNCATE items, configs, config_revisions, collections, audit_log, users, tenants CASCADE"
            )
        )
