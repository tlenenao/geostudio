# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : une même entrée produit la même sortie, run après run, quel que soit
l'ordre physique des lignes (insertion mélangée) et le parallélisme (threads=4).
Le hash porte sur la sortie TRIÉE : seul un rattachement ou une sélection dépendant
de l'ordre physique peut le faire varier."""

import hashlib
import random

import duckdb
import pytest

from app.pipelines.compiler import compile_transform_sql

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
    c.execute("CREATE TABLE ref (zid INTEGER, name VARCHAR, geometry GEOMETRY)")
    # 8 bandes verticales larges qui se chevauchent : chaque point touche plusieurs bandes.
    c.executemany(
        "INSERT INTO ref VALUES (?, ?, ST_MakeEnvelope(?, 47.9, ? + 0.05, 48.2))",
        [(k, n, x, x) for k, n, x, _ in polys],
    )
    return c


CASES = [
    ("transform.sampler", {"mode": "everyNth", "value": 3}, False),
    ("transform.neighborFinder", {"count": 2, "unit": "native"}, False),
    ("transform.matcher", {"keyColumns": ["cat"]}, False),
    ("transform.spatialJoin", {"predicate": "intersects", "match": "first"}, True),
    ("transform.countWithin", {"predicate": "intersects"}, True),
    ("transform.spatialRelator", {"predicate": "intersects"}, True),
]


def _digest(op: str, params: dict, binary: bool, seed: int) -> str:
    c = _conn(seed)
    try:
        sql = compile_transform_sql(
            op,
            params,
            input_view="src",
            join_view="ref" if binary else None,
            input_srid=4326,
            input_columns=["id", "cat", "geometry"],
            join_columns=["zid", "name", "geometry"] if binary else None,
        )
        rows = c.execute(
            f"SELECT * EXCLUDE (geometry), ST_AsText(geometry) AS wkt FROM ({sql})"
        ).fetchall()
    finally:
        c.close()
    return hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()


@pytest.mark.parametrize(("op", "params", "binary"), CASES, ids=[c[0] for c in CASES])
def test_three_runs_with_shuffled_input_give_the_same_hash(op, params, binary):
    assert len({_digest(op, params, binary, seed) for seed in (1, 2, 3)}) == 1
