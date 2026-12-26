# SPDX-License-Identifier: Apache-2.0
"""Contrat unique par op de pipeline (schéma/moteur/licence/modèle
d'exécution/compilateur/règle de SRID de sortie) — design
docs/archive/v0/superpowers/specs/2026-09-16-operation-contract-design.md.

Remplace, pour les 19 op de pipeline déjà livrées, les 5 structures
parallèles indexées par nom d'op qui existaient jusqu'ici
(app.pipelines.ops.schemas::OP_PARAMS/OP_KINDS/BINARY_OPS,
app.pipelines.compiler::compile_transform_sql/transform_output_srid) : le
registre OPERATIONS (construit ci-dessous) devient la seule source, ces
structures en deviennent des vues dérivées, définies dans CE module (pas
dans ops/schemas.py — un import circulaire réel l'interdit, cf. Écarts au
texte de la spec du plan).

Règle non négociable, vérifiée à la CONSTRUCTION de chaque contrat (donc à
chaque import de ce module, pas seulement par un test dédié) :
généralisation de la décision SP-15d déjà en vigueur pour QGIS — un moteur
copyleft (is_copyleft=True) exige un modèle d'exécution sidecar, jamais de
bindings in-process."""

import importlib.util
from collections.abc import Iterable
from dataclasses import replace
from types import ModuleType
from typing import Any

from pydantic import BaseModel

from app.auth.dependency import (
    is_pipeline_experimental_ops_enabled,
    is_pipeline_file_io_enabled,
    is_raster_enabled,
)
from app.pipelines import compiler as _compiler
from app.pipelines import http_call_runtime as _http_call
from app.pipelines.ops import (
    attrs,
    cloudfiles,
    dbio,
    gdal_readers,
    geometry,
    messaging,
    mongodb,
    proximity,
    quality,
    raster_processing,
    srid_join_topojson,
    subpipeline,
)
from app.pipelines.ops import database as _database
from app.pipelines.ops import execute as _execute
from app.pipelines.ops import filtering as _filtering
from app.pipelines.ops import geocode as _geocode
from app.pipelines.ops import raster as _raster
from app.pipelines.ops import routing as _routing
from app.pipelines.ops import wfs as _wfs
from app.pipelines.ops.operation_contract import OperationContract
from app.pipelines.ops.schemas import (
    ReaderCollectionParams,
    ReaderConnectorBlobParams,
    ReaderConnectorMssqlParams,
    ReaderConnectorOracleParams,
    ReaderConnectorPostgresParams,
    ReaderConnectorRestParams,
    ReaderFileParams,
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
    TransformDensifyParams,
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
    TransformHttpCallParams,
    TransformIntersectionParams,
    TransformJoinParams,
    TransformMapSchemaParams,
    TransformMergeChildrenParams,
    TransformMergeParams,
    TransformMinimumBoundingCircleParams,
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
    TransformTriangulateParams,
    TransformValidateAttributesParams,
    WriterCollectionParams,
    WriterDatasetParams,
    WriterExportParams,
    WriterFileParams,
)
from app.pipelines.units import metric_execute

# Registre « socle » (ops livrées avant la fermeture FME 2026-10-15) : figé, les nouvelles
# ops vivent dans un module de voie (cf. LANE_MODULES ci-dessous), jamais ici.
_BASE_OPERATIONS: dict[str, OperationContract] = {
    "reader.collection": OperationContract(
        op="reader.collection",
        kind="reader",
        params_schema=ReaderCollectionParams,
    ),
    "transform.filter": OperationContract(
        op="transform.filter",
        kind="transform",
        params_schema=TransformFilterParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_filter,
    ),
    "transform.select": OperationContract(
        op="transform.select",
        kind="transform",
        params_schema=TransformSelectParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_select,
    ),
    "transform.derive": OperationContract(
        op="transform.derive",
        kind="transform",
        params_schema=TransformDeriveParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_derive,
    ),
    "transform.aggregate": OperationContract(
        op="transform.aggregate",
        kind="transform",
        params_schema=TransformAggregateParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_aggregate,
    ),
    "transform.join": OperationContract(
        op="transform.join",
        kind="transform",
        params_schema=TransformJoinParams,
        accepts_secondary_input=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_join,
        needs_columns=True,
    ),
    "transform.buffer": OperationContract(
        op="transform.buffer",
        kind="transform",
        params_schema=TransformBufferParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_buffer,
    ),
    "transform.reproject": OperationContract(
        op="transform.reproject",
        kind="transform",
        params_schema=TransformReprojectParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_reproject,
        output_srid=_compiler._output_srid_reproject,
    ),
    "transform.intersection": OperationContract(
        op="transform.intersection",
        kind="transform",
        params_schema=TransformIntersectionParams,
        accepts_secondary_input=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_intersection,
        output_srid=_compiler._output_srid_reconcile_join,
    ),
    "transform.countWithin": OperationContract(
        op="transform.countWithin",
        kind="transform",
        params_schema=TransformCountWithinParams,
        accepts_secondary_input=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_count_within,
        needs_columns=True,
        needs_order=True,
        output_srid=_compiler._output_srid_reconcile_join,
    ),
    "transform.h3Aggregate": OperationContract(
        op="transform.h3Aggregate",
        kind="transform",
        params_schema=TransformH3AggregateParams,
        engine="duckdb",
        engine_license="MIT (DuckDB) + Apache-2.0 (extension communautaire h3)",
        compile=_compiler._compile_h3_aggregate,
        output_srid=_compiler._output_srid_h3_aggregate,
    ),
    "transform.bulkRemoveAttributes": OperationContract(
        op="transform.bulkRemoveAttributes",
        kind="transform",
        params_schema=TransformBulkRemoveAttributesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_bulk_remove_attributes,
    ),
    "transform.bulkRenameAttributes": OperationContract(
        op="transform.bulkRenameAttributes",
        kind="transform",
        params_schema=TransformBulkRenameAttributesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_bulk_rename_attributes,
    ),
    "transform.scanSchema": OperationContract(
        op="transform.scanSchema",
        kind="transform",
        params_schema=TransformScanSchemaParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_scan_schema,
    ),
    "writer.collection": OperationContract(
        op="writer.collection",
        kind="writer",
        params_schema=WriterCollectionParams,
    ),
    "writer.export": OperationContract(
        op="writer.export",
        kind="writer",
        params_schema=WriterExportParams,
    ),
    "writer.dataset": OperationContract(
        op="writer.dataset",
        kind="writer",
        params_schema=WriterDatasetParams,
    ),
    "reader.connector.rest": OperationContract(
        op="reader.connector.rest",
        kind="reader",
        params_schema=ReaderConnectorRestParams,
    ),
    "reader.connector.postgres": OperationContract(
        op="reader.connector.postgres",
        kind="reader",
        params_schema=ReaderConnectorPostgresParams,
    ),
    "reader.connector.mssql": OperationContract(
        op="reader.connector.mssql",
        kind="reader",
        params_schema=ReaderConnectorMssqlParams,
    ),
    "reader.connector.oracle": OperationContract(
        op="reader.connector.oracle",
        kind="reader",
        params_schema=ReaderConnectorOracleParams,
    ),
    "reader.connector.blob": OperationContract(
        op="reader.connector.blob",
        kind="reader",
        params_schema=ReaderConnectorBlobParams,
        # Écart au brief de Task 15 (même écart, même rationale que Task
        # 12/13/14) : aucun des 6 autres readers déjà livrés
        # (rest/postgres/mssql/oracle) ne pose
        # `engine`/`engine_license` sur son OperationContract — ces deux
        # champs ne sont utilisés que par les transforms DuckDB dans ce
        # registre (vérifié par grep sur ce module, aucune autre occurrence
        # de `engine_license` dans app.pipelines). Rester cohérent avec les 6
        # lecteurs existants plutôt qu'introduire une exception isolée.
    ),
    "transform.merge": OperationContract(
        op="transform.merge",
        kind="transform",
        params_schema=TransformMergeParams,
        accepts_secondary_input=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_merge,
        output_srid=_compiler._output_srid_reconcile_join,
    ),
    "transform.scaleGeometry": OperationContract(
        op="transform.scaleGeometry",
        kind="transform",
        params_schema=TransformScaleGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_scale_geometry,
    ),
    "transform.swapCoordinates": OperationContract(
        op="transform.swapCoordinates",
        kind="transform",
        params_schema=TransformSwapCoordinatesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_swap_coordinates,
    ),
    "transform.translateGeometry": OperationContract(
        op="transform.translateGeometry",
        kind="transform",
        params_schema=TransformTranslateGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_translate_geometry,
    ),
    "transform.rotateGeometry": OperationContract(
        op="transform.rotateGeometry",
        kind="transform",
        params_schema=TransformRotateGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_rotate_geometry,
    ),
    "transform.createGeometry": OperationContract(
        op="transform.createGeometry",
        kind="transform",
        params_schema=TransformCreateGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_create_geometry,
    ),
    "transform.roundCoordinates": OperationContract(
        op="transform.roundCoordinates",
        kind="transform",
        params_schema=TransformRoundCoordinatesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_round_coordinates,
    ),
    "transform.concatCoordinates": OperationContract(
        op="transform.concatCoordinates",
        kind="transform",
        params_schema=TransformConcatCoordinatesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_concat_coordinates,
    ),
    "transform.extractCoordinates": OperationContract(
        op="transform.extractCoordinates",
        kind="transform",
        params_schema=TransformExtractCoordinatesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_extract_coordinates,
    ),
    "transform.extractElevation": OperationContract(
        op="transform.extractElevation",
        kind="transform",
        params_schema=TransformExtractElevationParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_extract_elevation,
    ),
    "transform.extractDimension": OperationContract(
        op="transform.extractDimension",
        kind="transform",
        params_schema=TransformExtractDimensionParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_extract_dimension,
    ),
    "transform.countVertices": OperationContract(
        op="transform.countVertices",
        kind="transform",
        params_schema=TransformCountVerticesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_count_vertices,
    ),
    "transform.extractSrid": OperationContract(
        op="transform.extractSrid",
        kind="transform",
        params_schema=TransformExtractSridParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_extract_srid,
    ),
    "transform.setSrid": OperationContract(
        op="transform.setSrid",
        kind="transform",
        params_schema=TransformSetSridParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_set_srid,
        output_srid=_compiler._output_srid_set_srid,
    ),
    "transform.reprojectAttribute": OperationContract(
        op="transform.reprojectAttribute",
        kind="transform",
        params_schema=TransformReprojectAttributeParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_reproject_attribute,
    ),
    "transform.formatCoordinates": OperationContract(
        op="transform.formatCoordinates",
        kind="transform",
        params_schema=TransformFormatCoordinatesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_format_coordinates,
    ),
    "transform.explodeList": OperationContract(
        op="transform.explodeList",
        kind="transform",
        params_schema=TransformExplodeListParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_explode_list,
    ),
    "transform.explodeGeometry": OperationContract(
        op="transform.explodeGeometry",
        kind="transform",
        params_schema=TransformExplodeGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_explode_geometry,
    ),
    "transform.centroid": OperationContract(
        op="transform.centroid",
        kind="transform",
        params_schema=TransformCentroidParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_centroid,
    ),
    "transform.convexHull": OperationContract(
        op="transform.convexHull",
        kind="transform",
        params_schema=TransformConvexHullParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_convex_hull,
    ),
    "transform.simplify": OperationContract(
        op="transform.simplify",
        kind="transform",
        params_schema=TransformSimplifyParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_simplify,
    ),
    "transform.boundingGeometry": OperationContract(
        op="transform.boundingGeometry",
        kind="transform",
        params_schema=TransformBoundingGeometryParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_bounding_geometry,
    ),
    "transform.exposeAttributes": OperationContract(
        op="transform.exposeAttributes",
        kind="transform",
        params_schema=TransformExposeAttributesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_expose_attributes,
    ),
    "transform.validateAttributes": OperationContract(
        op="transform.validateAttributes",
        kind="transform",
        params_schema=TransformValidateAttributesParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_validate_attributes,
        needs_columns=True,
    ),
    "transform.sort": OperationContract(
        op="transform.sort",
        kind="transform",
        params_schema=TransformSortParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_sort,
        needs_order=True,  # ex-aequo des clés départagés par l'ordre amont (sortie stable)
    ),
    "transform.detectChanges": OperationContract(
        op="transform.detectChanges",
        kind="transform",
        params_schema=TransformDetectChangesParams,
        accepts_secondary_input=True,
        needs_columns=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_detect_changes,
    ),
    "transform.mergeChildren": OperationContract(
        op="transform.mergeChildren",
        kind="transform",
        params_schema=TransformMergeChildrenParams,
        accepts_secondary_input=True,
        needs_columns=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_merge_children,
        needs_order=True,
    ),
    "transform.mapSchema": OperationContract(
        op="transform.mapSchema",
        kind="transform",
        params_schema=TransformMapSchemaParams,
        needs_columns=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_map_schema,
    ),
    "transform.snapToLayer": OperationContract(
        op="transform.snapToLayer",
        kind="transform",
        params_schema=TransformSnapToLayerParams,
        accepts_secondary_input=True,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_snap_to_layer,
        output_srid=_compiler._output_srid_reconcile_join,
    ),
    "transform.resolveOverlaps": OperationContract(
        op="transform.resolveOverlaps",
        kind="transform",
        params_schema=TransformResolveOverlapsParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_compiler._compile_resolve_overlaps,
    ),
    "transform.triangulate": OperationContract(
        op="transform.triangulate",
        kind="transform",
        params_schema=TransformTriangulateParams,
        engine="shapely",
        engine_license="BSD-3-Clause (Shapely)",
        execute=_execute._execute_triangulate,
    ),
    "transform.densify": OperationContract(
        op="transform.densify",
        kind="transform",
        params_schema=TransformDensifyParams,
        engine="shapely",
        engine_license="BSD-3-Clause (Shapely)",
        execute=metric_execute("transform.densify", _execute._execute_densify, keep_untouched=True),
        needs_runtime_context=True,
    ),
    "transform.minimumBoundingCircle": OperationContract(
        op="transform.minimumBoundingCircle",
        kind="transform",
        params_schema=TransformMinimumBoundingCircleParams,
        engine="shapely",
        engine_license="BSD-3-Clause (Shapely)",
        execute=_execute._execute_minimum_bounding_circle,
    ),
    "reader.file": OperationContract(
        op="reader.file",
        kind="reader",
        params_schema=ReaderFileParams,
        enabled_when=is_pipeline_file_io_enabled,
    ),
    "writer.file": OperationContract(
        op="writer.file",
        kind="writer",
        params_schema=WriterFileParams,
        enabled_when=is_pipeline_file_io_enabled,
    ),
    # Voie M (ARC vague 4) : params définis dans le module de chaque op (fichiers neufs).
    "transform.geocode": OperationContract(
        op="transform.geocode",
        kind="transform",
        params_schema=_geocode.TransformGeocodeParams,
        engine="python",
        engine_license="Apache-2.0 (httpx) ; BAN/Géoplateforme (Etalab 2.0) ou Nominatim (ODbL)",
        execute=_geocode.execute_geocode,
        needs_runtime_context=True,
        output_srid=_geocode._output_srid,
    ),
    # Voie P (ARC-34, ADR 0025) : routage Valhalla, params dans ops/routing.py (fichier neuf).
    "transform.isochrone": OperationContract(
        op="transform.isochrone",
        kind="transform",
        params_schema=_routing.TransformIsochroneParams,
        engine="python",
        engine_license="MIT (Valhalla, service externe) ; données OSM (ODbL) de l'opérateur",
        execute=_routing.execute_isochrone,
        needs_runtime_context=True,
        output_srid=_routing._output_srid,
    ),
    "transform.route": OperationContract(
        op="transform.route",
        kind="transform",
        params_schema=_routing.TransformRouteParams,
        engine="python",
        engine_license="MIT (Valhalla, service externe) ; données OSM (ODbL) de l'opérateur",
        execute=_routing.execute_route,
        needs_runtime_context=True,
        output_srid=_routing._output_srid,
    ),
    "reader.wfs": OperationContract(
        op="reader.wfs",
        kind="reader",
        params_schema=_wfs.ReaderWfsParams,
    ),
    "reader.raster": OperationContract(
        op="reader.raster",
        kind="reader",
        params_schema=_raster.ReaderRasterParams,
        enabled_when=is_raster_enabled,
    ),
    "transform.zonalStats": OperationContract(
        op="transform.zonalStats",
        kind="transform",
        params_schema=_raster.TransformZonalStatsParams,
        engine="python",
        engine_license="BSD-3-Clause (rasterio) ; GDAL (MIT)",
        execute=_raster.execute_zonal_stats,
        needs_runtime_context=True,
        enabled_when=is_raster_enabled,
    ),
    "transform.testFilter": OperationContract(
        op="transform.testFilter",
        kind="transform",
        params_schema=_filtering.TransformTestFilterParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        execute=_filtering.execute_test_filter,
    ),
    "transform.sampler": OperationContract(
        op="transform.sampler",
        kind="transform",
        params_schema=_filtering.TransformSamplerParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_filtering.compile_sampler,
        needs_order=True,
    ),
    "transform.neighborFinder": OperationContract(
        op="transform.neighborFinder",
        kind="transform",
        params_schema=_filtering.TransformNeighborFinderParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        compile=_filtering.compile_neighbor_finder,
        needs_order=True,
        pre_check=_filtering.pre_check_neighbor_finder,
    ),
    "transform.sqlExecutor": OperationContract(
        op="transform.sqlExecutor",
        kind="transform",
        params_schema=_database.TransformSqlExecutorParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        execute=_database.execute_sql_executor,
    ),
    "transform.httpCall": OperationContract(
        op="transform.httpCall",
        kind="transform",
        params_schema=TransformHttpCallParams,
        engine="python",
        engine_license="Apache-2.0 (requests) + Apache-2.0 (dlt, pagination)",
        execute=_http_call.execute_http_call,
        needs_runtime_context=True,
    ),
}

# Couture anti-conflit (plan
# docs/archive/v0/superpowers/plans/2026-10-15-fme-fermeture-108-planned.md
# §1.2) : chaque voie déclare ses ops dans son propre module (`CONTRACTS`, + `READERS`/
# `WRITERS` agrégés par app.pipelines.registries) ; ce tuple est la seule ligne partagée.
# Un module de voie n'importe JAMAIS ce module (ni runtime/registries) au niveau module :
# cycle d'import — OperationContract vient de ops/operation_contract.py.
LANE_MODULES: tuple[ModuleType, ...] = (
    attrs,
    dbio,
    geometry,
    cloudfiles,
    messaging,
    raster_processing,
    gdal_readers,
    mongodb,
    srid_join_topojson,
    quality,
    subpipeline,
    proximity,
)


def _aggregate(
    base: dict[str, OperationContract], lanes: tuple[ModuleType, ...]
) -> dict[str, OperationContract]:
    operations = dict(base)
    for lane in lanes:
        for contract in lane.CONTRACTS:
            if contract.op in operations:
                raise ValueError(f"op '{contract.op}' déclarée deux fois ({lane.__name__})")
            operations[contract.op] = contract
    return operations


# Op « expérimentales » (lot 9, release v0.2.0) : parlent à un service tiers (messagerie,
# cloud, bases externes, OGC, routage, géocodage…) et n'ont été testées que contre des
# doubles, jamais contre le vrai service. Critère et preuve par op :
# docs/revue/2026-10-16-ops-experimentales.md. Hors CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED
# elles sont masquées du catalogue et refusées à l'écriture et à l'exécution.
EXPERIMENTAL_OPS: frozenset[str] = frozenset(
    {
        # messagerie, FTP, OGC (WMS/WCS/WFS, imageFetch, webMapTiler) : tous gradués (DATA-08)
    }
)

# Palette « Essentiels » du builder (v0.6) : ce qui couvre « fichier → carte/tableau de bord »
# sans ouvrir les 140 op. Servi par ops_catalog() (clé `essential`) au shell et aux agents MCP.
ESSENTIAL_OPS: frozenset[str] = frozenset(
    {
        "reader.collection",
        "reader.connector.rest",
        "reader.connector.postgres",
        "reader.wfs",
        "transform.filter",
        "transform.select",
        "transform.derive",
        "transform.join",
        "transform.spatialJoin",
        "transform.aggregate",
        "transform.sort",
        "transform.buffer",
        "transform.reproject",
        "transform.validateGeometry",
        "transform.geocode",
        "writer.collection",
        "writer.export",
        "writer.email",
    }
)


def _flag_experimental(operations: dict[str, OperationContract]) -> dict[str, OperationContract]:
    unknown = EXPERIMENTAL_OPS - operations.keys()
    if unknown:
        raise ValueError(f"EXPERIMENTAL_OPS référence des op inconnues : {sorted(unknown)}")
    return {
        op: replace(c, experimental=True) if op in EXPERIMENTAL_OPS else c
        for op, c in operations.items()
    }


# DATA-02 : op qui conservent les lignes (ou en filtrent) sans modifier les valeurs des
# colonnes existantes hors géométrie — l'ordre déclaré amont (transform.sort) les traverse.
# Tout ajout ici doit le vérifier dans le compilateur : une op qui réécrit une colonne lue par
# l'ordre (clé de tri, clé stable) rendrait l'ordre hérité faux.
ORDER_PRESERVING_OPS: frozenset[str] = frozenset(
    {
        "transform.assert",
        "transform.filter",
        "transform.testFilter",
        "transform.attributeRangeFilter",
        "transform.featureTypeFilter",
        "transform.geometryFilter",
        "transform.derive",
        "transform.countVertices",
        "transform.extractSrid",
        "transform.buffer",
        "transform.simplify",
        "transform.reproject",
        "transform.centroid",
        "transform.convexHull",
        "transform.roundCoordinates",
        "transform.rotateGeometry",
        "transform.scaleGeometry",
        "transform.translateGeometry",
        "transform.swapCoordinates",
        "transform.setSrid",
        "transform.removeSrid",
    }
)
# Sous-ensemble qui réécrit la géométrie : un ordre amont qui LIT la géométrie (sort
# bySpatialHilbert) n'y est pas recalculé (il le serait sur la nouvelle géométrie) mais figé —
# le runtime compile l'op sur la vue triée de son entrée et matérialise sa sortie, dont l'ordre
# d'insertion (rowid) porte alors l'ordre demandé au tri (revue T7/T8, I-A).
GEOMETRY_REWRITING_OPS: frozenset[str] = frozenset(
    {
        "transform.buffer",
        "transform.simplify",
        "transform.reproject",
        "transform.centroid",
        "transform.convexHull",
        "transform.roundCoordinates",
        "transform.rotateGeometry",
        "transform.scaleGeometry",
        "transform.translateGeometry",
        "transform.swapCoordinates",
    }
)
assert GEOMETRY_REWRITING_OPS <= ORDER_PRESERVING_OPS
# DATA-02 : op `execute` et writers dont le résultat dépend de l'ordre de lecture (octets du
# fichier, ordre des messages, dernière valeur gagnante, dernière géométrie gravée). Les op
# `compile` le déclarent elles-mêmes (`needs_order=True` dans leur contrat).
ORDER_NEEDING_OPS: frozenset[str] = frozenset(
    {
        "transform.vectorOnRaster",
        "writer.collection",  # upsert/update : la 1re occurrence d'une clé dupliquée gagne
        "writer.export",  # octets du fichier exporté
        "writer.file",
        "writer.topojson",
        "writer.ftp",
        "writer.connector.postgres.update",
        "writer.connector.postgres.delete",
        "writer.email",
        "writer.rabbitmq",
    }
)


def _flag_ordering(operations: dict[str, OperationContract]) -> dict[str, OperationContract]:
    unknown = (ORDER_PRESERVING_OPS | ORDER_NEEDING_OPS) - operations.keys()
    if unknown:
        raise ValueError(f"ordre DATA-02 : op inconnues {sorted(unknown)}")
    return {
        op: replace(
            c,
            preserves_order=c.preserves_order or op in ORDER_PRESERVING_OPS,
            needs_order=c.needs_order or op in ORDER_NEEDING_OPS,
        )
        for op, c in operations.items()
    }


OPERATIONS: dict[str, OperationContract] = _flag_ordering(
    _flag_experimental(_aggregate(_BASE_OPERATIONS, LANE_MODULES))
)
# Ops apportées par les modules de voie : les tests à liste figée comparent
# `set(...) - LANE_OPS` à la liste socle, chaque voie teste ses ops dans son propre fichier.
LANE_OPS: frozenset[str] = frozenset(OPERATIONS) - frozenset(_BASE_OPERATIONS)

OP_KINDS: dict[str, str] = {op: c.kind for op, c in OPERATIONS.items()}
OP_PARAMS: dict[str, type[BaseModel]] = {op: c.params_schema for op, c in OPERATIONS.items()}

# Op dont la seconde entrée peut venir soit d'un paramètre `withCollectionId`,
# soit d'une arête `role="secondary"` (design SP-15g §2.2/§4.2). Exporté
# (pas `_`-préfixé) : importé directement par app.pipelines.config_validation,
# même package app.pipelines, aucune frontière de couches à traverser.
BINARY_OPS: set[str] = {op for op, c in OPERATIONS.items() if c.accepts_secondary_input}


def parse_op_params(op: str, params: dict[str, Any]) -> BaseModel:
    model = OP_PARAMS.get(op)
    if model is None:
        raise ValueError(f"unknown op '{op}'")
    return model.model_validate(params)


def _user_facing_description(description: str) -> str:
    """N'expose que le premier paragraphe d'un docstring de classe (avant le
    premier saut de ligne vide) comme description utilisateur du catalogue.

    Correctif revue finale GAP-16 (Important I2) : `model_json_schema()`
    reprend tel quel le docstring Python complet d'une classe de params dans
    sa clé `description` — pour plusieurs op (les connecteurs +
    transform.merge), ce docstring contient du jargon développeur (noms de
    classes, chemins de module, renvois "design §n"/"SPnn") qui n'a rien à
    faire dans le tooltip de palette lu par
    shell/src/builder/pipeline/PipelinePalette.tsx. Le docstring de classe
    reste une documentation développeur complète (paragraphes suivants) ;
    seul le premier paragraphe — rédigé pour être compris par l'auteur d'un
    pipeline — atteint le catalogue exposé par GET /pipelines/ops."""
    return description.split("\n\n", 1)[0].strip()


def blocked_experimental_ops(ops: Iterable[str]) -> list[str]:
    """Op expérimentales parmi `ops`, triées, quand le flag est éteint (sinon [])."""
    if is_pipeline_experimental_ops_enabled():
        return []
    return sorted({op for op in ops if op in EXPERIMENTAL_OPS})


def experimental_refusal(blocked: list[str]) -> str:
    return (
        f"Opération expérimentale désactivée : {', '.join(blocked)}. Elle n'a jamais été "
        "rejouée contre le service réel ; un administrateur peut l'activer avec "
        "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=true."
    )


# DATA-08 (v0.6) : op supprimées faute de rejeu possible contre le vrai service. Une config
# stockée qui en contient une reste lisible, mais est refusée à l'écriture et à l'exécution
# avec ce remplacement conseillé (docs/revue/2026-10-16-ops-experimentales.md).
REMOVED_OPS: dict[str, str] = {
    "writer.slack": "transform.httpCall vers un webhook entrant, ou writer.email",
    "writer.trello": "transform.httpCall vers l'API REST du service",
    "writer.sns": "transform.httpCall, ou writer.rabbitmq",
    "writer.kinesis": "writer.rabbitmq",
    "reader.kinesis": "reader.connector.rest",
    "writer.servicebus": "writer.rabbitmq",
    "writer.azurequeue": "writer.rabbitmq",
    "reader.azurequeue": "reader.connector.rest",
    "reader.cloudfile": "reader.ftp, ou reader.connector.blob (s3://)",
    "transform.mcpCall": "transform.httpCall",
    "reader.arcgisonline": "reader.wfs, ou le moissonnage ArcGIS (app.harvest)",
    "reader.connector.googlesheets": "reader.connector.rest (export CSV publié)",
    "reader.ckan": "le moissonnage CKAN (app.harvest), ou reader.connector.rest",
    "reader.connector.snowflake": (
        "reader.connector.postgres (entrepôt compatible), "
        "ou un export Parquet vers s3:// lu par reader.connector.blob"
    ),
    "reader.connector.bigquery": "un export Parquet vers s3:// lu par reader.connector.blob",
    "reader.connector.databricks": "un export Parquet vers s3:// lu par reader.connector.blob",
}


def removed_ops(ops: Iterable[str]) -> list[str]:
    """Op supprimées parmi `ops`, triées."""
    return sorted({op for op in ops if op in REMOVED_OPS})


def removed_refusal(removed: list[str]) -> str:
    hints = " ; ".join(f"{op} → {REMOVED_OPS[op]}" for op in removed)
    return (
        f"Opération supprimée en v0.6 (jamais rejouable contre le vrai service) : "
        f"{', '.join(removed)}. Remplacement : {hints}."
    )


# CORE-07 : pilotes absents de l'image par défaut, apportés par l'extra `connectors`
# (image construite avec `--build-arg CORE_EXTRAS=connectors`, ou `uv sync`).
OPTIONAL_DRIVERS: dict[str, tuple[str, ...]] = {
    "reader.connector.mssql": ("pymssql",),
    "reader.connector.oracle": ("oracledb",),
    "reader.connector.blob": ("s3fs", "aiohttp"),
    "reader.mongodb": ("pymongo",),
    "writer.rabbitmq": ("pika",),
}


def _importable(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:  # paquet parent absent (a.b sans a)
        return False


def missing_drivers(ops: Iterable[str]) -> list[str]:
    """Op, triées, dont un pilote optionnel manque dans ce processus."""
    return sorted({op for op in ops for m in OPTIONAL_DRIVERS.get(op, ()) if not _importable(m)})


def missing_drivers_refusal(missing: list[str]) -> str:
    return (
        f"Pilote absent de cette image pour : {', '.join(missing)}. L'administrateur doit "
        "utiliser une image construite avec l'extra « connectors » "
        "(--build-arg CORE_EXTRAS=connectors)."
    )


def op_limits() -> dict[str, dict[str, float]]:
    """DATA-15 : bornes d'exécution par op, lues sur les constantes des modules."""
    from app.pipelines.ops import execute as py_exec
    from app.pipelines.ops import filtering, geocode, routing
    from app.pipelines.ops import geometry as geom
    from app.pipelines.ops import raster_processing as rproc
    from app.pipelines.ops.raster_processing import base as rproc_base
    from app.raster import zonal

    out: dict[str, dict[str, float]] = {}
    for op, c in OPERATIONS.items():
        if c.execute is not None and c.execute.__module__ == py_exec.__name__:
            out[op] = {
                "maxRows": py_exec.MAX_GEOMETRY_ROWS,
                "maxVertices": py_exec.MAX_GEOMETRY_VERTICES,
            }
    for c in geom.CONTRACTS:
        out[c.op] = {
            "maxFeatures": geom.MAX_FEATURES,
            "maxVertices": geom.MAX_VERTICES,
            "timeoutSeconds": geom.TIMEOUT_S,
            "maxOutputRows": geom.MAX_OUTPUT_ROWS,
        }
    # transform.intersector : faces en O(n²), borné plus bas que les autres.
    out["transform.intersector"] = {
        **out["transform.intersector"],
        "maxFeatures": geom.MAX_AREA_FEATURES,
    }
    for c in rproc.CONTRACTS:
        out[c.op] = {
            "maxRows": rproc_base.MAX_ROWS,
            "maxPixels": rproc_base.MAX_PIXELS,
            "timeoutSeconds": rproc_base.MAX_SECONDS,
        }
    for op in ("transform.route", "transform.isochrone"):
        out[op] = {"maxRows": routing.MAX_ROWS}
    out["transform.neighborFinder"] = {
        "maxRowsWithoutDistance": filtering.NEIGHBOR_FINDER_MAX_ROWS_WITHOUT_DISTANCE
    }
    out["transform.zonalStats"] = {"maxPolygons": zonal.MAX_POLYGONS}
    out["transform.nearest"] = {"maxPairs": proximity.MAX_NEAREST_PAIRS}
    out["transform.cluster"] = {
        "maxPoints": proximity.MAX_CLUSTER_POINTS,
        "maxPairs": proximity.MAX_CLUSTER_PAIRS,
    }
    out["transform.geocode"] = {"maxAddresses": geocode.MAX_ADDRESSES}
    return {op: v for op, v in out.items() if op in OPERATIONS}


def ops_catalog() -> dict[str, dict[str, Any]]:
    limits = op_limits()
    catalog: dict[str, dict[str, Any]] = {}
    for op, model in OP_PARAMS.items():
        contract = OPERATIONS[op]
        if contract.enabled_when is not None and not contract.enabled_when():
            continue
        if contract.experimental and not is_pipeline_experimental_ops_enabled():
            continue
        schema = model.model_json_schema()
        if schema.get("description"):
            schema["description"] = _user_facing_description(schema["description"])
        catalog[op] = {
            "kind": OP_KINDS[op],
            "paramsSchema": schema,
            "acceptsSecondaryInput": op in BINARY_OPS,
            "experimental": contract.experimental,
            "essential": op in ESSENTIAL_OPS,
        }
        if op in limits:
            catalog[op]["limits"] = limits[op]
    return catalog
