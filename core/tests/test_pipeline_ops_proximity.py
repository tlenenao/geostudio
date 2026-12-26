# SPDX-License-Identifier: Apache-2.0
"""transform.nearest (plus proche voisin entre deux jeux) et transform.cluster (DBSCAN)."""

import math

import duckdb
import numpy as np
import pytest
import shapely
from pydantic import ValidationError
from pyproj import Geod, Transformer

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops import proximity
from app.pipelines.ops.contracts import OPERATIONS, ops_catalog
from tests.factories import point_wkt
from tests.test_pipeline_units import EDGE_CASES, _plan, duck

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)
GEOD = Geod(ellps="WGS84")
P0 = (2.0, 48.0)


# ------------------------------------------------------------------------------------ nearest


def _nearest(src, ref, srid=4326, **params):
    """[(id, near_nom, distance, rang)] ; `src`/`ref` : WKT (ou None)."""
    c = duck()
    try:
        c.execute("CREATE TABLE src (id INTEGER, geometry GEOMETRY)")
        c.executemany(
            "INSERT INTO src VALUES (?, ST_GeomFromText(?::VARCHAR))",
            [[i, w] for i, w in enumerate(src)],
        )
        c.execute("CREATE TABLE ref (nom VARCHAR, geometry GEOMETRY)")
        if ref:
            c.executemany(
                "INSERT INTO ref VALUES (?, ST_GeomFromText(?::VARCHAR))", [list(r) for r in ref]
            )
        sql = compile_transform_sql(
            "transform.nearest",
            params,
            input_view="src",
            join_view="ref",
            input_srid=srid,
            input_columns=["id", "geometry"],
            join_columns=["nom", "geometry"],
        )
        cur = c.execute(f"SELECT * FROM ({sql}) ORDER BY id, nearest_rank")
        assert [d[0] for d in cur.description] == [
            "id",
            "geometry",
            "near_nom",
            "nearest_distance",
            "nearest_rank",
        ]
        return [(r[0], r[2], r[3], r[4]) for r in cur.fetchall()]
    finally:
        c.close()


def test_nearest_refuses_a_dense_case_before_measuring_any_distance(monkeypatch):
    monkeypatch.setattr(proximity, "MAX_NEAREST_PAIRS", 6)
    pts = [point_wkt((P0[0] + i / 1000, P0[1])) for i in range(3)]
    assert len(_nearest(pts, [(str(i), w) for i, w in enumerate(pts[:2])])) == 3  # 6 paires
    ref = [(str(i), w) for i, w in enumerate(pts)]
    with pytest.raises(duckdb.Error, match="plus de 6 paires à comparer"):
        _nearest(pts, ref)
    # la distance maximale réduit les paires : le conseil du message suffit
    assert [r[1] for r in _nearest(pts, ref, maxDistance=10)] == ["0", "1", "2"]
    assert ops_catalog()["transform.nearest"]["limits"] == {"maxPairs": 6}
    with pytest.raises(ValidationError):
        proximity.TransformNearestParams(maxDistance=1_000_001)


def test_nearest_ranks_neighbours_by_ground_distance_and_keeps_lonely_rows():
    # À 48°, 900 m vers l'est font plus de degrés que 1 000 m vers le nord.
    east, north = GEOD.fwd(*P0, 90, 900)[:2], GEOD.fwd(*P0, 0, 1000)[:2]
    far, lonely = GEOD.fwd(*P0, 0, 5000)[:2], GEOD.fwd(*P0, 180, 60_000)[:2]
    ref = [("nord", point_wkt(north)), ("loin", point_wkt(far)), ("est", point_wkt(east))]
    out = _nearest(
        [point_wkt(P0), point_wkt(lonely), None, "POINT EMPTY"], ref, count=2, maxDistance=2000
    )
    assert [(r[0], r[1], r[3]) for r in out] == [
        (0, "est", 1),
        (0, "nord", 2),
        (1, None, None),
        (2, None, None),
        (3, None, None),
    ]
    assert math.isclose(out[0][2], 900, rel_tol=1e-4) and math.isclose(
        out[1][2], 1000, rel_tol=1e-4
    )
    assert [r[1] for r in _nearest([point_wkt(P0)], ref)] == ["est"]  # défaut : un voisin
    assert [r[1] for r in _nearest([point_wkt(P0)], ref, maxDistance=899)] == [None]
    assert _nearest([point_wkt(P0)], []) == [(0, None, None, None)]


def test_nearest_distance_is_in_meters_from_a_projected_crs():
    to = Transformer.from_crs(4326, 2154, always_xy=True)
    other = GEOD.fwd(*P0, 37, 1234)[:2]
    out = _nearest(
        [point_wkt(to.transform(*P0))], [("a", point_wkt(to.transform(*other)))], srid=2154
    )
    assert out[0][1] == "a" and math.isclose(out[0][2], 1234, rel_tol=1e-4)


def test_nearest_measures_to_the_edge_of_a_polygon():
    poly = shapely.box(P0[0] + 0.01, 47.9, P0[0] + 0.02, 48.1)
    d = _nearest([point_wkt(P0)], [("p", poly.wkt)])[0][2]
    assert math.isclose(d, GEOD.inv(*P0, P0[0] + 0.01, 48.0)[2], rel_tol=1e-3)


@pytest.mark.parametrize(("p0", "az", "dist", "radius"), EDGE_CASES)
def test_nearest_at_poles_and_antimeridian(p0, az, dist, radius):
    other = GEOD.fwd(*p0, az, dist)[:2]
    out = _nearest([point_wkt(p0)], [("o", point_wkt(other))], maxDistance=radius)
    assert out[0][1] == "o" and math.isclose(out[0][2], dist, rel_tol=1e-4)


def test_nearest_ties_follow_the_stable_order_of_the_second_input():
    p = point_wkt(GEOD.fwd(*P0, 0, 100)[:2])
    for ref in ([("b", p), ("a", p)], [("a", p), ("b", p)]):
        assert [r[1] for r in _nearest([point_wkt(P0)], ref)] == ["a"]


def test_nearest_stays_an_indexed_spatial_join():
    plan = _plan("transform.nearest", {"count": 3, "maxDistance": 1000})
    assert "SPATIAL_JOIN" in plan
    assert "NL_JOIN" not in plan and "NESTED_LOOP_JOIN" not in plan


def test_nearest_refuses_column_clashes_and_unknown_srid():
    kw = {"input_view": "src", "join_view": "ref", "input_srid": 4326}
    for left, right, params in (
        (["near_nom", "geometry"], ["nom", "geometry"], {}),
        (["nearest_rank", "geometry"], ["nom", "geometry"], {}),
        (["id", "geometry"], ["distance", "geometry"], {"prefix": "nearest_"}),
    ):
        with pytest.raises(PipelineRuntimeError, match="déjà présente"):
            compile_transform_sql(
                "transform.nearest", params, input_columns=left, join_columns=right, **kw
            )
    with pytest.raises(PipelineRuntimeError, match="SRID"):
        compile_transform_sql(
            "transform.nearest",
            {},
            input_columns=["geometry"],
            join_columns=["geometry"],
            **{**kw, "input_srid": None},
        )


# ------------------------------------------------------------------------------------ cluster


def labels(xs, distance, min_points):
    return proximity.dbscan(shapely.points(np.array(xs, float)), distance, min_points)


def test_cluster_finds_two_groups_and_noise():
    xs = [(0, 0), (0, 1), (1, 0), (10, 10), (10, 11), (11, 10), (50, 50)]
    assert labels(xs, distance=1.5, min_points=3) == [1, 1, 1, 2, 2, 2, None]


def test_border_point_joins_the_lowest_cluster():
    # (3, 0) est à 1 exactement d'un cœur de chaque groupe, sans être un cœur (3 voisins < 4).
    left = [(2, 0), (1.5, 0), (1.5, 0.5), (1.5, -0.5)]
    right = [(4, 0), (4.5, 0), (4.5, 0.5), (4.5, -0.5)]
    assert labels([*left, (3, 0), *right], 1, 4) == [1] * 5 + [2] * 4
    assert labels([*right, (3, 0), *left], 1, 4) == [1] * 5 + [2] * 4


def test_dbscan_matches_the_definition_across_chunks():
    """Oracle O(n²) : cœurs = composantes connexes ; plus de points qu'un lot de requête."""
    pts = np.random.default_rng(3).uniform(0, 30, (350, 2))
    got = labels(pts, 1.2, 4)
    near = np.hypot(*(pts[:, None] - pts[None]).transpose(2, 0, 1)) <= 1.2
    core = near.sum(axis=1) >= 4
    comp = [None] * len(pts)
    n = 0
    for i in np.flatnonzero(core):
        if comp[i] is None:
            n += 1
            todo = [i]
            while todo:
                k = todo.pop()
                if comp[k] is None:
                    comp[k] = n
                    todo += [j for j in np.flatnonzero(near[k] & core) if comp[j] is None]
    want = [
        comp[i] if core[i] else min((comp[j] for j in np.flatnonzero(near[i] & core)), default=None)
        for i in range(len(pts))
    ]
    assert n > 3 and None in want and got == want


def test_dbscan_of_nothing():
    assert proximity.dbscan(shapely.points(np.empty((0, 2))), 1, 2) == []


def _cluster(rows, srid=4326, order="", **params):
    c = duck()
    try:
        c.execute("CREATE TABLE t (id INTEGER, geometry GEOMETRY)")
        c.executemany(
            "INSERT INTO t VALUES (?, ST_GeomFromText(?::VARCHAR))", [list(r) for r in rows]
        )
        c.execute(f"CREATE VIEW src AS SELECT * FROM t {order}")
        OPERATIONS["transform.cluster"].execute(
            c, input_view="src", view_name="out", params=params, input_srid=srid
        )
        cur = c.execute("SELECT * EXCLUDE (geometry), ST_AsText(geometry) FROM out ORDER BY id")
        assert [(d[0], str(d[1])) for d in cur.description][:2] == [
            ("id", "INTEGER"),
            ("cluster_id", "BIGINT"),
        ]
        return cur.fetchall()
    finally:
        c.close()


def test_cluster_op_in_ground_meters_keeps_every_row_and_geometry():
    near = [GEOD.fwd(*P0, az, 40)[:2] for az in (0, 120, 240)]
    rows = [
        (7, point_wkt(GEOD.fwd(*P0, 90, 5000)[:2])),
        (1, point_wkt(P0)),
        *[(i + 2, point_wkt(p)) for i, p in enumerate(near)],
        (5, None),
        (6, "POINT EMPTY"),
    ]
    out = _cluster(rows, distance=50, minPoints=4)
    assert [(r[0], r[1]) for r in out] == [
        (1, 1),
        (2, 1),
        (3, 1),
        (4, 1),
        (5, None),
        (6, None),
        (7, None),
    ]
    assert out[0][2] == "POINT (2 48)" and out[4][2] is None  # géométrie d'origine
    # numéros indépendants de l'ordre de lecture ; 50 degrés englobent tout en natif
    assert _cluster(rows, order="ORDER BY random()", distance=50, minPoints=4) == out
    native = _cluster(rows, distance=50, minPoints=4, unit="native")
    assert [r[1] for r in native] == [1, 1, 1, 1, None, None, 1]


def test_cluster_limits_are_readable_errors(monkeypatch):
    rows = [(i, f"POINT(2 {48 + i * 1e-5})") for i in range(20)]
    monkeypatch.setattr(proximity, "MAX_CLUSTER_POINTS", 19)
    with pytest.raises(PipelineRuntimeError, match="plus de 19 points"):
        _cluster(rows, distance=5)
    monkeypatch.setattr(proximity, "MAX_CLUSTER_POINTS", 20)
    monkeypatch.setattr(proximity, "MAX_CLUSTER_PAIRS", 100)
    with pytest.raises(PipelineRuntimeError, match="réduire"):
        _cluster(rows, distance=5000)
    # emprise où le repère métrique unique fausserait les distances : refus, pas d'à-peu-près
    with pytest.raises(PipelineRuntimeError, match="emprise"):
        _cluster([(1, "POINT(2 48)"), (2, "POINT(55 -21)")], distance=50)


def test_params_bounds_and_catalog():
    cluster = OPERATIONS["transform.cluster"].params_schema
    nearest = OPERATIONS["transform.nearest"].params_schema
    for model, bad in (
        (cluster, {}),
        (cluster, {"distance": 0}),
        (cluster, {"distance": float("inf")}),
        (cluster, {"distance": 1, "minPoints": 1}),
        (nearest, {"count": 11}),
        (nearest, {"maxDistance": 0}),
        (nearest, {"maxDistance": float("inf")}),
        (nearest, {"prefix": 'a"'}),
    ):
        with pytest.raises(ValidationError):
            model.model_validate(bad)
    catalog = ops_catalog()
    assert catalog["transform.nearest"]["acceptsSecondaryInput"] is True
    assert catalog["transform.cluster"]["limits"] == {
        "maxPoints": proximity.MAX_CLUSTER_POINTS,
        "maxPairs": proximity.MAX_CLUSTER_PAIRS,
    }


def test_cluster_from_a_projected_crs():
    rows = [(i, f"POINT({650000 + i} 6860000)") for i in range(5)]
    assert [r[1] for r in _cluster(rows, srid=2154, distance=2, minPoints=3)] == [1] * 5
