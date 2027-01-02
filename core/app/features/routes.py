# SPDX-License-Identifier: Apache-2.0
"""Routes OGC API Features (Part 1 lecture, Part 4 écriture).
Le repository et le scope RLS sont injectables : les tests peuvent substituer
un fake et un scope nul ; le vrai chemin est PostGIS-only."""

from datetime import UTC, datetime
from types import ModuleType
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional
from app.clock import iso_z
from app.collections.access import get_collection_for_read
from app.collections.deps import get_introspector
from app.collections.introspection import Introspector, hide_sensitive_columns
from app.collections.sensitive import unmask_for_owner
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features import analytics_routes, write_routes

# Q03 : noms réexportés (alias explicites) pour les modules et tests qui les importent
# depuis app.features.routes ; leur source est le module cité.
from app.features.analytics_routes import EXPORT_FORMATS_ITEMS as EXPORT_FORMATS_ITEMS
from app.features.analytics_routes import EXPORT_ITEMS_CAP as EXPORT_ITEMS_CAP
from app.features.analytics_routes import analytics_sql as analytics_sql
from app.features.conformance import announced
from app.features.deps import get_analytics_base_uri as get_analytics_base_uri
from app.features.deps import get_duckdb_connection_factory as get_duckdb_connection_factory
from app.features.deps import get_export_job_starter as get_export_job_starter
from app.features.deps import get_feature_exists as get_feature_exists
from app.features.deps import get_features_repo, get_masked_for_user, get_rls_scope
from app.features.deps import get_relation_hooks as get_relation_hooks
from app.features.deps import null_rls_scope as null_rls_scope
from app.features.etag import feature_etag
from app.features.oas30 import derive_oas30
from app.features.params import (
    MAX_LIMIT,
    MAX_OFFSET,
    READ_STATEMENT_TIMEOUT_MS,
    _collect_filters,
    _page_links,
    _parse_geom_intersects,
    _validation_error,
    parse_bbox,
    parse_crs,
    parse_sortby,
)
from app.features.params import RESERVED_QUERY_PARAMS as RESERVED_QUERY_PARAMS
from app.features.repository import CursorError, FilterError, _property_columns
from app.features.rls import RlsScope
from app.features.writes import _get_writable as _get_writable
from app.features.writes import _raise_if_outside_geo_limit as _raise_if_outside_geo_limit
from app.features.writes import _snapshot as _snapshot
from app.features.writes import insert_feature_core as insert_feature_core
from app.features.writes import replace_feature_core as replace_feature_core
from app.ogc_crs import crs_uri
from app.users.models import User

router = APIRouter()


class GeoJSONResponse(JSONResponse):
    """OGC API Features Part 1 : une entité se sert en `application/geo+json` (celui que
    l'asset STAC `data` annonce, GEO-10)."""

    media_type = "application/geo+json"


@router.get("/", response_model=None)
def landing_page(request: Request) -> dict[str, Any]:
    # request.base_url ne porte jamais le préfixe du routeur (juste
    # scheme://host/) — ce routeur est nesté sous /v1 (SP-57b) donc les
    # liens vers ses propres routes (self/conformance/data) doivent l'ajouter
    # explicitement ; /openapi.json reste hors /v1 (endpoint FastAPI natif,
    # posé directement sur `app`, jamais sous un routeur inclus).
    base = str(request.base_url).rstrip("/")
    v1 = f"{base}/v1"
    body: dict[str, Any] = {
        "title": "GeoStudio OGC API Features",
        "description": "Collections éditables du cœur GeoStudio",
        "links": [
            {"rel": "self", "type": "application/json", "href": f"{v1}/"},
            {"rel": "conformance", "type": "application/json", "href": f"{v1}/conformance"},
            {"rel": "data", "type": "application/json", "href": f"{v1}/collections"},
            {
                "rel": "service-desc",
                # ADR 0032 : document 3.0 dédié aux Features (dérivé de l'OpenAPI 3.1 générale,
                # /openapi.json inchangé) ; les ETS TeamEngine valident du 3.0.
                "type": OAS30_MEDIA_TYPE,
                "href": f"{v1}/api",
            },
        ],
    }
    if getattr(request.app.state, "ogc_tiles_enabled", False):  # AUD-042
        body["links"].append(
            {
                "rel": "http://www.opengis.net/def/rel/ogc/1.0/tiling-schemes",
                "type": "application/json",
                "href": f"{v1}/tileMatrixSets",
            }
        )
    if getattr(request.app.state, "ogc_processes_enabled", False):  # I01
        body["links"].append(
            {
                "rel": "http://www.opengis.net/def/rel/ogc/1.0/processes",
                "type": "application/json",
                "href": f"{v1}/processes",
            }
        )
    return body


OAS30_MEDIA_TYPE = "application/vnd.oai.openapi+json;version=3.0"


@router.get("/api", response_class=JSONResponse)
def api_definition(request: Request) -> JSONResponse:
    """OpenAPI 3.0.3 de l'API Features (sous-ensemble OGC de /openapi.json, ADR 0032)."""
    cache = request.app.state
    if getattr(cache, "oas30_document", None) is None:  # le 3.1 est figé après le démarrage
        cache.oas30_document = derive_oas30(request.app.openapi())
    base = str(request.base_url).rstrip("/")
    body = {**cache.oas30_document, "servers": [{"url": f"{base}/v1"}]}
    return JSONResponse(body, media_type=OAS30_MEDIA_TYPE)


@router.get("/conformance", response_model=None)
def conformance(request: Request) -> dict[str, Any]:
    """Classes de conformité OGC annoncées, chacune adossée à une preuve exécutée (ADR 0032).

    WFS-T (WFS 2.0 transactionnel) est hors périmètre (ADR 0046) : `/v1/ows/wfs` est en lecture
    seule (`ImplementsTransactionalWFS` = FALSE). L'écriture passe par OGC API Features Part 4,
    `http://www.opengis.net/spec/ogcapi-features-4/1.0/conf/create-replace-delete`."""
    tiles = getattr(request.app.state, "ogc_tiles_enabled", False)
    processes = getattr(request.app.state, "ogc_processes_enabled", False)
    return {
        "conformsTo": announced("features")
        + (announced("tiles") if tiles else [])
        + (announced("processes") if processes else [])
    }


_QUERYABLE_TYPES = {
    "string": {"type": "string"},
    "integer": {"type": "integer"},
    "number": {"type": "number"},
    "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"},
    "datetime": {"type": "string", "format": "date-time"},
    "enum": {"type": "string"},
}


@router.get("/collections/{collection_id}/queryables")
def get_queryables(
    collection_id: str,
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    masked: bool = Depends(get_masked_for_user),
) -> JSONResponse:
    """OGC API Features Part 3 (AUD-041) : propriétés filtrables (CQL2 / filtres simples),
    même porte de lecture et même masquage que /items. Les colonnes list/unsupported
    ne sont pas filtrables (_where les refuse) donc absentes."""
    col = get_collection_for_read(session, user, collection_id, guest=guest)
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    props: dict[str, dict[str, Any]] = {}
    for c in _property_columns(info):
        if c.type not in _QUERYABLE_TYPES:
            continue
        schema: dict[str, Any] = {"title": c.name, **_QUERYABLE_TYPES[c.type]}
        if c.type == "enum" and c.enum_values:
            schema["enum"] = list(c.enum_values)
        if c.max_length:
            schema["maxLength"] = c.max_length
        props[c.name] = schema
    if info.geometry_column:
        # alias « geometry » accepté par app/features/cql2.py pour la colonne géométrique
        props["geometry"] = {"format": "geometry-any", "x-ogc-role": "primary-geometry"}
    v1 = str(request.base_url).rstrip("/") + "/v1"
    body = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{v1}/collections/{col.id}/queryables",
        "type": "object",
        "title": col.title,
        "properties": props,
        "additionalProperties": False,
    }
    return JSONResponse(content=body, media_type="application/schema+json")


@router.get(
    "/collections/{collection_id}/items", response_class=GeoJSONResponse, response_model=None
)
def list_features(
    collection_id: str,
    request: Request,
    # Au-delà de MAX_LIMIT : ramené au plafond (pas de 422), plafond publié dans l'OpenAPI
    # (l'ETS Features pagine au maximum annoncé).
    limit: int = Query(100, ge=1, json_schema_extra={"maximum": MAX_LIMIT}),
    # AUD-099 : plafond d'offset (au-delà, le curseur keyset est la voie).
    # ponytail: 100 000 ; à ajuster si un client légitime pagine plus loin par offset.
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    cursor: str | None = None,
    bbox: str | None = None,
    geom_intersects: str | None = None,
    sortby: str | None = None,
    datetime_q: str | None = Query(None, alias="datetime"),
    datetime_field: str | None = None,
    crs: str | None = None,
    bbox_crs: str | None = Query(None, alias="bbox-crs"),
    filter_q: str | None = Query(None, alias="filter"),
    filter_lang: str | None = Query(None, alias="filter-lang"),
    filter_crs: str | None = Query(None, alias="filter-crs"),
    response: Response = None,  # type: ignore[assignment]
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
) -> dict[str, Any]:
    col = get_collection_for_read(session, user, collection_id, guest=guest)
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    limit = min(limit, MAX_LIMIT)
    out_srid = parse_crs(crs, "crs")
    bbox_srid = parse_crs(bbox_crs, "bbox-crs") or 4326
    parsed_bbox = parse_bbox(bbox, check_bounds=bbox_srid == 4326)
    parsed_geom_intersects = _parse_geom_intersects(geom_intersects)
    filters = _collect_filters(request)
    if filter_lang is not None and filter_lang != "cql2-text":
        raise _validation_error(
            [
                {
                    "field": "filter-lang",
                    "code": "invalid_filter_lang",
                    "message": "only cql2-text is supported",
                }
            ]
        )
    if cursor is not None and offset > 0:
        raise _validation_error(
            [{"field": "cursor", "code": "invalid_cursor", "message": "cursor excludes offset"}]
        )
    # ARC-02 : paramètres transmis seulement s'ils sont posés (contrat inchangé sinon)
    extra: dict[str, Any] = {
        k: v
        for k, v in {
            "sortby": parse_sortby(sortby),
            "datetime_": datetime_q,
            "datetime_field": datetime_field,
            "out_srid": out_srid,
            "bbox_srid": bbox_srid if bbox_srid != 4326 else None,
            "cql2": filter_q,
            "cql2_srid": parse_crs(filter_crs, "filter-crs"),
        }.items()
        if v is not None
    }
    try:
        with rls(session, col.tenant_id, masked=masked):
            # AUD-099 : une lecture n'occupe jamais le pool au-delà de ce budget
            # (CQL2/sortby libres, offset profond).
            session.execute(
                text("SELECT set_config('statement_timeout', :ms, true)"),
                {"ms": str(READ_STATEMENT_TIMEOUT_MS)},
            )
            page = repo.select_features(
                session,
                info,
                limit=limit,
                offset=offset,
                bbox=parsed_bbox,
                geom_intersects=parsed_geom_intersects,
                filters=filters or None,
                after=cursor,
                count_mode="capped",
                **extra,
            )
    except CursorError as exc:
        raise _validation_error(
            [{"field": "cursor", "code": "invalid_cursor", "message": "invalid cursor"}]
        ) from exc
    except FilterError as exc:
        raise _validation_error(
            [{"field": exc.field, "code": exc.code, "message": exc.message}]
        ) from exc
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != "57014":  # query_canceled
            raise
        raise ApiError(
            503, ErrorCode.QUERY_TIMED_OUT_NARROW_THE_FILTER, "query timed out; narrow the filter"
        ) from exc
    # Part 2 (/req/crs/ogc-crs-header) : Content-Crs sur toute réponse, CRS84 par défaut.
    response.headers["Content-Crs"] = f"<{crs_uri(out_srid or 4326)}>"
    body: dict[str, Any] = {"type": "FeatureCollection", "features": page.features}
    if page.number_matched is not None:
        body["numberMatched"] = page.number_matched
    if page.number_matched_lower_bound:
        body["numberMatchedLowerBound"] = True
    body["numberReturned"] = page.number_returned
    body["timeStamp"] = iso_z(datetime.now(UTC))
    body["links"] = _page_links(request, limit=limit, offset=offset, page=page, cursor=cursor)
    return body


# Inclus ici, entre les routes de lecture : l'ordre d'enregistrement (donc des chemins
# de l'OpenAPI) reste celui d'avant le découpage (Q03).
router.include_router(analytics_routes.router)


@router.get(
    "/collections/{collection_id}/items/{fid}", response_class=GeoJSONResponse, response_model=None
)
def get_single_feature(
    collection_id: str,
    fid: str,
    request: Request,
    response: Response,
    crs: str | None = None,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
) -> dict[str, Any]:
    col = get_collection_for_read(session, user, collection_id, guest=guest)
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    out_srid = parse_crs(crs, "crs")
    with rls(session, col.tenant_id, masked=masked):
        feature = repo.get_feature(session, info, fid=fid)
        projected = (
            repo.get_feature(session, info, fid=fid, out_srid=out_srid)
            if out_srid is not None and feature is not None
            else feature
        )
    if feature is None or projected is None:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    # ETag sur la vue de stockage : If-Match reste valable d'un CRS à l'autre.
    response.headers["ETag"] = feature_etag(feature)
    response.headers["Content-Crs"] = f"<{crs_uri(out_srid or 4326)}>"
    # /req/core/f-links : self + collection (l'ETS Features les exige).
    collection_url = str(request.base_url).rstrip("/") + f"/v1/collections/{collection_id}"
    links = [
        {"rel": "self", "type": "application/geo+json", "href": str(request.url)},
        {"rel": "collection", "type": "application/json", "href": collection_url},
    ]
    return {**projected, "links": links}


router.include_router(write_routes.router)
