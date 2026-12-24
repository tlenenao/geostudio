# SPDX-License-Identifier: Apache-2.0
"""Q13 (porte V1) : oracles indépendants des familles de calcul exposées qui n'en avaient pas.

- Emprise d'une collection (OGC `extent.spatial`, STAC/DCAT) : chaque point reprojeté par
  pyproj doit être DANS l'emprise CRS84 servie (Shapely pour l'enveloppe de référence).
- Profil « X-rays » : nulls, distincts, min/max/moyenne, quartiles, histogramme et emprise,
  recalculés en Python pur (`statistics`, `fractions`) et Shapely.
- Statistiques raster par zone : pixels dont le centre est dans le polygone (Shapely
  `contains_xy`), indépendant de `rasterio.mask`.

Les autres familles ont déjà leur oracle : agrégats et filtres (test_oracle_aggregates,
test_oracle_filters), temporel (test_oracle_time_buckets), géodésie et unités
(test_oracle_geodesy, test_pipeline_units), reprojection (test_oracle_reprojection), tuiles
(test_oracle_tiles_postgis)."""

import math
import statistics
import tempfile
from fractions import Fraction
from pathlib import Path

import duckdb
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import MultiPoint, Point, Polygon, mapping
from sqlalchemy import text

from app.analytics.profile import HISTOGRAM_BINS, run_collection_profile
from app.collections.extent import table_extent, table_extents
from app.collections.introspection import ColumnInfo, TableInfo
from app.raster.zonal import zonal_stats
from app.stac.extent import rls_scoped_bbox_4326

ORACLE_FEATURES = (
    "collections-lire-le-detail-d-une-collection-avec-emprise-spatiale",
    "federation-des-donnees-api-stac-native-landing-conformance-collections-items-rec",
    "analytique-exploration-automatique-d-une-collection-profil-par-colonne-x-rays",
    "cartographie-rasters-heberges-cog-tuiles-et-statistiques-par-zone",
)


def _close(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-9)


# --- emprise d'une collection (PostGIS ST_Extent reprojeté) -------------------------------

# Bord nord de la France en Lambert-93 : le milieu du bord haut est PLUS au nord que ses
# coins (parallèles courbes en conique conforme). Une emprise reprojetée par ses 4 coins
# seulement exclut ce point.
EXTENT_CASES = [
    (2154, [(100_000, 6_100_000), (1_200_000, 6_100_000), (100_000, 7_100_000),
            (1_200_000, 7_100_000), (650_000, 7_100_000), (650_000, 6_100_000)]),
    (32631, [(200_000, 4_000_000), (800_000, 4_000_000), (200_000, 6_000_000),
             (800_000, 6_000_000), (500_000, 6_000_000), (500_000, 4_000_000)]),
]  # fmt: skip


def _oracle_extent(srid: int, pts: list[tuple[float, float]]) -> tuple[float, ...]:
    to84 = Transformer.from_crs(srid, 4326, always_xy=True)
    return MultiPoint([to84.transform(x, y) for x, y in pts]).bounds


def _assert_contains(served: list[float] | None, oracle: tuple[float, ...], srid: int) -> None:
    assert served is not None
    tol = 1e-6  # ~11 cm
    x0, y0, x1, y1 = oracle
    assert served[0] <= x0 + tol and served[1] <= y0 + tol, (srid, served, oracle)
    assert served[2] >= x1 - tol and served[3] >= y1 - tol, (srid, served, oracle)
    # et pas une emprise monde : au plus ~0,5° de marge (enveloppe du rectangle natif)
    assert all(abs(s - o) < 0.5 for s, o in zip(served, oracle, strict=True)), (served, oracle)


@pytest.mark.postgis
@pytest.mark.parametrize(("srid", "pts"), EXTENT_CASES)
def test_served_extent_contains_every_reprojected_point(pg_session_factory, srid, pts):
    name = f"oracle_extent_{srid}"
    info = TableInfo(
        table_name=name,
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=srid,
        columns=[ColumnInfo(name="id", type="integer", required=True)],
    )
    oracle = _oracle_extent(srid, pts)
    with pg_session_factory() as s:
        s.execute(text(f"DROP TABLE IF EXISTS {name}"))
        s.execute(
            text(f"CREATE TABLE {name} (id serial PRIMARY KEY, geom geometry(Point, {srid}))")
        )
        for x, y in pts:
            s.execute(
                text(
                    f"INSERT INTO {name} (geom) VALUES (ST_SetSRID(ST_MakePoint(:x, :y), {srid}))"
                ),
                {"x": x, "y": y},
            )
        s.commit()
        try:
            _assert_contains(table_extent(s, info), oracle, srid)
            _assert_contains(table_extents(s, [info])[name], oracle, srid)
            _assert_contains(rls_scoped_bbox_4326(s, info), oracle, srid)
        finally:
            s.rollback()
            s.execute(text(f"DROP TABLE IF EXISTS {name}"))
            s.commit()


# --- profil d'une collection (DuckDB sur le lac) --------------------------------------------

PROFILE_INFO = TableInfo(
    table_name="prof_t",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="v", type="integer", required=False)],
)

_ROWS = st.lists(
    st.tuples(
        st.one_of(st.none(), st.integers(-1000, 1000)),
        st.floats(-179, 179, allow_nan=False),
        st.floats(-89, 89, allow_nan=False),
    ),
    min_size=1,
    max_size=40,
)


def _profile(rows: list[tuple[int | None, float, float]]) -> dict:
    frame = pd.DataFrame(
        {
            "id": range(1, len(rows) + 1),
            "v": pd.array([r[0] for r in rows], dtype="Int64"),
            "_op": "insert",
            "_lsn": 1,
            "_seq": range(len(rows)),
            "_ts": 1.0,
        }
    )
    gdf = gpd.GeoDataFrame(frame, geometry=[Point(r[1], r[2]) for r in rows], crs="EPSG:4326")
    with tempfile.TemporaryDirectory() as tmp:
        part = Path(tmp) / "tenant_id=t1" / "collection_id=prof_t" / "dt=2026-12-23"
        part.mkdir(parents=True)
        gdf.to_parquet(part / "part-0.parquet")
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            return run_collection_profile(
                conn, base_uri=tmp, tenant_id="t1", collection_id="prof_t", table_info=PROFILE_INFO
            )
        finally:
            conn.close()


def _oracle_histogram(values: list[int]) -> dict[int, int]:
    """Bornes exactes (fractions) : une valeur sur une borne va dans le panier supérieur,
    le maximum dans le dernier."""
    lo, hi = min(values), max(values)
    if lo == hi:
        return {0: len(values)}
    out: dict[int, int] = {}
    for v in values:
        k = min(HISTOGRAM_BINS - 1, math.floor(Fraction(v - lo) * HISTOGRAM_BINS / (hi - lo)))
        out[k] = out.get(k, 0) + 1
    return out


@settings(max_examples=60, deadline=None)
@given(_ROWS)
def test_profile_matches_the_python_oracle(rows):
    got = _profile(rows)
    values = [r[0] for r in rows if r[0] is not None]
    assert got["rowCount"] == len(rows)
    (col,) = got["columns"]
    assert col["nonNull"] == len(values)
    assert col["nulls"] == len(rows) - len(values)
    assert col["distinct"] == len(set(values))
    if values:
        q = (
            statistics.quantiles(values, n=4, method="inclusive")
            if len(values) > 1
            else [values[0]] * 3
        )
        assert _close(col["min"], min(values)) and _close(col["max"], max(values))
        assert _close(col["mean"], statistics.fmean(values))
        assert _close(col["p25"], q[0]) and _close(col["median"], q[1]), (col, q)
        assert _close(col["p75"], q[2]), (col, q)
        hist = {b["bucketIndex"]: b["count"] for b in col["histogram"]}
        assert hist == _oracle_histogram(values), (values, col["histogram"])
    else:
        assert col["min"] is None and col["mean"] is None and col["histogram"] == []
    oracle_bbox = MultiPoint([(r[1], r[2]) for r in rows]).bounds
    assert all(_close(a, b) for a, b in zip(got["geometry"]["bbox"], oracle_bbox, strict=True))


def test_histogram_puts_a_value_on_a_bin_edge_in_the_upper_bin():
    # 0..3 en 10 paniers : 0,9 / 0,3 = 3,0000000000000004 en flottant ; 2,1 tombe sur une borne.
    values = [0, 3, 3, 3, 3, 3, 3, 3, 3, 3]
    rows = [(v, 0.0, 0.0) for v in values] + [(None, 1.0, 1.0)]
    hist = {b["bucketIndex"]: b["count"] for b in _profile(rows)["columns"][0]["histogram"]}
    assert hist == _oracle_histogram(values)


# --- statistiques raster par zone (rasterio.mask contre Shapely) ----------------------------

RES = 0.01
NODATA = -9999.0
W = H = 40
ORIGIN = (2.0, 49.0)  # coin nord-ouest, EPSG:4326


def _raster(data: np.ndarray):
    mem = MemoryFile()
    with mem.open(
        driver="GTiff",
        width=W,
        height=H,
        count=1,
        dtype="float64",
        crs="EPSG:4326",
        transform=from_origin(*ORIGIN, RES, RES),
        nodata=NODATA,
    ) as dst:
        dst.write(data, 1)
    return mem


def _oracle_zonal(data: np.ndarray, poly: Polygon) -> list[float]:
    cols, rows = np.meshgrid(np.arange(W), np.arange(H))
    xs = ORIGIN[0] + (cols + 0.5) * RES
    ys = ORIGIN[1] - (rows + 0.5) * RES
    inside = shapely.contains_xy(poly, xs, ys) & (data != NODATA)
    return [float(v) for v in data[inside]]


_VERTEX = st.tuples(st.floats(-5, W + 5), st.floats(-5, H + 5))  # en pixels, débords inclus


@settings(max_examples=80, deadline=None)
@given(
    st.lists(_VERTEX, min_size=3, max_size=6),
    st.integers(0, 2**32 - 1),
)
def test_zonal_stats_match_the_pixel_centre_oracle(vertices, seed):
    poly = Polygon([(ORIGIN[0] + c * RES, ORIGIN[1] - r * RES) for c, r in vertices])
    assume(poly.is_valid and poly.area > (RES * RES))
    # un centre de pixel à moins de 1e-9 du bord est ambigu (rasterisation GDAL) : écarté
    cols, rows = np.meshgrid(np.arange(W), np.arange(H))
    centres = shapely.points(ORIGIN[0] + (cols + 0.5) * RES, ORIGIN[1] - (rows + 0.5) * RES)
    assume(float(shapely.distance(poly.exterior, centres).min()) > 1e-9)
    rng = np.random.default_rng(seed)
    data = rng.uniform(-100, 100, (H, W))
    data[rng.random((H, W)) < 0.1] = NODATA  # ~10 % de pixels sans donnée
    expected = _oracle_zonal(data, poly)
    with _raster(data) as mem, mem.open() as ds:
        (got,) = zonal_stats(ds, [mapping(poly)])
    assert got["count"] == len(expected)
    if not expected:
        assert got["sum"] is None and got["mean"] is None
        return
    assert math.isclose(got["sum"], math.fsum(expected), rel_tol=1e-9, abs_tol=1e-9)
    assert math.isclose(got["mean"], statistics.fmean(expected), rel_tol=1e-9, abs_tol=1e-9)
    assert got["min"] == min(expected) and got["max"] == max(expected)
    assert math.isclose(got["std"], statistics.pstdev(expected), rel_tol=1e-9, abs_tol=1e-9)


def test_zonal_stats_outside_the_raster_counts_nothing():
    data = np.ones((H, W))
    far = Polygon([(10, 10), (11, 10), (11, 11)])
    with _raster(data) as mem, mem.open() as ds:
        (got,) = zonal_stats(ds, [mapping(far)])
    assert got["count"] == 0 and got["sum"] is None
