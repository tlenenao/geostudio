# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501
"""Widget « Analyse » (ARC-25) : un outil d'analyse spatiale = UNE op de pipeline
(`OperationContract`) appliquée à un dataset, sans nouveau moteur ni SQL propre à l'analyse.

Le service synthétise un mini-pipeline `reader.collection -> transform.<op> [-> select -> writer]` et le
confie au runtime de pipeline, dont le reader lit le lac GeoParquet PAR LE MÊME CHEMIN que
`POST /collections/{id}/aggregate` (`_dedup_cte`) : colonnes sensibles retirées (GAP-22), refus fail-closed
d'une collection à limites géographiques (GAP-27), `can(read)` ; mêmes bornes DuckDB (mémoire, threads,
temp, `open_connection`) ; sortie éphémère = `preview_pipeline` (durée bornée), sortie collection =
`create_empty_collection` (quotas, `data.manage`) puis `writer.collection` (`can(write)`, validation,
audit). Aucun nouveau chemin de lecture."""

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analytics.aggregate import MAX_FILTER_LENGTH, UnknownAggregateField, inline_where
from app.audit.writer import write_audit
from app.auth.dependency import is_raster_enabled, is_routing_enabled
from app.collections.introspection import (
    ColumnInfo,
    Introspector,
    TableInfo,
    hide_sensitive_columns,
)
from app.collections.provisioning import create_empty_collection
from app.collections.schemas import EmptyCollectionColumn
from app.configs.schemas import PipelineEdge, PipelineNode, PipelinePayload
from app.filter_values import split_in_values
from app.input_model import InputModel
from app.pipelines import compiler
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops import proximity
from app.pipelines.ops import routing as routing_op
from app.pipelines.ops.routing import CostingName
from app.pipelines.runtime import preview_pipeline, run_pipeline
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.routing.client import MAX_CONTOUR_MINUTES, MAX_CONTOURS
from app.settings import get_settings
from app.users.models import User

EPHEMERAL_MAX_FEATURES = 5000
# Sortie collection : exécutée dans la requête HTTP, donc loin des 6 h d'un run de pipeline.
COLLECTION_TIMEOUT_S = 300
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,58}$")
_JS_MAX_INT = 2**53 - 1
_RESERVED_COLUMNS = {"id", "tenant_id", "geom", "geometry"}
_SQL_TYPE = {
    "string": "text",
    "enum": "text",
    "integer": "bigint",
    "number": "double precision",
    "boolean": "boolean",
    "date": "date",
    "datetime": "timestamptz",
}
_MULTI = {
    "Point": "MultiPoint",
    "MultiPoint": "MultiPoint",
    "LineString": "MultiLineString",
    "MultiLineString": "MultiLineString",
    "Polygon": "MultiPolygon",
    "MultiPolygon": "MultiPolygon",
}


class AnalysisError(Exception):
    """Entrée invalide (422) — jamais un 500."""


def max_features() -> int:
    """Plafond d'entités d'une collection analysable (borne de coût, hors timeout DuckDB)."""
    return get_settings().core_analysis_max_features


# --- paramètres propres à chaque outil (schéma + aide pour le widget et le MCP) -----------------------


class BufferArgs(BaseModel):
    distance: float = Field(..., gt=0, le=1_000_000, description="Rayon du tampon.")
    unit: Literal["meters", "native"] = Field(
        "meters",
        description="meters = en mètres réels (projection azimutale locale par entité) ; native = unité du CRS.",
    )


class NoArgs(BaseModel):
    pass


class IntersectionArgs(BaseModel):
    outputGeometry: Literal["left", "intersection"] = Field(
        "intersection", description="Géométrie rendue : la zone commune, ou la géométrie d'origine."
    )


class CountWithinArgs(BaseModel):
    countColumn: str = Field("count", description="Nom de la colonne de comptage ajoutée.")
    predicate: Literal["intersects", "contains"] = Field(
        "intersects",
        description="intersects = touche ou recouvre ; contains = l'autre jeu est contenu.",
    )


class DissolveArgs(BaseModel):
    groupBy: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Champs de regroupement ; vide = tout fusionner.",
    )


class SimplifyArgs(BaseModel):
    tolerance: float = Field(..., gt=0, description="Tolérance de simplification (voir unit).")
    unit: Literal["meters", "native"] = Field(
        "meters",
        description="meters = en mètres réels ; native = unité du CRS.",
    )
    preserveTopology: bool = Field(True, description="Évite les auto-intersections.")


class BoundingArgs(BaseModel):
    mode: Literal["envelope", "orientedRectangle"] = Field(
        "envelope", description="Boîte alignée aux axes ou rectangle orienté minimal."
    )


class ReprojectArgs(BaseModel):
    targetCrs: str = Field(..., pattern=r"^EPSG:\d+$", description="CRS cible, ex. EPSG:2154.")


_ZonalStat = Literal["count", "min", "max", "mean", "sum", "std"]


def _default_zonal_stats() -> list[_ZonalStat]:
    return ["count", "mean", "min", "max"]


class ZonalStatsArgs(BaseModel):
    rasterItemId: str = Field(
        ..., min_length=1, title="Raster", description="Raster (COG hébergé) à résumer."
    )
    band: int = Field(1, ge=1, title="Bande", description="Bande du raster.")
    stats: list[_ZonalStat] = Field(
        default_factory=_default_zonal_stats,
        title="Statistiques",
        min_length=1,
        max_length=6,
        description="Statistiques, séparées par des virgules : count, min, max, mean, sum, std.",
    )


class JoinAttributesArgs(BaseModel):
    predicate: Literal["intersects", "within", "contains", "dwithin"] = Field(
        "intersects",
        title="Relation",
        description="intersects = touche ou recouvre ; within = contenue dans ; contains = contient ; "
        "dwithin = à moins de la distance donnée.",
    )
    distance: float | None = Field(
        None,
        gt=0,
        le=1_000_000,
        title="Distance (m)",
        description="Pour dwithin seulement, en mètres.",
    )
    how: Literal["left", "inner"] = Field(
        "left",
        title="Entités sans correspondance",
        description="left = gardées (attributs vides) ; inner = retirées.",
    )
    match: Literal["first", "largestOverlap", "all"] = Field(
        "first",
        title="Plusieurs correspondances",
        description="first = la première ; largestOverlap = la plus grande surface commune ; "
        "all = une ligne par correspondance.",
    )
    prefix: str = Field(
        "join_",
        pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,30}$",
        title="Préfixe",
        description="Préfixe des champs rapportés du second jeu.",
    )

    @model_validator(mode="after")
    def _distance_for_dwithin(self) -> "JoinAttributesArgs":
        if (self.predicate == "dwithin") != (self.distance is not None):
            raise ValueError("distance est requise pour dwithin, et seulement pour lui")
        return self


class IsochroneArgs(BaseModel):
    minutes: list[float] = Field(
        ...,
        min_length=1,
        max_length=MAX_CONTOURS,
        title="Durées (minutes)",
        description=f"1 à {MAX_CONTOURS} durées de trajet, séparées par des virgules (ex. 5, 10, 15 ; "
        f"au plus {MAX_CONTOUR_MINUTES} min).",
    )
    costing: CostingName = Field("auto", title="Mode", description="auto = voiture.")

    @model_validator(mode="after")
    def _bounds(self) -> "IsochroneArgs":
        if any(not 0 < m <= MAX_CONTOUR_MINUTES for m in self.minutes):
            raise ValueError(f"durées attendues entre 0 et {MAX_CONTOUR_MINUTES} minutes")
        return self


class NearestArgs(BaseModel):
    count: int = Field(
        1, ge=1, le=10, title="Nombre de voisins", description="Une ligne par voisin trouvé."
    )
    maxDistance: float = Field(
        10_000,
        gt=0,
        le=1_000_000,
        title="Distance maximale (m)",
        description="Au-delà, l'entité est gardée sans voisin (champs vides).",
    )
    prefix: str = Field(
        "near_",
        pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,30}$",
        title="Préfixe",
        description="Préfixe des champs rapportés du second jeu.",
    )


class DensityArgs(BaseModel):
    resolution: int = Field(
        8,
        ge=4,
        le=10,
        title="Finesse",
        description="Taille des hexagones (H3) : 4 = environ 45 km de large, 8 = 1 km, 10 = 130 m.",
    )


class ClusterArgs(BaseModel):
    distance: float = Field(
        ...,
        gt=0,
        le=1_000_000,
        title="Distance (m)",
        description="Distance maximale entre deux points voisins d'un groupe, en mètres.",
    )
    minPoints: int = Field(
        5,
        ge=2,
        le=100,
        title="Taille minimale",
        description="Nombre de points, lui compris, à cette distance pour former un groupe.",
    )


def _join_added(a: BaseModel, other: TableInfo | None) -> list[tuple[str, str]]:
    assert other is not None
    return [
        (f"{a.prefix}{c.name}", _SQL_TYPE[c.type])  # type: ignore[attr-defined]
        for c in _prop_columns(other)
        if c.type in _SQL_TYPE
    ]


@dataclass(frozen=True)
class AnalysisTool:
    name: str
    label: str
    help: str
    op: str  # op de pipeline (OperationContract)
    args: type[BaseModel]
    needs_other: bool = False
    # (géométrie source -> type de géométrie de la collection de sortie) ; None = non déterminable
    out_geometry: Callable[[str | None], str | None] = lambda g: _MULTI.get(g or "")
    op_params: Callable[[BaseModel], dict[str, Any]] = lambda a: a.model_dump()
    # colonnes propriétés conservées en sortie (None = toutes) et colonnes ajoutées
    keep: Callable[[BaseModel, list[str]], list[str]] = lambda a, cols: cols
    added: Callable[[BaseModel, TableInfo | None], list[tuple[str, str]]] = lambda a, o: []
    # aperçu éphémère borné par l'op elle-même (routage : PREVIEW_ROWS origines) ; None = aucun
    preview_cap: int | None = None
    # CRS exigé par l'op : l'entrée y est reprojetée si besoin
    input_srid: int | None = None
    # écarte les entités sans géométrie, dont l'op ferait un groupe à part
    needs_geometry: bool = False
    # capacité d'instance optionnelle (outil absent du catalogue et refusé si éteinte)
    enabled: Callable[[], bool] = lambda: True


_POLYGON = lambda g: "MultiPolygon"  # noqa: E731
_POINT = lambda g: "Point"  # noqa: E731

TOOLS: dict[str, AnalysisTool] = {
    t.name: t
    for t in [
        AnalysisTool(
            "buffer",
            "Tampon",
            "Zone tampon autour de chaque entité (distance en mètres par défaut).",
            "transform.buffer",
            BufferArgs,
            out_geometry=_POLYGON,
        ),
        AnalysisTool(
            "intersection",
            "Intersection",
            "Découpe les entités par un second jeu de données : ne garde que ce qui l'intersecte.",
            "transform.intersection",
            IntersectionArgs,
            needs_other=True,
            op_params=lambda a: {**a.model_dump(), "how": "inner"},
        ),
        AnalysisTool(
            "spatialJoin",
            "Sélection par localisation",
            "Garde les entités qui intersectent un second jeu (jointure spatiale sur le prédicat « intersecte » ; "
            "les attributs du second jeu ne sont pas rapportés).",
            "transform.intersection",
            NoArgs,
            needs_other=True,
            op_params=lambda a: {"how": "inner", "outputGeometry": "left"},
        ),
        AnalysisTool(
            "countWithin",
            "Comptage par entité",
            "Compte, pour chaque entité, les entités d'un second jeu qui l'intersectent ou qu'elle contient.",
            "transform.countWithin",
            CountWithinArgs,
            needs_other=True,
            added=lambda a, o: [(a.countColumn, "bigint")],  # type: ignore[attr-defined]
        ),
        AnalysisTool(
            "dissolve",
            "Fusion (dissolve)",
            "Fusionne les géométries, éventuellement par valeur d'un ou plusieurs champs.",
            "transform.aggregate",
            DissolveArgs,
            op_params=lambda a: {
                "groupBy": a.groupBy,  # type: ignore[attr-defined]
                "metrics": {"geometry": "ST_Union_Agg(geometry)"},
            },
            keep=lambda a, cols: list(a.groupBy),  # type: ignore[attr-defined]
        ),
        AnalysisTool(
            "centroid",
            "Centroïde",
            "Remplace chaque géométrie par son centre de gravité.",
            "transform.centroid",
            NoArgs,
            out_geometry=_POINT,
        ),
        AnalysisTool(
            "convexHull",
            "Enveloppe convexe",
            "Remplace chaque géométrie par son enveloppe convexe.",
            "transform.convexHull",
            NoArgs,
            out_geometry=_POLYGON,
        ),
        AnalysisTool(
            "simplify",
            "Simplification",
            "Réduit le nombre de sommets selon une tolérance.",
            "transform.simplify",
            SimplifyArgs,
        ),
        AnalysisTool(
            "boundingGeometry",
            "Boîte englobante",
            "Remplace chaque géométrie par sa boîte englobante.",
            "transform.boundingGeometry",
            BoundingArgs,
            out_geometry=_POLYGON,
        ),
        AnalysisTool(
            "reproject",
            "Reprojection",
            "Change le système de coordonnées des géométries.",
            "transform.reproject",
            ReprojectArgs,
        ),
        AnalysisTool(
            "zonalStats",
            "Statistiques raster par zone",
            "Résume une bande d'un raster sous chaque polygone (au plus 1 000 polygones) : "
            "une colonne zonal_<statistique> par statistique demandée.",
            "transform.zonalStats",
            ZonalStatsArgs,
            op_params=lambda a: {
                "itemId": a.rasterItemId,  # type: ignore[attr-defined]
                "band": a.band,  # type: ignore[attr-defined]
                "stats": a.stats,  # type: ignore[attr-defined]
            },
            added=lambda a, o: [
                (f"zonal_{s}", "double precision")
                for s in dict.fromkeys(a.stats)  # type: ignore[attr-defined]
            ],
            enabled=is_raster_enabled,
        ),
        AnalysisTool(
            "joinAttributes",
            "Jointure spatiale",
            "Rapporte les champs d'un second jeu sur chaque entité selon leur relation spatiale "
            "(intersecte, contenue, contient, à moins de N mètres).",
            "transform.spatialJoin",
            JoinAttributesArgs,
            needs_other=True,
            op_params=lambda a: {**a.model_dump(exclude_none=True), "outputGeometry": "left"},
            added=_join_added,
        ),
        AnalysisTool(
            "isochrone",
            "Isochrones",
            "Zone atteignable depuis chaque entité en N minutes (une ligne par durée). Aperçu : "
            f"{routing_op.PREVIEW_ROWS} premières entités ; en collection : au plus {routing_op.MAX_ROWS}.",
            "transform.isochrone",
            IsochroneArgs,
            out_geometry=_POLYGON,
            added=lambda a, o: [
                ("contour_minutes", "double precision"),
                ("routing_status", "text"),
            ],
            preview_cap=routing_op.PREVIEW_ROWS,
            enabled=is_routing_enabled,
        ),
        AnalysisTool(
            "nearest",
            "Plus proche équipement",
            "Rapporte sur chaque entité les champs des entités les plus proches d'un second jeu, avec "
            "leur distance en mètres (à vol d'oiseau).",
            "transform.nearest",
            NearestArgs,
            needs_other=True,
            added=lambda a, o: [
                *_join_added(a, o),
                ("nearest_distance", "double precision"),
                ("nearest_rank", "bigint"),
            ],
        ),
        AnalysisTool(
            "density",
            "Densité",
            "Compte les entités par hexagone d'une grille régulière (H3).",
            "transform.h3Aggregate",
            DensityArgs,
            out_geometry=_POLYGON,
            op_params=lambda a: {**a.model_dump(), "metrics": {"count": "count(*)"}},
            keep=lambda a, cols: [],
            added=lambda a, o: [("h3Cell", "bigint"), ("count", "bigint")],
            input_srid=4326,
            needs_geometry=True,
        ),
        AnalysisTool(
            "cluster",
            "Regroupement",
            "Repère les groupes d'entités proches : cluster_id donne le numéro du groupe, vide pour "
            f"une entité isolée. Au plus {proximity.MAX_CLUSTER_POINTS} entités.",
            "transform.cluster",
            ClusterArgs,
            added=lambda a, o: [("cluster_id", "bigint")],
        ),
    ]
}


def tool_catalog() -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "label": t.label,
            "help": t.help,
            "needsOtherCollection": t.needs_other,
            "paramsSchema": t.args.model_json_schema(),
        }
        for t in TOOLS.values()
        if t.enabled()
    ]


# --- exécution ----------------------------------------------------------------------------------------


class AnalysisRequest(InputModel):
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)
    otherCollectionId: str | None = None
    output: Literal["ephemeral", "collection"] = "ephemeral"
    title: str | None = Field(
        None, min_length=1, description="Titre de la collection créée (output=collection)."
    )
    limit: int = Field(1000, ge=1, le=EPHEMERAL_MAX_FEATURES)
    # Restreint l'entrée (sélection sur la carte, filtres d'une source) ; mêmes clés que
    # POST /collections/{id}/aggregate (`champ`, `champ__in`, `champ__gte`…). Emprise en WGS84.
    # Borne : une sélection de 1 000 identifiants (UUID compris) tient dans un seul `__in`.
    filters: dict[str, Annotated[str, Field(max_length=MAX_FILTER_LENGTH)]] = Field(
        default_factory=dict
    )
    bbox: tuple[float, float, float, float] | None = None
    geomIntersects: dict[str, Any] | None = None


def _prop_columns(info: TableInfo) -> list[ColumnInfo]:
    skip = {info.pk_column, "tenant_id", info.geometry_column}
    return [c for c in info.columns if c.name not in skip]


def _validate(
    req: AnalysisRequest, info: TableInfo, other: TableInfo | None, feature_count: int | None
) -> tuple[AnalysisTool, BaseModel]:
    tool = TOOLS.get(req.tool)
    if tool is None or not tool.enabled():
        raise AnalysisError(
            f"outil inconnu '{req.tool}' (disponibles : {', '.join(n for n, t in TOOLS.items() if t.enabled())})"
        )
    try:
        args = tool.args.model_validate(req.params)
    except ValidationError as exc:
        raise AnalysisError(
            f"paramètres invalides pour '{tool.name}' : {exc.errors()[0]['msg']}"
        ) from exc
    if tool.needs_other and not req.otherCollectionId:
        raise AnalysisError(f"'{tool.name}' exige otherCollectionId (second jeu de données)")
    if not tool.needs_other and req.otherCollectionId:
        raise AnalysisError(f"'{tool.name}' n'accepte pas otherCollectionId")
    if info.geometry_column is None:
        raise AnalysisError("la collection n'a pas de géométrie")
    if other is not None and other.geometry_column is None:
        raise AnalysisError("la seconde collection n'a pas de géométrie")
    visible = {c.name for c in _prop_columns(info)}
    for field in getattr(args, "groupBy", []):
        if field not in visible:
            raise AnalysisError(f"champ de regroupement inconnu ou non lisible : '{field}'")
    kept = tool.keep(args, sorted(visible))
    for cc, _type in tool.added(args, other):
        if not _IDENT.match(cc) or cc in _RESERVED_COLUMNS or cc in kept:
            raise AnalysisError(f"nom de colonne ajoutée invalide ou déjà utilisé : '{cc}'")
    if feature_count is not None and feature_count > max_features():
        raise AnalysisError(
            f"collection trop volumineuse pour l'analyse ({feature_count} > {max_features()} entités)"
        )
    if req.output == "collection" and not req.title:
        raise AnalysisError("title est obligatoire avec output=collection")
    return tool, args


def _srids(
    tool: AnalysisTool, op_params: dict[str, Any], info: TableInfo, other: TableInfo | None
) -> int:
    try:
        return compiler.transform_output_srid(
            tool.op,
            op_params,
            input_srid=tool.input_srid or info.srid or 4326,
            join_srid=(other.srid or 4326) if other else None,
        )
    except ValueError as exc:
        raise AnalysisError(str(exc)) from exc


def _payload(
    tool: AnalysisTool,
    op_params: dict[str, Any],
    req: AnalysisRequest,
    *,
    source_id: str,
    out_srid: int,
    keep_columns: list[str] | None,
    target_collection_id: str | None,
    where: str | None = None,
    source_srid: int = 4326,
) -> tuple[PipelinePayload, str]:
    params = dict(op_params)
    if tool.needs_other:
        params["withCollectionId"] = req.otherCollectionId
    nodes = [
        PipelineNode(
            id="r1", kind="reader", op="reader.collection", params={"collectionId": source_id}
        ),
    ]
    if tool.needs_geometry:
        where = " AND ".join(filter(None, ["NOT ST_IsEmpty(geometry)", where]))
    if where is not None:  # après le reader : les champs masqués n'y sont déjà plus
        nodes.append(
            PipelineNode(id="f1", kind="transform", op="transform.filter", params={"expr": where})
        )
    if tool.input_srid not in (None, source_srid):
        nodes.append(
            PipelineNode(
                id="p1",
                kind="transform",
                op="transform.reproject",
                params={"targetCrs": f"EPSG:{tool.input_srid}"},
            )
        )
    nodes.append(PipelineNode(id="t1", kind="transform", op=tool.op, params=params))
    last = "t1"

    def chain(node: PipelineNode) -> None:
        nonlocal last
        nodes.append(node)
        last = node.id

    if target_collection_id is not None:
        if keep_columns is not None:
            chain(
                PipelineNode(
                    id="t2",
                    kind="transform",
                    op="transform.select",
                    params={"columns": {c: None for c in [*keep_columns, "geometry"]}},
                )
            )
        chain(
            PipelineNode(
                id="w1",
                kind="writer",
                op="writer.collection",
                params={"collectionId": target_collection_id, "mode": "append"},
            )
        )
    elif out_srid != 4326:  # le widget carte attend du WGS84
        chain(
            PipelineNode(
                id="t2",
                kind="transform",
                op="transform.reproject",
                params={"targetCrs": "EPSG:4326"},
            )
        )
    result_node = last
    if target_collection_id is None:
        # PipelinePayload exige un writer : l'aperçu s'arrête avant lui (up_to), il n'est jamais exécuté.
        nodes.append(
            PipelineNode(
                id="w0",
                kind="writer",
                op="writer.export",
                params={"format": "geojson", "key": "analysis"},
            )
        )
    edges = []
    prev = "r1"
    for n in nodes[1:]:
        edges.append(
            PipelineEdge.model_validate({"id": f"e_{prev}_{n.id}", "from": prev, "to": n.id})
        )
        prev = n.id
    return PipelinePayload(nodes=nodes, edges=edges), result_node


def run_analysis(
    session: Session,
    *,
    user: User,
    source: Any,
    other: Any | None,
    req: AnalysisRequest,
    introspect: Introspector,
    masked_source: frozenset[str],
    masked_other: frozenset[str],
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    base_uri: str,
    apply_ddl: Callable[[Session, str], None] | None = None,
) -> dict[str, Any]:
    """`source`/`other` = lignes Collection déjà autorisées en lecture par l'appelant (porte REST
    `get_collection_for_read`, comme /aggregate). Lève AnalysisError (422) ou PipelineRuntimeError."""
    info = hide_sensitive_columns(introspect(session, source.table_name), sorted(masked_source))
    other_info = (
        hide_sensitive_columns(introspect(session, other.table_name), sorted(masked_other))
        if other is not None
        else None
    )
    counts = [
        c for c in (source.feature_count, getattr(other, "feature_count", None)) if c is not None
    ]
    tool, args = _validate(req, info, other_info, max(counts) if counts else None)
    op_params = tool.op_params(args)
    out_srid = _srids(tool, op_params, info, other_info)
    try:
        # Le reader renomme toujours la géométrie en `geometry`.
        where = inline_where(
            replace(info, geometry_column="geometry"),
            filters=req.filters,
            bbox=req.bbox,
            geom_intersects=req.geomIntersects,
        )
    except UnknownAggregateField as exc:
        raise AnalysisError(f"filtre invalide : {exc.message}") from exc

    if req.output == "collection":
        require_privilege(session, user, Privilege.DATA_MANAGE.value)
        geom_type = tool.out_geometry(info.geometry_type)
        if geom_type is None:
            raise AnalysisError(
                "type de géométrie de sortie indéterminé (couche source mixte) : sortie collection impossible"
            )
        keep = [
            c.name
            for c in _prop_columns(info)
            if c.type in _SQL_TYPE and c.name not in _RESERVED_COLUMNS
        ]
        keep = tool.keep(args, keep)
        by_name = {c.name: c for c in info.columns}
        columns = [
            EmptyCollectionColumn(name=n, sqlType=_SQL_TYPE[by_name[n].type])  # type: ignore[arg-type]
            for n in keep
        ] + [EmptyCollectionColumn(name=n, sqlType=t) for n, t in tool.added(args, other_info)]  # type: ignore[arg-type]
        assert apply_ddl is not None
        target = create_empty_collection(
            session,
            tenant_id=user.tenant_id,
            owner_id=user.id,
            title=req.title or "",
            columns=columns,
            geometry_type=geom_type,  # type: ignore[arg-type]
            srid=out_srid,
            introspect=introspect,
            apply_ddl=apply_ddl,
        )
        payload, _ = _payload(
            tool,
            op_params,
            req,
            source_id=source.id,
            out_srid=out_srid,
            keep_columns=[*keep, *[n for n, _t in tool.added(args, other_info)]],
            target_collection_id=target.id,
            where=where,
            source_srid=info.srid or 4326,
        )
        stats = run_pipeline(
            session,
            payload=payload,
            tenant_id=user.tenant_id,
            user=user,
            endpoint_url=endpoint_url,
            access_key=access_key,
            secret_key=secret_key,
            base_uri=base_uri,
            max_seconds=COLLECTION_TIMEOUT_S,
        )
        written = next(s.rowCount for s in stats if s.op == "writer.collection")
        session.execute(
            text("UPDATE collections SET feature_count = :n WHERE id = :id"),
            {"n": written, "id": target.id},
        )
        write_audit(
            session,
            tenant_id=user.tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="analysis.run",
            object_type="collection",
            object_id=target.id,
            payload={
                "tool": tool.name,
                "source": source.id,
                "other": req.otherCollectionId,
                "rows": written,
            },
        )
        return {
            "tool": tool.name,
            "output": "collection",
            "collectionId": target.id,
            "rowCount": written,
            "srid": out_srid,
        }

    payload, last = _payload(
        tool,
        op_params,
        req,
        source_id=source.id,
        out_srid=out_srid,
        keep_columns=None,
        target_collection_id=None,
        where=where,
        source_srid=info.srid or 4326,
    )
    rows = preview_pipeline(
        session=session,
        payload=payload,
        tenant_id=user.tenant_id,
        user=user,
        up_to=last,
        endpoint_url=endpoint_url,
        access_key=access_key,
        secret_key=secret_key,
        base_uri=base_uri,
        limit=req.limit + 1,
    )
    truncated = len(rows) > req.limit
    if tool.preview_cap is not None:
        # Entrée connue par sa sélection, sinon par la collection ; un autre filtre laisse le doute.
        selected = req.filters.get(f"{info.pk_column}__in")
        known = len(set(split_in_values(selected))) if selected else source.feature_count
        reached = len({row.get(info.pk_column) for row in rows}) >= tool.preview_cap
        truncated |= reached and (known is None or known > tool.preview_cap)
    features = []
    for row in rows[: req.limit]:
        geometry = row.pop("geometry", None)
        # Un entier au-delà de 2^53 (h3Cell) serait arrondi par JSON.parse : rendu en texte.
        props = {
            k: str(v) if isinstance(v, int) and abs(v) > _JS_MAX_INT else v for k, v in row.items()
        }
        features.append({"type": "Feature", "geometry": geometry, "properties": props})
    return {
        "tool": tool.name,
        "output": "ephemeral",
        "srid": 4326,
        "truncated": truncated,
        "featureCollection": {"type": "FeatureCollection", "features": features},
    }


__all__ = [
    "TOOLS",
    "AnalysisError",
    "AnalysisRequest",
    "PipelineRuntimeError",
    "run_analysis",
    "tool_catalog",
]
