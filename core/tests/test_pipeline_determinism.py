# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : une même entrée produit la même sortie, run après run, quel que soit
l'ordre physique des lignes (insertion mélangée) et le parallélisme (threads=4).
Le hash porte sur la sortie TRIÉE : seul un rattachement ou une sélection dépendant
de l'ordre physique peut le faire varier."""

import hashlib
import json
import random
import re
from pathlib import Path

import duckdb
import pytest

from app.pipelines.compiler import compile_transform_sql
from app.pipelines.ops import routing
from app.pipelines.ordering import stable_key

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)

N = 120


def _conn(seed: int) -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial; SET threads=4")
    rows = [(i, f"c{i % 7}", 2.0 + (i % 11) * 0.01, 48.0 + (i // 11) * 0.01) for i in range(N)]
    random.Random(seed).shuffle(rows)
    c.execute("CREATE TABLE src (id INTEGER, cat VARCHAR, geometry GEOMETRY)")
    c.executemany(
        "INSERT INTO src VALUES (?, ?, ST_Point(?, ?))", [(a, b, x, y) for a, b, x, y in rows]
    )
    polys = [(k, f"z{k}", 2.0 + k * 0.01, 48.0) for k in range(8)]
    random.Random(seed + 1).shuffle(polys)
    # Doublons de `zid` (k % 4) : mergeChildren rattache plusieurs enfants par parent.
    c.execute("CREATE TABLE ref (zid INTEGER, name VARCHAR, geometry GEOMETRY)")
    # 8 bandes verticales larges qui se chevauchent : chaque point touche plusieurs bandes.
    c.executemany(
        "INSERT INTO ref VALUES (?, ?, ST_MakeEnvelope(?, 47.9, ? + 0.05, 48.2))",
        [(k % 4, n, x, x) for k, n, x, _ in polys],
    )
    return c


CASES = [
    ("transform.sampler", {"mode": "everyNth", "value": 3}, False),
    ("transform.neighborFinder", {"count": 2, "unit": "native"}, False),
    ("transform.matcher", {"keyColumns": ["cat"]}, False),
    ("transform.spatialJoin", {"predicate": "intersects", "match": "first"}, True),
    ("transform.countWithin", {"predicate": "intersects"}, True),
    ("transform.spatialRelator", {"predicate": "intersects"}, True),
    ("transform.spatialJoin", {"predicate": "intersects", "match": "all"}, True),
    ("transform.sampler", {"mode": "first", "value": 10}, False),
    ("transform.sampler", {"mode": "random", "value": 10, "seed": 7}, False),
    ("transform.mergeChildren", {"parentOn": "id", "childOn": "zid", "childrenColumn": "k"}, True),
    ("transform.resolveOverlaps", {}, True),
    ("transform.nearest", {"count": 2, "maxDistance": 3000}, True),
]


def _digest(op: str, params: dict, binary: bool, seed: int, keyed: bool) -> str:
    c = _conn(seed)
    # resolveOverlaps : l'entrée est la couche de bandes qui se chevauchent.
    inp = "ref" if op == "transform.resolveOverlaps" else "src"
    try:
        sql = compile_transform_sql(
            op,
            params,
            input_view=inp,
            join_view="ref" if binary else None,
            input_srid=4326,
            input_columns=["id", "cat", "geometry"],
            join_columns=["zid", "name", "geometry"] if binary else None,
            input_order=stable_key(c, inp) if keyed else None,
            join_order=stable_key(c, "ref") if keyed and binary else None,
        )
        rows = c.execute(
            f"SELECT * EXCLUDE (geometry), ST_AsText(geometry) AS wkt FROM ({sql})"
        ).fetchall()
    finally:
        c.close()
    return hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()


@pytest.mark.parametrize("keyed", [True, False], ids=["pk", "row"])
@pytest.mark.parametrize(
    ("op", "params", "binary"), CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)]
)
def test_three_runs_with_shuffled_input_give_the_same_hash(op, params, binary, keyed):
    assert len({_digest(op, params, binary, seed, keyed) for seed in (1, 2, 3)}) == 1


def test_stable_key_is_the_first_column_only_when_unique_and_non_null():
    c = duckdb.connect(":memory:")
    c.execute("CREATE TABLE u AS SELECT i AS id, i % 3 AS k FROM range(10) r(i)")
    assert stable_key(c, "u") == '"id"'
    c.execute("CREATE TABLE d AS SELECT i % 3 AS k, i AS id FROM range(10) r(i)")
    assert stable_key(c, "d") is None  # première colonne dupliquée
    c.execute(
        "CREATE TABLE n AS SELECT CASE WHEN i = 0 THEN NULL ELSE i END AS id FROM range(9) r(i)"
    )
    assert stable_key(c, "n") is None  # NULL
    c.execute("CREATE TABLE f AS SELECT i::DOUBLE AS v FROM range(9) r(i)")
    assert stable_key(c, "f") is None  # type non exact
    c.execute("CREATE TABLE l AS SELECT [i] AS a FROM range(9) r(i)")
    assert stable_key(c, "l") is None  # liste : refusée même unique (m1)


def test_service_results_are_attached_to_their_own_row():
    """Deux lectures d'une vue à ordre instable (ORDER BY random()) : le résultat calculé
    pour la ligne `rn` doit revenir sur CETTE ligne (rattachement par rang stable)."""
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial; SET threads=4")
    c.execute(
        "CREATE TABLE t AS SELECT i AS id, ST_Point(i * 0.001, 45.0) AS geometry "
        "FROM range(200) r(i)"
    )
    c.execute("CREATE VIEW v AS SELECT * FROM t ORDER BY random()")
    origins = routing._origins(c, "v", [], False, 4326)
    results = [
        {
            "rn": rn,
            "geom": json.dumps({"type": "Point", "coordinates": [x, y]}),
            "routing_status": "ok",
        }
        for rn, x, y in origins
    ]
    routing._materialize(
        c, input_view="v", view_name="out", results=results, extra_cols=[], inner_join=False
    )
    wrong = c.execute(
        "SELECT count(*) FROM out JOIN t USING (id) "
        "WHERE abs(ST_X(out.geometry) - ST_X(t.geometry)) > 1e-12"
    ).fetchone()[0]
    assert wrong == 0


# Fenêtres insensibles à l'ordre : sans ORDER BY, leur résultat ne dépend pas de la lecture.
_ORDER_FREE = {"count", "sum", "min", "max", "avg", "bool_and", "bool_or", "any_value"}


def _window_function(text: str, end: int) -> str:
    """Nom de la fonction fenêtrée qui précède `text[end]` (le mot OVER) : identifiant devant
    la parenthèse ouvrante de ses arguments ; une clause `FILTER (...)` est sautée."""
    j, depth = len(text[:end].rstrip()) - 1, 0
    while j >= 0:
        depth += {")": 1, "(": -1}.get(text[j], 0)
        if depth == 0 and text[j] == "(":
            break
        j -= 1
    fn = re.search(r"(\w+)\s*$", text[:j])
    if fn and fn.group(1).lower() == "filter":
        return _window_function(text, fn.start())
    return fn.group(1).lower() if fn else ""


def _unordered_windows(text: str) -> list[int]:
    """Positions des `OVER (...)` SQL sans ORDER BY dont le résultat dépend de l'ordre :
    fonction sensible à l'ordre (row_number, lag, first_value, ...) ou cadre ROWS/RANGE/GROUPS
    (même pour sum/count). Texte complet du fichier, casse ignorée, parenthèses équilibrées
    (donc multi-lignes et fragments d'f-string coupés). `.over(` (SQLAlchemy) ignoré."""
    found = []
    for m in re.finditer(r"\bover[\s\"'f]*\(", text, re.I):
        if text[: m.start()].rstrip().endswith("."):
            continue
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        window = text[m.end() : i]
        if re.search(r"order\s+by", window, re.I):
            continue
        framed = re.search(r"\b(rows|range|groups)\b", window, re.I)
        if framed or _window_function(text, m.start()) not in _ORDER_FREE:
            found.append(m.start())
    return found


@pytest.mark.parametrize(
    ("snippet", "flagged"),
    [
        ("row_number() OVER ()", True),
        ("row_number() over ()", True),
        ("row_number() OVER (\n)", True),
        ('f"row_number() OVER " f"()"', True),
        ("lag(x) OVER (PARTITION BY k)", True),
        ("row_number() OVER (PARTITION BY lower(k))", True),
        ("row_number() OVER (PARTITION BY k ORDER BY s)", False),
        ('f"row_number() OVER (PARTITION BY {k} "\n    f"ORDER BY {o})"', False),
        ("count(*) OVER (PARTITION BY k)", False),
        ("sum(x) over ()", False),
        ("func.row_number().over(partition_by=a, order_by=b)", False),
        ("sum(x) OVER (PARTITION BY k ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)", True),
        ("count(*) over (range between unbounded preceding and current row)", True),
        ("count(*) FILTER (WHERE x > 0) OVER (PARTITION BY k)", False),
        ("row_number() FILTER (WHERE x > 0) OVER (PARTITION BY k)", True),
        ("sum(x) OVER (PARTITION BY range_col)", False),
    ],
)
def test_unordered_window_lint(snippet, flagged):
    assert bool(_unordered_windows(snippet)) is flagged


def test_no_unordered_row_number_left_in_core_app():
    app_dir = Path(__file__).resolve().parent.parent / "app"
    offenders = [
        f"{p.relative_to(app_dir)}@{pos}"
        for p in app_dir.rglob("*.py")
        for pos in _unordered_windows(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


# ------------------------------------------------- C1 (re-revue T7/T8) : ordre déclaré hérité

_RUN = {"tenant_id": "t", "user": None, "endpoint_url": "http://localhost:9000",
        "access_key": "x", "secret_key": "y"}  # fmt: skip
_FILTER = {"id": "f", "kind": "transform", "op": "transform.filter", "params": {"expr": "pop >= 0"}}
_DERIVE = {"id": "d", "kind": "transform", "op": "transform.derive",
           "params": {"column": "pop2", "expr": "pop * 2"}}  # fmt: skip


def _shuffled_reader(conn, *, view_name, **_):
    # id unique en tête (clé stable) ; pop = permutation de 0..100 ; k = 7 classes ex-aequo.
    conn.execute(
        f"CREATE TEMP TABLE {view_name} AS SELECT id, (id * 37) % 101 AS pop, id % 7 AS k, "
        "ST_Point(id, 0) AS geometry FROM range(101) r(id) ORDER BY random()"
    )
    return 4326


def _chain(*middle, sort_by=("pop", "desc"), tail=()):
    from app.configs.schemas import PipelinePayload

    nodes = [
        {"id": "r", "kind": "reader", "op": "reader.connector.rest",
         "params": {"baseUrl": "https://x.test"}},
        {"id": "s", "kind": "transform", "op": "transform.sort",
         "params": {"by": [{"column": sort_by[0], "direction": sort_by[1]}]}},
        *middle, *tail,
    ]  # fmt: skip
    pairs = enumerate(zip(nodes, nodes[1:], strict=False))
    edges = [{"id": f"e{i}", "from": a["id"], "to": b["id"]} for i, (a, b) in pairs]
    return PipelinePayload.model_validate({"nodes": nodes, "edges": edges})


def _recording_writer(seen):
    from app.pipelines import runtime

    def rec(session, conn, *, node, view_by_node, **_):
        seen[:] = conn.execute(f'SELECT id, pop FROM "{view_by_node[node.id]}"').fetchall()
        return runtime.NodeStat(node.id, node.op, len(seen))

    return rec


_SAMPLER = {"id": "p", "kind": "transform", "op": "transform.sampler",
            "params": {"mode": "first", "value": 3}}  # fmt: skip
_WRITER = {"id": "w", "kind": "writer", "op": "writer.topojson", "params": {"path": "/x.json"}}


@pytest.mark.parametrize("middle", [(), (_FILTER,), (_FILTER, _DERIVE)], ids=["0", "f", "fd"])
def test_sort_then_first_returns_the_top_n_in_run_and_preview(monkeypatch, tmp_path, middle):
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    seen: list = []
    monkeypatch.setitem(WRITERS, "writer.topojson", _recording_writer(seen))
    runtime.run_pipeline(None, payload=_chain(*middle, tail=(_SAMPLER, _WRITER)),
                         base_uri=str(tmp_path), **_RUN)  # fmt: skip
    assert [pop for _, pop in seen] == [100, 99, 98]
    rows = runtime.preview_pipeline(session=None, payload=_chain(*middle, tail=(_SAMPLER, _WRITER)),
                                    up_to="p", base_uri=str(tmp_path), **_RUN)  # fmt: skip
    assert sorted(r["pop"] for r in rows) == [98, 99, 100]


def test_writer_receives_the_sort_order_with_stable_tie_break(monkeypatch, tmp_path):
    """sort k ASC (ex-aequo) → writer : ordre (k, id), identique run après run."""
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    seen: list = []
    monkeypatch.setitem(WRITERS, "writer.topojson", _recording_writer(seen))
    runtime.run_pipeline(None, payload=_chain(_FILTER, sort_by=("k", "asc"), tail=(_WRITER,)),
                         base_uri=str(tmp_path), **_RUN)  # fmt: skip
    assert [i for i, _ in seen] == sorted(range(101), key=lambda i: (i % 7, i))


def test_non_preserving_op_resets_the_inherited_order(monkeypatch, tmp_path):
    """sort pop DESC → select (ne transmet pas) → first 3 : clé stable (3 plus petits id)."""
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    seen: list = []
    monkeypatch.setitem(WRITERS, "writer.topojson", _recording_writer(seen))
    sel = {"id": "x", "kind": "transform", "op": "transform.select",
           "params": {"columns": {"id": None, "pop": None, "geometry": None}}}  # fmt: skip
    runtime.run_pipeline(None, payload=_chain(sel, tail=(_SAMPLER, _WRITER)),
                         base_uri=str(tmp_path), **_RUN)  # fmt: skip
    assert [i for i, _ in seen] == [0, 1, 2]


def test_orders_compute_no_stable_key_when_nothing_reads_it(monkeypatch, tmp_path):
    """I1 : spatialJoin `all` / aperçu : aucun count(DISTINCT)."""
    from app.pipelines import ordering, runtime
    from app.pipelines.registries import READERS

    calls: list = []
    monkeypatch.setattr(runtime, "stable_key", lambda *a: calls.append(a) or None)
    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    runtime.preview_pipeline(session=None, payload=_chain(_FILTER, tail=(_SAMPLER, _WRITER)),
                             up_to="p", base_uri=str(tmp_path), **_RUN)  # fmt: skip
    assert calls == []  # aperçu : ligne entière (même ordre que la clé), pas de vérification
    assert ordering.stable_key is not runtime.stable_key


def test_lazy_orders_are_resolved_only_when_the_compilation_reads_them():
    """I1 : spatialJoin `all` ne lit aucun ordre ; countWithin ne lit pas celui de la jointure."""

    def boom():
        raise AssertionError("ordre résolu inutilement")

    common = {"input_view": "a", "join_view": "b", "input_srid": 4326,
              "input_columns": ["id", "geometry"], "join_columns": ["z", "geometry"]}  # fmt: skip
    compile_transform_sql("transform.spatialJoin", {"predicate": "intersects", "match": "all"},
                          input_order=boom, join_order=boom, **common)  # fmt: skip
    compile_transform_sql("transform.countWithin", {"predicate": "intersects"},
                          input_order=lambda: None, join_order=boom, **common)  # fmt: skip


def test_every_writer_but_the_lake_reads_a_sorted_view():
    """I2 / I-B : tout writer hors writer.dataset (lac, relu sans ordre) déclare needs_order —
    le runtime lui donne une vue triée (ordre hérité, sinon clé stable). writer.collection :
    doublon retenu en upsert ; writer.export : octets du fichier."""
    from app.pipelines.ops.contracts import OPERATIONS

    unordered = {op for op, c in OPERATIONS.items() if c.kind == "writer" and not c.needs_order}
    assert unordered == {"writer.dataset"}
    assert OPERATIONS["transform.vectorOnRaster"].needs_order


# ------------------------------------- I-A (revue T7/T8 fix2) : Hilbert à travers la géométrie


def _scatter_reader(conn, *, view_name, **_):
    conn.execute(
        f"CREATE TEMP TABLE {view_name} AS SELECT id, id % 5 AS pop, "
        "ST_Point((id * 37) % 101 * 0.1 + 2, (id * 53) % 97 * 0.1 + 45) AS geometry "
        "FROM range(400) r(id) ORDER BY random()"
    )
    return 4326


_HILBERT = {"id": "s", "kind": "transform", "op": "transform.sort",
            "params": {"bySpatialHilbert": True}}  # fmt: skip
_REPROJECT = {"id": "g", "kind": "transform", "op": "transform.reproject",
              "params": {"targetCrs": "EPSG:3857"}}  # fmt: skip
_BUFFER = {"id": "g", "kind": "transform", "op": "transform.buffer",
           "params": {"distance": 50_000, "unit": "meters"}}  # fmt: skip
_SORT_POP = {"id": "s2", "kind": "transform", "op": "transform.sort",
             "params": {"by": [{"column": "pop", "direction": "asc"}]}}  # fmt: skip


def _hilbert_chain(*middle, tail=(_WRITER,)):
    from app.configs.schemas import PipelinePayload

    nodes = [{"id": "r", "kind": "reader", "op": "reader.connector.rest",
              "params": {"baseUrl": "https://x.test"}}, _HILBERT, *middle, *tail]  # fmt: skip
    pairs = enumerate(zip(nodes, nodes[1:], strict=False))
    edges = [{"id": f"e{i}", "from": a["id"], "to": b["id"]} for i, (a, b) in pairs]
    return PipelinePayload.model_validate({"nodes": nodes, "edges": edges})


def _run_ids(monkeypatch, tmp_path, payload):
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _scatter_reader)
    seen: list = []
    monkeypatch.setitem(WRITERS, "writer.topojson", _recording_writer(seen))
    runtime.run_pipeline(None, payload=payload, base_uri=str(tmp_path), **_RUN)
    return [i for i, _ in seen]


@pytest.mark.parametrize(
    "middle",
    [(_REPROJECT,), (_BUFFER,), (_REPROJECT, _FILTER)],
    ids=["reproject", "buffer", "reproject+filter"],
)
def test_hilbert_order_survives_a_geometry_rewriting_op(monkeypatch, tmp_path, middle):
    """L'ordre est celui demandé au tri (géométrie d'origine), pas un Hilbert recalculé sur
    la géométrie réécrite (points en mètres hors de l'emprise en degrés)."""
    direct = _run_ids(monkeypatch, tmp_path, _hilbert_chain())
    assert _run_ids(monkeypatch, tmp_path, _hilbert_chain(*middle)) == direct


def test_sort_after_a_frozen_hilbert_order_breaks_ties_by_it(monkeypatch, tmp_path):
    direct = _run_ids(monkeypatch, tmp_path, _hilbert_chain())
    rank = {i: n for n, i in enumerate(direct)}
    got = _run_ids(monkeypatch, tmp_path, _hilbert_chain(_REPROJECT, _SORT_POP))
    assert got == sorted(direct, key=lambda i: (i % 5, rank[i]))


def test_hilbert_order_through_a_geometry_op_is_the_same_in_preview(monkeypatch, tmp_path):
    from app.pipelines import runtime

    direct = _run_ids(monkeypatch, tmp_path, _hilbert_chain())
    # re-revue 3e correctif I-1 : une op transmettrice (filter, derive, seconde op
    # géométrique) après le nœud figé doit aussi être matérialisée en aperçu.
    buffer_after = {**_BUFFER, "id": "g2"}
    for middle in [(_REPROJECT,), (_REPROJECT, _SORT_POP), (_REPROJECT, _FILTER),
                   (_REPROJECT, _DERIVE), (_BUFFER, _FILTER),
                   (_REPROJECT, buffer_after)]:  # fmt: skip
        payload = _hilbert_chain(*middle, tail=(_SAMPLER, _WRITER))
        rows = runtime.preview_pipeline(session=None, payload=payload, up_to="p",
                                        base_uri=str(tmp_path), **_RUN)  # fmt: skip
        sort_pop = _SORT_POP in middle
        want = [i for i in direct if i % 5 == 0][:3] if sort_pop else direct[:3]
        assert sorted(r["id"] for r in rows) == sorted(want)


# ------------------------------------- I-B (revue T7/T8 fix2) : collection et export triés


@pytest.mark.parametrize("op", ["writer.collection", "writer.export"])
def test_collection_and_export_writers_read_the_stable_order(monkeypatch, tmp_path, op):
    """Lecteur mélangé, sans tri amont : le writer lit l'ordre de la clé stable (id)."""
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    seen: list = []

    def rec(*args, node, view_by_node, **_):
        conn = args[1] if op == "writer.collection" else args[0]
        seen[:] = conn.execute(f'SELECT id FROM "{view_by_node[node.id]}"').fetchall()
        return runtime.NodeStat(node.id, node.op, len(seen))

    monkeypatch.setitem(WRITERS, op, rec)
    from app.configs.schemas import PipelinePayload

    params = (
        {"collectionId": "c", "mode": "upsert"}
        if op == "writer.collection"
        else {"format": "csv", "key": "x.csv"}
    )
    nodes = [{"id": "r", "kind": "reader", "op": "reader.connector.rest",
              "params": {"baseUrl": "https://x.test"}}, _FILTER,
             {"id": "w", "kind": "writer", "op": op, "params": params}]  # fmt: skip
    edges = [{"id": "e0", "from": "r", "to": "f"}, {"id": "e1", "from": "f", "to": "w"}]
    payload = PipelinePayload.model_validate({"nodes": nodes, "edges": edges})
    kw = {"s3_client": object(), "exports_bucket": "b"} if op == "writer.export" else {}
    runtime.run_pipeline(None, payload=payload, base_uri=str(tmp_path), **_RUN, **kw)
    assert [i for (i,) in seen] == list(range(101))


# ----------------------------------------- m2 (revue T7/T8 fix2) : sampler random sur la clé


def test_sampler_random_hashes_the_stable_key_in_run_and_preview(monkeypatch, tmp_path):
    """Une colonne ajoutée en amont (derive) ne change pas l'échantillon ; aperçu = run."""
    from app.configs.schemas import PipelinePayload
    from app.pipelines import runtime
    from app.pipelines.registries import READERS, WRITERS

    monkeypatch.setitem(READERS, "reader.connector.rest", _shuffled_reader)
    seen: list = []
    monkeypatch.setitem(WRITERS, "writer.topojson", _recording_writer(seen))
    sampler = {"id": "p", "kind": "transform", "op": "transform.sampler",
               "params": {"mode": "random", "value": 10, "seed": 3}}  # fmt: skip

    def payload(*middle):
        nodes = [{"id": "r", "kind": "reader", "op": "reader.connector.rest",
                  "params": {"baseUrl": "https://x.test"}}, *middle, sampler, _WRITER]  # fmt: skip
        pairs = enumerate(zip(nodes, nodes[1:], strict=False))
        edges = [{"id": f"e{i}", "from": a["id"], "to": b["id"]} for i, (a, b) in pairs]
        return PipelinePayload.model_validate({"nodes": nodes, "edges": edges})

    samples = []
    for middle in [(), (_DERIVE,)]:
        runtime.run_pipeline(None, payload=payload(*middle), base_uri=str(tmp_path), **_RUN)
        run_ids = sorted(i for i, _ in seen)
        rows = runtime.preview_pipeline(session=None, payload=payload(*middle), up_to="p",
                                        base_uri=str(tmp_path), **_RUN)  # fmt: skip
        assert sorted(r["id"] for r in rows) == run_ids
        samples.append(run_ids)
    assert samples[0] == samples[1]


# ----------------------------------- m1 (revue T7/T8 fix2) : ORDER BY d'une vue triée conservé


def test_sorted_view_order_survives_projection_filter_and_limit_on_many_rows():
    """Writers et op `execute` lisent `_Orders.sorted_view` en supposant que DuckDB conserve
    l'ORDER BY de la vue dans la requête englobante (vrai en 1.5.5, non contractuel) : 300 000
    lignes mélangées, 4 threads — une montée de version qui casse l'hypothèse fait rougir."""
    from app.configs.schemas import PipelineNode
    from app.pipelines.runtime import _Orders

    c = duckdb.connect(":memory:")
    try:
        c.execute("SET threads = 4")
        c.execute(
            "CREATE TEMP TABLE t AS SELECT id, id % 13 AS g, md5(id::VARCHAR) AS s "
            "FROM range(300000) r(id) ORDER BY random()"
        )
        node = PipelineNode.model_validate(
            {"id": "r", "kind": "reader", "op": "reader.connector.rest", "params": {}}
        )
        orders = _Orders(c, [node], [], {"r": "t"}, verify=True)
        assert orders.sorted_view("r", "v") == "v"
        physical = [i for (i,) in c.execute("SELECT id FROM t LIMIT 1000").fetchall()]
        assert physical != sorted(physical)  # sans tri, l'ordre se voit
        for q, want in [
            ("SELECT id, s FROM v", list(range(300000))),
            ("SELECT id FROM v WHERE g <> 0", [i for i in range(300000) if i % 13]),
            ("SELECT id FROM v LIMIT 250001", list(range(250001))),
        ]:
            assert [r[0] for r in c.execute(q).fetchall()] == want, q
    finally:
        c.close()


_OUT_CASES = [
    ("transform.spatialJoin", {"predicate": "intersects", "match": m, "how": h}, True)
    for m in ("first", "largestOverlap", "all")
    for h in ("left", "inner")
] + [
    ("transform.spatialJoin", {"predicate": "dwithin", "distance": 500, "match": m, "how": h}, True)
    for m in ("first", "all")
    for h in ("left", "inner")
] + [
    ("transform.neighborFinder", {"count": 2, "unit": "native"}, False),
    ("transform.nearest", {"count": 2}, True),
]  # fmt: skip


@pytest.mark.parametrize(
    ("op", "params", "binary"), _OUT_CASES, ids=[str(i) for i in range(len(_OUT_CASES))]
)
def test_transform_output_never_exposes_internal_columns(op, params, binary):
    """DATA-02 : `__gs_rid_1` fuyait en sortie de spatialJoin (match != all)."""
    c = _conn(1)
    try:
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref" if binary else None,
            input_srid=4326,
            input_columns=["id", "cat", "geometry"],
            join_columns=["zid", "name", "geometry"] if binary else None,
            input_order=stable_key(c, "src"),
            join_order=stable_key(c, "ref") if binary else None,
        )
        cols = [d[0] for d in c.execute(f"DESCRIBE {sql}").fetchall()]
    finally:
        c.close()
    assert not [x for x in cols if x.startswith("__gs_")], cols
    if op == "transform.spatialJoin":
        assert cols[:3] == ["id", "cat", "geometry"] and len(cols) == 5, cols
