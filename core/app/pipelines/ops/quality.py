# SPDX-License-Identifier: Apache-2.0
"""Module de voie « qualité » (SP-L5, AUD-079/021) : validation/réparation de géométrie,
mesures planes ou géodésiques, jointure spatiale avec report d'attributs.

Agrégé par app.pipelines.ops.contracts.LANE_MODULES ; ne jamais importer contracts/runtime/
registries au niveau module (cycle d'import)."""

from collections.abc import Callable
from typing import Any, Literal

import shapely.wkb
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field, model_validator
from shapely.validation import explain_validity

from app.analytics.duckdb_conn import fetch_row
from app.pipelines.compiler import _output_srid_reconcile_join
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.attrs import _columns, _create_view, _no_clash, _udf
from app.pipelines.ops.operation_contract import OperationContract, OutputColumn
from app.pipelines.ordering import OrderArg, numbered
from app.pipelines.units import (
    DistanceUnit,
    meters_distance_sql,
    require_srid,
    with_aeqd,
    with_degree_window,
)
from app.sql_ident import quote_ident_duckdb as _qi

CONTRACTS: list[OperationContract] = []
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}

_DUCKDB = "MIT (DuckDB)"
_RID = '"__gs_rid"'


# --------------------------------------------------------------------------- validateGeometry


class TransformValidateGeometryParams(BaseModel):
    """Contrôle OGC de chaque géométrie. `flag` : ajoute `validColumn` (booléen, NULL si
    géométrie absente) et, si `reasonColumn` est renseigné, la raison de l'invalidité.
    `repair` : remplace aussi la géométrie par `ST_MakeValid` (le drapeau décrit l'état
    AVANT réparation)."""

    mode: Literal["flag", "repair"] = "flag"
    validColumn: OutputColumn = "geometry_valid"
    reasonColumn: OutputColumn | None = None


def execute_validate_geometry(
    conn: DuckDBPyConnection, *, input_view: str, view_name: str, params: dict[str, Any]
) -> None:
    p = TransformValidateGeometryParams.model_validate(params)
    have = _columns(conn, input_view)
    extra = [p.reasonColumn] if p.reasonColumn else []
    _no_clash("transform.validateGeometry", have, p.validColumn, *extra)
    sel = [f"ST_IsValid(geometry) AS {_qi(p.validColumn)}"]
    if p.reasonColumn:
        fn = _udf(
            conn,
            view_name,
            "why",
            lambda wkb: (
                None
                if (r := explain_validity(shapely.wkb.loads(bytes(wkb)))) == "Valid Geometry"
                else r
            ),
            ["BLOB"],
            "VARCHAR",
        )
        sel.append(f"{fn}(ST_AsWKB(geometry)) AS {_qi(p.reasonColumn)}")
    geom = "ST_MakeValid(geometry)" if p.mode == "repair" else "geometry"
    _create_view(
        conn,
        view_name,
        f"SELECT * EXCLUDE (geometry), {geom} AS geometry, {', '.join(sel)} FROM {_qi(input_view)}",
    )


# --------------------------------------------------------------------------- measure


class TransformMeasureParams(BaseModel):
    """Ajoute une mesure par géométrie. `planar` : unités du SCR (mètres pour un SCR
    projeté métrique). `geodesic` : mètres / m² sur l'ellipsoïde WGS84, quel que soit le
    SCR d'entrée (reprojection interne en EPSG:4326)."""

    measure: Literal["area", "length", "perimeter"]
    method: Literal["planar", "geodesic"] = "geodesic"
    column: OutputColumn


_PLANAR = {"area": "ST_Area", "length": "ST_Length", "perimeter": "ST_Perimeter"}
_SPHEROID = {
    "area": "ST_Area_Spheroid",
    "length": "ST_Length_Spheroid",
    "perimeter": "ST_Perimeter_Spheroid",
}


def execute_measure(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    input_srid: int | None = None,
    **_: Any,
) -> None:
    p = TransformMeasureParams.model_validate(params)
    _no_clash("transform.measure", _columns(conn, input_view), p.column)
    if p.method == "planar":
        expr = f"{_PLANAR[p.measure]}(geometry)"
    else:
        if not input_srid:
            raise PipelineRuntimeError(
                "transform.measure : SRID d'entrée inconnu — utiliser transform.setSrid"
            )
        g = "geometry"
        if input_srid != 4326:
            g = f"ST_Transform(geometry, 'EPSG:{input_srid}', 'EPSG:4326', true)"
        # *_Spheroid attend (lat, lon) : ST_FlipCoordinates (vérifié DuckDB 1.5.5).
        expr = f"{_SPHEROID[p.measure]}(ST_FlipCoordinates({g}))"
    _create_view(conn, view_name, f"SELECT *, {expr} AS {_qi(p.column)} FROM {_qi(input_view)}")


# --------------------------------------------------------------------------- spatialJoin


class TransformSpatialJoinParams(BaseModel):
    """Jointure spatiale avec report des attributs de la seconde entrée, préfixés par
    `prefix`. `match` : `all` (une ligne par correspondance), `first` (une seule : la
    première dans l'ordre stable des lignes de la seconde entrée — reproductible),
    `largestOverlap` (celle de plus grande surface d'intersection — polygones).
    `how=left` garde les lignes sans correspondance (attributs NULL). La géométrie de sortie
    est celle de l'entrée principale, ou l'intersection."""

    withCollectionId: str | None = Field(None, json_schema_extra={"format": "collection-id"})
    predicate: Literal["intersects", "within", "contains", "dwithin"] = "intersects"
    distance: float | None = Field(None, gt=0)
    how: Literal["inner", "left"] = "left"
    match: Literal["all", "first", "largestOverlap"] = "first"
    prefix: str = Field("join_", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,30}$")
    outputGeometry: Literal["left", "intersection"] = "left"
    unit: DistanceUnit = Field(
        "meters",
        description="Unité de `distance` (prédicat dwithin seulement ; ignorée par les "
        "autres prédicats) : meters = mètres au sol (défaut) ; native = unité du CRS d'entrée.",
    )

    @model_validator(mode="after")
    def _distance_for_dwithin(self) -> "TransformSpatialJoinParams":
        if (self.predicate == "dwithin") != (self.distance is not None):
            raise ValueError("distance est requis pour dwithin, et seulement pour lui")
        return self


def compile_spatial_join(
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
    p = TransformSpatialJoinParams.model_validate(params)
    assert join_view is not None, "transform.spatialJoin requires join_view"
    right = [c for c in (join_columns or []) if c != "geometry"]
    out = [f"{p.prefix}{c}" for c in right]
    oid = '"__gs_oid"'
    _no_clash("transform.spatialJoin", input_columns or [], *out, _RID.strip('"'), "__gs_oid")
    # re-revue m-c : `__gs_mrid` est projeté à côté de `o.*` (rattachement LEFT en mètres).
    _no_clash("transform.spatialJoin", join_columns or [], "__gs_mrid")
    pred = {
        "intersects": "ST_Intersects(t.geometry, o.geometry)",
        "within": "ST_Within(t.geometry, o.geometry)",
        "contains": "ST_Contains(t.geometry, o.geometry)",
        "dwithin": f"ST_DWithin(t.geometry, o.geometry, {p.distance})",
    }[p.predicate]
    t_src, o_src = _qi(input_view), _qi(join_view)
    t_drop = "geometry"
    meters = p.predicate == "dwithin" and p.unit == "meters"
    if meters:
        # DATA-01 : distance au sol, mesurée dans le repère aeqd de la ligne de gauche ;
        # préfiltre conservateur en degrés pour garder la jointure indexable.
        srid = require_srid(input_srid, "transform.spatialJoin")
        t_src = with_degree_window(with_aeqd(t_src, srid), p.distance or 0.0)
        o_src = (
            f"(SELECT *, ST_Transform(geometry, 'EPSG:{srid}', 'EPSG:4326', true) AS __gs_g4 "
            f"FROM {o_src})"
        )
        t_drop = "geometry, __gs_g4, __gs_aeqd, __gs_win"
        pred = (
            f"ST_Intersects(t.__gs_win, o.__gs_g4) AND "
            f"{meters_distance_sql('t.__gs_g4', 'o.__gs_g4', 't.__gs_aeqd')} <= {p.distance}"
        )
    right_sel = "".join(f", o.{_qi(c)} AS {_qi(n)}" for c, n in zip(right, out, strict=True))
    geom = (
        "t.geometry"
        if p.outputGeometry == "left"
        else (
            "coalesce(ST_Intersection(ST_MakeValid(t.geometry), ST_MakeValid(o.geometry)), "
            "t.geometry)"
        )
    )
    # Surface d'intersection calculée seulement quand elle départage (largestOverlap).
    overlap = (
        "ST_Area(ST_Intersection(ST_MakeValid(t.geometry), ST_MakeValid(o.geometry)))"
        if p.match == "largestOverlap"
        else "NULL::DOUBLE"
    )
    ranked = p.match != "all"
    # DATA-02 : rangs stables des deux côtés — `first` = la première correspondance dans
    # l'ordre stable de la seconde entrée, `largestOverlap` départagé par ce même rang.
    # `all` : aucun départage, pas de rang ni de tri (sauf l'identifiant du LEFT ci-dessous).
    t_rel = numbered(t_src, _RID, input_order) if ranked else t_src
    o_rel = numbered(o_src, oid, join_order) if ranked else o_src
    if meters and p.how == "left":
        # DuckDB 1.5.5 ne planifie un LEFT JOIN à prédicat composé (fenêtre ET distance) qu'en
        # BLOCKWISE_NL_JOIN (n², revue T10). Correspondances par jointure INTERNE (indexée,
        # SPATIAL_JOIN), rattachées ensuite à la gauche par identifiant de ligne. La gauche est
        # matérialisée : son identifiant est le même des deux côtés.
        if not ranked:  # identifiant de ligne seulement (rang stable : même valeur partout)
            t_rel = numbered(t_src, _RID, input_order)
            t_drop += f", {_RID}"
        frm = (
            f"__gs_t t LEFT JOIN (SELECT t.{_RID} AS __gs_mrid, o.* FROM __gs_t t "
            f"JOIN {o_rel} o ON {pred}) o ON o.__gs_mrid = t.{_RID}"
        )
        with_ = f"WITH __gs_t AS MATERIALIZED {t_rel} "
    else:
        frm = f"{t_rel} t {'LEFT JOIN' if p.how == 'left' else 'JOIN'} {o_rel} o ON {pred}"
        with_ = ""
    if not ranked:
        return f"{with_}SELECT t.* EXCLUDE ({t_drop}), {geom} AS geometry{right_sel} FROM {frm}"
    t_drop += f", {_RID}"  # numbered() l'ajoute à t.* : sans cela il ressort en `__gs_rid_1`
    base = (
        f"SELECT t.* EXCLUDE ({t_drop}), {geom} AS geometry{right_sel}, t.{_RID} AS {_RID}, "
        f"o.{oid} AS {oid}, {overlap} AS __gs_overlap FROM {frm}"
    )
    drop = f"{_RID}, {oid}, __gs_overlap"
    order = f"__gs_overlap DESC NULLS LAST, {oid}" if p.match == "largestOverlap" else oid
    return (
        f"{with_}SELECT * EXCLUDE ({drop}) FROM ({base}) "
        f"QUALIFY row_number() OVER (PARTITION BY {_RID} ORDER BY {order}) = 1"
    )


# --------------------------------------------------------------------------- assert (DATA-12)


class AssertFreshness(BaseModel):
    column: str
    maxAgeHours: float = Field(gt=0)


class TransformAssertParams(BaseModel):
    """Contrôles de qualité de la sortie (à la dbt) : le run échoue avec le nom de chaque
    contrôle en défaut et le nombre de lignes fautives. Les lignes passent inchangées : à
    placer juste avant le writer."""

    nonNullColumns: list[str] = Field(default_factory=list)
    uniqueColumns: list[str] = Field(default_factory=list)
    minRows: int | None = Field(default=None, ge=0)
    maxRows: int | None = Field(default=None, ge=0)
    freshness: AssertFreshness | None = None


def execute_assert(
    conn: DuckDBPyConnection, *, input_view: str, view_name: str, params: dict[str, Any]
) -> None:
    p = TransformAssertParams.model_validate(params)
    have = _columns(conn, input_view)
    wanted = [*p.nonNullColumns, *p.uniqueColumns, *([p.freshness.column] if p.freshness else [])]
    missing = [c for c in wanted if c not in have]
    if missing:
        raise PipelineRuntimeError(f"transform.assert: colonne(s) introuvable(s) : {missing}")
    src = _qi(input_view)
    failures: list[str] = []
    for col in p.nonNullColumns:
        n = fetch_row(conn, f"SELECT count(*) FROM {src} WHERE {_qi(col)} IS NULL")[0]
        if n:
            failures.append(f"nonNull({col}) : {n} ligne(s)")
    for col in p.uniqueColumns:
        n = fetch_row(
            conn,
            f"SELECT count(*) FROM (SELECT {_qi(col)} FROM {src} WHERE {_qi(col)} IS NOT NULL "
            f"GROUP BY 1 HAVING count(*) > 1)",
        )[0]
        if n:
            failures.append(f"unique({col}) : {n} valeur(s) en double")
    rows = fetch_row(conn, f"SELECT count(*) FROM {src}")[0]
    if p.minRows is not None and rows < p.minRows:
        failures.append(f"minRows={p.minRows} : {rows} ligne(s)")
    if p.maxRows is not None and rows > p.maxRows:
        failures.append(f"maxRows={p.maxRows} : {rows} ligne(s)")
    if p.freshness:
        col = p.freshness.column
        col_type = fetch_row(
            conn, f"SELECT column_type FROM (DESCRIBE {src}) WHERE column_name = ?", [col]
        )[0]
        if not (col_type == "DATE" or col_type.startswith("TIMESTAMP")):
            raise PipelineRuntimeError(
                f"transform.assert: freshness({col}) attend une colonne DATE ou TIMESTAMP "
                f"(type : {col_type})"
            )
        if rows == 0:
            failures.append(f"freshness({col}) : aucune ligne pour évaluer la fraîcheur")
        else:
            fresh = fetch_row(
                conn,
                f"SELECT max({_qi(col)}) >= now() - to_seconds(CAST(? AS DOUBLE)) FROM {src}",
                [p.freshness.maxAgeHours * 3600],
            )[0]
            if not fresh:
                failures.append(f"freshness({col}) > {p.freshness.maxAgeHours} h")
    if failures:
        raise PipelineRuntimeError("transform.assert: " + " ; ".join(failures))
    _create_view(conn, view_name, f"SELECT * FROM {src}")


def _c(op: str, schema: type[BaseModel], **kw: Any) -> OperationContract:
    return OperationContract(
        op=f"transform.{op}",
        kind="transform",
        params_schema=schema,
        engine="duckdb",
        engine_license=_DUCKDB,
        **kw,
    )


CONTRACTS.extend(
    [
        _c("assert", TransformAssertParams, execute=execute_assert),
        _c(
            "validateGeometry",
            TransformValidateGeometryParams,
            execute=execute_validate_geometry,
        ),
        _c(
            "measure",
            TransformMeasureParams,
            execute=execute_measure,
            needs_runtime_context=True,
        ),
        _c(
            "spatialJoin",
            TransformSpatialJoinParams,
            accepts_secondary_input=True,
            needs_columns=True,
            compile=compile_spatial_join,
            needs_order=True,
            output_srid=_output_srid_reconcile_join,
        ),
    ]
)
