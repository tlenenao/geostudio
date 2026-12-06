# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : distances d'op en mètres au sol (défaut) ou en unités natives (opt-in).
Oracle : pyproj.Geod (distances au sol WGS84)."""

import math

import duckdb
import pytest
import shapely
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from pyproj import Geod

from app.pipelines.analysis import SimplifyArgs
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


def test_simplify_meters_keeps_null_and_empty_geometries():
    """`POINT EMPTY` : seul cas où le CASE de metric_geometry_select change le résultat
    (sans lui, l'aller-retour aeqd rend `POINT Z EMPTY`)."""
    wkts = [None, "GEOMETRYCOLLECTION EMPTY", "POINT EMPTY", "POINT(10 60)"]
    out = _run("transform.simplify", {"tolerance": 5}, wkts)
    assert [r[-1] for r in out[:3]] == [None, "GEOMETRYCOLLECTION EMPTY", "POINT EMPTY"]
    assert out[3][-1] is not None


def test_round_coordinates_meters_keeps_null_and_empty_geometries():
    """Non-régression (ST_ReducePrecision direct, pas de CASE à protéger)."""
    out = _run("transform.roundCoordinates", {"gridSize": 1}, [None, "GEOMETRYCOLLECTION EMPTY"])
    assert [r[-1] for r in out] == [None, "GEOMETRYCOLLECTION EMPTY"]


def test_simplify_meters_in_projected_crs():
    line = "LINESTRING(700000 6600000, 700500 6600020, 701000 6600000)"
    assert _vertices(_run("transform.simplify", {"tolerance": 10}, [line], srid=2154)[0][-1]) == 3
    assert _vertices(_run("transform.simplify", {"tolerance": 40}, [line], srid=2154)[0][-1]) == 2


def test_simplify_without_topology_preservation_in_meters():
    line = _bent_line(20.0)
    p = {"tolerance": 40, "preserveTopology": False}
    assert _vertices(_run("transform.simplify", p, [line])[0][-1]) == 2


def test_simplify_args_unit_is_validated():
    assert SimplifyArgs.model_validate({"tolerance": 5}).unit == "meters"
    with pytest.raises(ValidationError):
        SimplifyArgs.model_validate({"tolerance": 5, "unit": "feet"})


# Sur le 60e parallèle, 900 m vers l'est ≈ 0,0162° ; 1 100 m vers le nord ≈ 0,0099° :
# le plus proche en degrés n'est PAS le plus proche au sol.
P0 = (10.0, 60.0)
P_EAST = GEOD.fwd(10.0, 60.0, 90.0, 900.0)[:2]
P_NORTH = GEOD.fwd(10.0, 60.0, 0.0, 1100.0)[:2]
_NF_COLS = ["id", "source_index", "neighbor_index", "neighbor_distance", "neighbor_rank", "wkt"]


def _pt(p) -> str:
    return f"POINT({p[0]!r} {p[1]!r})"


def test_neighbor_finder_ranks_by_ground_distance():
    pts = [_pt(P0), _pt(P_EAST), _pt(P_NORTH)]
    out = _run("transform.neighborFinder", {"count": 1}, pts)
    row = dict(zip(_NF_COLS, [r for r in out if r[0] == 0][0], strict=True))
    assert math.isclose(row["neighbor_distance"], 900.0, rel_tol=1e-4)
    native = _run("transform.neighborFinder", {"count": 1, "unit": "native"}, pts)
    nrow = dict(zip(_NF_COLS, [r for r in native if r[0] == 0][0], strict=True))
    assert nrow["neighbor_distance"] < 0.02  # degrés : le voisin « nord » gagne


def test_spatial_join_dwithin_is_in_ground_meters():
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": 1000.0, "match": "all", "how": "inner"},
        [_pt(P0)],
        join=[("east", _pt(P_EAST)), ("north", _pt(P_NORTH))],
    )
    assert [r[1] for r in out] == ["east"]  # colonnes : id, join_name, wkt


# Revue T10 : pôle (P0 à -89,99°, voisin à 300 m) et antiméridien (voisin à 900 m de l'autre
# côté de ±180°), rayon au-delà de la distance — le préfiltre en degrés ne doit rien perdre.
EDGE_CASES = [
    ((10.0, -89.99), 45.0, 300.0, 500.0),
    ((10.0, 89.99), 200.0, 300.0, 500.0),
    ((179.9995, 0.0), 90.0, 900.0, 1000.0),
    ((-179.9995, 0.0), 270.0, 900.0, 1000.0),
    ((179.9995, 60.0), 90.0, 900.0, 1000.0),
]


@pytest.mark.parametrize(("p0", "az", "dist", "radius"), EDGE_CASES)
def test_dwithin_meters_at_poles_and_antimeridian(p0, az, dist, radius):
    other = GEOD.fwd(p0[0], p0[1], az, dist)[:2]
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": radius, "match": "all", "how": "inner"},
        [_pt(p0)],
        join=[("o", _pt(other))],
    )
    assert [r[1] for r in out] == ["o"]


@pytest.mark.parametrize(("p0", "az", "dist", "radius"), EDGE_CASES)
def test_neighbor_finder_max_distance_at_poles_and_antimeridian(p0, az, dist, radius):
    other = GEOD.fwd(p0[0], p0[1], az, dist)[:2]
    params = {"count": 1, "maxDistance": radius}
    out = _run("transform.neighborFinder", params, [_pt(p0), _pt(other)])
    row = dict(zip(_NF_COLS, out[0], strict=True))
    assert row["neighbor_index"] is not None
    assert math.isclose(row["neighbor_distance"], dist, rel_tol=1e-4)


@settings(max_examples=60, deadline=None, derandomize=True, database=None)
@given(
    st.floats(-89.999, 89.999) | st.sampled_from([-89.99, 89.99]),
    st.floats(-180, 180) | st.sampled_from([-179.9995, 179.9995]),
    st.floats(0, 360),
    st.floats(10, 20_000),
    st.floats(0.9, 1.1),
)
def test_dwithin_meters_agrees_with_geod(lat, lon, az, radius, ratio):
    """Distances concentrées sur la frontière (dist = rayon × [0,9 ; 1,1]), latitudes et
    longitudes extrêmes comprises ; graine fixe (reproductible)."""
    dist = radius * ratio
    assume(abs(dist - radius) > 1e-3 * radius)
    other = GEOD.fwd(lon, lat, az, dist)[:2]
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": radius, "match": "all", "how": "inner"},
        [_pt((lon, lat))],
        join=[("o", _pt(other))],
    )
    assert bool(out) == (dist <= radius)
