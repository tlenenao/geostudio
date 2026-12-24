# SPDX-License-Identifier: Apache-2.0
"""Bout en bout sur PostGIS réel : run_import seul (table + collection + item
carte), sans procrastinate ni S3 — même infra que test_features_integration.py."""

from pathlib import Path

import numpy as np
import pytest
import shapely
from pyogrio.raw import write as pyogrio_write
from shapely.geometry import Point
from sqlalchemy import select, text

from app.audit.models import AuditLog
from app.collections import repository as collections_repo
from app.collections.introspection_pg import introspect_table
from app.configs import repository as configs_repo
from app.db import Base, make_session_factory
from app.ingestion.importer import _resolve_geometry_mode, run_import
from app.ingestion.parsers import GeometryMode, IngestionParseError
from app.items.models import Item
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis

_FIXTURES = Path(__file__).parent / "fixtures" / "ingestion"

GEOJSON = (
    b'{"type":"FeatureCollection","features":['
    b'{"type":"Feature","properties":{"nom":"A","population":100},'
    b'"geometry":{"type":"Point","coordinates":[1.0,45.0]}},'
    b'{"type":"Feature","properties":{"nom":"B","population":200},'
    b'"geometry":{"type":"Point","coordinates":[2.0,46.0]}}]}'
)


def test_resolve_geometry_mode_defaults_to_latlon_autodetect():
    mode = _resolve_geometry_mode(
        lat_field=None, lon_field=None, wkt_field=None, geometry_mode=None
    )
    assert mode == GeometryMode(kind="latlon", lat_field=None, lon_field=None)


def test_resolve_geometry_mode_wkt():
    mode = _resolve_geometry_mode(
        lat_field=None, lon_field=None, wkt_field="geom_wkt", geometry_mode="wkt"
    )
    assert mode == GeometryMode(kind="wkt", wkt_field="geom_wkt")


def test_resolve_geometry_mode_none():
    mode = _resolve_geometry_mode(
        lat_field=None, lon_field=None, wkt_field=None, geometry_mode="none"
    )
    assert mode == GeometryMode(kind="none")


@pytest.fixture()
def env(pg_engine):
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
        )
        s.commit()
    yield Session, tenant, user
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE items, configs, config_revisions, collections, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_geojson_import_creates_queryable_collection_and_map_item(env):
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.geojson",
            content=GEOJSON,
            collection_title="Villes",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        config = configs_repo.get_config_by_item(s, item_id=result.item_id)
        assert config is not None
        assert config.config.kind == "map"
        assert len(config.config.map.layers) == 1
        layer = config.config.map.layers[0]
        # P29.01 : couche géométrique = tuiles MVT (pas de plafond de page /items)
        assert layer.kind == "vector"
        assert result.collection_id in layer.tilesUrl
        assert layer.sourceLayer == result.collection_id

    with Session() as s:
        rows = s.execute(
            text(f"SELECT nom, population FROM public.{result.collection_id} ORDER BY nom")
        ).all()
        assert [tuple(r) for r in rows] == [("A", 100), ("B", 200)]


def test_csv_import_with_auto_detected_lat_lon(env):
    Session, tenant, user = env
    csv_content = b"nom,lat,lon\nParis,48.85,2.35\nLyon,45.76,4.83\n"
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.csv",
            content=csv_content,
            collection_title="Villes CSV",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        assert result.collection_id is not None
        assert result.item_id is not None


def test_import_stamps_real_tenant_id_on_inserted_rows(env):
    # Finding 1 (revue finale SP-6a) : apply_collection_ddl ajoute la colonne
    # tenant_id APRES l'INSERT (ADD COLUMN ... DEFAULT 'default') — sans le
    # correctif, les lignes importées valent 'default' quel que soit le
    # tenant réel, et deviennent invisibles sous RLS pour tout tenant dont
    # l'id n'est pas littéralement "default".
    Session, tenant, user = env
    with Session() as s:
        tenant_b = Tenant(id="tenant-b", slug="tenant-b", name="Tenant B")
        s.add(tenant_b)
        s.flush()
        user_b = get_or_create_user(
            s,
            tenant_id=tenant_b.id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        tenant_b_id = tenant_b.id

    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant_b_id,
            created_by=user_b.id,
            filename="villes.geojson",
            content=GEOJSON,
            collection_title="Villes B",
            lat_field=None,
            lon_field=None,
        )
        s.commit()

    with Session() as s:
        # Requête directe (rôle propriétaire de la session de test, pas
        # gis_rls) : même contournement de RLS que le test existant
        # ci-dessus qui lit `public.{table}` sans SET ROLE.
        rows = (
            s.execute(text(f"SELECT DISTINCT tenant_id FROM public.{result.collection_id}"))
            .scalars()
            .all()
        )
        assert rows == [tenant_b_id]
        assert rows != ["default"]


def test_import_writes_audit_entries_for_collection_and_item(env):
    # Finding 2 (revue finale SP-6a) : seul "ingestion.job_create" était
    # audité (routes.py, au moment de l'upload) — la création réelle de la
    # collection et de l'item par le worker (run_import) ne laissait aucune
    # trace d'audit, contrairement au chemin admin manuel
    # (collections/routes.py::register_collection).
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.geojson",
            content=GEOJSON,
            collection_title="Villes Auditées",
            lat_field=None,
            lon_field=None,
        )
        s.commit()

    with Session() as s:
        col_entries = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "collection.create",
                AuditLog.object_id == result.collection_id,
            )
        ).all()
        assert len(col_entries) == 1
        assert col_entries[0].actor_id == user.id
        assert col_entries[0].actor_kind == "user"

        item_entries = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "item.create",
                AuditLog.object_id == result.item_id,
            )
        ).all()
        assert len(item_entries) == 1
        assert item_entries[0].actor_id == user.id
        assert item_entries[0].actor_kind == "user"


def test_corrupted_geojson_raises_without_creating_anything(env):
    Session, tenant, user = env
    with Session() as s:
        with pytest.raises(IngestionParseError):
            run_import(
                s,
                tenant_id=tenant.id,
                created_by=user.id,
                filename="broken.geojson",
                content=b"not json",
                collection_title="Casse",
                lat_field=None,
                lon_field=None,
            )
        s.rollback()
    with Session() as s:
        cols = collections_repo.list_visible_collections(
            s, tenant_id=tenant.id, user_id=user.id, can_see_all=True
        )
        assert cols == []


def _gpkg_bytes(tmp_path, *, layer="entites", crs="EPSG:4326", points=None):
    points = points or [(1.0, 45.0), (2.0, 46.0)]
    path = tmp_path / f"{layer}.gpkg"
    geometry = shapely.to_wkb(np.array([Point(x, y) for x, y in points], dtype=object))
    pyogrio_write(
        str(path),
        geometry=geometry,
        field_data=[np.array(["A", "B"][: len(points)], dtype=object)],
        fields=["nom"],
        layer=layer,
        geometry_type="Point",
        crs=crs,
    )
    return path.read_bytes()


def test_gpkg_import_creates_queryable_collection_and_map_item(env, tmp_path):
    Session, tenant, user = env
    content = _gpkg_bytes(tmp_path)
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.gpkg",
            content=content,
            collection_title="Villes GPKG",
            lat_field=None,
            lon_field=None,
            layer_name="entites",
        )
        s.commit()
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT nom FROM public.{result.collection_id} ORDER BY nom"))
            .scalars()
            .all()
        )
        assert rows == ["A", "B"]


def test_gpkg_import_reprojects_non_wgs84_crs(env, tmp_path):
    import pyproj

    Session, tenant, user = env
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
    x, y = transformer.transform(2.35, 48.85)
    content = _gpkg_bytes(tmp_path, crs="EPSG:2154", points=[(x, y)])
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="l93.gpkg",
            content=content,
            collection_title="Villes L93",
            lat_field=None,
            lon_field=None,
            layer_name="entites",
        )
        s.commit()
    with Session() as s:
        lon, lat = s.execute(
            text(f"SELECT ST_X(geom), ST_Y(geom) FROM public.{result.collection_id}")
        ).one()
        assert lon == pytest.approx(2.35, abs=1e-6)
        assert lat == pytest.approx(48.85, abs=1e-6)


def test_gpkg_import_requires_layer_name_when_multiple_layers(env, tmp_path):
    Session, tenant, user = env
    path = tmp_path / "multi.gpkg"
    geometry = shapely.to_wkb(np.array([Point(1.0, 1.0)], dtype=object))
    pyogrio_write(
        str(path),
        geometry=geometry,
        field_data=[np.array(["A"], dtype=object)],
        fields=["nom"],
        layer="a",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    pyogrio_write(
        str(path),
        geometry=geometry,
        field_data=[np.array(["B"], dtype=object)],
        fields=["nom"],
        layer="b",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    content = path.read_bytes()
    with Session() as s:
        with pytest.raises(IngestionParseError):
            run_import(
                s,
                tenant_id=tenant.id,
                created_by=user.id,
                filename="multi.gpkg",
                content=content,
                collection_title="Multi",
                lat_field=None,
                lon_field=None,
                layer_name=None,
            )
        s.rollback()
    with Session() as s:
        cols = collections_repo.list_visible_collections(
            s, tenant_id=tenant.id, user_id=user.id, can_see_all=True
        )
        assert cols == []


def test_shapefile_zip_import_creates_queryable_collection(env, tmp_path):
    import zipfile

    Session, tenant, user = env
    shp_path = tmp_path / "villes.shp"
    geometry = shapely.to_wkb(np.array([Point(1.0, 45.0), Point(2.0, 46.0)], dtype=object))
    pyogrio_write(
        str(shp_path),
        geometry=geometry,
        field_data=[np.array(["A", "B"], dtype=object)],
        fields=["nom"],
        geometry_type="Point",
        crs="EPSG:4326",
    )
    zip_path = tmp_path / "villes.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        for ext in ("shp", "shx", "dbf", "prj", "cpg"):
            p = tmp_path / f"villes.{ext}"
            if p.exists():
                z.write(p, arcname=p.name)
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.zip",
            content=zip_path.read_bytes(),
            collection_title="Villes Shapefile",
            lat_field=None,
            lon_field=None,
            layer_name="villes",
        )
        s.commit()
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT nom FROM public.{result.collection_id} ORDER BY nom"))
            .scalars()
            .all()
        )
        assert rows == ["A", "B"]


def test_geojson_import_stores_feature_count(env):
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.geojson",
            content=GEOJSON,
            collection_title="Villes",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
    with Session() as s:
        col = collections_repo.get_collection(
            s, tenant_id=tenant.id, collection_id=result.collection_id
        )
        assert col.feature_count == 2  # GEOJSON contient 2 features (A, B)


def test_unsupported_extension_raises_parse_error(env):
    Session, tenant, user = env
    with Session() as s:
        with pytest.raises(IngestionParseError, match="non supporté"):
            run_import(
                s,
                tenant_id=tenant.id,
                created_by=user.id,
                filename="villes.txt",
                content=b"nom,lat,lon\n",
                collection_title="Casse",
                lat_field=None,
                lon_field=None,
            )
        s.rollback()


def _xlsx_bytes(rows: list[list], headers: list[str]) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_import_creates_queryable_collection_and_map_item(env):
    Session, tenant, user = env
    content = _xlsx_bytes([["A", 48.85, 2.35], ["B", 45.76, 4.83]], ["nom", "lat", "lon"])
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.xlsx",
            content=content,
            collection_title="Villes XLSX",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        config = configs_repo.get_config_by_item(s, item_id=result.item_id)
        assert config is not None
        assert config.config.kind == "map"
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT nom FROM public.{result.collection_id} ORDER BY nom"))
            .scalars()
            .all()
        )
        assert rows == ["A", "B"]


def _kml_bytes(name: str = "Paris", lon: float = 2.35, lat: float = 48.85) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<Placemark><name>{name}</name>"
        f"<Point><coordinates>{lon},{lat},0</coordinates></Point>"
        "</Placemark></Document></kml>"
    ).encode()


def _kmz_bytes(name: str = "Paris", lon: float = 2.35, lat: float = 48.85) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.kml", _kml_bytes(name, lon, lat))
    return buf.getvalue()


def test_kml_import_creates_queryable_collection_and_map_item(env):
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="paris.kml",
            content=_kml_bytes(),
            collection_title="Paris KML",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        config = configs_repo.get_config_by_item(s, item_id=result.item_id)
        assert config is not None
        assert config.config.kind == "map"
    with Session() as s:
        rows = s.execute(text(f'SELECT "Name" FROM public.{result.collection_id}')).scalars().all()
        assert rows == ["Paris"]


def test_kmz_import_creates_queryable_collection_and_map_item(env):
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="paris.kmz",
            content=_kmz_bytes(),
            collection_title="Paris KMZ",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
    with Session() as s:
        rows = s.execute(text(f'SELECT "Name" FROM public.{result.collection_id}')).scalars().all()
        assert rows == ["Paris"]


def test_run_import_gml_creates_collection_with_reprojected_geometry(env):
    Session, tenant, user = env
    content = (_FIXTURES / "archsites.gml").read_bytes()
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="archsites.gml",
            content=content,
            collection_title="Sites",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        assert result.item_id is not None  # géométrie présente -> Map créée
        config = configs_repo.get_config_by_item(s, item_id=result.item_id)
        assert config is not None
        assert config.config.kind == "map"


def test_run_import_jsonlines_no_geometry_creates_tabular_collection_without_map(env):
    Session, tenant, user = env
    content = (_FIXTURES / "scifact_claims_sample.jsonl").read_bytes()
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="claims.jsonl",
            content=content,
            collection_title="Claims",
            lat_field=None,
            lon_field=None,
            geometry_mode="none",
        )
        s.commit()
        assert result.item_id is not None and result.item_resource_type == "dataset"
        assert result.collection_id is not None
        info = introspect_table(s, result.collection_id)
        assert info.geometry_column is None
        # Pas de Map/Config créée quand il n'y a pas de géométrie.
        col = collections_repo.get_collection(
            s, tenant_id=tenant.id, collection_id=result.collection_id
        )
        assert col is not None
        assert col.geometry_column is None


def test_run_import_csv_wkt_mode_creates_geometry_collection(env):
    Session, tenant, user = env
    content = b"name,wkt\nA,POINT (1 2)\n"
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="points.csv",
            content=content,
            collection_title="Points",
            lat_field=None,
            lon_field=None,
            geometry_mode="wkt",
            wkt_field="wkt",
        )
        s.commit()
        assert result.item_id is not None
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT ST_AsText(geom) FROM public.{result.collection_id}"))
            .scalars()
            .all()
        )
        assert rows == ["POINT(1 2)"]


def test_run_import_xml_generic_no_geometry_creates_tabular_collection(env):
    Session, tenant, user = env
    content = (_FIXTURES / "books.xml").read_bytes()
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="catalog.xml",
            content=content,
            collection_title="Catalog",
            lat_field=None,
            lon_field=None,
            geometry_mode="none",
        )
        s.commit()
        assert result.item_id is not None and result.item_resource_type == "dataset"
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT author FROM public.{result.collection_id} ORDER BY author"))
            .scalars()
            .all()
        )
        assert "Gambardella, Matthew" in rows


def test_run_import_parquet_tabular_no_geometry_creates_collection(env, tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    Session, tenant, user = env
    table = pa.Table.from_pylist([{"nom": "Paris", "population": 2000000}])
    path = tmp_path / "villes.parquet"
    pq.write_table(table, path)
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.parquet",
            content=path.read_bytes(),
            collection_title="Villes tabulaires",
            lat_field=None,
            lon_field=None,
            geometry_mode="none",
        )
        s.commit()
        assert result.item_id is not None and result.item_resource_type == "dataset"
    with Session() as s:
        rows = s.execute(text(f"SELECT nom FROM public.{result.collection_id}")).scalars().all()
        assert rows == ["Paris"]


def test_geoparquet_import_creates_queryable_collection_and_map_item(env, tmp_path):
    import geopandas as gpd

    Session, tenant, user = env
    gdf = gpd.GeoDataFrame(
        {"nom": ["A", "B"]},
        geometry=[Point(1.0, 45.0), Point(2.0, 46.0)],
        crs="EPSG:4326",
    )
    path = tmp_path / "villes.parquet"
    gdf.to_parquet(path)
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="villes.parquet",
            content=path.read_bytes(),
            collection_title="Villes GeoParquet",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        config = configs_repo.get_config_by_item(s, item_id=result.item_id)
        assert config is not None
        assert config.config.kind == "map"
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT nom FROM public.{result.collection_id} ORDER BY nom"))
            .scalars()
            .all()
        )
        assert rows == ["A", "B"]


def _import_csv(env, content: bytes, **kw):
    Session, tenant, user = env
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="d.csv",
            content=content,
            collection_title="D",
            lat_field=kw.pop("lat_field", None),
            lon_field=kw.pop("lon_field", None),
            **kw,
        )
        s.commit()
    return result


def test_import_map_carries_bbox_and_render_hints(env):
    # P28.04 (j03-009) + P28.05 (j03-010)
    Session, _t, _u = env
    result = _import_csv(env, b"nom,lat,lon\nParis,48.85,2.35\nLyon,45.76,4.83\n")
    assert result.item_resource_type == "map"
    with Session() as s:
        item = s.get(Item, result.item_id)
        assert item.bbox_min_x == pytest.approx(2.35)
        assert item.bbox_max_y == pytest.approx(48.85)
        layer = configs_repo.get_config_by_item(s, item_id=result.item_id).config.map.layers[0]
        assert layer.collectionId == result.collection_id
        assert (layer.geometryKind, layer.renderAs) == ("point", "circle")


def test_tabular_import_creates_dataset_item_in_catalog(env):
    # P28.06 (j03-021) ; REV-282b : le résultat porte l'item dataset et son type
    Session, _t, _u = env
    result = _import_csv(env, b"a,b\n1,x\n", geometry_mode="none")
    with Session() as s:
        ds = s.execute(select(Item).where(Item.resource_type == "dataset")).scalar_one()
        cfg = configs_repo.get_config_by_item(s, item_id=ds.id).config
        assert cfg.dataset.collectionId == result.collection_id
    assert result.item_id == ds.id
    assert result.item_resource_type == "dataset"


def test_csv_import_infers_integer_decimal_and_date_columns(env):
    # P28.07 (j05-025) ; le zéro de tête (code postal) reste du texte
    Session, _t, _u = env
    result = _import_csv(
        env,
        b"nom,lat,lon,hab,surf,maj,cp,mix\n"
        b"A,48.8,2.3,100,1.5,2024-01-31,01000,1\n"
        b"B,45.7,4.8,,2.0,2024-02-01,75001,x\n",
    )
    with Session() as s:
        info = introspect_table(
            s,
            collections_repo.get_collection(
                s, tenant_id=env[1].id, collection_id=result.collection_id
            ).table_name,
        )
        types = {f.name: f.type for f in info.columns}
    assert types["hab"] == "integer"
    assert types["surf"] == "number"
    assert types["maj"] == "date"
    assert types["cp"] == "string"
    assert types["mix"] == "string"


def test_csv_column_kind_edge_cases():
    from app.ingestion.importer import _csv_column_kind

    assert _csv_column_kind(["1"] * 10_000 + ["x"]) is None  # valeur tardive : texte, pas d'échec
    assert _csv_column_kind(["1", "2.5"]) == "float"
    assert _csv_column_kind(["9" * 19]) is None  # hors bigint : texte
    assert _csv_column_kind(["2026-W01-1"]) is None
    assert _csv_column_kind(["2026-02-30"]) is None  # date impossible
    assert _csv_column_kind(["2026-01-31"]) == "date"


def test_csv_column_kind_decimal_comma_only_when_separator_is_not_comma():
    # REV-282c : « 1,5 » est décimal seulement si la virgule n'est pas le séparateur ;
    # « 1,234 » (milliers ou décimale ?) reste ambigu, donc texte.
    from app.ingestion.importer import _csv_column_kind

    assert _csv_column_kind(["1,5", "2,25", "3"], decimal_comma=True) == "float"
    assert _csv_column_kind(["1,5"]) is None
    assert _csv_column_kind(["1,234"], decimal_comma=True) is None


def test_semicolon_csv_with_decimal_comma_imports_numbers(env):
    # REV-282c : export Excel FR typique (« ; » + virgule décimale)
    Session, _t, _u = env
    result = _import_csv(env, b"nom;surf\nA;1,5\nB;2,25\n", geometry_mode="none")
    with Session() as s:
        rows = (
            s.execute(text(f"SELECT surf FROM public.{result.collection_id} ORDER BY surf"))
            .scalars()
            .all()
        )
    assert rows == [1.5, 2.25]


def test_filegdb_zip_import_end_to_end(env, tmp_path):
    """ARC-23 : FileGDB 3 couches -> la couche choisie devient une collection."""
    import geopandas as gpd

    from tests.test_ingestion_gdal_formats import _zip_tree

    Session, tenant, user = env
    g = str(tmp_path / "p.gdb")
    for name, geom in [("pts", Point(2, 48)), ("pts2", Point(3, 49)), ("pts3", Point(4, 50))]:
        gpd.GeoDataFrame({"nom": [name]}, geometry=[geom], crs=4326).to_file(
            g, driver="OpenFileGDB", layer=name
        )
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="p.gdb.zip",
            content=_zip_tree(g),
            collection_title="Parcelles",
            lat_field=None,
            lon_field=None,
            layer_name="pts2",
        )
        s.commit()
        n = s.execute(text(f"SELECT count(*) FROM public.{result.collection_id}")).scalar()
    assert n == 1


@pytest.mark.parametrize(
    "filename, content, kwargs",
    [
        (
            "l93.geojson",
            b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},'
            b'"geometry":{"type":"Point","coordinates":[652000,6862000]}}]}',
            {},
        ),
        ("vide.csv", b"wkt,nom\nPOINT EMPTY,a\n", {"geometry_mode": "wkt", "wkt_field": "wkt"}),
    ],
)
def test_out_of_wgs84_or_empty_geometry_creates_nothing(env, filename, content, kwargs):
    """#322 : refus au passage d'analyse, avant toute table/collection."""
    Session, tenant, user = env
    with Session() as s:
        with pytest.raises(IngestionParseError, match="WGS84|géométrie vide"):
            run_import(
                s,
                tenant_id=tenant.id,
                created_by=user.id,
                filename=filename,
                content=content,
                collection_title="Refus",
                lat_field=None,
                lon_field=None,
                **kwargs,
            )
        s.rollback()
    with Session() as s:
        assert (
            collections_repo.list_visible_collections(
                s, tenant_id=tenant.id, user_id=user.id, can_see_all=True
            )
            == []
        )


def test_import_bounds_names_to_63_bytes_and_dedupes_case_insensitively(env):
    """REV-576 : « ID » réservé hors casse, noms bornés à 63 octets, « Nom »/« nom » uniques."""
    import json

    Session, tenant, user = env
    long_a, long_b = "x" * 70, "x" * 70 + "y"
    props = {"ID": 1, "Nom": "a", "nom": "b", long_a: 1, long_b: 2}
    feat = {
        "type": "Feature",
        "properties": props,
        "geometry": {"type": "Point", "coordinates": [1.0, 45.0]},
    }
    content = json.dumps({"type": "FeatureCollection", "features": [feat]}).encode()
    with Session() as s:
        result = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="n.geojson",
            content=content,
            collection_title="N",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        cols = [
            r[0]
            for r in s.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = :t AND column_name <> 'tenant_id'"
                ),
                {"t": result.collection_id},
            )
        ]
    lowered = [c.lower() for c in cols]
    assert len(lowered) == len(set(lowered))
    assert all(len(c.encode()) <= 63 for c in cols)
    assert "geojson_ID" in cols or "geojson_id" in lowered
    assert "nom" in lowered and "nom_2" in lowered
