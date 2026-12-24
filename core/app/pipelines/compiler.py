# SPDX-License-Identifier: Apache-2.0
"""Compilateur DAG→SQL du runtime étage 1 (design SP-15a §6.1). Topologie
linéaire+join uniquement (Global Constraints de ce plan — feasibility study
§4.1 D1) : chaque nœud a au plus une arête entrante, le second flux de
transform.join est un PARAM (withCollectionId), jamais une seconde arête.
Pas de fusion : compile_transform_sql produit UN fragment SQL par nœud
transform, exécuté comme sa propre TEMP VIEW par le runtime (Task 8) — ce
module ne touche jamais une connexion DuckDB, il ne fait que construire des
chaînes de caractères, testable en pur."""

from typing import Any

from app.configs.schemas import PipelineEdge, PipelineNode
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.schemas import (
    TransformAggregateParams,
    TransformBoundingGeometryParams,
    TransformBufferParams,
    TransformBulkRemoveAttributesParams,
    TransformBulkRenameAttributesParams,
    TransformCentroidParams,
    TransformConcatCoordinatesParams,
    TransformConvexHullParams,
    TransformCountVerticesParams,
    TransformCountWithinParams,
    TransformCreateGeometryParams,
    TransformDeriveParams,
    TransformDetectChangesParams,
    TransformExplodeGeometryParams,
    TransformExplodeListParams,
    TransformExposeAttributesParams,
    TransformExtractCoordinatesParams,
    TransformExtractDimensionParams,
    TransformExtractElevationParams,
    TransformExtractSridParams,
    TransformFilterParams,
    TransformFormatCoordinatesParams,
    TransformH3AggregateParams,
    TransformIntersectionParams,
    TransformJoinParams,
    TransformMapSchemaParams,
    TransformMergeChildrenParams,
    TransformMergeParams,
    TransformReprojectAttributeParams,
    TransformReprojectParams,
    TransformResolveOverlapsParams,
    TransformRotateGeometryParams,
    TransformRoundCoordinatesParams,
    TransformScaleGeometryParams,
    TransformScanSchemaParams,
    TransformSelectParams,
    TransformSetSridParams,
    TransformSimplifyParams,
    TransformSnapToLayerParams,
    TransformSortParams,
    TransformSwapCoordinatesParams,
    TransformTranslateGeometryParams,
    TransformValidateAttributesParams,
)
from app.pipelines.ordering import STABLE_SRC, OrderArg, numbered, stable_order
from app.pipelines.units import (
    conservative_native_length,
    metric_geometry_select,
    require_srid,
    with_aeqd,
    with_degree_window,
)
from app.sql_ident import quote_ident_duckdb as _qi

_RID = '"__gs_rid"'


def topological_order(nodes: list[PipelineNode], edges: list[PipelineEdge]) -> list[PipelineNode]:
    by_id = {n.id: n for n in nodes}
    indegree = {n.id: 0 for n in nodes}
    adjacency: dict[str, list[str]] = {n.id: [] for n in nodes}
    for edge in edges:
        adjacency[edge.from_].append(edge.to)
        indegree[edge.to] += 1

    queue = sorted(n.id for n in nodes if indegree[n.id] == 0)
    ordered: list[str] = []
    while queue:
        current = queue.pop(0)
        ordered.append(current)
        newly_ready = []
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                newly_ready.append(neighbor)
        queue = sorted(queue + newly_ready)

    if len(ordered) != len(nodes):
        raise ValueError("pipeline graph must be acyclic")
    return [by_id[i] for i in ordered]


def predecessor_id(node_id: str, edges: list[PipelineEdge]) -> str | None:
    incoming = [e.from_ for e in edges if e.to == node_id and e.role != "secondary"]
    if len(incoming) > 1:
        raise ValueError(
            f"node '{node_id}' has more than one incoming edge "
            "(linear+join topology only, SP-15a MVP)"
        )
    return incoming[0] if incoming else None


def secondary_predecessor_id(node_id: str, edges: list[PipelineEdge]) -> str | None:
    """Résout la seconde entrée (SP-15g §3.1) d'un op binaire — l'alternative
    additive à son paramètre `withCollectionId`. Ignoré pour tout autre op
    (une arête secondaire y est de toute façon rejetée à la sauvegarde,
    app.pipelines.config_validation)."""
    incoming = [e.from_ for e in edges if e.to == node_id and e.role == "secondary"]
    if len(incoming) > 1:
        raise ValueError(f"node '{node_id}' has more than one secondary incoming edge")
    return incoming[0] if incoming else None


def _compile_filter(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformFilterParams.model_validate(params)
    return f"SELECT * FROM {_qi(input_view)} WHERE ({p.expr})"


def _compile_select(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformSelectParams.model_validate(params)
    cols = ", ".join(
        f"{_qi(src)} AS {_qi(dst)}" if dst else _qi(src) for src, dst in p.columns.items()
    )
    return f"SELECT {cols} FROM {_qi(input_view)}"


def _compile_derive(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformDeriveParams.model_validate(params)
    return f"SELECT *, ({p.expr}) AS {_qi(p.column)} FROM {_qi(input_view)}"


def _compile_aggregate(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformAggregateParams.model_validate(params)
    group_cols = ", ".join(_qi(c) for c in p.groupBy)
    metric_cols = ", ".join(f"({expr}) AS {_qi(name)}" for name, expr in p.metrics.items())
    select_cols = ", ".join(filter(None, [group_cols, metric_cols]))
    group_clause = f" GROUP BY {group_cols}" if group_cols else ""
    return f"SELECT {select_cols} FROM {_qi(input_view)}{group_clause}"


def _compile_join(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_columns: list[str] | None = None,
    join_columns: list[str] | None = None,
) -> str:
    p = TransformJoinParams.model_validate(params)
    assert join_view is not None, "transform.join requires join_view"
    assert input_columns is not None and join_columns is not None
    for side, cols in (("principale", input_columns), ("secondaire", join_columns)):
        if p.on not in cols:
            raise PipelineRuntimeError(
                f"transform.join : clé {p.on!r} absente de l'entrée {side} (colonnes : {cols})"
            )
    right = [c for c in join_columns if c not in (p.on, "geometry")]
    out_names = [f"{p.rightPrefix}{c}" if c in input_columns else c for c in right]
    clash = [n for n in out_names if n in input_columns]
    if clash:
        raise PipelineRuntimeError(
            f"transform.join : colonne(s) de sortie déjà présente(s) : {clash} "
            "— changer rightPrefix"
        )
    join_kw = "LEFT JOIN" if p.how == "left" else "JOIN"
    right_sel = "".join(f", o.{_qi(c)} AS {_qi(n)}" for c, n in zip(right, out_names, strict=True))
    return (
        f"SELECT t.*{right_sel} FROM {_qi(input_view)} t {join_kw} {_qi(join_view)} o "
        f"ON t.{_qi(p.on)} = o.{_qi(p.on)}"
    )


def _compile_buffer(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformBufferParams.model_validate(params)
    if p.unit == "native":
        return (
            f"SELECT * EXCLUDE (geometry), ST_Buffer(geometry, {p.distance}) AS geometry "
            f"FROM {_qi(input_view)}"
        )
    assert input_srid is not None, "transform.buffer(unit='meters') requires input_srid"
    src = f"'EPSG:{input_srid}'"
    # Tampon en mètres RÉELS (AUD-005) : EPSG:3857 dilate les distances de 1/cos(lat)
    # (100 m -> 66 m à 49°N). On projette chaque ligne en azimutal équidistant centré sur
    # le centroïde de sa géométrie (PROJ dynamique par ligne, exact au centre), on bufferise,
    # puis on revient au CRS source. always_xy=true : cf. plan Global Constraints.
    # Centre arrondi au degré : DuckDB reconstruit l'objet PROJ pour chaque CRS distinct
    # (centre exact par ligne : 10 000 points en 20 s au lieu de 4 s) ; décentrage <= ~80 km
    # -> erreur d'échelle aeqd ~ (d/R)^2/6 < 3e-5 (3 cm pour 1 000 m).
    # ponytail: précision dégradée pour une géométrie de plusieurs centaines de km
    # d'étendue ; passer à un tampon géodésique par sommet si le besoin apparaît.
    aeqd = (
        "printf('+proj=aeqd +lat_0=%d +lon_0=%d +x_0=0 +y_0=0 +datum=WGS84 +units=m "
        "+no_defs', round(ST_Y(__gs_c))::INT, round(ST_X(__gs_c))::INT)"
    )
    return (
        f"SELECT * EXCLUDE (geometry, __gs_aeqd), "
        f"ST_Transform(ST_Buffer(ST_Transform(geometry, {src}, __gs_aeqd, true), "
        f"{p.distance}), __gs_aeqd, {src}, true) AS geometry "
        f"FROM (SELECT * EXCLUDE (__gs_c), {aeqd} AS __gs_aeqd FROM ("
        f"SELECT *, ST_Centroid(ST_Transform(geometry, {src}, 'EPSG:4326', true)) AS __gs_c "
        f"FROM {_qi(input_view)}))"
    )


def _compile_reproject(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformReprojectParams.model_validate(params)
    if not input_srid:
        raise PipelineRuntimeError(
            "transform.reproject : SRID d'entrée inconnu — déclarer le SRID source avec "
            "transform.setSrid avant de reprojeter"
        )
    return (
        f"SELECT * EXCLUDE (geometry), "
        f"ST_Transform(geometry, 'EPSG:{input_srid}', '{p.targetCrs}', true) AS geometry "
        f"FROM {_qi(input_view)}"
    )


# AUD-129 : GEOS lève une TopologyException sur une entrée invalide (nœud papillon) ;
# `ST_MakeValid` en amont de l'intersection évite d'échouer le run entier.
_VALID_T = "ST_MakeValid(t.geometry)"
_VALID_O = "ST_MakeValid(o.geometry)"


def _guarded(view: str, mode: str) -> str:
    """Source d'une jointure selon `invalidGeometry` : `repair` = vue telle quelle."""
    if mode == "repair":
        return _qi(view)
    ok = "ST_IsValid(geometry)"
    if mode == "error":
        ok = f"CASE WHEN {ok} THEN true ELSE error('géométrie invalide dans {view}')::BOOLEAN END"
    return f"(SELECT * FROM {_qi(view)} WHERE {ok})"


def _compile_intersection(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformIntersectionParams.model_validate(params)
    assert join_view is not None, "transform.intersection requires join_view"
    join_kw = "LEFT JOIN" if p.how == "left" else "JOIN"
    geom_expr = (
        "t.geometry" if p.outputGeometry == "left" else f"ST_Intersection({_VALID_T}, {_VALID_O})"
    )
    return (
        f"SELECT t.* EXCLUDE (geometry), {geom_expr} AS geometry "
        f"FROM {_guarded(input_view, p.invalidGeometry)} t "
        f"{join_kw} {_guarded(join_view, p.invalidGeometry)} o "
        f"ON ST_Intersects(t.geometry, o.geometry)"
    )


def _compile_count_within(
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
    p = TransformCountWithinParams.model_validate(params)
    assert join_view is not None, "transform.countWithin requires join_view"
    clash = [n for n in (p.countColumn, "__gs_rid") if n in (input_columns or [])]
    if clash:
        raise PipelineRuntimeError(
            f"transform.countWithin : colonne(s) de sortie déjà présente(s) en entrée : {clash}"
        )
    if p.predicate == "intersects":
        predicate_expr = "ST_Intersects(t.geometry, o.geometry)"
    else:  # contains
        predicate_expr = "ST_Contains(o.geometry, t.geometry)"
    # Regroupement par identifiant de ligne, jamais GROUP BY ALL : deux lignes d'entrée
    # identiques restent deux lignes (AUD-077, patron de transform.spatialRelator).
    return (
        f"WITH __gs_b AS {numbered(_qi(input_view), _RID, input_order)}, "
        f"__gs_c AS (SELECT t.{_RID} AS rid, COUNT(o.geometry) AS n FROM __gs_b t "
        f"LEFT JOIN {_qi(join_view)} o ON {predicate_expr} GROUP BY t.{_RID}) "
        f"SELECT b.* EXCLUDE ({_RID}), c.n AS {_qi(p.countColumn)} "
        f"FROM __gs_b b JOIN __gs_c c ON c.rid = b.{_RID}"
    )


def _compile_h3_aggregate(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformH3AggregateParams.model_validate(params)
    h3_expr = (
        f"h3_latlng_to_cell(ST_Y(ST_Centroid(geometry)), "
        f"ST_X(ST_Centroid(geometry)), {p.resolution})"
    )
    select_parts = [
        f"{h3_expr} AS h3Cell",
        f"ST_GeomFromText(h3_cell_to_boundary_wkt({h3_expr})) AS geometry",
    ]
    metric_cols = ", ".join(f"({expr}) AS {_qi(name)}" for name, expr in p.metrics.items())
    if metric_cols:
        select_parts.append(metric_cols)
    return f"SELECT {', '.join(select_parts)} FROM {_qi(input_view)} GROUP BY h3Cell"


def _compile_merge(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformMergeParams.model_validate(params)  # forme seulement, aucun autre champ à lire
    assert join_view is not None, "transform.merge requires join_view"
    return f"SELECT * FROM {_qi(input_view)} UNION ALL BY NAME SELECT * FROM {_qi(join_view)}"


def _compile_scale_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformScaleGeometryParams.model_validate(params)
    return (
        f"SELECT * EXCLUDE (geometry), ST_Scale(geometry, {p.xs}, {p.ys}) AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_swap_coordinates(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformSwapCoordinatesParams.model_validate(params)  # forme seulement, aucun champ
    return (
        f"SELECT * EXCLUDE (geometry), ST_FlipCoordinates(geometry) AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_translate_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformTranslateGeometryParams.model_validate(params)
    return (
        f"SELECT * EXCLUDE (geometry), (CASE WHEN ST_HasZ(geometry) THEN error("
        f"'transform.translateGeometry: 3D geometry not supported (ST_Translate "
        f"corrupts Z coordinates in this DuckDB spatial version)') "
        f"ELSE ST_Translate(geometry, {p.dx}, {p.dy}) END) AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_rotate_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformRotateGeometryParams.model_validate(params)
    centered = "ST_Translate(geometry, -ST_X(ST_Centroid(geometry)), -ST_Y(ST_Centroid(geometry)))"
    rotated = f"ST_Rotate({centered}, {p.radians})"
    recentered = (
        f"ST_Translate({rotated}, ST_X(ST_Centroid(geometry)), ST_Y(ST_Centroid(geometry)))"
    )
    return (
        f"SELECT * EXCLUDE (geometry), (CASE WHEN ST_HasZ(geometry) THEN error("
        f"'transform.rotateGeometry: 3D geometry not supported (ST_Translate "
        f"corrupts Z coordinates in this DuckDB spatial version)') "
        f"ELSE {recentered} END) AS geometry FROM {_qi(input_view)}"
    )


def _compile_create_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformCreateGeometryParams.model_validate(params)
    escaped_wkt = p.wkt.replace("'", "''")
    return (
        f"SELECT COLUMNS(c -> lower(c) <> 'geometry'), "
        f"ST_GeomFromText('{escaped_wkt}') AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_round_coordinates(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformRoundCoordinatesParams.model_validate(params)
    grid = p.gridSize
    if p.unit == "meters":
        # Grille : « au moins aussi fin que demandé » — conversion conservatrice.
        grid = conservative_native_length(
            p.gridSize, require_srid(input_srid, "transform.roundCoordinates")
        )
    return (
        f"SELECT * EXCLUDE (geometry), ST_ReducePrecision(geometry, {grid!r}) AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_concat_coordinates(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformConcatCoordinatesParams.model_validate(params)
    return (
        f"SELECT COLUMNS(c -> lower(c) <> 'geometry'), "
        f"ST_Point({_qi(p.xColumn)}, {_qi(p.yColumn)}) AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_extract_coordinates(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExtractCoordinatesParams.model_validate(params)
    return (
        f"SELECT *, ST_X(geometry) AS {_qi(p.xColumn)}, ST_Y(geometry) AS {_qi(p.yColumn)} "
        f"FROM {_qi(input_view)}"
    )


def _compile_extract_elevation(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExtractElevationParams.model_validate(params)
    return f"SELECT *, ST_Z(geometry) AS {_qi(p.column)} FROM {_qi(input_view)}"


def _compile_extract_dimension(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExtractDimensionParams.model_validate(params)
    return (
        f"SELECT *, (CASE WHEN ST_HasZ(geometry) THEN 3 ELSE 2 END) AS {_qi(p.column)} "
        f"FROM {_qi(input_view)}"
    )


def _compile_count_vertices(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformCountVerticesParams.model_validate(params)
    return f"SELECT *, ST_NPoints(geometry) AS {_qi(p.column)} FROM {_qi(input_view)}"


def _compile_extract_srid(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExtractSridParams.model_validate(params)
    assert input_srid is not None, "transform.extractSrid requires input_srid"
    return f"SELECT *, {input_srid} AS {_qi(p.column)} FROM {_qi(input_view)}"


def _compile_set_srid(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformSetSridParams.model_validate(params)  # forme seulement, lu par _output_srid_set_srid
    return f"SELECT * FROM {_qi(input_view)}"


def _compile_reproject_attribute(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformReprojectAttributeParams.model_validate(params)
    point_expr = f"ST_Point({_qi(p.xColumn)}, {_qi(p.yColumn)})"
    transformed = f"ST_Transform({point_expr}, '{p.sourceCrs}', '{p.targetCrs}', true)"
    return (
        f"SELECT * EXCLUDE ({_qi(p.xColumn)}, {_qi(p.yColumn)}), "
        f"ST_X({transformed}) AS {_qi(p.xColumn)}, ST_Y({transformed}) AS {_qi(p.yColumn)} "
        f"FROM {_qi(input_view)}"
    )


def _compile_format_coordinates(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformFormatCoordinatesParams.model_validate(params)
    src = _qi(p.sourceColumn)
    if p.format == "decimalDegrees":
        expr = f"ROUND({src}, {p.precision})"
    else:
        total_seconds = f"ROUND(abs({src}) * 3600, {p.precision})"
        deg = f"CAST(floor({total_seconds} / 3600) AS INTEGER)"
        minutes = f"CAST(floor(({total_seconds} - {deg} * 3600) / 60) AS INTEGER)"
        seconds = f"({total_seconds} - {deg} * 3600 - {minutes} * 60)"
        sign = f"CASE WHEN {src} < 0 THEN '-' ELSE '' END"
        expr = f"{sign} || printf('%d°%d''%.{p.precision}f\"', {deg}, {minutes}, {seconds})"
    return f"SELECT *, ({expr}) AS {_qi(p.targetColumn)} FROM {_qi(input_view)}"


def _compile_bulk_remove_attributes(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformBulkRemoveAttributesParams.model_validate(params)
    escaped = p.pattern.replace("'", "''")
    return f"SELECT COLUMNS(c -> NOT regexp_matches(c, '{escaped}')) FROM {_qi(input_view)}"


def _compile_bulk_rename_attributes(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformBulkRenameAttributesParams.model_validate(params)
    escaped_pattern = p.pattern.replace("'", "''")
    escaped_replacement = p.replacement.replace("'", "''")
    return (
        f"SELECT COLUMNS(c -> NOT regexp_matches(c, '{escaped_pattern}')), "
        f"COLUMNS('{escaped_pattern}') AS '{escaped_replacement}' "
        f"FROM {_qi(input_view)}"
    )


def _compile_scan_schema(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformScanSchemaParams.model_validate(params)  # forme seulement, aucun champ
    return f"SELECT column_name, column_type FROM (DESCRIBE {_qi(input_view)})"


def _compile_explode_list(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExplodeListParams.model_validate(params)
    col = _qi(p.column)
    return f"SELECT * EXCLUDE ({col}), UNNEST({col}) AS {col} FROM {_qi(input_view)}"


def _compile_explode_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformExplodeGeometryParams.model_validate(params)  # forme seulement, aucun champ
    return (
        f"SELECT * EXCLUDE (geometry), unnest(ST_Dump(geometry)).geom AS geometry "
        f"FROM {_qi(input_view)}"
    )


def _compile_centroid(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformCentroidParams.model_validate(params)  # forme seulement, aucun champ
    return f"SELECT * EXCLUDE (geometry), ST_Centroid(geometry) AS geometry FROM {_qi(input_view)}"


def _compile_convex_hull(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformConvexHullParams.model_validate(params)  # forme seulement, aucun champ
    return (
        f"SELECT * EXCLUDE (geometry), ST_ConvexHull(geometry) AS geometry FROM {_qi(input_view)}"
    )


def _compile_simplify(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformSimplifyParams.model_validate(params)
    fn = "ST_SimplifyPreserveTopology" if p.preserveTopology else "ST_Simplify"
    if p.unit == "native":
        return (
            f"SELECT * EXCLUDE (geometry), {fn}(geometry, {p.tolerance}) AS geometry "
            f"FROM {_qi(input_view)}"
        )
    srid = require_srid(input_srid, "transform.simplify")
    return metric_geometry_select(_qi(input_view), srid, f"{fn}(__gs_m, {p.tolerance})")


def _compile_bounding_geometry(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformBoundingGeometryParams.model_validate(params)
    fn = "ST_Envelope" if p.mode == "envelope" else "ST_MinimumRotatedRectangle"
    return f"SELECT * EXCLUDE (geometry), {fn}(geometry) AS geometry FROM {_qi(input_view)}"


def _compile_expose_attributes(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformExposeAttributesParams.model_validate(params)
    col = _qi(p.column)
    return f"SELECT * EXCLUDE ({col}), {col}.* FROM {_qi(input_view)}"


def _compile_validate_attributes(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_columns: list[str] | None = None,
    join_columns: list[str] | None = None,
) -> str:
    p = TransformValidateAttributesParams.model_validate(params)
    outputs = [
        r for r in (p.nonNullResultColumn, p.notBlankResultColumn, p.uniqueResultColumn) if r
    ]
    clash = [c for c in outputs if c in (input_columns or [])]
    if clash or len(set(outputs)) != len(outputs):
        raise PipelineRuntimeError(
            f"transform.validateAttributes : colonne(s) de résultat en collision : "
            f"{clash or outputs}"
        )
    extra_cols = []
    if p.nonNullColumns and p.nonNullResultColumn:
        checks = " AND ".join(f"{_qi(c)} IS NOT NULL" for c in p.nonNullColumns)
        extra_cols.append(f"({checks}) AS {_qi(p.nonNullResultColumn)}")
    if p.notBlankColumns and p.notBlankResultColumn:
        checks = " AND ".join(
            f"coalesce(trim(CAST({_qi(c)} AS VARCHAR)), '') <> ''" for c in p.notBlankColumns
        )
        extra_cols.append(f"({checks}) AS {_qi(p.notBlankResultColumn)}")
    if p.uniqueColumns and p.uniqueResultColumn:
        partition = ", ".join(_qi(c) for c in p.uniqueColumns)
        any_null = " OR ".join(f"{_qi(c)} IS NULL" for c in p.uniqueColumns)
        extra_cols.append(
            f"(CASE WHEN {any_null} THEN NULL "
            f"ELSE COUNT(*) OVER (PARTITION BY {partition}) = 1 END) "
            f"AS {_qi(p.uniqueResultColumn)}"
        )
    return f"SELECT *, {', '.join(extra_cols)} FROM {_qi(input_view)}"


def sort_keys(params: dict[str, Any], *, input_view: str, alias: str = "") -> list[str]:
    """Clés ORDER BY de transform.sort ; `alias` qualifie les colonnes (ordre hérité, DATA-02)."""
    p = TransformSortParams.model_validate(params)
    q = f"{alias}." if alias else ""
    order_parts = []
    if p.bySpatialHilbert:
        # ST_Hilbert(geom GEOMETRY, bounds BOX_2D) -> UINTEGER (signature
        # vérifiée empiriquement contre un DuckDB spatial réel, v1.5.5 :
        # duckdb_functions() liste bien un overload (GEOMETRY, BOX_2D), comme
        # supposé au design). Mais ST_Extent_Agg(geometry) renvoie une
        # GEOMETRY (l'enveloppe convexe/rectangle en géométrie), PAS un
        # BOX_2D — il faut la repasser par ST_Extent() pour obtenir le type
        # BOX_2D attendu par ce second paramètre (écart réel au texte du
        # brief, qui supposait ST_Extent_Agg directement utilisable comme
        # bounds).
        order_parts.append(
            f"ST_Hilbert({q}geometry, (SELECT ST_Extent(ST_Extent_Agg(geometry)) "
            f"FROM {_qi(input_view)}))"
        )
    order_parts += [f"{q}{_qi(k.column)} {k.direction.upper()}" for k in p.by]
    return order_parts


def sort_columns(params: dict[str, Any]) -> set[str]:
    p = TransformSortParams.model_validate(params)
    return {k.column for k in p.by} | ({"geometry"} if p.bySpatialHilbert else set())


def _compile_sort(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_order: OrderArg = None,
    join_order: OrderArg = None,
) -> str:
    keys = sort_keys(params, input_view=input_view, alias=STABLE_SRC)
    return (
        f"SELECT {STABLE_SRC}.* FROM {_qi(input_view)} {STABLE_SRC} "
        f"ORDER BY {', '.join(keys)}, {stable_order(input_order)}"
    )


def _compile_detect_changes(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_columns: list[str] | None = None,
    join_columns: list[str] | None = None,
) -> str:
    p = TransformDetectChangesParams.model_validate(params)
    assert join_view is not None, "transform.detectChanges requires join_view"
    assert input_columns is not None and join_columns is not None
    if p.statusColumn in (*input_columns, *join_columns):
        raise PipelineRuntimeError(
            f"transform.detectChanges : colonne de statut {p.statusColumn!r} déjà présente"
        )
    keys = ", ".join(_qi(k) for k in p.keyColumns)
    any_null = " OR ".join(f"{_qi(k)} IS NULL" for k in p.keyColumns)
    null_t = " OR ".join(f"t.{_qi(k)} IS NULL" for k in p.keyColumns)
    null_o = " OR ".join(f"o.{_qi(k)} IS NULL" for k in p.keyColumns)
    common_cols = [c for c in input_columns if c in join_columns and c not in p.keyColumns]
    key_join = " AND ".join(f"t.{_qi(k)} = o.{_qi(k)}" for k in p.keyColumns)
    if common_cols:
        diff_expr = " OR ".join(f"t.{_qi(c)} IS DISTINCT FROM o.{_qi(c)}" for c in common_cols)
    else:
        diff_expr = "FALSE"
    # Sentinelles de présence : tester la clé elle-même est faux (une clé NULL ne joint
    # jamais ; seule la 1re clé d'un jeu composite était testée — D13-02). Une clé NULL
    # n'est jamais rapprochée : chaque côté sort seul en `invalid` (AUD-080), jamais
    # `inserted` + `deleted`.
    status_expr = (
        "CASE "
        f"WHEN (t.__gs_present AND ({null_t})) OR (o.__gs_present AND ({null_o})) "
        "THEN 'invalid' "
        "WHEN t.__gs_present IS NULL THEN 'inserted' "
        "WHEN o.__gs_present IS NULL THEN 'deleted' "
        f"WHEN {diff_expr} THEN 'updated' "
        "ELSE 'unchanged' END"
    )
    # Schéma « après » : o.c si la ligne existe après, sinon t.c (deleted) quand la colonne
    # existe avant, sinon NULL. Sans ces colonnes l'upsert de writer.collection écrivait
    # des lignes vides (AUD-007).
    data_select = ", ".join(
        f"CASE WHEN o.__gs_present IS NULL THEN "
        f"{'t.' + _qi(c) if c in input_columns else 'NULL'} "
        f"ELSE o.{_qi(c)} END AS {_qi(c)}"
        for c in join_columns
    )

    def side(view: str) -> str:
        # Clé dupliquée d'un côté : le FULL JOIN multiplierait les lignes en silence
        # (AUD-080) — le nœud échoue. `__gs_dup` est référencé par le WHERE final pour
        # que DuckDB ne l'élague pas.
        return (
            f"(SELECT *, TRUE AS __gs_present, "
            f"CASE WHEN count(*) OVER (PARTITION BY {keys}) > 1 AND NOT ({any_null}) "
            f"THEN error('transform.detectChanges : clé dupliquée') END AS __gs_dup "
            f"FROM {_qi(view)})"
        )

    return (
        f"SELECT {data_select}, ({status_expr}) AS {_qi(p.statusColumn)} "
        f"FROM {side(input_view)} t "
        f"FULL OUTER JOIN {side(join_view)} o "
        f"ON {key_join} AND NOT ({null_t}) AND NOT ({null_o}) "
        f"WHERE coalesce(t.__gs_dup, o.__gs_dup) IS NULL"
    )


def _compile_merge_children(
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
    p = TransformMergeChildrenParams.model_validate(params)
    assert join_view is not None, "transform.mergeChildren requires join_view"
    assert join_columns is not None
    if p.childrenColumn in (input_columns or []):
        raise PipelineRuntimeError(
            f"transform.mergeChildren : colonne {p.childrenColumn!r} déjà présente en entrée"
        )
    child_cols = [c for c in join_columns if c != p.childOn]
    struct_fields = ", ".join(f"{_qi(c)} := o.{_qi(c)}" for c in child_cols)
    # FILTER + COALESCE(..., []) : un parent sans enfant reçoit [] (pas [{...: NULL}]).
    # DATA-02 : enfants triés sur leur propre struct (ordre total ; ex-aequo = identiques).
    kid = f"struct_pack({struct_fields})"
    children_expr = (
        f"COALESCE(list({kid} ORDER BY {kid}) FILTER (WHERE o.{_qi(p.childOn)} IS NOT NULL), [])"
    )
    # Regroupement par identifiant de ligne (AUD-077) : deux parents identiques restent deux.
    return (
        f"WITH __gs_b AS {numbered(_qi(input_view), _RID, input_order)}, "
        f"__gs_c AS (SELECT t.{_RID} AS rid, {children_expr} AS kids FROM __gs_b t "
        f"LEFT JOIN {_qi(join_view)} o ON t.{_qi(p.parentOn)} = o.{_qi(p.childOn)} "
        f"GROUP BY t.{_RID}) "
        f"SELECT b.* EXCLUDE ({_RID}), c.kids AS {_qi(p.childrenColumn)} "
        f"FROM __gs_b b JOIN __gs_c c ON c.rid = b.{_RID}"
    )


def _compile_map_schema(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
    input_columns: list[str] | None = None,
    join_columns: list[str] | None = None,
) -> str:
    p = TransformMapSchemaParams.model_validate(params)
    assert input_columns is not None
    select_parts = [
        f"{_qi(c)}" if c in input_columns else f"NULL AS {_qi(c)}" for c in p.targetColumns
    ]
    return f"SELECT {', '.join(select_parts)} FROM {_qi(input_view)}"


def _compile_snap_to_layer(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    p = TransformSnapToLayerParams.model_validate(params)
    assert join_view is not None, "transform.snapToLayer requires join_view"
    # AUD-006 : la référence est réduite à UNE géométrie (union) pour conserver la
    # cardinalité de l'entrée ; référence vide -> NULL -> on garde la géométrie d'origine.
    ref = f"WITH ref AS (SELECT ST_Union_Agg(geometry) AS g FROM {_qi(join_view)}) "
    if p.unit == "native":
        return (
            f"{ref}SELECT t.* EXCLUDE (geometry), "
            f"COALESCE(ST_Snap(t.geometry, ref.g, {p.tolerance}), t.geometry) AS geometry "
            f"FROM {_qi(input_view)} t CROSS JOIN ref"
        )
    srid = require_srid(input_srid, "transform.snapToLayer")
    # La référence est d'abord rognée à la fenêtre (degrés, conservatrice) de la ligne : seule
    # la part voisine est reprojetée (M1 revue T11). Ligne non accrochée : géométrie d'origine
    # intacte ; accrochée : le sommet repart sur la référence par un second ST_Snap natif de
    # 1e-9° (l'aller-retour aeqd le laisse à ~1e-14° de la cible, jamais exactement dessus).
    src = f"'EPSG:{srid}'"
    window = f"ST_Transform(__gs_win, 'EPSG:4326', {src}, true)"
    skip = "geometry IS NULL OR ST_IsEmpty(geometry) OR __gs_ref IS NULL"
    joined = f"(SELECT t.*, ref.g AS __gs_ref FROM {_qi(input_view)} t CROSS JOIN ref)"
    clipped = (
        f"(SELECT *, CASE WHEN {skip} THEN NULL "
        f"ELSE ST_Intersection(__gs_ref, {window}) END AS __gs_rc "
        f"FROM {with_degree_window(with_aeqd(joined, srid), p.tolerance)})"
    )
    snapped = (
        f"(SELECT *, CASE WHEN __gs_rc IS NULL OR ST_IsEmpty(__gs_rc) THEN NULL ELSE "
        f"ST_Snap(ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true), "
        f"ST_Transform(__gs_rc, {src}, __gs_aeqd, true), {p.tolerance}) END AS __gs_s "
        f"FROM {clipped})"
    )
    return (
        f"{ref}SELECT * EXCLUDE (geometry, __gs_ref, __gs_g4, __gs_aeqd, __gs_win, __gs_rc, "
        f"__gs_s, __gs_ms), CASE WHEN __gs_s IS NULL OR ST_AsWKB(__gs_s) = __gs_ms THEN geometry "
        f"ELSE ST_Snap(ST_Transform(__gs_s, __gs_aeqd, {src}, true), __gs_rc, 1e-9) "
        f"END AS geometry "
        f"FROM (SELECT *, ST_AsWKB(ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true)) "
        f"AS __gs_ms FROM {snapped})"
    )


def _compile_resolve_overlaps(
    params: dict[str, Any],
    *,
    input_view: str,
    join_view: str | None = None,
    input_srid: int | None = None,
) -> str:
    TransformResolveOverlapsParams.model_validate(params)  # forme seulement, aucun champ
    return (
        # DATA-02 : listes triées (WKB) — le noeud/polygonize ne dépend plus du parallélisme.
        f"WITH agg AS (SELECT list(geometry ORDER BY ST_AsWKB(geometry)) AS geoms "
        f"FROM {_qi(input_view)}), "
        f"noded AS (SELECT ST_Node(ST_Collect(geoms)) AS n FROM agg), "
        f"edges AS (SELECT UNNEST(ST_Dump(n)).geom AS g FROM noded), "
        f"edge_list AS (SELECT list(g ORDER BY ST_AsWKB(g)) AS glist FROM edges) "
        f"SELECT UNNEST(ST_Dump(ST_Polygonize(glist))).geom AS geometry FROM edge_list"
    )


def compile_transform_sql(
    op: str,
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
    from app.pipelines.ops.contracts import OPERATIONS

    contract = OPERATIONS.get(op)
    if contract is None or contract.compile is None:
        raise ValueError(f"'{op}' is not a transform op")
    kwargs: dict[str, Any] = {
        "input_view": input_view,
        "join_view": join_view,
        "input_srid": input_srid,
    }
    if contract.needs_columns:
        kwargs["input_columns"] = input_columns
        kwargs["join_columns"] = join_columns
    if contract.needs_order:
        kwargs["input_order"] = input_order
        kwargs["join_order"] = join_order
    return contract.compile(params, **kwargs)


def _output_srid_reproject(
    params: dict[str, Any],
    *,
    op: str,
    input_srid: int,
    join_srid: int | None = None,
) -> int:
    p = TransformReprojectParams.model_validate(params)
    return int(p.targetCrs.rsplit(":", 1)[1])


def _output_srid_reconcile_join(
    params: dict[str, Any],
    *,
    op: str,
    input_srid: int,
    join_srid: int | None = None,
) -> int:
    assert join_srid is not None, f"{op} requires join_srid"
    if input_srid != join_srid:
        raise ValueError(
            f"'{op}': input CRS (EPSG:{input_srid}) and joined collection CRS "
            f"(EPSG:{join_srid}) differ — insert transform.reproject first"
        )
    return input_srid


def _output_srid_h3_aggregate(
    params: dict[str, Any],
    *,
    op: str,
    input_srid: int,
    join_srid: int | None = None,
) -> int:
    if input_srid != 4326:
        raise ValueError(
            f"'transform.h3Aggregate' requires EPSG:4326 input (got EPSG:{input_srid}) "
            "— insert transform.reproject first"
        )
    return 4326


def _output_srid_set_srid(
    params: dict[str, Any],
    *,
    op: str,
    input_srid: int,
    join_srid: int | None = None,
) -> int:
    p = TransformSetSridParams.model_validate(params)
    return p.targetSrid


def transform_output_srid(
    op: str,
    params: dict[str, Any],
    *,
    input_srid: int,
    join_srid: int | None = None,
) -> int:
    """SRID de sortie d'un nœud transform, calculé sans connexion DuckDB
    (pur, comme compile_transform_sql). Lève ValueError si les deux entrées
    d'une op spatiale binaire ne partagent pas le même CRS — design §2/§3.3/
    §3.4/§3.5 : aucune réconciliation implicite, jamais un résultat spatial
    silencieusement faux. runtime.py convertit ce ValueError en
    PipelineRuntimeError avant de le laisser remonter."""
    from app.pipelines.ops.contracts import OPERATIONS

    contract = OPERATIONS.get(op)
    if contract is None or contract.output_srid is None:
        return input_srid  # passthrough — comportement déjà existant, aucune
        # branche d'erreur pour un op inconnu, contrairement à
        # compile_transform_sql.
    return contract.output_srid(params, op=op, input_srid=input_srid, join_srid=join_srid)
