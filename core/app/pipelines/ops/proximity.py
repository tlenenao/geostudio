# SPDX-License-Identifier: Apache-2.0
"""Module de voie « proximité » (analyse spatiale liée à la carte) : plus proche voisin entre
deux jeux et regroupement de points par densité (DBSCAN).

Agrégé par app.pipelines.ops.contracts.LANE_MODULES ; ne jamais importer contracts/runtime/
registries au niveau module (cycle d'import)."""

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
import shapely
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field

from app.pipelines.compiler import _output_srid_reconcile_join
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.attrs import _columns, _no_clash
from app.pipelines.ops.operation_contract import OperationContract
from app.pipelines.ordering import OrderArg, numbered
from app.pipelines.units import (
    METRIC_FRAME_MAX_RADIUS_M,
    DistanceUnit,
    metric_execute,
    require_srid,
    with_aeqd,
    with_degree_window,
)
from app.sql_ident import quote_ident_duckdb as _qi

CONTRACTS: list[OperationContract] = []
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}

MAX_NEAREST_PAIRS = 5_000_000
MAX_NEAREST_DISTANCE_M = 1_000_000
MAX_CLUSTER_POINTS = 50_000
MAX_CLUSTER_PAIRS = 5_000_000
_CHUNK = 100  # points par requête d'index : borne la mémoire avant le contrôle des paires


# --------------------------------------------------------------------------- nearest


class TransformNearestParams(BaseModel):
    """Rattache à chaque ligne ses `count` plus proches voisins dans la seconde entrée, à moins
    de `maxDistance` mètres au sol : une ligne par voisin, avec ses attributs préfixés par
    `prefix`, la distance `nearest_distance` (mètres) et le rang `nearest_rank` (1 = le plus
    proche). Une ligne sans voisin est gardée, avec des valeurs NULL."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    count: int = Field(1, ge=1, le=10)
    maxDistance: float = Field(
        10_000,
        gt=0,
        le=MAX_NEAREST_DISTANCE_M,
        allow_inf_nan=False,
        description="Distance maximale, en mètres au sol.",
    )
    prefix: str = Field("near_", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,30}$")


def compile_nearest(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_columns: list[str] | None = None,
    join_columns: list[str] | None = None,
    input_order: OrderArg = None,
    join_order: OrderArg = None,
) -> str:
    op = "transform.nearest"
    p = TransformNearestParams.model_validate(params)
    assert join_view is not None, f"{op} requires join_view"
    srid = require_srid(input_srid, op)
    right = [c for c in (join_columns or []) if c != "geometry"]
    out = [f"{p.prefix}{c}" for c in right]
    _no_clash(op, [*(input_columns or []), *out], "nearest_distance", "nearest_rank")
    _no_clash(op, input_columns or [], *out)
    # Même forme que le LEFT en mètres de transform.spatialJoin : jointure INTERNE sur la
    # fenêtre en degrés (indexée), puis rattachement à la gauche par identifiant de ligne.
    t_src = numbered(
        with_degree_window(with_aeqd(_qi(input_view), srid), p.maxDistance), "__gs_rid", input_order
    )
    o_src = (
        f"(SELECT *, ST_Transform(geometry, 'EPSG:{srid}', 'EPSG:4326', true) AS __gs_g4 "
        f"FROM {numbered(_qi(join_view), '__gs_oid', join_order)})"
    )
    # Projections hors des paires : la gauche une fois, la droite une fois par repère local
    # (partagé par toutes les lignes d'un même degré, cf. `with_aeqd`).
    left_m = "ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true) AS __gs_tm"
    names = "".join(f", o.{_qi(c)} AS {_qi(n)}" for c, n in zip(right, out, strict=True))
    # #367 : les paires candidates sont comptées avant toute distance (deux projections par
    # paire) ; la LIMIT arrête la jointure dès que le budget est dépassé.
    too_many = (
        f"{op} : plus de {MAX_NEAREST_PAIRS} paires à comparer — réduire la distance maximale "
        "ou filtrer les données"
    )
    return (
        f"WITH __gs_t AS MATERIALIZED (SELECT *, {left_m} FROM {t_src}), "
        f"__gs_o AS MATERIALIZED {o_src}, "
        "__gs_p AS MATERIALIZED (SELECT t.__gs_rid AS __gs_prid, o.__gs_oid AS __gs_poid "
        "FROM __gs_t t JOIN __gs_o o ON ST_Intersects(t.__gs_win, o.__gs_g4) "
        f"LIMIT {MAX_NEAREST_PAIRS + 1}), "
        f"__gs_b AS MATERIALIZED (SELECT CASE WHEN count(*) > {MAX_NEAREST_PAIRS} "
        f"THEN error('{too_many}')::BOOLEAN ELSE true END AS __gs_ok FROM __gs_p), "
        "__gs_f AS MATERIALIZED (SELECT q.*, "
        "ST_Transform(o.__gs_g4, 'EPSG:4326', q.__gs_frame, true) AS __gs_om "
        "FROM (SELECT DISTINCT t.__gs_aeqd AS __gs_frame, p.__gs_poid FROM __gs_p p "
        "JOIN __gs_t t ON t.__gs_rid = p.__gs_prid WHERE (SELECT __gs_ok FROM __gs_b)) q "
        "JOIN __gs_o o ON o.__gs_oid = q.__gs_poid), "
        "__gs_m AS (SELECT p.__gs_prid AS __gs_mrid, p.__gs_poid AS __gs_moid, "
        "ST_Distance(t.__gs_tm, f.__gs_om) AS __gs_d FROM __gs_p p "
        "JOIN __gs_t t ON t.__gs_rid = p.__gs_prid "
        "JOIN __gs_f f ON f.__gs_frame = t.__gs_aeqd AND f.__gs_poid = p.__gs_poid), "
        "__gs_n AS (SELECT *, row_number() OVER (PARTITION BY __gs_mrid "
        f"ORDER BY __gs_d, __gs_moid) AS __gs_rank FROM __gs_m WHERE __gs_d <= {p.maxDistance} "
        f"QUALIFY __gs_rank <= {p.count}) "
        f"SELECT t.* EXCLUDE (__gs_g4, __gs_aeqd, __gs_win, __gs_rid, __gs_tm){names}, "
        "m.__gs_d AS nearest_distance, m.__gs_rank AS nearest_rank "
        "FROM __gs_t t LEFT JOIN __gs_n m ON m.__gs_mrid = t.__gs_rid "
        "LEFT JOIN __gs_o o ON o.__gs_oid = m.__gs_moid"
    )


# --------------------------------------------------------------------------- cluster


class TransformClusterParams(BaseModel):
    """Regroupe les lignes proches (DBSCAN) : un groupe naît là où au moins `minPoints` points,
    lui compris, sont à moins de `distance`. Ajoute `cluster_id` (1, 2, … dans l'ordre stable
    des lignes), NULL hors de tout groupe. Une géométrie non ponctuelle compte pour son
    centroïde ; une géométrie absente ou vide reste hors groupe."""

    distance: float = Field(..., gt=0, allow_inf_nan=False)
    minPoints: int = Field(5, ge=2, le=100)
    unit: DistanceUnit = Field(
        "meters",
        description="Unité de `distance` : meters = mètres au sol (défaut) ; native = unité du "
        "CRS d'entrée.",
    )


def dbscan(points: np.ndarray, distance: float, min_points: int) -> list[int | None]:
    """Numéro de groupe de chaque point (None = hors groupe). Un point de bord à portée de
    plusieurs groupes rejoint celui de plus petit numéro."""
    tree = shapely.STRtree(points)
    neighbours: list[np.ndarray] = []
    pairs = 0
    for start in range(0, len(points), _CHUNK):
        chunk = points[start : start + _CHUNK]
        left, right = tree.query(chunk, predicate="dwithin", distance=distance)
        pairs += len(left)
        if pairs > MAX_CLUSTER_PAIRS:
            raise PipelineRuntimeError(
                f"transform.cluster : plus de {MAX_CLUSTER_PAIRS} paires de points voisins — "
                "réduire `distance` ou filtrer l'entrée"
            )
        counts = np.bincount(left, minlength=len(chunk))
        neighbours += np.split(right[np.argsort(left, kind="stable")], np.cumsum(counts)[:-1])
    core = [len(n) >= min_points for n in neighbours]
    labels: list[int | None] = [None] * len(points)
    current = 0
    for i in range(len(points)):
        if not core[i] or labels[i] is not None:
            continue
        current += 1
        labels[i] = current
        stack = [i]
        while stack:
            for j in neighbours[stack.pop()].tolist():
                if labels[j] is None:
                    labels[j] = current
                    if core[j]:
                        stack.append(j)
    return labels


def _cluster(
    conn: DuckDBPyConnection, *, input_view: str, view_name: str, params: dict[str, Any]
) -> None:
    op = "transform.cluster"
    p = TransformClusterParams.model_validate(params)
    _no_clash(op, _columns(conn, input_view), "cluster_id")
    rows = _qi(f"{view_name}__rows")
    conn.execute(
        f"CREATE TEMP TABLE {rows} AS SELECT * FROM {numbered(_qi(input_view), '__gs_rid')}"
    )
    pts = conn.execute(
        "SELECT __gs_rid AS rid, ST_X(c) AS x, ST_Y(c) AS y FROM "
        f"(SELECT __gs_rid, ST_Centroid(geometry) AS c FROM {rows} "
        "WHERE geometry IS NOT NULL AND NOT ST_IsEmpty(geometry)) "
        f"ORDER BY __gs_rid LIMIT {MAX_CLUSTER_POINTS + 1}"
    ).fetchnumpy()
    rid, x, y = (np.ma.getdata(pts[k]) for k in ("rid", "x", "y"))
    if len(rid) > MAX_CLUSTER_POINTS:
        raise PipelineRuntimeError(
            f"{op} : plus de {MAX_CLUSTER_POINTS} points en entrée — filtrer l'entrée"
        )
    # `metric_execute` projette toute l'entrée dans un repère unique : au-delà de ce rayon les
    # distances seraient fausses. L'origine du repère est le centre de l'emprise.
    if p.unit == "meters" and len(rid) and np.hypot(x, y).max() > METRIC_FRAME_MAX_RADIUS_M:
        raise PipelineRuntimeError(
            f"{op} : emprise de plus de {METRIC_FRAME_MAX_RADIUS_M / 1000:.0f} km de rayon — "
            "filtrer l'entrée par zone ou passer unit='native'"
        )
    labels = dbscan(shapely.points(x, y), p.distance, p.minPoints)
    found = [(r, c) for r, c in zip(rid.tolist(), labels, strict=True) if c is not None]
    conn.register(
        "_cluster_tmp", pd.DataFrame(found, columns=["rid", "cluster_id"]).astype("int64")
    )
    try:
        conn.execute(
            f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT s.* EXCLUDE (__gs_rid), "
            f"c.cluster_id FROM {rows} s LEFT JOIN _cluster_tmp c ON c.rid = s.__gs_rid "
            "ORDER BY s.__gs_rid"
        )
    finally:
        conn.unregister("_cluster_tmp")
    conn.execute(f"DROP TABLE {rows}")


CONTRACTS.extend(
    [
        OperationContract(
            op="transform.nearest",
            kind="transform",
            params_schema=TransformNearestParams,
            engine="duckdb",
            engine_license="MIT (DuckDB)",
            accepts_secondary_input=True,
            needs_columns=True,
            needs_order=True,
            compile=compile_nearest,
            output_srid=_output_srid_reconcile_join,
        ),
        OperationContract(
            op="transform.cluster",
            kind="transform",
            params_schema=TransformClusterParams,
            engine="shapely",
            engine_license="BSD-3-Clause (Shapely)",
            execute=metric_execute("transform.cluster", _cluster, keep_untouched=True),
            needs_runtime_context=True,
        ),
    ]
)
