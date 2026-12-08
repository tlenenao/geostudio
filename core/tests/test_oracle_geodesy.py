# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle géodésique. Référence : pyproj.Geod (GeographicLib, WGS84),
indépendante de DuckDB spatial ; contre-vérification PostGIS `geography`."""

import math

import duckdb
import pytest
import shapely
from hypothesis import given
from hypothesis import strategies as st
from pyproj import Geod
from shapely.geometry import LineString, Polygon
from sqlalchemy import text

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.ops.quality import execute_measure

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
    "automatisation-analyse-spatiale-du-widget-analyse-catalogue-d-outils-et-ex-cution",
)
GEOD = Geod(ellps="WGS84")


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


_LON = st.floats(-170, 170)
_LAT = st.floats(-70, 70)


@st.composite
def regular_polygon(draw):
    lon, lat = draw(_LON), draw(_LAT)
    r = draw(st.floats(0.001, 2.0))
    n = draw(st.integers(3, 12))
    ring = [
        (lon + r * math.cos(2 * math.pi * k / n), lat + r * math.sin(2 * math.pi * k / n))
        for k in range(n)
    ]
    return Polygon(ring)


def _measure(geom, measure: str) -> float:
    c = duck()
    try:
        c.execute("CREATE TABLE src AS SELECT ST_GeomFromText(?) AS geometry", [geom.wkt])
        execute_measure(
            c,
            input_view="src",
            view_name="out",
            params={"measure": measure, "method": "geodesic", "column": "m"},
            input_srid=4326,
        )
        return float(c.execute("SELECT m FROM out").fetchone()[0])
    finally:
        c.close()


@given(regular_polygon())
def test_geodesic_area_and_perimeter_match_geod(poly):
    area, perim = GEOD.geometry_area_perimeter(poly)
    assert math.isclose(_measure(poly, "area"), abs(area), rel_tol=1e-6)
    assert math.isclose(_measure(poly, "perimeter"), perim, rel_tol=1e-6)


@given(st.lists(st.tuples(_LON, _LAT), min_size=2, max_size=8, unique=True))
def test_geodesic_length_matches_geod(points):
    line = LineString(points)
    assert math.isclose(_measure(line, "length"), GEOD.geometry_length(line), rel_tol=1e-6)


@given(_LON, st.floats(-80, 80), st.floats(1.0, 50_000.0))
def test_buffer_in_meters_puts_every_vertex_at_the_requested_ground_distance(lon, lat, d):
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": d, "unit": "meters"},
        input_view="src",
        input_srid=4326,
        input_columns=["geometry"],
    )
    c = duck()
    try:
        c.execute(f"CREATE TABLE src AS SELECT ST_Point({lon}, {lat}) AS geometry")
        wkb = c.execute(f"SELECT ST_AsWKB(geometry) FROM ({sql})").fetchone()[0]
    finally:
        c.close()
    ring = shapely.from_wkb(bytes(wkb)).exterior.coords
    for x, y in ring:
        _, _, dist = GEOD.inv(lon, lat, x, y)
        assert abs(dist - d) <= max(1e-3 * d, 0.01), (x, y, dist, d)


@pytest.mark.postgis
def test_postgis_geography_agrees_with_geod(pg_engine):
    """Deuxième référence indépendante : PostGIS geography (spheroid) sur 3 polygones fixes."""
    polys = [
        Polygon([(2.0, 48.0), (3.0, 48.0), (3.0, 49.0), (2.0, 49.0)]),
        Polygon([(-70.0, -33.0), (-69.5, -33.0), (-69.5, -32.6)]),
        Polygon([(139.0, 35.0), (140.5, 35.0), (140.5, 36.2), (139.0, 36.2)]),
    ]
    with pg_engine.connect() as conn:
        for p in polys:
            pg = conn.execute(
                text("SELECT ST_Area(ST_GeogFromText(:w), true)"), {"w": p.wkt}
            ).scalar_one()
            assert math.isclose(float(pg), abs(GEOD.geometry_area_perimeter(p)[0]), rel_tol=1e-6)
            assert math.isclose(_measure(p, "area"), float(pg), rel_tol=1e-6)
