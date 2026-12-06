# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : distances d'op en mètres au sol (défaut) ou en unités natives (opt-in).
Oracle : pyproj.Geod (distances au sol WGS84)."""

import math

import duckdb
import pytest
import shapely
from pyproj import Geod

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.units import conservative_native_length, meters_per_unit, require_srid

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)
GEOD = Geod(ellps="WGS84")


def duck() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    return c


def _run(op: str, params: dict, wkts: list[str], *, srid: int | None = 4326, join=None):
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        for i, w in enumerate(wkts):
            c.execute("INSERT INTO src VALUES (?, ST_GeomFromText(?))", [i, w])
        if join is not None:
            c.execute("CREATE TABLE ref (name VARCHAR, geometry GEOMETRY)")
            for row in join:
                c.execute("INSERT INTO ref VALUES (?, ST_GeomFromText(?))", list(row))
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref" if join is not None else None,
            input_srid=srid,
            input_columns=["id", "geometry"],
            join_columns=["name", "geometry"] if join is not None else None,
        )
        return c.execute(
            f"SELECT * EXCLUDE (geometry), ST_AsText(geometry) AS wkt FROM ({sql}) ORDER BY id"
        ).fetchall()
    finally:
        c.close()


def test_meters_per_unit():
    assert meters_per_unit(2154) == 1.0
    assert meters_per_unit(4326) is None
    assert math.isclose(meters_per_unit(2263), 0.3048006096, rel_tol=1e-9)  # US survey foot
    assert conservative_native_length(111_694.0, 4326) == 1.0


def test_meters_without_srid_is_refused():
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        require_srid(None, "transform.simplify")
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        _run("transform.simplify", {"tolerance": 5}, ["LINESTRING(0 0, 1 1)"], srid=None)


def _bent_line(offset_m: float) -> str:
    """Segment de ~1,1 km sur le 60e parallèle, sommet médian décalé de `offset_m` au nord."""
    mid_lon, _, _ = GEOD.fwd(10.0, 60.0, 90.0, 556.0)
    mx, my, _ = GEOD.fwd(mid_lon, 60.0, 0.0, offset_m)
    end_lon, _, _ = GEOD.fwd(10.0, 60.0, 90.0, 1112.0)
    return f"LINESTRING(10 60, {mx!r} {my!r}, {end_lon!r} 60)"


def _vertices(wkt: str) -> int:
    return len(shapely.from_wkt(wkt).coords)


def test_simplify_tolerance_is_in_ground_meters_by_default():
    line = _bent_line(20.0)
    assert _vertices(_run("transform.simplify", {"tolerance": 10}, [line])[0][-1]) == 3
    assert _vertices(_run("transform.simplify", {"tolerance": 40}, [line])[0][-1]) == 2


def test_simplify_native_keeps_the_crs_unit():
    line = _bent_line(20.0)
    out = _run("transform.simplify", {"tolerance": 10, "unit": "native"}, [line])
    assert _vertices(out[0][-1]) == 2  # 10 degrés : tout disparaît (comportement antérieur)


def test_round_coordinates_in_meters_never_moves_a_point_further_than_the_grid():
    pts = [f"POINT({10 + k * 0.0123457!r} {60 + k * 0.0098765!r})" for k in range(20)]
    out = _run("transform.roundCoordinates", {"gridSize": 1.0}, pts)
    for (i, wkt), src in zip(((r[0], r[-1]) for r in out), pts, strict=True):
        a, b = shapely.from_wkt(src), shapely.from_wkt(wkt)
        _, _, d = GEOD.inv(a.x, a.y, b.x, b.y)
        assert d <= 1.0, (i, d)
