# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : distances d'op en mètres au sol (défaut) ou en unités natives (opt-in).
Oracle : pyproj.Geod (distances au sol WGS84)."""

import math
import random
import re

import duckdb
import pytest
import shapely
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from pyproj import Geod, Transformer

from app.pipelines.analysis import SimplifyArgs
from app.pipelines.compiler import compile_transform_sql
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.contracts import OPERATIONS
from app.pipelines.units import conservative_native_length, meters_per_unit, require_srid
from tests.factories import point_wkt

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


def test_neighbor_finder_ranks_by_ground_distance():
    pts = [point_wkt(P0), point_wkt(P_EAST), point_wkt(P_NORTH)]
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
        [point_wkt(P0)],
        join=[("east", point_wkt(P_EAST)), ("north", point_wkt(P_NORTH))],
    )
    assert [r[1] for r in out] == ["east"]  # colonnes : id, join_name, wkt


P_FAR = GEOD.fwd(10.0, 60.0, 180.0, 50_000.0)[:2]


@pytest.mark.parametrize("match", ["all", "first"])
def test_spatial_join_dwithin_meters_left_keeps_unmatched_rows_once(match):
    """LEFT en mètres (jointure interne indexée puis rattachement par identifiant) : ligne
    sans correspondance gardée une fois, `first` = première dans l'ordre stable de la
    seconde entrée."""
    p_east2 = GEOD.fwd(10.0, 60.0, 90.0, 950.0)[:2]
    out = _run(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": 1000.0, "match": match, "how": "left"},
        [point_wkt(P0), point_wkt(P_FAR)],
        join=[
            ("east2", point_wkt(p_east2)),
            ("north", point_wkt(P_NORTH)),
            ("east", point_wkt(P_EAST)),
        ],
    )
    got = sorted((r[0], r[1] or "") for r in out)
    want = [(0, "east"), (0, "east2"), (1, "")] if match == "all" else [(0, "east"), (1, "")]
    assert got == want


def _plan(op: str, params: dict) -> str:
    c = duck()
    try:
        for t in ("src", "ref"):
            c.execute(
                f"CREATE TABLE {t} AS SELECT range AS id, range::VARCHAR AS name, "
                "ST_Point(2 + random() * 5, 45 + random() * 5) AS geometry FROM range(2000)"
            )
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref",
            input_srid=4326,
            input_columns=["id", "name", "geometry"],
            join_columns=["id", "name", "geometry"],
        )
        return c.execute(f"EXPLAIN {sql}").fetchall()[0][1]
    finally:
        c.close()


@pytest.mark.parametrize("how", ["inner", "left"])
@pytest.mark.parametrize("match", ["all", "first", "largestOverlap"])
@pytest.mark.parametrize("unit", ["meters", "native"])
def test_spatial_join_dwithin_stays_an_indexed_spatial_join(how, match, unit):
    """Revue T10 : un LEFT JOIN à prédicat composé (fenêtre ET distance) était planifié en
    BLOCKWISE_NL_JOIN (n² : 15 s à 5 000 × 5 000)."""
    d = 1000.0 if unit == "meters" else 0.01
    plan = _plan(
        "transform.spatialJoin",
        {"predicate": "dwithin", "distance": d, "how": how, "match": match, "unit": unit},
    )
    assert "SPATIAL_JOIN" in plan
    assert "NL_JOIN" not in plan and "NESTED_LOOP_JOIN" not in plan


@pytest.mark.parametrize("unit", ["meters", "native"])
def test_neighbor_finder_with_max_distance_stays_an_indexed_spatial_join(unit):
    d = 1000.0 if unit == "meters" else 0.01
    plan = _plan("transform.neighborFinder", {"count": 2, "maxDistance": d, "unit": unit})
    assert "SPATIAL_JOIN" in plan
    assert "NESTED_LOOP_JOIN" not in plan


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
        [point_wkt(p0)],
        join=[("o", point_wkt(other))],
    )
    assert [r[1] for r in out] == ["o"]


@pytest.mark.parametrize(("p0", "az", "dist", "radius"), EDGE_CASES)
def test_neighbor_finder_max_distance_at_poles_and_antimeridian(p0, az, dist, radius):
    other = GEOD.fwd(p0[0], p0[1], az, dist)[:2]
    params = {"count": 1, "maxDistance": radius}
    out = _run("transform.neighborFinder", params, [point_wkt(p0), point_wkt(other)])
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
        [point_wkt((lon, lat))],
        join=[("o", point_wkt(other))],
    )
    assert bool(out) == (dist <= radius)


def _snap(tol, pts, ref, **extra):
    return _run(
        "transform.snapToLayer", {"tolerance": tol, **extra}, pts, join=[("r", point_wkt(ref))]
    )


def test_snap_tolerance_is_in_ground_meters():
    target = GEOD.fwd(10.0, 60.0, 90.0, 30.0)[:2]
    s = shapely.from_wkt(_snap(50.0, [point_wkt(P0)], target)[0][-1])
    k = shapely.from_wkt(_snap(20.0, [point_wkt(P0)], target)[0][-1])
    assert GEOD.inv(s.x, s.y, *target)[2] < 1e-3
    assert GEOD.inv(k.x, k.y, *P0)[2] < 1e-3
    # natif : 50 degrés accrochent tout
    n = shapely.from_wkt(_snap(50.0, [point_wkt(P0)], target, unit="native")[0][-1])
    assert GEOD.inv(n.x, n.y, *target)[2] < 1e-3


def test_snap_meters_keeps_null_empty_and_empty_reference():
    out = _run(
        "transform.snapToLayer",
        {"tolerance": 50.0},
        [point_wkt(P0), "POINT EMPTY"],
        join=[("r", point_wkt(P0))],
    )
    assert [r[-1] for r in out][1] == "POINT EMPTY"
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        c.execute("INSERT INTO src VALUES (1, NULL)")
        c.execute("INSERT INTO src VALUES (2, ST_GeomFromText('POINT(10 60)'))")
        c.execute("CREATE TABLE ref (name VARCHAR, geometry GEOMETRY)")
        sql = compile_transform_sql(
            "transform.snapToLayer",
            {"tolerance": 50.0},
            input_view="src",
            join_view="ref",
            input_srid=4326,
            input_columns=["id", "geometry"],
            join_columns=["name", "geometry"],
        )
        rows = c.execute(f"SELECT id, ST_AsText(geometry) FROM ({sql}) ORDER BY id").fetchall()
    finally:
        c.close()
    assert rows[0] == (1, None)
    p = shapely.from_wkt(rows[1][1])  # référence vide : inchangé (à l'aller-retour près)
    assert GEOD.inv(p.x, p.y, *P0)[2] < 1e-6


def _densify(end, unit=None):
    params = {"maxSegmentLength": 100.0, **({"unit": unit} if unit else {})}
    c = duck()
    try:
        c.execute(
            f"CREATE TABLE src AS SELECT 1 AS id, "
            f"ST_GeomFromText('LINESTRING(10 60, {end[0]!r} {end[1]!r})') AS geometry"
        )
        OPERATIONS["transform.densify"].execute(
            c, input_view="src", view_name="out", params=params, input_srid=4326
        )
        return shapely.from_wkt(c.execute("SELECT ST_AsText(geometry) FROM out").fetchone()[0])
    finally:
        c.close()


def test_densify_max_segment_length_is_in_ground_meters():
    end = GEOD.fwd(10.0, 60.0, 45.0, 1000.0)[:2]
    coords = list(_densify(end).coords)
    assert len(coords) >= 11
    for (x0, y0), (x1, y1) in zip(coords, coords[1:], strict=False):
        assert GEOD.inv(x0, y0, x1, y1)[2] <= 100.0 * 1.001
    assert len(_densify(end, "native").coords) == 2  # 100 degrés : rien à ajouter
    assert OPERATIONS["transform.densify"].needs_runtime_context


def test_densify_meters_keeps_null_and_empty_geometries():
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        c.execute("INSERT INTO src VALUES (1, NULL)")
        c.execute("INSERT INTO src VALUES (2, ST_GeomFromText('LINESTRING EMPTY'))")
        OPERATIONS["transform.densify"].execute(
            c,
            input_view="src",
            view_name="out",
            params={"maxSegmentLength": 100.0},
            input_srid=4326,
        )
        rows = c.execute("SELECT id, ST_AsText(geometry) FROM out ORDER BY id").fetchall()
    finally:
        c.close()
    assert rows == [(1, None), (2, "LINESTRING EMPTY")]


@settings(derandomize=True, max_examples=40, deadline=None)
@given(
    lat=st.sampled_from([-85.0, -60.0, 0.0, 45.0, 85.0]),
    az=st.floats(0, 360),
    dist=st.floats(5, 200),
    tol=st.floats(5, 200),
)
def test_snap_agrees_with_geod(lat, az, dist, tol):
    assume(abs(dist - tol) / tol > 0.02)  # loin de la frontière numérique
    target = GEOD.fwd(10.0, lat, az, dist)[:2]
    out = shapely.from_wkt(_snap(tol, [point_wkt((10.0, lat))], target)[0][-1])
    snapped = GEOD.inv(out.x, out.y, *target)[2] < 1e-2
    assert snapped == (dist < tol)


# --- Task 12 : couverture, fusion, découpe -------------------------------------------
_TO_LL = Transformer.from_crs(
    "+proj=aeqd +lat_0=60 +lon_0=10 +datum=WGS84 +units=m", 4326, always_xy=True
)


def _rect_ll(x0: float, x1: float, y0: float = 0, y1: float | None = None, lat_shift=0.0) -> str:
    y1 = x1 - x0 if y1 is None else y1
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    ll = [_TO_LL.transform(x, y) for x, y in ring]
    return "POLYGON((" + ", ".join(f"{x!r} {y!r}" for x, y in ll) + "))"


def _square_ll(x0: float, size: float) -> str:
    return _rect_ll(x0, x0 + size, 0, size)


def _execute(op: str, params: dict, wkts: list[str], srid: int | None = 4326) -> list[str]:
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        for i, w in enumerate(wkts):
            c.execute("INSERT INTO src VALUES (?, ST_GeomFromText(?))", [i, w])
        OPERATIONS[op].execute(c, input_view="src", view_name="out", params=params, input_srid=srid)
        return [r[0] for r in c.execute("SELECT ST_AsText(geometry) FROM out").fetchall()]
    finally:
        c.close()


def test_amalgamate_distance_is_in_ground_meters():
    squares = [_square_ll(0, 500), _square_ll(600, 500)]  # 100 m d'écart au sol
    assert len(_execute("transform.amalgamateAreas", {"distance": 150.0}, squares)) == 1
    assert len(_execute("transform.amalgamateAreas", {"distance": 50.0}, squares)) == 2


def test_amalgamate_fill_holes_below_area_is_in_square_meters():
    outer = [(0, 0), (1000, 0), (1000, 1000), (0, 1000), (0, 0)]
    hole = [(400, 400), (400, 500), (500, 500), (500, 400), (400, 400)]  # 10 000 m²

    def poly(r):
        return "(" + ", ".join(f"{x!r} {y!r}" for x, y in (_TO_LL.transform(*p) for p in r)) + ")"

    donut = f"POLYGON({poly(outer)}, {poly(hole)})"
    filled = _execute("transform.amalgamateAreas", {"fillHolesBelowArea": 12000.0}, [donut])
    kept = _execute("transform.amalgamateAreas", {"fillHolesBelowArea": 8000.0}, [donut])
    assert not shapely.from_wkt(filled[0]).interiors.__len__()
    assert len(shapely.from_wkt(kept[0]).interiors) == 1


def test_clean_gap_area_is_in_square_meters_and_neighbours_stay_adjacent():
    # deux rectangles séparés par un interstice de 10 m x 100 m = 1000 m²
    a, b = _rect_ll(0, 100, 0, 100), _rect_ll(110, 210, 0, 100)
    out = _execute(
        "transform.cleanAreaGapsOverlaps", {"maxGapArea": 2000.0, "gapTolerance": 12.0}, [a, b]
    )
    assert len(out) == 2
    assert (
        shapely.from_wkt(out[0]).union(shapely.from_wkt(out[1])).buffer(1e-9).geom_type == "Polygon"
    )
    out = _execute(
        "transform.cleanAreaGapsOverlaps", {"maxGapArea": 500.0, "gapTolerance": 12.0}, [a, b]
    )
    assert (
        shapely.from_wkt(out[0]).union(shapely.from_wkt(out[1])).buffer(1e-9).geom_type
        == "MultiPolygon"
    )


def test_clean_keeps_adjacent_polygons_exactly_adjacent():
    a, b = _rect_ll(0, 100, 0, 100), _rect_ll(100, 200, 0, 100)
    out = [
        shapely.from_wkt(w)
        for w in _execute("transform.cleanAreaGapsOverlaps", {"maxGapArea": 10.0}, [a, b])
    ]
    assert out[0].intersection(out[1]).area == 0
    assert out[0].touches(out[1])


def _rect_deg(lon: float, lat: float, w: float, h: float) -> str:
    """Rectangle défini EN LAT/LON (arêtes alignées sur les degrés, coordonnées à 4 décimales
    comme un jeu réel) — pas dans le repère aeqd."""
    x0, y0, x1, y1 = (round(v, 4) for v in (lon, lat, lon + w, lat + h))
    return f"POLYGON(({x0} {y0}, {x1} {y0}, {x1} {y1}, {x0} {y1}, {x0} {y0}))"


def _latlon_pairs(n: int, seed: int = 5) -> list[tuple[list[str], float]]:
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        lat, lon = rnd.uniform(-60, 60), rnd.uniform(-170, 170)
        w1, h1, w2, h2 = (rnd.uniform(0.0003, 0.003) for _ in range(4))
        gap, dy, tol = rnd.uniform(2e-5, 4e-4), rnd.uniform(-1e-3, 1e-3), rnd.uniform(5, 40)
        out.append(
            ([_rect_deg(lon, lat, w1, h1), _rect_deg(lon + w1 + gap, lat + dy, w2, h2)], tol)
        )
    return out


def test_clean_with_gap_tolerance_on_latlon_rectangles_fills_the_gap():
    """Revue T12, I1 : rectangles lat/lon réels (21°S, 55,5°E, interstice 0,0002° ≈ 21 m) —
    TopologyException avant le snap-rounding du repère métrique."""
    a = "POLYGON((55.5 -21.1,55.5009 -21.1,55.5009 -21.0991,55.5 -21.0991,55.5 -21.1))"
    b = "POLYGON((55.5011 -21.1,55.502 -21.1,55.502 -21.0991,55.5011 -21.0991,55.5011 -21.1))"
    out = [
        shapely.from_wkt(w)
        for w in _execute(
            "transform.cleanAreaGapsOverlaps", {"maxGapArea": 2500.0, "gapTolerance": 30.0}, [a, b]
        )
    ]
    assert all(g.is_valid for g in out)
    assert shapely.union_all(out).buffer(1e-9).geom_type == "Polygon"  # interstice comblé
    assert out[0].intersection(out[1]).area < 1e-15


@pytest.mark.parametrize(
    ("op", "params"),
    [
        (
            "transform.cleanAreaGapsOverlaps",
            lambda tol: {"maxGapArea": 2500.0, "gapTolerance": tol},
        ),
        ("transform.amalgamateAreas", lambda tol: {"distance": tol, "fillHolesBelowArea": 2500.0}),
    ],
)
def test_topological_metric_ops_are_robust_on_latlon_rectangles(op, params):
    """30 paires de rectangles lat/lon (graine fixe) : ni exception GEOS ni géométrie invalide
    (sommets quasi confondus une fois ramenés en degrés) — 11/60 en échec avant correctif."""
    for wkts, tol in _latlon_pairs(30):
        out = _execute(op, params(tol), wkts)
        assert all(shapely.from_wkt(w).is_valid for w in out), (wkts, tol)


_DEPT = [_rect_deg(2.30, 48.80, 0.001, 0.001), _rect_deg(2.3012, 48.80, 0.001, 0.001)]


@pytest.mark.parametrize(
    "far",
    [
        [_rect_deg(55.5, -21.1, 0.001, 0.001)],  # La Réunion
        [_rect_deg(-52.3, 4.9, 0.001, 0.001), _rect_deg(-149.6, -17.5, 0.001, 0.001)],
    ],
    ids=["reunion", "guyane+polynesie"],
)
@pytest.mark.parametrize("op", ["transform.cleanAreaGapsOverlaps", "transform.amalgamateAreas"])
def test_topological_metric_ops_refuse_a_too_wide_extent(op, far):
    """Revue T12, I2 : repère aeqd unique faux au-delà de quelques centaines de km (aire
    +10 % à 5 000 km) — refus explicite plutôt qu'un seuil en m² dépendant des autres lignes."""
    params = {"maxGapArea": 2500.0} if op.endswith("Overlaps") else {"distance": 10.0}
    with pytest.raises(PipelineRuntimeError, match="1000 km de rayon.*unit='native'"):
        _execute(op, params, [*_DEPT, *far])
    assert _execute(op, {**params, "unit": "native"}, [*_DEPT, *far])


def test_topological_metric_ops_refuse_an_extent_across_the_antimeridian():
    fiji = [_rect_deg(179.9, -17.0, 0.001, 0.001), _rect_deg(-179.95, -17.0, 0.001, 0.001)]
    with pytest.raises(PipelineRuntimeError, match="antiméridien"):
        _execute("transform.amalgamateAreas", {"distance": 10.0}, fiji)


def test_topological_metric_ops_accept_a_regional_extent():
    corner = [_rect_deg(7.5, 48.6, 0.001, 0.001)]  # Strasbourg : ~380 km, rayon ~190 km
    # interstice de 0,0002° ≈ 14,7 m à 48,8°N : fusionné à 20 m, le coin éloigné reste seul
    assert len(_execute("transform.amalgamateAreas", {"distance": 20.0}, [*_DEPT, *corner])) == 2
    assert len(_execute("transform.cleanAreaGapsOverlaps", {"maxGapArea": 2500.0},
                        [*_DEPT, *corner])) == 3  # fmt: skip


def test_topological_metric_ops_accept_metropolitan_france():
    """Re-revue m-d : borne à 1 000 km (+0,41 % d'aire), la France métropolitaine Corse
    comprise (emprise -4,8..9,6 × 41,3..51,1, rayon ≈ 795 km) passe en mètres."""
    france = [_rect_deg(-4.8, 48.4, 0.001, 0.001), _rect_deg(9.6, 41.3, 0.001, 0.001),
              _rect_deg(2.4, 51.1, 0.001, 0.001)]  # fmt: skip
    assert len(_execute("transform.amalgamateAreas", {"distance": 20.0}, [*_DEPT, *france])) == 4


def test_chop_by_vertices_only_needs_no_srid_and_stays_native():
    """Revue T12, M1 : aucune distance en jeu — pas d'exigence de SRID, découpage natif."""
    line = "LINESTRING(0 0, 1 1, 2 2, 3 3, 4 4, 5 5)"
    out = _execute("transform.chop", {"maxVertices": 4}, [line], srid=None)
    assert out == _execute("transform.chop", {"maxVertices": 4, "unit": "native"}, [line])
    assert len(out) == 2


def test_chop_max_length_is_in_ground_meters():
    end = GEOD.fwd(10.0, 60.0, 30.0, 950.0)[:2]
    line = f"LINESTRING(10 60, {end[0]!r} {end[1]!r})"
    pieces = _execute("transform.chop", {"maxLength": 100.0}, [line])
    assert len(pieces) == 10
    for wkt in pieces:
        assert GEOD.geometry_length(shapely.from_wkt(wkt)) <= 100.0 * 1.005


@pytest.mark.parametrize(
    ("op", "params"),
    [
        ("transform.cleanAreaGapsOverlaps", {"maxGapArea": 10.0}),
        ("transform.amalgamateAreas", {"distance": 10.0}),
        ("transform.chop", {"maxLength": 10.0}),
        ("transform.demGenerator", {"cellSize": 10.0}),
    ],
)
def test_geom2_metric_ops_need_a_srid_and_runtime_context(op, params):
    assert OPERATIONS[op].needs_runtime_context
    geom = (
        "LINESTRING Z(10 60 1, 10.01 60.01 2, 10 60.01 3)"
        if op in ("transform.chop", "transform.demGenerator")
        else _square_ll(0, 100)
    )
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        _execute(op, params, [geom], srid=None)
    assert _execute(op, {**params, "unit": "native"}, [geom], srid=None)


@pytest.mark.parametrize("lat", [-85.0, 0.0, 70.0])
def test_amalgamate_distance_at_extreme_latitudes(lat):
    def sq(lon0):
        pts = [GEOD.fwd(lon0, lat, az, d)[:2] for az, d in ((90, 0), (90, 500))]
        x0, x1 = pts[0][0], pts[1][0]
        y1 = GEOD.fwd(lon0, lat, 0, 500)[1] if lat < 80 else lat - 0.004
        y0 = lat
        return (
            f"POLYGON(({x0!r} {y0!r}, {x1!r} {y0!r}, {x1!r} {y1!r}, {x0!r} {y1!r}, {x0!r} {y0!r}))"
        )

    gap_end = GEOD.fwd(10.0, lat, 90, 600)[0]
    squares = [sq(10.0), sq(gap_end)]
    assert len(_execute("transform.amalgamateAreas", {"distance": 150.0}, squares)) == 1
    assert len(_execute("transform.amalgamateAreas", {"distance": 50.0}, squares)) == 2


def test_metric_frame_returns_untouched_geometries_bit_for_bit():
    # chop : une ligne plus courte que maxLength n'est pas modifiée -> coordonnées identiques
    short = "LINESTRING(10.123456789012 60.123456789012, 10.1235 60.1236)"
    long_ = "LINESTRING(10 60, 10.05 60.05)"
    out = _execute("transform.chop", {"maxLength": 1000.0}, [short, long_])
    assert shapely.from_wkt(out[0]).equals_exact(shapely.from_wkt(short), 0)
    assert len(out) > 2
    # densify : une ligne déjà assez courte est rendue à l'identique
    got = _execute("transform.densify", {"maxSegmentLength": 1000.0}, [short])
    assert shapely.from_wkt(got[0]).equals_exact(shapely.from_wkt(short), 0)


def test_metric_frame_keeps_row_order_on_many_rows():
    wkts = [f"LINESTRING({10 + i * 1e-3!r} 60, {10 + i * 1e-3!r} 60.0001)" for i in range(3000)]
    out = _execute("transform.chop", {"maxLength": 1000.0}, wkts)
    assert [shapely.from_wkt(w).coords[0][0] for w in out] == [
        shapely.from_wkt(w).coords[0][0] for w in wkts
    ]


def test_snap_is_exact_when_snapped_and_untouched_when_not():
    ref = (2.3523, 48.8567)
    near = GEOD.fwd(*ref, 90.0, 20.0)[:2]  # à 20 m de la référence
    far = GEOD.fwd(*ref, 90.0, 500.0)[:2]
    rows = _snap(50.0, [point_wkt(near), point_wkt(far)], ref)
    assert rows[0][-1] == "POINT (2.3523 48.8567)"  # sommet accroché == référence, exactement
    c = duck()
    try:
        c.execute("CREATE TABLE a AS SELECT ST_GeomFromText(?) AS geometry", [point_wkt(far)])
        want = c.execute("SELECT ST_AsText(geometry) FROM a").fetchone()[0]
    finally:
        c.close()
    assert rows[1][-1] == want


def test_snap_meters_clips_reference_but_still_snaps_to_a_far_segment_vertex():
    # grande référence : seule la part proche compte, l'accrochage à un segment reste correct
    line = "LINESTRING(10 60.0001, 10.001 60.0001, 20 61)"
    p = GEOD.fwd(10.0005, 60.0001, 0.0, 10.0)[:2]
    rows = _run("transform.snapToLayer", {"tolerance": 50.0}, [point_wkt(p)], join=[("r", line)])
    out = shapely.from_wkt(rows[0][-1])
    assert abs(out.y - 60.0001) < 1e-9


# Champs de distance/surface exemptés, avec la raison (revue à chaque nouvelle op).
_Z_RMS = "écart RMS en Z (unité verticale), pas une distance au sol"
_GEOREF = "géoréférencement raster : unités du CRS cible par définition"
_TRANSLATE = "translation : un « mètre » n'a pas de sens constant en degrés"
EXEMPT = {
    ("transform.nearest", "maxDistance"): "toujours en mètres au sol, comme nearest_distance",
    ("reader.wcs", "width"): "pixels",
    ("reader.wcs", "height"): "pixels",
    ("reader.wms", "width"): "pixels",
    ("reader.wms", "height"): "pixels",
    ("transform.planarityFilter", "tolerance"): _Z_RMS,
    ("transform.rasterGeoreference", "cellWidth"): _GEOREF,
    ("transform.rasterGeoreference", "cellHeight"): _GEOREF,
    ("transform.translateGeometry", "dx"): _TRANSLATE,
    ("transform.translateGeometry", "dy"): _TRANSLATE,
}
_DIST = re.compile(r"(distance|tolerance|length|gridsize|area|radius|width|height|dx|dy)$", re.I)


def test_every_distance_parameter_has_an_explicit_unit():
    missing = [
        (op, field)
        for op, contract in sorted(OPERATIONS.items())
        if contract.params_schema is not None
        for field in contract.params_schema.model_fields
        if _DIST.search(field)
        and (op, field) not in EXEMPT
        and "unit" not in contract.params_schema.model_fields
    ]
    assert missing == []


def test_unit_defaults_to_meters_everywhere():
    for op, contract in OPERATIONS.items():
        schema = contract.params_schema
        if schema is not None and "unit" in schema.model_fields:
            assert schema.model_fields["unit"].default == "meters", op


def test_dem_generator_cell_size_is_in_ground_meters():
    """E05 : `cellSize` en mètres au sol ; le Z traverse l'aller-retour du repère métrique."""
    north = GEOD.fwd(10.0, 60.0, 0, 200)[:2]
    corners = [(10.0, 60.0), GEOD.fwd(10.0, 60.0, 90, 200)[:2], north]
    corners.append(GEOD.fwd(*north, 90, 200)[:2])
    wkt = "MULTIPOINT Z(" + ", ".join(f"({x!r} {y!r} 7)" for x, y in corners) + ")"
    out = [
        shapely.from_wkt(w) for w in _execute("transform.demGenerator", {"cellSize": 50.0}, [wkt])
    ]
    # grille 5x5 au sol : 9 nœuds intérieurs au moins (ceux du bord dépendent des arrondis)
    assert 9 <= len(out) <= 25
    assert all(g.has_z and g.z == pytest.approx(7.0) for g in out)
    a, b = sorted(out, key=lambda g: (round(g.y, 5), g.x))[:2]
    assert GEOD.inv(a.x, a.y, b.x, b.y)[2] == pytest.approx(50.0, rel=1e-3)
