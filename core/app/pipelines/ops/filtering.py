# SPDX-License-Identifier: Apache-2.0
"""Famille Filtering (ARC vague 4, voie M, F8) : testFilter, sampler, neighborFinder.

Le modèle de pipeline n'a pas de ports de sortie nommés (une arête part d'un nœud, pas d'un
port) : le « passed/failed » de FME se modélise par deux nœuds `testFilter` aux mêmes tests,
l'un `output="passed"`, l'autre `output="failed"` — ils partitionnent l'entrée."""

from typing import Any, Literal

from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field

from app.analytics.duckdb_conn import fetch_row
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.expr_validation import validate_bounded_expr
from app.pipelines.ordering import STABLE_SRC, Order, OrderArg, numbered, stable_order
from app.pipelines.units import (
    DistanceUnit,
    meters_distance_sql,
    require_srid,
    with_aeqd,
    with_degree_window,
)
from app.sql_ident import quote_ident_duckdb as _qi

_I = '"__i"'


class TransformTestFilterParams(BaseModel):
    """Garde les lignes qui réussissent (`passed`) ou échouent (`failed`) à des conditions SQL
    booléennes combinées par ET/OU. Une condition NULL compte comme un échec ; avec les mêmes
    tests, `passed` et `failed` partitionnent l'entrée."""

    tests: list[str] = Field(..., min_length=1, max_length=20)
    combine: Literal["and", "or"] = "and"
    output: Literal["passed", "failed"] = "passed"


class TransformSamplerParams(BaseModel):
    """Échantillonne les lignes : les `value` premières (first), une sur `value` (everyNth) ou
    `value` lignes tirées au hasard (random, graine fixe donc reproductible)."""

    mode: Literal["first", "random", "everyNth"] = "first"
    value: int = Field(..., ge=1)
    seed: int = Field(
        42,
        description="Graine du tirage random : même graine, même échantillon (hash de la clé "
        "stable — 1re colonne unique — sinon de la ligne entière ; peut changer avec la "
        "version de DuckDB).",
    )


class TransformNeighborFinderParams(BaseModel):
    """Associe à chaque ligne ses `count` plus proches voisines parmi les autres lignes de
    l'entrée (distance au sol en mètres par défaut, `unit='native'` pour l'unité du CRS).
    Une ligne par couple (ligne, voisine), colonnes `source_index`, `neighbor_index`
    (rang 1-based dans l'entrée), `neighbor_distance`, `neighbor_rank` ; une ligne sans voisine
    (aucune dans `maxDistance`) est conservée avec des valeurs NULL."""

    count: int = Field(1, ge=1, le=100)
    maxDistance: float | None = Field(None, gt=0)
    unit: DistanceUnit = Field(
        "meters",
        description="Unité de `distance`/`maxDistance` et de la distance rapportée : "
        "meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )


def execute_test_filter(
    conn: DuckDBPyConnection, *, input_view: str, view_name: str, params: dict[str, Any]
) -> None:
    p = TransformTestFilterParams.model_validate(params)
    for t in p.tests:
        validate_bounded_expr(conn, t)
    joiner = f" {p.combine.upper()} "
    cond = joiner.join(f"coalesce(({t}), false)" for t in p.tests)
    where = cond if p.output == "passed" else f"NOT ({cond})"
    conn.execute(
        f"CREATE TEMP VIEW {_qi(view_name)} AS SELECT * FROM {_qi(input_view)} WHERE {where}"
    )


def compile_sampler(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_order: OrderArg = None,
    join_order: OrderArg = None,
) -> str:
    p = TransformSamplerParams.model_validate(params)
    src = _qi(input_view)
    # DATA-02 : ORDER BY ... LIMIT = top-N (tas de n lignes), jamais un tri complet.
    # `first`/`everyNth` : ordre hérité de l'amont (transform.sort), sinon clé stable.
    # `random` : hash graine de la clé stable quand l'entrée en a une (le runtime la vérifie,
    # aperçu compris : aperçu = run), sinon de la ligne entière — indépendant de l'ordre
    # d'entrée, du nombre de threads et des colonnes ajoutées en amont (clé présente) ; l'ordre
    # stable départage les collisions. Reproductible pour une version de DuckDB donnée (`hash`
    # n'est pas garanti stable entre versions).
    if p.mode == "first":
        order = stable_order(input_order)
        return f"SELECT {STABLE_SRC}.* FROM {src} {STABLE_SRC} ORDER BY {order} LIMIT {p.value}"
    if p.mode == "random":
        resolved = input_order() if callable(input_order) else input_order
        hashed = STABLE_SRC
        if isinstance(resolved, Order) and resolved.tie and not resolved.keys:
            hashed = resolved.tie
        elif isinstance(resolved, str) and resolved:
            hashed = f"{STABLE_SRC}.{resolved}"
        return (
            f"SELECT {STABLE_SRC}.* FROM {src} {STABLE_SRC} "
            f"ORDER BY hash({hashed}, {p.seed}), {stable_order(resolved)} LIMIT {p.value}"
        )
    return (
        f'SELECT * EXCLUDE ("__i") FROM {numbered(src, _I, input_order)} '
        f'WHERE ("__i" - 1) % {p.value} = 0'
    )


# AUD-078 : sans maxDistance la requête est un produit cartésien — plafond explicite.
NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE = 5_000


def pre_check_neighbor_finder(
    conn: DuckDBPyConnection, *, input_view: str, params: dict[str, Any]
) -> None:
    p = TransformNeighborFinderParams.model_validate(params)
    if p.maxDistance is not None:
        return
    (n,) = fetch_row(conn, f"SELECT count(*) FROM {_qi(input_view)}")
    if n > NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE:
        raise PipelineRuntimeError(
            f"transform.neighborFinder : {n} lignes sans maxDistance "
            f"(max {NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE}) — renseigner maxDistance"
        )


def compile_neighbor_finder(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_order: OrderArg = None,
    join_order: OrderArg = None,
) -> str:
    p = TransformNeighborFinderParams.model_validate(params)
    src = numbered(_qi(input_view), _I, input_order)
    if p.unit == "native":
        dist = "ST_Distance(a.geometry, c.geometry)"
        near = (
            f"ST_DWithin(a.geometry, c.geometry, {float(p.maxDistance)})"
            if p.maxDistance is not None
            else "true"
        )
        drop = '"__i"'
    else:
        src = with_aeqd(src, require_srid(input_srid, "transform.neighborFinder"))
        dist = meters_distance_sql("a.__gs_g4", "c.__gs_g4", "a.__gs_aeqd")
        near = "true"
        drop = '"__i", __gs_g4, __gs_aeqd'
        if p.maxDistance is not None:
            src = with_degree_window(src, float(p.maxDistance))
            near = f"ST_Intersects(a.__gs_win, c.__gs_g4) AND {dist} <= {float(p.maxDistance)}"
            drop += ", __gs_win"
    # ponytail: jointure spatiale indexée quand maxDistance est posé ; sans
    # maxDistance (≤ 5 000 lignes, pre_check), n² paires à 2 ST_Transform chacune en mètres
    # (aucun préfiltre en degrés n'est correct pour un plus-proche-voisin). Index spatial
    # (R-tree) si des entrées de plusieurs dizaines de milliers de lignes l'exigent.
    return (
        f"WITH b AS {src}, "
        f'pairs AS (SELECT a."__i" AS s, c."__i" AS n, {dist} AS d '
        # Exclusion de soi écrite `a - c <> 0` : DuckDB 1.5.5 prend un `a <> c` comme
        # condition de jointure (NESTED_LOOP_JOIN, prédicat spatial relégué en filtre) ; sous
        # cette forme la jointure reste un SPATIAL_JOIN indexé (revue T10).
        f'FROM b a JOIN b c ON {near} WHERE a."__i" - c."__i" <> 0), '
        f"ranked AS (SELECT s, n, d, row_number() OVER (PARTITION BY s ORDER BY d, n) AS r "
        f"FROM pairs) "
        f'SELECT b.* EXCLUDE ({drop}), b."__i" AS source_index, ranked.n AS neighbor_index, '
        f"ranked.d AS neighbor_distance, ranked.r AS neighbor_rank "
        f'FROM b LEFT JOIN ranked ON ranked.s = b."__i" AND ranked.r <= {p.count}'
    )
