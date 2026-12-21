# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle de reprojection — pyproj.Transformer (always_xy) contre
transform.reproject (DuckDB ST_Transform), dans l'aire d'usage de chaque CRS."""

import math

import duckdb
from hypothesis import given
from hypothesis import strategies as st
from pyproj import Transformer

from app.pipelines.compiler import compile_transform_sql

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)

# (EPSG cible, (lon min, lon max), (lat min, lat max)) — aire d'usage de chaque CRS.
TARGETS = [
    (2154, (-4.5, 8.5), (41.5, 51.0)),
    (3857, (-179.0, 179.0), (-84.0, 84.0)),
    (32631, (0.2, 5.8), (1.0, 80.0)),
]


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


def _reproject(x: float, y: float, src: int, dst: int) -> tuple[float, float]:
    sql = compile_transform_sql(
        "transform.reproject",
        {"targetCrs": f"EPSG:{dst}"},
        input_view="src",
        input_srid=src,
        input_columns=["geometry"],
    )
    c = duck()
    try:
        c.execute(f"CREATE TABLE src AS SELECT ST_Point({x!r}, {y!r}) AS geometry")
        return c.execute(f"SELECT ST_X(geometry), ST_Y(geometry) FROM ({sql})").fetchone()
    finally:
        c.close()


@st.composite
def target_and_point(draw):
    epsg, (x0, x1), (y0, y1) = draw(st.sampled_from(TARGETS))
    return epsg, draw(st.floats(x0, x1)), draw(st.floats(y0, y1))


@given(target_and_point())
def test_reproject_matches_pyproj_to_the_millimetre(case):
    epsg, lon, lat = case
    ex, ey = Transformer.from_crs(4326, epsg, always_xy=True).transform(lon, lat)
    gx, gy = _reproject(lon, lat, 4326, epsg)
    assert math.hypot(gx - ex, gy - ey) <= 1e-3, (epsg, lon, lat)


@given(target_and_point())
def test_round_trip_returns_the_original_point(case):
    epsg, lon, lat = case
    x, y = _reproject(lon, lat, 4326, epsg)
    blon, blat = _reproject(x, y, epsg, 4326)
    assert abs(blon - lon) <= 1e-9 and abs(blat - lat) <= 1e-9
