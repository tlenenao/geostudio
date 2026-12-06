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
            input_key=stable_key(c, inp) if keyed else None,
            join_key=stable_key(c, "ref") if keyed and binary else None,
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


def _unordered_windows(text: str) -> list[int]:
    """Positions des `OVER (...)` SQL sans ORDER BY dont la fonction dépend de l'ordre
    (row_number, lag, first_value, ...). Texte complet du fichier, casse ignorée, parenthèses
    équilibrées (donc multi-lignes et fragments d'f-string coupés). `.over(` (SQLAlchemy,
    arguments Python) ignoré."""
    found = []
    for m in re.finditer(r"\bover[\s\"'f]*\(", text, re.I):
        if text[: m.start()].rstrip().endswith("."):
            continue
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        if re.search(r"order\s+by", text[m.end() : i], re.I):
            continue
        # fonction fenêtrée : identifiant devant la parenthèse ouvrante de ses arguments
        j, depth = len(text[: m.start()].rstrip()) - 1, 0
        while j >= 0:
            depth += {")": 1, "(": -1}.get(text[j], 0)
            if depth == 0 and text[j] == "(":
                break
            j -= 1
        fn = re.search(r"(\w+)\s*$", text[:j])
        if not (fn and fn.group(1).lower() in _ORDER_FREE):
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
