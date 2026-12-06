# SPDX-License-Identifier: Apache-2.0
import duckdb
import pytest

from app.configs.schemas import PipelineEdge, PipelineNode
from app.pipelines import compiler
from app.pipelines.compiler import compile_transform_sql, predecessor_id, topological_order


def _node(id_, kind, op, **params) -> PipelineNode:
    return PipelineNode(id=id_, kind=kind, op=op, params=params)


def _edge(id_, from_, to) -> PipelineEdge:
    return PipelineEdge(id=id_, **{"from": from_}, to=to)


def test_topological_order_linear_chain():
    nodes = [
        _node("w1", "writer", "writer.collection", collectionId="out"),
        _node("r1", "reader", "reader.collection", collectionId="in"),
        _node("t1", "transform", "transform.filter", expr="1=1"),
    ]
    edges = [_edge("e1", "r1", "t1"), _edge("e2", "t1", "w1")]
    ordered_ids = [n.id for n in topological_order(nodes, edges)]
    assert ordered_ids == ["r1", "t1", "w1"]


def test_topological_order_raises_on_cycle():
    nodes = [
        _node("a", "transform", "transform.filter", expr="1=1"),
        _node("b", "transform", "transform.filter", expr="1=1"),
    ]
    edges = [_edge("e1", "a", "b"), _edge("e2", "b", "a")]
    with pytest.raises(ValueError, match="acyclic"):
        topological_order(nodes, edges)


def test_predecessor_id_returns_single_upstream():
    edges = [_edge("e1", "r1", "t1")]
    assert predecessor_id("t1", edges) == "r1"


def test_predecessor_id_returns_none_when_no_incoming_edge():
    assert predecessor_id("r1", []) is None


def test_predecessor_id_raises_on_multiple_incoming_edges():
    edges = [_edge("e1", "r1", "w1"), _edge("e2", "r2", "w1")]
    with pytest.raises(ValueError, match="one incoming edge"):
        predecessor_id("w1", edges)


@pytest.fixture()
def conn():
    c = duckdb.connect(":memory:")
    c.execute("CREATE TABLE base (id INTEGER, region VARCHAR, pop INTEGER)")
    c.execute("INSERT INTO base VALUES (1, 'Nord', 10), (2, 'Sud', 5), (3, 'Nord', 20)")
    return c


def test_compile_filter(conn):
    sql = compile_transform_sql("transform.filter", {"expr": "pop > 8"}, input_view="base")
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id FROM out ORDER BY id").fetchall()
    assert rows == [(1,), (3,)]


def test_compile_select_with_rename(conn):
    sql = compile_transform_sql(
        "transform.select",
        {"columns": {"region": "zone", "pop": None}},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert cols == ["zone", "pop"]


def test_compile_derive(conn):
    sql = compile_transform_sql(
        "transform.derive",
        {"column": "pop_double", "expr": "pop * 2"},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn.execute("SELECT pop_double FROM out WHERE id = 1").fetchone()
    assert row == (20,)


def test_compile_aggregate(conn):
    sql = compile_transform_sql(
        "transform.aggregate",
        {"groupBy": ["region"], "metrics": {"total_pop": "SUM(pop)"}},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = dict(conn.execute("SELECT region, total_pop FROM out").fetchall())
    assert rows == {"Nord": 30, "Sud": 5}


def test_compile_join(conn):
    conn.execute("CREATE TABLE other (id INTEGER, label VARCHAR)")
    conn.execute("INSERT INTO other VALUES (1, 'A'), (2, 'B')")
    sql = compile_transform_sql(
        "transform.join",
        {"withCollectionId": "x", "on": "id", "how": "inner"},
        input_view="base",
        join_view="other",
        input_columns=["id", "region", "pop"],
        join_columns=["id", "label"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id, label FROM out ORDER BY id").fetchall()
    assert rows == [(1, "A"), (2, "B")]


def test_compile_join_without_join_view_raises():
    with pytest.raises(AssertionError):
        compile_transform_sql(
            "transform.join",
            {"withCollectionId": "x", "on": "id"},
            input_view="base",
        )


def test_compile_unknown_transform_op_raises():
    with pytest.raises(ValueError, match="not a transform op"):
        compile_transform_sql("reader.collection", {"collectionId": "x"}, input_view="base")


def test_compile_bulk_remove_attributes(conn):
    sql = compile_transform_sql(
        "transform.bulkRemoveAttributes",
        {"pattern": "^pop$"},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert cols == ["id", "region"]


def test_compile_bulk_rename_attributes(conn):
    sql = compile_transform_sql(
        "transform.bulkRenameAttributes",
        {"pattern": "^(pop)$", "replacement": r"\1_count"},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert sorted(cols) == ["id", "pop_count", "region"]


def test_compile_bulk_rename_attributes_escapes_single_quotes(conn):
    sql = compile_transform_sql(
        "transform.bulkRenameAttributes",
        {"pattern": "^(pop)$", "replacement": "it's_\\1"},
        input_view="base",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert "it's_pop" in cols


@pytest.fixture()
def conn_spatial():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    c.execute("INSTALL h3 FROM community; LOAD h3;")
    c.execute("CREATE TABLE base (id INTEGER, geometry GEOMETRY)")
    c.execute("INSERT INTO base VALUES (1, ST_Point(3.0, 45.0)), (2, ST_Point(3.001, 45.0))")
    return c


def test_compile_buffer_native_unit(conn_spatial):
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": 1, "unit": "native"},
        input_view="base",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_GeometryType(geometry) FROM out WHERE id = 1").fetchone()
    assert row == ("POLYGON",)


def test_compile_buffer_meters_unit_uses_correct_axis_order(conn_spatial):
    # Régression : sans always_xy=true dans les deux ST_Transform internes,
    # DuckDB spatial applique l'ordre d'axe EPSG (lat,lng) et le buffer sort
    # décalé de plusieurs milliers de km — vérifié empiriquement (cf. plan
    # Global Constraints). Un point à ~333 m au nord doit être DANS un buffer
    # de 500 m ; un point à ~111 km doit être EN DEHORS.
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": 500, "unit": "meters"},
        input_view="base",
        input_srid=4326,
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    near, far = conn_spatial.execute(
        "SELECT ST_Contains(geometry, ST_Point(3.0, 45.003)), "
        "ST_Contains(geometry, ST_Point(3.0, 46.0)) FROM out WHERE id = 1"
    ).fetchone()
    assert near is True
    assert far is False


@pytest.mark.parametrize("lat", [46.0, 49.0, 60.0])
def test_compile_buffer_meters_is_metric_at_any_latitude(conn_spatial, lat):
    # AUD-005 : en EPSG:3857 le rayon réel valait d*cos(lat) (66 m pour 100 m à 49°N).
    conn_spatial.execute(
        f"CREATE TEMP TABLE pt AS SELECT 1 AS id, ST_Point(2.35, {lat}) AS geometry"
    )
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": 1000, "unit": "meters"},
        input_view="pt",
        input_srid=4326,
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out_buf AS {sql}")
    ymax, ymin, xmax = conn_spatial.execute(
        "SELECT ST_YMax(geometry), ST_YMin(geometry), ST_XMax(geometry) FROM out_buf"
    ).fetchone()
    import math

    north_m = (ymax - lat) * 111_195  # 1° de latitude ~ 111,195 km (sphère R=6 371 km)
    east_m = (xmax - 2.35) * 111_195 * math.cos(math.radians(lat))
    assert north_m == pytest.approx(1000, rel=0.01)
    assert east_m == pytest.approx(1000, rel=0.01)
    assert (lat - ymin) * 111_195 == pytest.approx(1000, rel=0.01)


def test_compile_buffer_meters_projected_source_and_extra_columns(conn_spatial):
    # Source projetée (Lambert-93) : 100 m doivent rester 100 m ; colonnes préservées,
    # colonne interne absente de la sortie.
    conn_spatial.execute(
        "CREATE TEMP TABLE pl AS SELECT 7 AS id, 'a' AS name, ST_Point(652000, 6862000) AS geometry"
    )
    sql = compile_transform_sql(
        "transform.buffer",
        {"distance": 100, "unit": "meters"},
        input_view="pl",
        input_srid=2154,
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out_pl AS {sql}")
    cols = [r[0] for r in conn_spatial.execute("DESCRIBE out_pl").fetchall()]
    assert sorted(cols) == ["geometry", "id", "name"]
    xmax, xmin = conn_spatial.execute(
        "SELECT ST_XMax(geometry), ST_XMin(geometry) FROM out_pl"
    ).fetchone()
    # Lambert-93 est quasi conforme : échelle locale ~1 à 1 % près en métropole.
    assert xmax - xmin == pytest.approx(200, rel=0.01)


def test_compile_reproject_uses_correct_axis_order(conn_spatial):
    sql = compile_transform_sql(
        "transform.reproject",
        {"targetCrs": "EPSG:3857"},
        input_view="base",
        input_srid=4326,
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    x, y = conn_spatial.execute(
        "SELECT ST_X(geometry), ST_Y(geometry) FROM out WHERE id = 1"
    ).fetchone()
    assert x == pytest.approx(333958.47, abs=1)
    assert y == pytest.approx(5621521.49, abs=1)


def test_compile_intersection_default_keeps_left_geometry(conn_spatial):
    conn_spatial.execute("CREATE TABLE other (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO other VALUES (10, ST_Buffer(ST_Point(3.0, 45.0), 1))")
    sql = compile_transform_sql(
        "transform.intersection",
        {"withCollectionId": "x"},
        input_view="base",
        join_view="other",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT id FROM out ORDER BY id").fetchall()
    assert rows == [(1,), (2,)]  # both points fall inside the 1-unit buffer


def test_compile_intersection_output_geometry_intersection(conn_spatial):
    conn_spatial.execute("CREATE TABLE other (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO other VALUES (10, ST_Buffer(ST_Point(3.0, 45.0), 1))")
    sql = compile_transform_sql(
        "transform.intersection",
        {"withCollectionId": "x", "outputGeometry": "intersection"},
        input_view="base",
        join_view="other",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    types = conn_spatial.execute("SELECT ST_GeometryType(geometry) FROM out").fetchall()
    assert all(t == ("POINT",) for t in types)  # point ∩ polygon == point


def test_compile_intersection_survives_an_invalid_bowtie_input(conn_spatial):
    """AUD-129 : une entrée invalide ne fait plus échouer l'intersection (TopologyException)."""
    conn_spatial.execute("CREATE TABLE bow (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO bow VALUES (1, ST_GeomFromText('POLYGON((0 0,2 2,2 0,0 2,0 0))'))"
    )
    conn_spatial.execute("CREATE TABLE sq (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO sq VALUES (10, ST_GeomFromText('POLYGON((0 0,3 0,3 3,0 3,0 0))'))"
    )
    sql = compile_transform_sql(
        "transform.intersection",
        {"withCollectionId": "x", "outputGeometry": "intersection"},
        input_view="bow",
        join_view="sq",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    (area,) = conn_spatial.execute("SELECT ST_Area(geometry) FROM out").fetchone()
    assert area == pytest.approx(2.0)  # deux triangles d'aire 1 (nœud papillon réparé)


@pytest.mark.parametrize("mode", ["skip", "error"])
def test_intersection_invalid_geometry_modes(conn_spatial, mode):
    """AUD-129 : `skip` écarte la ligne invalide, `error` fait échouer le run."""
    conn_spatial.execute("CREATE TABLE bow (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO bow VALUES (1, ST_GeomFromText('POLYGON((0 0,2 2,2 0,0 2,0 0))')),"
        " (2, ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 1,0 0))'))"
    )
    conn_spatial.execute("CREATE TABLE sq (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO sq VALUES (10, ST_GeomFromText('POLYGON((0 0,3 0,3 3,0 3,0 0))'))"
    )
    sql = compile_transform_sql(
        "transform.intersection",
        {"withCollectionId": "x", "outputGeometry": "intersection", "invalidGeometry": mode},
        input_view="bow",
        join_view="sq",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    if mode == "error":
        with pytest.raises(Exception, match="géométrie invalide"):
            conn_spatial.execute("SELECT count(*) FROM out").fetchall()
    else:
        assert conn_spatial.execute("SELECT id FROM out").fetchall() == [(2,)]


def test_compile_count_within_intersects_default(conn_spatial):
    conn_spatial.execute("CREATE TABLE other (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO other VALUES (10, ST_Buffer(ST_Point(3.0, 45.0), 1))")
    sql = compile_transform_sql(
        "transform.countWithin",
        {"withCollectionId": "x"},
        input_view="base",
        join_view="other",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = dict(conn_spatial.execute("SELECT id, count FROM out").fetchall())
    assert rows == {1: 1, 2: 1}


def test_compile_count_within_custom_column_and_contains_predicate(conn_spatial):
    conn_spatial.execute("CREATE TABLE other (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO other VALUES (10, ST_Buffer(ST_Point(3.0, 45.0), 0.0001))")
    sql = compile_transform_sql(
        "transform.countWithin",
        {"withCollectionId": "x", "countColumn": "n", "predicate": "contains"},
        input_view="base",
        join_view="other",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = dict(conn_spatial.execute("SELECT id, n FROM out").fetchall())
    assert rows[1] == 1  # id=1 is exactly the buffer's center, contained
    assert rows[2] == 0  # id=2 is ~111m away, outside a ~11m buffer


def test_compile_h3_aggregate_groups_nearby_points(conn_spatial):
    sql = compile_transform_sql(
        "transform.h3Aggregate",
        {"resolution": 9, "metrics": {"n": "COUNT(*)"}},
        input_view="base",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT h3Cell, n FROM out").fetchall()
    assert len(rows) == 1  # both points fall in the same res-9 cell
    assert rows[0][1] == 2


def test_compile_h3_aggregate_with_no_metrics_has_no_trailing_comma(conn_spatial):
    sql = compile_transform_sql(
        "transform.h3Aggregate",
        {"resolution": 9, "metrics": {}},
        input_view="base",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT h3Cell FROM out").fetchall()
    assert len(rows) == 1


def test_transform_output_srid_passthrough_for_unaffected_ops():
    assert compiler.transform_output_srid("transform.filter", {}, input_srid=4326) == 4326
    assert (
        compiler.transform_output_srid(
            "transform.buffer",
            {"distance": 1},
            input_srid=2154,
        )
        == 2154
    )


def test_transform_output_srid_reproject_parses_target():
    srid = compiler.transform_output_srid(
        "transform.reproject",
        {"targetCrs": "EPSG:2154"},
        input_srid=4326,
    )
    assert srid == 2154


def test_transform_output_srid_intersection_raises_on_mismatch():
    with pytest.raises(ValueError, match="transform.reproject"):
        compiler.transform_output_srid(
            "transform.intersection",
            {"withCollectionId": "x"},
            input_srid=4326,
            join_srid=3857,
        )


def test_transform_output_srid_intersection_passes_on_match():
    srid = compiler.transform_output_srid(
        "transform.intersection",
        {"withCollectionId": "x"},
        input_srid=4326,
        join_srid=4326,
    )
    assert srid == 4326


def test_transform_output_srid_count_within_raises_on_mismatch():
    with pytest.raises(ValueError, match="transform.reproject"):
        compiler.transform_output_srid(
            "transform.countWithin",
            {"withCollectionId": "x"},
            input_srid=4326,
            join_srid=2154,
        )


def test_transform_output_srid_h3_aggregate_requires_4326():
    with pytest.raises(ValueError, match="EPSG:4326"):
        compiler.transform_output_srid(
            "transform.h3Aggregate",
            {"resolution": 9, "metrics": {}},
            input_srid=3857,
        )
    assert (
        compiler.transform_output_srid(
            "transform.h3Aggregate",
            {"resolution": 9, "metrics": {}},
            input_srid=4326,
        )
        == 4326
    )


def test_secondary_predecessor_id_returns_none_without_secondary_edge():
    edges = [_edge("e1", "r1", "t1")]
    assert compiler.secondary_predecessor_id("t1", edges) is None


def test_secondary_predecessor_id_returns_the_secondary_source():
    edges = [
        _edge("e1", "r1", "t1"),
        PipelineEdge(id="e2", **{"from": "r2"}, to="t1", role="secondary"),
    ]
    assert compiler.secondary_predecessor_id("t1", edges) == "r2"


def test_secondary_predecessor_id_raises_on_multiple_secondary_edges():
    edges = [
        PipelineEdge(id="e1", **{"from": "r1"}, to="t1", role="secondary"),
        PipelineEdge(id="e2", **{"from": "r2"}, to="t1", role="secondary"),
    ]
    with pytest.raises(ValueError, match="secondary incoming edge"):
        compiler.secondary_predecessor_id("t1", edges)


def test_predecessor_id_ignores_secondary_edges():
    # Un nœud binaire avec 1 arête primaire + 1 arête secondaire n'est PAS "2
    # arêtes entrantes" pour predecessor_id — seule secondary_predecessor_id
    # voit la seconde. predecessor_id doit continuer à ne compter que la
    # primaire, exactement comme si l'arête secondaire n'existait pas.
    edges = [
        _edge("e1", "r1", "t1"),
        PipelineEdge(id="e2", **{"from": "r2"}, to="t1", role="secondary"),
    ]
    assert predecessor_id("t1", edges) == "r1"


def test_compile_merge(conn):
    conn.execute("CREATE TABLE other (id INTEGER, pop INTEGER)")
    conn.execute("INSERT INTO other VALUES (10, 99)")
    sql = compile_transform_sql("transform.merge", {}, input_view="base", join_view="other")
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id, region, pop FROM out ORDER BY id").fetchall()
    assert rows == [(1, "Nord", 10), (2, "Sud", 5), (3, "Nord", 20), (10, None, 99)]


def test_compile_detect_changes_marks_inserted_deleted_updated_unchanged(conn):
    conn.execute("CREATE TABLE before_t (id INTEGER, region VARCHAR)")
    conn.execute("INSERT INTO before_t VALUES (1, 'Nord'), (2, 'Sud'), (3, 'Est')")
    conn.execute("CREATE TABLE after_t (id INTEGER, region VARCHAR)")
    conn.execute("INSERT INTO after_t VALUES (1, 'Nord'), (2, 'Ouest'), (4, 'Sud')")
    sql = compile_transform_sql(
        "transform.detectChanges",
        {"keyColumns": ["id"], "statusColumn": "status"},
        input_view="before_t",
        join_view="after_t",
        input_columns=["id", "region"],
        join_columns=["id", "region"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    out_rows = conn.execute("SELECT * FROM out ORDER BY id NULLS LAST").fetchall()
    rows = dict((row[0], row[-1]) for row in out_rows)
    # id=1 inchangé, id=2 modifié (region différente), id=3 supprimé, id=4 ajouté
    assert rows[1] == "unchanged"
    assert rows[2] == "updated"
    assert rows[3] == "deleted"
    assert rows[4] == "inserted"


def test_compile_detect_changes_without_join_view_raises():
    with pytest.raises(AssertionError):
        compile_transform_sql(
            "transform.detectChanges",
            {"keyColumns": ["id"], "statusColumn": "status"},
            input_view="before_t",
        )


def test_compile_merge_children_packs_matching_rows_into_a_struct_list(conn):
    conn.execute("CREATE TABLE parents (id INTEGER, name VARCHAR)")
    conn.execute("INSERT INTO parents VALUES (1, 'A'), (2, 'B')")
    conn.execute("CREATE TABLE children (parentId INTEGER, label VARCHAR)")
    conn.execute("INSERT INTO children VALUES (1, 'c1'), (1, 'c2'), (2, 'c3')")
    sql = compile_transform_sql(
        "transform.mergeChildren",
        {"parentOn": "id", "childOn": "parentId", "childrenColumn": "children"},
        input_view="parents",
        join_view="children",
        input_columns=["id", "name"],
        join_columns=["parentId", "label"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn.execute("SELECT id, name, children FROM out WHERE id = 1").fetchone()
    assert row[0:2] == (1, "A")
    assert len(row[2]) == 2
    assert {c["label"] for c in row[2]} == {"c1", "c2"}


def test_compile_merge_children_preserves_multiple_parent_columns(conn):
    conn.execute("CREATE TABLE parents (id INTEGER, name VARCHAR, category VARCHAR)")
    conn.execute("INSERT INTO parents VALUES (1, 'A', 'x'), (2, 'B', 'y')")
    conn.execute("CREATE TABLE children (parentId INTEGER, label VARCHAR, qty INTEGER)")
    conn.execute("INSERT INTO children VALUES (1, 'c1', 10), (1, 'c2', 20), (2, 'c3', 30)")
    sql = compile_transform_sql(
        "transform.mergeChildren",
        {"parentOn": "id", "childOn": "parentId", "childrenColumn": "children"},
        input_view="parents",
        join_view="children",
        input_columns=["id", "name", "category"],
        join_columns=["parentId", "label", "qty"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = {
        r[0]: r for r in conn.execute("SELECT id, name, category, children FROM out").fetchall()
    }
    assert rows[1][0:3] == (1, "A", "x")
    assert len(rows[1][3]) == 2
    assert rows[2][0:3] == (2, "B", "y")
    assert len(rows[2][3]) == 1


def test_compile_merge_children_yields_empty_list_for_unmatched_parents(conn):
    conn.execute("CREATE TABLE parents (id INTEGER, name VARCHAR)")
    conn.execute("INSERT INTO parents VALUES (1, 'A'), (2, 'B'), (3, 'C')")
    conn.execute("CREATE TABLE children (parentId INTEGER, label VARCHAR)")
    conn.execute("INSERT INTO children VALUES (1, 'c1')")
    sql = compile_transform_sql(
        "transform.mergeChildren",
        {"parentOn": "id", "childOn": "parentId", "childrenColumn": "children"},
        input_view="parents",
        join_view="children",
        input_columns=["id", "name"],
        join_columns=["parentId", "label"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn.execute("SELECT children FROM out WHERE id = 3").fetchone()
    assert row[0] == []


def test_compile_merge_children_without_join_view_raises():
    with pytest.raises(AssertionError):
        compile_transform_sql(
            "transform.mergeChildren",
            {"parentOn": "id", "childOn": "parentId", "childrenColumn": "children"},
            input_view="parents",
        )


def test_compile_map_schema_fills_missing_target_columns_with_null(conn):
    sql = compile_transform_sql(
        "transform.mapSchema",
        {"targetColumns": ["id", "region", "elevation"]},
        input_view="base",
        input_columns=["id", "region", "pop"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert cols == ["id", "region", "elevation"]
    row = conn.execute("SELECT elevation FROM out LIMIT 1").fetchone()
    assert row == (None,)


def test_compile_map_schema_drops_source_columns_not_in_target_list(conn):
    sql = compile_transform_sql(
        "transform.mapSchema",
        {"targetColumns": ["id"]},
        input_view="base",
        input_columns=["id", "region", "pop"],
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    cols = [d[0] for d in conn.execute("SELECT * FROM out LIMIT 0").description]
    assert cols == ["id"]


def test_compile_merge_without_join_view_raises():
    with pytest.raises(AssertionError):
        compile_transform_sql("transform.merge", {}, input_view="base")


def test_transform_output_srid_merge_raises_on_mismatch():
    with pytest.raises(ValueError, match="transform.reproject"):
        compiler.transform_output_srid(
            "transform.merge",
            {},
            input_srid=4326,
            join_srid=3857,
        )


def test_transform_output_srid_merge_passes_on_match():
    srid = compiler.transform_output_srid(
        "transform.merge",
        {},
        input_srid=4326,
        join_srid=4326,
    )
    assert srid == 4326


def test_transform_output_srid_snap_to_layer_raises_on_mismatch():
    with pytest.raises(ValueError, match="transform.reproject"):
        compiler.transform_output_srid(
            "transform.snapToLayer",
            {"tolerance": 0.01},
            input_srid=4326,
            join_srid=3857,
        )


def test_transform_output_srid_snap_to_layer_passes_on_match():
    srid = compiler.transform_output_srid(
        "transform.snapToLayer",
        {"tolerance": 0.01},
        input_srid=4326,
        join_srid=4326,
    )
    assert srid == 4326


def test_compile_swap_coordinates(conn_spatial):
    sql = compile_transform_sql("transform.swapCoordinates", {}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    x, y = conn_spatial.execute(
        "SELECT ST_X(geometry), ST_Y(geometry) FROM out WHERE id = 1"
    ).fetchone()
    assert (x, y) == (45.0, 3.0)


def test_compile_translate_geometry(conn_spatial):
    sql = compile_transform_sql(
        "transform.translateGeometry", {"dx": 1.0, "dy": 2.0}, input_view="base"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    x, y = conn_spatial.execute(
        "SELECT ST_X(geometry), ST_Y(geometry) FROM out WHERE id = 1"
    ).fetchone()
    assert (x, y) == pytest.approx((4.0, 47.0))


def test_compile_translate_geometry_rejects_3d_geometry(conn_spatial):
    # Régression : ST_Translate corrompt silencieusement les géométries 3D
    # dans cette version de DuckDB spatial (§0 du plan) — ce nœud doit
    # échouer bruyamment plutôt que produire des coordonnées fausses.
    conn_spatial.execute("CREATE TABLE base3d (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO base3d VALUES (1, ST_GeomFromText('POINT Z (1 2 3)'))")
    sql = compile_transform_sql(
        "transform.translateGeometry", {"dx": 1.0, "dy": 2.0}, input_view="base3d"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out3d AS {sql}")
    with pytest.raises(duckdb.InvalidInputException, match="3D geometry not supported"):
        conn_spatial.execute("SELECT * FROM out3d").fetchall()


def test_compile_scale_geometry(conn_spatial):
    sql = compile_transform_sql(
        "transform.scaleGeometry", {"xs": 2.0, "ys": 3.0}, input_view="base"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    x, y = conn_spatial.execute(
        "SELECT ST_X(geometry), ST_Y(geometry) FROM out WHERE id = 1"
    ).fetchone()
    assert (x, y) == pytest.approx((6.0, 135.0))


def test_compile_scale_geometry_keeps_z_untouched(conn_spatial):
    # Contrôle négatif du garde 3D : Scale, contrairement à Translate/Rotate,
    # est vérifié correct sur une géométrie avec Z (§0) — pas de garde ici.
    conn_spatial.execute("CREATE TABLE base3d (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO base3d VALUES (1, ST_GeomFromText('POINT Z (2 3 4)'))")
    sql = compile_transform_sql(
        "transform.scaleGeometry", {"xs": 2.0, "ys": 2.0}, input_view="base3d"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out3d AS {sql}")
    x, y, z = conn_spatial.execute(
        "SELECT ST_X(geometry), ST_Y(geometry), ST_Z(geometry) FROM out3d"
    ).fetchone()
    assert (x, y, z) == pytest.approx((4.0, 6.0, 4.0))


def test_compile_rotate_geometry_around_own_centroid(conn_spatial):
    # Un carré loin de l'origine tourné de 90° autour de SON PROPRE centre
    # (pas de l'origine (0,0) — ST_Rotate seul tourne autour de l'origine,
    # ce nœud recentre avant/après, design §4.1).
    conn_spatial.execute("CREATE TABLE square (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO square VALUES "
        "(1, ST_GeomFromText('POLYGON((10 10, 12 10, 12 12, 10 12, 10 10))'))"
    )
    import math

    sql = compile_transform_sql(
        "transform.rotateGeometry", {"radians": math.pi / 2}, input_view="square"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    wkt = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out").fetchone()[0]
    assert wkt == "POLYGON ((12 10, 12 12, 10 12, 10 10, 12 10))"


def test_compile_rotate_geometry_rejects_3d_geometry(conn_spatial):
    # rotateGeometry compose ST_Translate en interne (recentrage) — même
    # garde 3D que translateGeometry, même cause (§0).
    conn_spatial.execute("CREATE TABLE base3d (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO base3d VALUES (1, ST_GeomFromText('POINT Z (1 2 3)'))")
    sql = compile_transform_sql("transform.rotateGeometry", {"radians": 1.0}, input_view="base3d")
    conn_spatial.execute(f"CREATE TEMP VIEW out3d AS {sql}")
    with pytest.raises(duckdb.InvalidInputException, match="3D geometry not supported"):
        conn_spatial.execute("SELECT * FROM out3d").fetchall()


def test_compile_create_geometry_replaces_geometry_with_literal_wkt(conn_spatial):
    sql = compile_transform_sql(
        "transform.createGeometry", {"wkt": "POINT(2.35 48.85)"}, input_view="base"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out ORDER BY id").fetchall()
    assert rows == [("POINT (2.35 48.85)",), ("POINT (2.35 48.85)",)]


def test_compile_create_geometry_escapes_single_quotes(conn_spatial):
    # wkt vient d'un champ texte libre côté config — jamais interpolé sans
    # échappement dans le SQL généré (une géométrie littérale ne devrait
    # jamais contenir de guillemet simple, mais le compilateur ne doit pas
    # produire de SQL invalide/injectable si un jour c'est le cas).
    sql = compile_transform_sql(
        "transform.createGeometry", {"wkt": "POINT(1 2)'; DROP TABLE base; --"}, input_view="base"
    )
    assert "''" in sql


def test_compile_create_geometry_works_without_a_geometry_column(conn_spatial):
    conn_spatial.execute("CREATE TABLE attrs_no_geom (id INTEGER, name VARCHAR)")
    conn_spatial.execute("INSERT INTO attrs_no_geom VALUES (1, 'a')")
    sql = compile_transform_sql(
        "transform.createGeometry", {"wkt": "POINT(2.35 48.85)"}, input_view="attrs_no_geom"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out_no_geom AS {sql}")
    wkt = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out_no_geom").fetchone()[0]
    assert wkt == "POINT (2.35 48.85)"


def test_compile_round_coordinates(conn_spatial):
    sql = compile_transform_sql(
        "transform.roundCoordinates", {"gridSize": 0.01, "unit": "native"}, input_view="base"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out ORDER BY id").fetchall()
    assert rows == [("POINT (3 45)",), ("POINT (3 45)",)]


def test_compile_concat_coordinates_builds_a_point_from_attribute_columns(conn_spatial):
    conn_spatial.execute("CREATE TABLE xy (id INTEGER, lon DOUBLE, lat DOUBLE, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO xy VALUES (1, 3.0, 45.0, NULL)")
    sql = compile_transform_sql(
        "transform.concatCoordinates", {"xColumn": "lon", "yColumn": "lat"}, input_view="xy"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    wkt = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out").fetchone()[0]
    assert wkt == "POINT (3 45)"


def test_compile_concat_coordinates_works_without_a_geometry_column(conn_spatial):
    conn_spatial.execute("CREATE TABLE xy_no_geom (id INTEGER, lon DOUBLE, lat DOUBLE)")
    conn_spatial.execute("INSERT INTO xy_no_geom VALUES (1, 3.0, 45.0)")
    sql = compile_transform_sql(
        "transform.concatCoordinates", {"xColumn": "lon", "yColumn": "lat"}, input_view="xy_no_geom"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out_no_geom AS {sql}")
    wkt = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out_no_geom").fetchone()[0]
    assert wkt == "POINT (3 45)"


def test_compile_extract_coordinates_default_column_names(conn_spatial):
    sql = compile_transform_sql("transform.extractCoordinates", {}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT x, y FROM out WHERE id = 1").fetchone()
    assert row == (3.0, 45.0)


def test_compile_extract_coordinates_custom_column_names(conn_spatial):
    sql = compile_transform_sql(
        "transform.extractCoordinates",
        {"xColumn": "longitude", "yColumn": "latitude"},
        input_view="base",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT longitude, latitude FROM out WHERE id = 1").fetchone()
    assert row == (3.0, 45.0)


def test_compile_extract_elevation_is_null_for_2d_geometry(conn_spatial):
    sql = compile_transform_sql("transform.extractElevation", {}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT elevation FROM out WHERE id = 1").fetchone()
    assert row == (None,)


def test_compile_extract_elevation_reads_z_for_3d_geometry(conn_spatial):
    conn_spatial.execute("CREATE TABLE base3d (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO base3d VALUES (1, ST_GeomFromText('POINT Z (1 2 3)'))")
    sql = compile_transform_sql("transform.extractElevation", {"column": "z"}, input_view="base3d")
    conn_spatial.execute(f"CREATE TEMP VIEW out3d AS {sql}")
    row = conn_spatial.execute("SELECT z FROM out3d").fetchone()
    assert row == (3.0,)


def test_compile_extract_dimension_is_2_for_2d_geometry(conn_spatial):
    sql = compile_transform_sql("transform.extractDimension", {}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT dimension FROM out WHERE id = 1").fetchone()
    assert row == (2,)


def test_compile_extract_dimension_is_3_for_3d_geometry(conn_spatial):
    conn_spatial.execute("CREATE TABLE base3d (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO base3d VALUES (1, ST_GeomFromText('POINT Z (1 2 3)'))")
    sql = compile_transform_sql("transform.extractDimension", {}, input_view="base3d")
    conn_spatial.execute(f"CREATE TEMP VIEW out3d AS {sql}")
    row = conn_spatial.execute("SELECT dimension FROM out3d").fetchone()
    assert row == (3,)


def test_compile_count_vertices(conn_spatial):
    conn_spatial.execute("CREATE TABLE line (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO line VALUES (1, ST_GeomFromText('LINESTRING(0 0, 1 1, 2 2)'))"
    )
    sql = compile_transform_sql("transform.countVertices", {"column": "n"}, input_view="line")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT n FROM out").fetchone()
    assert row == (3,)


def test_compile_extract_srid_returns_the_pipeline_srid(conn_spatial):
    sql = compile_transform_sql("transform.extractSrid", {}, input_view="base", input_srid=4326)
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT srid FROM out WHERE id = 1").fetchone()
    assert row == (4326,)


def test_compile_set_srid_does_not_change_the_geometry(conn_spatial):
    sql = compile_transform_sql("transform.setSrid", {"targetSrid": 2154}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out WHERE id = 1").fetchone()
    assert row == ("POINT (3 45)",)


def test_set_srid_overrides_the_output_srid():
    from app.pipelines.compiler import transform_output_srid

    srid = transform_output_srid("transform.setSrid", {"targetSrid": 2154}, input_srid=4326)
    assert srid == 2154


def test_compile_reproject_attribute_uses_correct_axis_order(conn_spatial):
    conn_spatial.execute(
        "CREATE TABLE attr_xy (id INTEGER, lon DOUBLE, lat DOUBLE, geometry GEOMETRY)"
    )
    conn_spatial.execute("INSERT INTO attr_xy VALUES (1, 3.0, 45.0, ST_Point(0, 0))")
    sql = compile_transform_sql(
        "transform.reprojectAttribute",
        {"xColumn": "lon", "yColumn": "lat", "sourceCrs": "EPSG:4326", "targetCrs": "EPSG:3857"},
        input_view="attr_xy",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    lon, lat = conn_spatial.execute("SELECT lon, lat FROM out WHERE id = 1").fetchone()
    assert lon == pytest.approx(333958.47, abs=1)
    assert lat == pytest.approx(5621521.49, abs=1)


def test_compile_format_coordinates_decimal_degrees(conn_spatial):
    conn_spatial.execute("CREATE TABLE lat_table (id INTEGER, lat DOUBLE)")
    conn_spatial.execute("INSERT INTO lat_table VALUES (1, 48.858093)")
    sql = compile_transform_sql(
        "transform.formatCoordinates",
        {
            "sourceColumn": "lat",
            "targetColumn": "latText",
            "format": "decimalDegrees",
            "precision": 2,
        },
        input_view="lat_table",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT latText FROM out").fetchone()
    assert row == (48.86,)


def test_compile_format_coordinates_dms(conn_spatial):
    conn_spatial.execute("CREATE TABLE lat_table (id INTEGER, lat DOUBLE)")
    conn_spatial.execute("INSERT INTO lat_table VALUES (1, 48.858093), (2, -48.858093)")
    sql = compile_transform_sql(
        "transform.formatCoordinates",
        {"sourceColumn": "lat", "targetColumn": "latText", "format": "dms", "precision": 2},
        input_view="lat_table",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute("SELECT latText FROM out ORDER BY id").fetchall()
    assert rows == [("48°51'29.13\"",), ("-48°51'29.13\"",)]


def test_compile_format_coordinates_dms_carries_seconds_rounding_into_minutes(conn_spatial):
    conn_spatial.execute("CREATE TABLE lat_table2 (id INTEGER, lat DOUBLE)")
    conn_spatial.execute("INSERT INTO lat_table2 VALUES (1, 48.99999999)")
    sql = compile_transform_sql(
        "transform.formatCoordinates",
        {"sourceColumn": "lat", "targetColumn": "latText", "format": "dms", "precision": 2},
        input_view="lat_table2",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out2 AS {sql}")
    row = conn_spatial.execute("SELECT latText FROM out2").fetchone()
    assert row == ("49°0'0.00\"",)


def test_compile_scan_schema(conn):
    sql = compile_transform_sql("transform.scanSchema", {}, input_view="base")
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT column_name, column_type FROM out ORDER BY column_name").fetchall()
    assert rows == [
        ("id", "INTEGER"),
        ("pop", "INTEGER"),
        ("region", "VARCHAR"),
    ]


def test_compile_explode_list_multiplies_rows(conn):
    conn.execute("CREATE TABLE with_list (id INTEGER, tags VARCHAR[])")
    conn.execute("INSERT INTO with_list VALUES (1, ['a', 'b', 'c']), (2, ['x'])")
    sql = compile_transform_sql("transform.explodeList", {"column": "tags"}, input_view="with_list")
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id, tags FROM out ORDER BY id, tags").fetchall()
    assert rows == [(1, "a"), (1, "b"), (1, "c"), (2, "x")]


def test_compile_explode_geometry_dumps_multipoint(conn_spatial):
    conn_spatial.execute("CREATE TABLE multi (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO multi VALUES (1, ST_GeomFromText('MULTIPOINT (0 0, 1 1, 2 2)'))"
    )
    sql = compile_transform_sql("transform.explodeGeometry", {}, input_view="multi")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn_spatial.execute(
        "SELECT id, ST_AsText(geometry) FROM out ORDER BY ST_AsText(geometry)"
    ).fetchall()
    assert rows == [
        (1, "POINT (0 0)"),
        (1, "POINT (1 1)"),
        (1, "POINT (2 2)"),
    ]


def test_compile_explode_geometry_on_single_part_geometry_is_a_noop_on_row_count(conn_spatial):
    sql = compile_transform_sql("transform.explodeGeometry", {}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    count = conn_spatial.execute("SELECT count(*) FROM out").fetchone()[0]
    assert count == 2  # falsification : un point simple ne se dédouble pas


def test_compile_expose_attributes_expands_struct_fields(conn):
    conn.execute("CREATE TABLE nested (id INTEGER, payload STRUCT(a INTEGER, b VARCHAR))")
    conn.execute("INSERT INTO nested VALUES (1, {'a': 10, 'b': 'x'})")
    sql = compile_transform_sql(
        "transform.exposeAttributes", {"column": "payload"}, input_view="nested"
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn.execute("SELECT id, a, b FROM out").fetchone()
    assert row == (1, 10, "x")


def test_compile_validate_attributes_checks_non_null_columns(conn):
    conn.execute("CREATE TABLE nullable (id INTEGER, region VARCHAR)")
    conn.execute("INSERT INTO nullable VALUES (1, 'Nord'), (2, NULL)")
    sql = compile_transform_sql(
        "transform.validateAttributes",
        {"nonNullColumns": ["region"], "nonNullResultColumn": "isValid"},
        input_view="nullable",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id, isValid FROM out ORDER BY id").fetchall()
    assert rows == [(1, True), (2, False)]


def test_compile_validate_attributes_checks_uniqueness(conn):
    conn.execute("CREATE TABLE dupes (id INTEGER, region VARCHAR)")
    conn.execute("INSERT INTO dupes VALUES (1, 'Nord'), (2, 'Nord'), (3, 'Sud')")
    sql = compile_transform_sql(
        "transform.validateAttributes",
        {"uniqueColumns": ["region"], "uniqueResultColumn": "isUnique"},
        input_view="dupes",
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT id, isUnique FROM out ORDER BY id").fetchall()
    assert rows == [(1, False), (2, False), (3, True)]


def test_compile_validate_attributes_requires_at_least_one_check():
    with pytest.raises(Exception, match="at least one"):
        compile_transform_sql("transform.validateAttributes", {}, input_view="base")


def test_compile_sort_by_single_column_ascending(conn):
    sql = compile_transform_sql(
        "transform.sort", {"by": [{"column": "pop", "direction": "asc"}]}, input_view="base"
    )
    conn.execute(f"CREATE TEMP VIEW out AS {sql}")
    rows = conn.execute("SELECT pop FROM out").fetchall()
    assert rows == [(5,), (10,), (20,)]


def test_compile_sort_by_spatial_hilbert(conn_spatial):
    sql = compile_transform_sql("transform.sort", {"bySpatialHilbert": True}, input_view="base")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    count = conn_spatial.execute("SELECT count(*) FROM out").fetchone()[0]
    assert count == 2  # falsification de forme : la requête s'exécute et ne perd aucune ligne


def test_compile_sort_requires_at_least_one_sort_key():
    with pytest.raises(Exception, match="at least one"):
        compile_transform_sql("transform.sort", {}, input_view="base")


def test_compile_centroid(conn_spatial):
    conn_spatial.execute("CREATE TABLE poly (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO poly VALUES (1, ST_GeomFromText('POLYGON ((0 0, 4 0, 4 4, 0 4, 0 0))'))"
    )
    sql = compile_transform_sql("transform.centroid", {}, input_view="poly")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out").fetchone()
    assert row == ("POINT (2 2)",)


def test_compile_convex_hull(conn_spatial):
    conn_spatial.execute("CREATE TABLE pts (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO pts VALUES (1, ST_GeomFromText('MULTIPOINT (0 0, 4 0, 4 4, 0 4, 2 2)'))"
    )
    sql = compile_transform_sql("transform.convexHull", {}, input_view="pts")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_NPoints(geometry) FROM out").fetchone()
    assert row == (5,)  # 4 coins du carré + retour au premier point (anneau fermé)


def test_compile_simplify_reduces_vertex_count(conn_spatial):
    conn_spatial.execute("CREATE TABLE line (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO line VALUES (1, ST_GeomFromText('LINESTRING (0 0, 1 0.01, 2 0, 3 0.01, 4 0)'))"
    )
    sql = compile_transform_sql(
        "transform.simplify", {"tolerance": 0.1, "unit": "native"}, input_view="line"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_NPoints(geometry) FROM out").fetchone()
    assert row[0] < 5


def test_compile_simplify_preserve_topology_true_by_default(conn_spatial):
    sql = compile_transform_sql(
        "transform.simplify", {"tolerance": 0.1, "unit": "native"}, input_view="base"
    )
    assert "ST_SimplifyPreserveTopology" in sql


def test_compile_bounding_geometry_envelope(conn_spatial):
    conn_spatial.execute("CREATE TABLE pts (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO pts VALUES (1, ST_GeomFromText('MULTIPOINT (0 0, 4 0, 4 4, 0 4)'))"
    )
    sql = compile_transform_sql(
        "transform.boundingGeometry", {"mode": "envelope"}, input_view="pts"
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_Area(geometry) FROM out").fetchone()
    assert row == (16.0,)


def test_compile_bounding_geometry_oriented_rectangle(conn_spatial):
    sql = compile_transform_sql(
        "transform.boundingGeometry", {"mode": "orientedRectangle"}, input_view="base"
    )
    assert "ST_MinimumRotatedRectangle" in sql


def test_compile_snap_to_layer(conn_spatial):
    conn_spatial.execute("CREATE TABLE ref (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute("INSERT INTO ref VALUES (1, ST_GeomFromText('POINT (3.0005 45.0005)'))")
    sql = compile_transform_sql(
        "transform.snapToLayer",
        {"tolerance": 0.01, "unit": "native"},
        input_view="base",
        join_view="ref",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    row = conn_spatial.execute("SELECT ST_AsText(geometry) FROM out WHERE id = 1").fetchone()
    assert row == ("POINT (3.0005 45.0005)",)


def test_compile_snap_to_layer_preserves_input_cardinality(conn_spatial):
    # AUD-006 : N lignes d'entrée x M références doit rendre N lignes, pas N*M.
    conn_spatial.execute("CREATE TABLE ref2 (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO ref2 VALUES "
        "(1, ST_GeomFromText('POINT (3.0005 45.0005)')), "
        "(2, ST_GeomFromText('POINT (9 9)'))"
    )
    sql = compile_transform_sql(
        "transform.snapToLayer",
        {"tolerance": 0.01, "unit": "native"},
        input_view="base",
        join_view="ref2",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    assert conn_spatial.execute("SELECT count(*) FROM out").fetchone() == (2,)
    assert conn_spatial.execute("SELECT id FROM out ORDER BY id").fetchall() == [(1,), (2,)]


def test_compile_snap_to_layer_empty_reference_keeps_geometry(conn_spatial):
    conn_spatial.execute("CREATE TABLE ref_empty (id INTEGER, geometry GEOMETRY)")
    sql = compile_transform_sql(
        "transform.snapToLayer",
        {"tolerance": 0.01, "unit": "native"},
        input_view="base",
        join_view="ref_empty",
    )
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    assert conn_spatial.execute("SELECT count(*) FROM out").fetchone() == (2,)
    assert conn_spatial.execute("SELECT count(*) FROM out WHERE geometry IS NULL").fetchone() == (
        0,
    )


@pytest.mark.parametrize("bad", [0, -1, float("inf"), float("nan")])
def test_snap_to_layer_tolerance_must_be_positive_and_finite(bad):
    from pydantic import ValidationError

    from app.pipelines.ops.schemas import TransformSnapToLayerParams

    with pytest.raises(ValidationError):
        TransformSnapToLayerParams(tolerance=bad)


@pytest.mark.parametrize("bad", [-1, float("inf"), float("nan")])
def test_simplify_tolerance_must_be_non_negative_and_finite(bad):
    from pydantic import ValidationError

    from app.pipelines.ops.schemas import TransformSimplifyParams

    with pytest.raises(ValidationError):
        TransformSimplifyParams(tolerance=bad)


def test_compile_snap_to_layer_without_join_view_raises():
    with pytest.raises(AssertionError):
        compile_transform_sql(
            "transform.snapToLayer",
            {"tolerance": 0.01},
            input_view="base",
        )


def test_compile_resolve_overlaps_splits_into_disjoint_and_shared_parts(conn_spatial):
    conn_spatial.execute("CREATE TABLE overlapping (id INTEGER, geometry GEOMETRY)")
    conn_spatial.execute(
        "INSERT INTO overlapping VALUES "
        "(1, ST_GeomFromText('POLYGON ((0 0, 2 0, 2 2, 0 2, 0 0))')), "
        "(2, ST_GeomFromText('POLYGON ((1 1, 3 1, 3 3, 1 3, 1 1))'))"
    )
    sql = compile_transform_sql("transform.resolveOverlaps", {}, input_view="overlapping")
    conn_spatial.execute(f"CREATE TEMP VIEW out AS {sql}")
    count = conn_spatial.execute("SELECT count(*) FROM out").fetchone()[0]
    assert count == 3  # 2 parties disjointes + 1 partie commune


def test_detect_changes_null_and_composite_keys(conn):
    conn.execute("CREATE TABLE b2 (k1 INTEGER, k2 VARCHAR, v INTEGER)")
    conn.execute("INSERT INTO b2 VALUES (1, 'a', 1), (1, 'b', 1), (NULL, 'z', 9), (2, NULL, 5)")
    conn.execute("CREATE TABLE a2 (k1 INTEGER, k2 VARCHAR, v INTEGER)")
    conn.execute("INSERT INTO a2 VALUES (1, 'a', 1), (1, 'b', 2), (3, 'c', 7)")
    sql = compile_transform_sql(
        "transform.detectChanges",
        {"keyColumns": ["k1", "k2"], "statusColumn": "st"},
        input_view="b2",
        join_view="a2",
        input_columns=["k1", "k2", "v"],
        join_columns=["k1", "k2", "v"],
    )
    conn.execute(f"CREATE TEMP VIEW out2 AS {sql}")
    got = {
        (r[0], r[1], r[2]): r[3] for r in conn.execute("SELECT k1, k2, v, st FROM out2").fetchall()
    }
    assert got == {
        (1, "a", 1): "unchanged",
        (1, "b", 2): "updated",  # clé composite : (1,'b') != (1,'a')
        (None, "z", 9): "invalid",  # AUD-080 : clé NULL jamais rapprochée → invalid
        (2, None, 5): "invalid",  # NULL sur la 2e clé d'un jeu composite
        (3, "c", 7): "inserted",
    }
