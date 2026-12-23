# SPDX-License-Identifier: Apache-2.0
"""Routes OGC API Features (Part 1 lecture, Part 4 écriture).
Le repository et le scope RLS sont injectables : les tests peuvent substituer
un fake et un scope nul ; le vrai chemin est PostGIS-only."""

import functools
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import ModuleType
from typing import Any

from duckdb import DuckDBPyConnection
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import metrics
from pydantic import BaseModel, Field
from shapely.geometry import shape
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.analytics.aggregate import (
    AggregateRequestBody,
    AggregateResponse,
    UnknownAggregateField,
    aggregate_columns,
    lake_as_of,
    run_collection_aggregate,
)
from app.analytics.duckdb_conn import open_spatial_connection
from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    NoGeometryToTileError,
    export_filename,
    export_job_max,
    export_sync_max,
    features_to_format,
    rows_to_format,
)
from app.analytics.lake_lag import lake_lag_bytes
from app.analytics.profile import CollectionProfileResponse, run_collection_profile
from app.analytics.sql_sandbox import SqlSandboxError, run_analyst_sql
from app.attachments import repository as attachments_repo
from app.attachments.routes import get_attachments_bucket, get_s3_client
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional, read_post
from app.bbox import parse_bbox_floats
from app.collect import repository as collect_ops
from app.collections.domains import with_attribute_rules
from app.collections.introspection import (
    Introspector,
    TableInfo,
    TableNotFound,
    hide_sensitive_columns,
)
from app.collections.models import Collection
from app.collections.repository import get_access_facts, list_visible_collections
from app.collections.routes import (
    get_collection_for_read,
    get_introspector,
    get_readable_collection,
)
from app.collections.sensitive import (
    has_sensitive_privilege,
    masked_fields_for,
    may_read_sensitive,
    unmask_for_owner,
)
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError, ValidationHTTPException
from app.features.conformance import announced
from app.features.etag import feature_etag, if_match_satisfied
from app.features.oas30 import derive_oas30
from app.features.repository import CursorError, FeaturePage, FilterError, _property_columns
from app.features.rls import RlsScope
from app.features.validation import validate_for_write
from app.filter_values import fold_query_filters
from app.history import service as history
from app.i18n_core import with_default_tz
from app.input_model import InputModel
from app.ogc_crs import SUPPORTED_EPSG, crs_uri
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.sharing.geo_limits import GeoLimits, refuse_if_geo_limited
from app.users.models import User

router = APIRouter()


class GeoJSONResponse(JSONResponse):
    """OGC API Features Part 1 : une entité se sert en `application/geo+json` (celui que
    l'asset STAC `data` annonce, GEO-10)."""

    media_type = "application/geo+json"


_meter = metrics.get_meter(__name__)
_sql_queries_counter = _meter.create_counter(
    "geostudio.analytics.sql_queries",
    unit="1",
    description="Analyst read-only SQL queries executed via POST /analytics/sql",
)


class SqlQueryBody(InputModel):
    sql: str = Field(max_length=20_000)  # même borne que les requêtes enregistrées


class SqlQueryResponse(BaseModel):
    """DATA-03 : `asOf` = par collection lue, dernier flush CDC présent dans le lac (None :
    pas encore répliquée) ; `lagBytes` = retard slot-global en octets de WAL, exposé aux
    seuls exploitants (settings.instance.manage)."""

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    asOf: dict[str, str | None] = {}
    lagBytes: int | None = None


def _instance_lag(session: Session, user: User | None) -> int | None:
    # Retard slot-global de l'instance : réservé aux exploitants authentifiés.
    if user is None or not has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value):
        return None
    return lake_lag_bytes(session)


RESERVED_QUERY_PARAMS = {
    "limit",
    "offset",
    "cursor",
    "bbox",
    "geom_intersects",
    "f",
    "format",
    "sortby",
    "datetime",
    "datetime_field",
    "crs",
    "bbox-crs",
    "filter",
    "filter-lang",
    "filter-crs",
}
MAX_LIMIT = 1000
MAX_OFFSET = 100_000
READ_STATEMENT_TIMEOUT_MS = 15_000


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


def get_features_repo() -> ModuleType:  # overridable en test
    from app.features import repository

    return repository


@contextmanager
def null_rls_scope(
    session: Session, tenant_id: str, *, masked: bool = False, geo_limits: GeoLimits | None = None
) -> Iterator[None]:  # scope nul (tests sans rôles/GUC)
    yield


class _NoRelationHooks:
    """ARC-21 : points d'extension des relations entre collections (clé étrangère
    logique à l'écriture, politique de suppression). Câblés dans main.py par
    app.relations (couche au-dessus de features : injection, pas d'import)."""

    def check_write(
        self,
        session: Session,
        user: User,
        col: Collection,
        properties: dict[str, Any],
        fid: str | int,
        rls: RlsScope,
    ) -> None:
        return None

    def before_update(
        self,
        session: Session,
        user: User,
        col: Collection,
        fid: str | int,
        properties: dict[str, Any],
        rls: RlsScope,
    ) -> None:
        return None

    def before_delete(
        self, session: Session, user: User, col: Collection, fid: str | int, rls: RlsScope, s3: Any
    ) -> None:
        return None


def get_relation_hooks() -> Any:  # overridé dans main.py
    return _NoRelationHooks()


def get_rls_scope(
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> RlsScope:  # overridable en test
    """Scope RLS lié aux limites géographiques de la requête (GAP-27) : chaque
    `rls(session, tenant, ...)` des routes (features, tuiles, STAC, DCAT) est
    donc limité sans que le site d'appel ait à y penser (fail-closed)."""
    from app.features.rls import rls_scope

    return functools.partial(rls_scope, geo_limits=geo_limits)


def get_feature_exists(
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
) -> Callable[[Session, Collection, Any], bool]:
    """Contrôle d'existence d'une ligne pour app.attachments (M1) : même porte que la lecture
    (RLS + limites géographiques) ; ne rend jamais la ligne."""

    def exists(session: Session, col: Collection, fid: str | int) -> bool:
        info = introspect(session, col.table_name)
        with rls(session, col.tenant_id):
            return repo.get_feature(session, info, fid=str(fid)) is not None

    return exists


def get_masked_for_user(
    user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> bool:
    """Verdict de masquage colonne (GAP-22) pour la requête courante — jamais
    faire confiance à un lecteur anonyme pour du sensible."""
    if user is None:
        return True
    # Volet privilège seul ; l'exception propriétaire se règle par collection
    # (`unmask_for_owner`, appelée là où `col` est résolue).
    return not has_sensitive_privilege(session, user)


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


def _validation_error(errors: list[dict[str, Any]], status: int = 400) -> ValidationHTTPException:
    return ValidationHTTPException(errors=errors, status_code=status)


def parse_bbox(
    raw: str | None, *, check_bounds: bool = True
) -> tuple[float, float, float, float] | None:
    """`minx,miny,maxx,maxy` ; fini ; bornes EPSG:4326 sauf `check_bounds=False`
    (bbox-crs projeté). REV-353 : sinon l'erreur SQL de ST_MakeEnvelope = 500."""
    try:
        return parse_bbox_floats(raw, check_bounds=check_bounds)
    except ValueError:
        raise _validation_error(
            [
                {
                    "field": "bbox",
                    "code": "invalid_bbox",
                    "message": "bbox must be minx,miny,maxx,maxy",
                }
            ]
        ) from None


def parse_crs(raw: str | None, field: str) -> int | None:
    """`EPSG:2154`, `epsg:2154` ou URI `.../def/crs/EPSG/0/2154` (+ CRS84 = 4326) -> code
    EPSG parmi SUPPORTED_EPSG, sinon 400 `invalid_crs`."""
    if raw is None:
        return None
    tail = raw.strip().rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if tail == "4326" and "/EPSG/" in raw:
        # Part 2 : l'URI EPSG/0/4326 impose l'ordre lat/lon, que nous ne servons
        # pas ; CRS84 (ou le raccourci `EPSG:4326`) donne lon/lat.
        tail = "0"
    # Q12 : chiffres ASCII seulement ('²'.isdigit() est vrai mais int('²') lève -> 500).
    digits = tail.isascii() and tail.isdigit()
    code = 4326 if tail.upper() == "CRS84" else int(tail) if digits else None
    if code not in SUPPORTED_EPSG:
        raise _validation_error(
            [
                {
                    "field": field,
                    "code": "invalid_crs",
                    "message": f"unsupported crs, expected one of EPSG {list(SUPPORTED_EPSG)}",
                }
            ]
        )
    return code


def parse_sortby(raw: str | None) -> list[tuple[str, bool]] | None:
    """`sortby=-nom,+id` -> [("nom", True), ("id", False)] ; `+` (espace après décodage) ok."""
    if raw is None:
        return None
    out = []
    for part in raw.split(","):
        name = part.strip().removeprefix("+")
        desc = name.startswith("-")
        name = name.removeprefix("-").strip()
        if not name:
            raise _validation_error(
                [{"field": "sortby", "code": "invalid_sortby", "message": "empty sortby term"}]
            )
        out.append((name, desc))
    return out


def _parse_geom_intersects(raw: str | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        raise _validation_error(
            [
                {
                    "field": "geom_intersects",
                    "code": "invalid_geom_intersects",
                    "message": "geom_intersects must be a GeoJSON geometry encoded as JSON",
                }
            ]
        ) from None
    if not isinstance(parsed, dict) or "type" not in parsed or "coordinates" not in parsed:
        raise _validation_error(
            [
                {
                    "field": "geom_intersects",
                    "code": "invalid_geom_intersects",
                    "message": "geom_intersects must be a GeoJSON geometry encoded as JSON",
                }
            ]
        )
    try:
        # Revue L6 M5 : coordonnées vides/mal formées -> ST_GeomFromGeoJSON lèverait
        # une DBAPIError (500) ; shapely refuse ou rend une géométrie vide.
        empty = shape(parsed).is_empty
    except Exception:  # noqa: BLE001 - toute entrée illisible est une erreur client
        empty = True
    if empty:
        raise _validation_error(
            [
                {
                    "field": "geom_intersects",
                    "code": "invalid_geom_intersects",
                    "message": "geom_intersects must be a valid, non-empty GeoJSON geometry",
                }
            ]
        )
    return parsed


def _collect_filters(request: Request) -> dict[str, str]:
    return fold_query_filters(request.query_params.multi_items(), RESERVED_QUERY_PARAMS)


def _page_links(
    request: Request, *, limit: int, offset: int, page: FeaturePage, cursor: str | None = None
) -> list[dict[str, Any]]:
    links = [{"rel": "self", "type": "application/geo+json", "href": str(request.url)}]
    if page.next_cursor:
        # REV-279a : next par curseur keyset, jamais par offset.
        url = request.url.remove_query_params("offset").include_query_params(
            limit=limit, cursor=page.next_cursor
        )
        links.append({"rel": "next", "type": "application/geo+json", "href": str(url)})
    if page.next_offset is not None:  # tri personnalisé : pas de curseur keyset
        url = request.url.include_query_params(limit=limit, offset=page.next_offset)
        links.append({"rel": "next", "type": "application/geo+json", "href": str(url)})
    if offset > 0 and cursor is None:
        href = str(request.url.include_query_params(limit=limit, offset=max(0, offset - limit)))
        links.append({"rel": "prev", "type": "application/geo+json", "href": href})
    return links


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
    body["timeStamp"] = datetime.now(UTC).isoformat()
    body["links"] = _page_links(request, limit=limit, offset=offset, page=page, cursor=cursor)
    return body


def get_duckdb_connection_factory() -> Callable[[], DuckDBPyConnection]:  # overridé en test
    from app.analytics.duckdb_conn import open_connection

    def factory() -> DuckDBPyConnection:
        return open_connection(
            endpoint_url=get_settings().required("s3_endpoint_url"),
            access_key=get_settings().required("s3_access_key"),
            secret_key=get_settings().required("s3_secret_key"),
        )

    return factory


def get_analytics_base_uri() -> str:  # overridé en test (pointe un répertoire tmp_path local)
    bucket = get_settings().s3_cdc_bucket
    return f"s3://{bucket}/cdc"


@router.post("/collections/{collection_id}/aggregate", response_model=AggregateResponse)
@read_post
def aggregate_features(
    collection_id: str,
    body: AggregateRequestBody,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    conn_factory: Callable[[], DuckDBPyConnection] = Depends(get_duckdb_connection_factory),
    base_uri: str = Depends(get_analytics_base_uri),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> AggregateResponse:
    col = get_collection_for_read(session, user, collection_id, guest=guest)
    # GAP-27 : le lac DuckDB n'est pas soumis à la RLS — refus fail-closed.
    refuse_if_geo_limited(geo_limits, col.table_name, path="aggregates")
    info = introspect(session, col.table_name)
    masked_fields = masked_fields_for(session, user, col)
    conn = conn_factory()
    try:
        try:
            category_key, rows = run_collection_aggregate(
                conn,
                base_uri=base_uri,
                tenant_id=col.tenant_id,
                collection_id=col.id,
                table_info=info,
                request=with_default_tz(body, getattr(user, "timezone", None)),
                masked_fields=masked_fields,
            )
        except UnknownAggregateField as exc:
            raise _validation_error(
                [{"field": exc.field, "code": "unknown_field", "message": exc.message}]
            ) from exc
        # P25.10/11 : le lac peut retarder sur la base (flush CDC ~30 s) —
        # la réponse dit jusqu'où il est à jour ; pending = pas encore répliqué.
        as_of = lake_as_of(conn, base_uri, col.tenant_id, col.id)
    finally:
        conn.close()
    lag_bytes = _instance_lag(session, user)
    return AggregateResponse(
        categoryKey=category_key,
        rows=rows,
        asOf=as_of,
        pending=as_of is None,
        lagBytes=lag_bytes,
    )


@router.get("/collections/{collection_id}/profile", response_model=CollectionProfileResponse)
def profile_collection(
    collection_id: str,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    conn_factory: Callable[[], DuckDBPyConnection] = Depends(get_duckdb_connection_factory),
    base_uri: str = Depends(get_analytics_base_uri),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> CollectionProfileResponse:
    """Résumé exploratoire (REV-117) : mêmes droits, même masquage de colonnes
    sensibles et mêmes bornes DuckDB que POST /aggregate."""
    col = get_collection_for_read(session, user, collection_id, guest=guest)
    # REV-334 : le lac n'est pas soumis à la RLS — refus fail-closed (comme /aggregate).
    refuse_if_geo_limited(geo_limits, col.table_name, path="profile")
    info = introspect(session, col.table_name)
    masked_fields = masked_fields_for(session, user, col)
    conn = conn_factory()
    try:
        try:
            result = run_collection_profile(
                conn,
                base_uri=base_uri,
                tenant_id=col.tenant_id,
                collection_id=col.id,
                table_info=info,
                masked_fields=masked_fields,
            )
        except UnknownAggregateField as exc:
            raise _validation_error(
                [{"field": exc.field, "code": "unknown_field", "message": exc.message}]
            ) from exc
        as_of = lake_as_of(conn, base_uri, col.tenant_id, col.id)
    finally:
        conn.close()
    return CollectionProfileResponse(
        **result, asOf=as_of, pending=as_of is None, lagBytes=_instance_lag(session, user)
    )


EXPORT_FORMATS_AGGREGATE = {"csv", "xlsx"}


@router.post("/collections/{collection_id}/export")
def export_collection_aggregate(
    collection_id: str,
    body: AggregateRequestBody,
    format: str = Query(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    conn_factory: Callable[[], DuckDBPyConnection] = Depends(get_duckdb_connection_factory),
    base_uri: str = Depends(get_analytics_base_uri),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> Response:
    if format not in EXPORT_FORMATS_AGGREGATE:
        raise _validation_error(
            [
                {
                    "field": "format",
                    "code": "unsupported_format",
                    "message": f"unsupported format '{format}'",
                }
            ]
        )
    col = get_collection_for_read(session, user, collection_id)
    refuse_if_geo_limited(geo_limits, col.table_name, path="aggregate export")
    info = introspect(session, col.table_name)
    masked_fields = masked_fields_for(session, user, col)
    conn = conn_factory()
    try:
        try:
            category_key, rows = run_collection_aggregate(
                conn,
                base_uri=base_uri,
                tenant_id=col.tenant_id,
                collection_id=col.id,
                table_info=info,
                request=with_default_tz(body, getattr(user, "timezone", None)),
                masked_fields=masked_fields,
            )
        except UnknownAggregateField as exc:
            raise _validation_error(
                [{"field": exc.field, "code": "unknown_field", "message": exc.message}]
            ) from exc
    finally:
        conn.close()
    content = rows_to_format(
        rows, format=format, columns=aggregate_columns(body, category_key), tz=user.timezone
    )
    filename = export_filename(col.title, format=format, tz=user.timezone)
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="export.run",
        object_type="collection",
        object_id=col.id,
        payload={"format": format, "mode": "aggregate"},
    )
    return Response(
        content=content,
        media_type=EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


EXPORT_FORMATS_ITEMS = {"csv", "xlsx", "geojson", "gpkg", "parquet", "fgb", "pmtiles"}
# P29.04 : plafond mémoire de l'export synchrone, réglable (CORE_EXPORT_ITEMS_MAX).
# Export de collection : synchrone jusqu'à CORE_EXPORT_SYNC_MAX, puis job (écriture en
# flux, analytics/export.py). Ce plafond-ci borne l'export en mémoire du moissonnage
# (harvest/routes.py l'importe : un seul réglage, REV-283c).
EXPORT_ITEMS_CAP = get_settings().core_export_items_max


def get_export_job_starter() -> Callable[
    ..., Any
]:  # câblé dans main.py (app.dataexport) : pas d'arête vers le haut
    raise RuntimeError("collection export job starter not configured")


@router.get(
    "/collections/{collection_id}/export/items",
    responses={202: {"description": "Export asynchrone : {jobId}, suivre via export/jobs/{jobId}"}},
)
def export_collection_items(
    collection_id: str,
    request: Request,
    format: str = Query(...),
    bbox: str | None = None,
    geom_intersects: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
    start_job: Callable[..., Any] = Depends(get_export_job_starter),
) -> Response:
    if format not in EXPORT_FORMATS_ITEMS:
        raise _validation_error(
            [
                {
                    "field": "format",
                    "code": "unsupported_format",
                    "message": f"unsupported format '{format}'",
                }
            ]
        )
    col = get_collection_for_read(session, user, collection_id)
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    parsed_bbox = parse_bbox(bbox)
    parsed_geom_intersects = _parse_geom_intersects(geom_intersects)
    filters = _collect_filters(request)
    # E06 : le tuilage PMTiles (~1 s / 1 000 entités) part toujours en job dès 1 entité.
    sync_max = 0 if format == "pmtiles" else export_sync_max()
    job_max = export_job_max(format)

    features: list[dict[str, Any]] = []
    cursor = None
    while True:
        try:
            with rls(session, col.tenant_id, masked=masked):
                page = repo.select_features(
                    session,
                    info,
                    limit=MAX_LIMIT,
                    offset=0,
                    bbox=parsed_bbox,
                    geom_intersects=parsed_geom_intersects,
                    filters=filters or None,
                    after=cursor,
                    # Total sur la 1re page : il tranche sync / asynchrone / 413. Borné à
                    # job_max (REV-323 B : count(*) exact non borné sur une grosse table).
                    count_mode="capped" if cursor is None else "none",
                    count_cap=job_max,
                )
        except FilterError as exc:
            raise _validation_error(
                [{"field": exc.field, "code": "unknown_filter", "message": exc.message}]
            ) from exc
        if cursor is None and page.number_matched is not None:
            if page.number_matched_lower_bound or page.number_matched > job_max:
                raise ApiError(
                    413,
                    ErrorCode.TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS,
                    "too many entities matched, refine your filters",
                )
            if page.number_matched > sync_max:
                job_id = start_job(
                    session,
                    tenant_id=col.tenant_id,
                    collection_id=col.id,
                    user_id=user.id,
                    fmt=format,
                    masked=bool(masked),
                    query={
                        "bbox": list(parsed_bbox) if parsed_bbox else None,
                        "geomIntersects": parsed_geom_intersects,
                        "filters": filters,
                    },
                )
                return JSONResponse(
                    status_code=202,
                    content={"jobId": job_id},
                    headers={"Location": f"/v1/collections/{col.id}/export/jobs/{job_id}"},
                )
        features.extend(page.features)
        if len(features) > sync_max:
            raise ApiError(
                413,
                ErrorCode.TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS,
                "too many entities matched, refine your filters",
            )
        cursor = page.next_cursor
        if cursor is None:
            break

    if format == "gpkg":
        conn = open_spatial_connection()
        try:
            content = features_to_format(features, format=format, conn=conn)
        finally:
            conn.close()
    else:
        try:
            content = features_to_format(features, format=format)
        except NoGeometryToTileError as exc:
            raise _validation_error(
                [{"field": "format", "code": "no_geometry", "message": str(exc)}], 422
            ) from exc
    filename = export_filename(col.title, format=format)
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="export.run",
        object_type="collection",
        object_id=col.id,
        payload={"format": format, "mode": "items"},
    )
    return Response(
        content=content,
        media_type=EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/analytics/sql",
    response_model=SqlQueryResponse,
    dependencies=[Depends(RequirePrivilege(Privilege.ANALYTICS_SQL_LAB_ACCESS.value))],
)
def analytics_sql(
    body: SqlQueryBody,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    conn_factory: Callable[[], DuckDBPyConnection] = Depends(get_duckdb_connection_factory),
    base_uri: str = Depends(get_analytics_base_uri),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> SqlQueryResponse:
    sensitive_ok = has_sensitive_privilege(session, user)
    cols = list_visible_collections(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        can_see_all=has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value),
    )
    allowed: dict[str, Any] = {}
    masked_fields_by_collection: dict[str, frozenset[str]] = {}
    for col in cols:
        # GAP-27 : le lac DuckDB n'applique pas les limites géographiques — une
        # collection limitée pour l'appelant n'est simplement pas interrogeable.
        if col.table_name in geo_limits:
            continue
        try:
            allowed[col.id] = introspect(session, col.table_name)
        except TableNotFound:
            continue
        masked_fields_by_collection[col.id] = (
            frozenset()
            if sensitive_ok or col.owner_id == user.id
            else frozenset(col.sensitive_fields)
        )
    as_of: dict[str, str | None] = {}
    conn = conn_factory()
    try:
        columns, rows, truncated = run_analyst_sql(
            conn,
            sql=body.sql,
            allowed=allowed,
            base_uri=base_uri,
            tenant_id=user.tenant_id,
            masked_fields_by_collection=masked_fields_by_collection,
            as_of_out=as_of,
        )
    except SqlSandboxError as exc:
        _sql_queries_counter.add(1, {"outcome": "error"})
        write_audit(
            session,
            tenant_id=user.tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="analytics.sql",
            object_type="analytics",
            object_id="sql",
            payload={"sql": body.sql[:500], "outcome": "error"},
        )
        # Commit the abuse/failure trail on the request session itself: the outer
        # request_scoped_session rolls back on the raised 400, so we must persist
        # the audit row here (this route is otherwise read-only, so the audit is
        # the only pending write). The later rollback is then a harmless no-op.
        session.commit()
        raise _validation_error(
            [{"field": "sql", "code": "sql_error", "message": str(exc)}]
        ) from exc
    finally:
        conn.close()
    _sql_queries_counter.add(1, {"outcome": "success"})
    lag_bytes = _instance_lag(session, user)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="analytics.sql",
        object_type="analytics",
        object_id="sql",
        payload={"sql": body.sql[:500], "outcome": "success"},
    )
    return SqlQueryResponse(
        columns=columns, rows=rows, truncated=truncated, asOf=as_of, lagBytes=lag_bytes
    )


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


def _enforce_if_match(
    session: Session, repo: ModuleType, view_info: TableInfo, fid: str | int, if_match: str | None
) -> None:
    """ARC-04 : `If-Match` optionnel. Verrouille la ligne puis compare l'ETag recalculé
    (même vue que GET) : 404 si absente, 412 si périmé. À appeler dans le scope RLS, avant
    l'écriture ; sans en-tête : aucun effet (rétro-compatible)."""
    if if_match is None:
        return
    repo.lock_feature(session, view_info, fid=fid)
    current = repo.get_feature(session, view_info, fid=fid)
    if current is None:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    if not if_match_satisfied(if_match, feature_etag(current)):
        raise ApiError(
            412,
            ErrorCode.PRECONDITION_FAILED_THE_FEATURE_CHANGED_SINCE_IT_WAS_READ,
            "precondition failed: the feature changed since it was read",
        )


def _set_etag(
    response: Response, session: Session, repo: ModuleType, view_info: TableInfo, fid: str | int
) -> None:
    feature = repo.get_feature(session, view_info, fid=str(fid))
    if feature is not None:
        response.headers["ETag"] = feature_etag(feature)


def _raise_if_outside_geo_limit(exc: DBAPIError) -> None:
    """WITH CHECK de la policy `geo_limit` (GAP-27) : SQLSTATE 42501 sur une
    écriture dont la géométrie sort de la limite de l'appelant → 403 explicite."""
    if getattr(exc.orig, "sqlstate", None) == "42501":
        raise ApiError(
            403,
            ErrorCode.OUTSIDE_GEO_LIMIT_GEOMETRY_IS_OUTSIDE_YOUR_GEOGRAPHIC_LIMIT,
            "outside_geo_limit: geometry is outside your geographic limit",
        ) from exc


def _get_writable(session: Session, user: User, collection_id: str) -> Collection:
    col = get_readable_collection(session, user, collection_id)
    if not can(
        session,
        user_id=user.id,
        action="write",
        item=get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(403, ErrorCode.WRITE_ACCESS_REQUIRED, "write access required")
    if not col.editable:
        raise ApiError(403, ErrorCode.COLLECTION_IS_NOT_EDITABLE, "collection is not editable")
    return col


def _snapshot(
    session: Session, repo: ModuleType, info: TableInfo, fid: str | int
) -> dict[str, Any] | None:
    """Instantané du journal ARC-15. À appeler HORS `rls(...)` : rôle propriétaire, donc
    géométrie complète (jamais découpée par `geo_source` sous une limite géographique) ;
    l'appelant n'y lit que la ligne qu'il vient d'écrire (ou va écrire) sous RLS."""
    return history.snapshot(repo.get_feature(session, info, fid=str(fid)))


def insert_feature_core(
    session: Session,
    user: User,
    col: Collection,
    payload: dict[str, Any],
    *,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    relations: Any,
    response: Response | None = None,
    audit_extra: dict[str, Any] | None = None,
) -> Any:
    """Écriture d'une entité partagée REST <-> MCP (GEO-15) : validation, relations, insertion
    sous RLS, journal ARC-15 (donc webhook `feature.changed`), compteur, audit. L'idempotence
    (L8) et l'en-tête `Location` restent à la route."""
    info = with_attribute_rules(introspect(session, col.table_name), col)
    full_info = info  # journal ARC-15 : instantané complet (masqué à la lecture), comme PUT/DELETE
    # GAP-22 : comme le PUT, un éditeur masqué ne voit ni n'écrit les colonnes sensibles
    # (refusées à la validation) ; l'ETag est calculé sur sa vue, celle que compare If-Match.
    if not may_read_sensitive(session, user, col):
        info = hide_sensitive_columns(info, col.sensitive_fields)
    if errors := validate_for_write(info, payload):
        raise _validation_error(errors)
    relations.check_write(session, user, col, payload.get("properties") or {}, None, rls)
    try:
        with rls(session, col.tenant_id):
            fid = repo.insert_feature(
                session,
                info,
                properties=payload.get("properties") or {},
                geometry=payload.get("geometry"),
            )
            if response is not None:
                _set_etag(response, session, repo, info, fid)
        after = _snapshot(session, repo, full_info, fid)
    except IntegrityError as exc:
        raise ApiError(
            409,
            ErrorCode.FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW,
            "feature conflicts with an existing row",
        ) from exc
    except DBAPIError as exc:
        _raise_if_outside_geo_limit(exc)
        raise
    history.record_change(  # ARC-15 : même transaction que l'écriture
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=str(fid),
        op="create",
        before=None,
        after=after,
        actor_id=user.id,
    )
    session.execute(
        text("UPDATE collections SET feature_count = feature_count + 1 WHERE id = :id"),
        {"id": col.id},
    )
    # REV-016 : aligné sur col.tenant_id — même patron que les write_audit voisins.
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.create",
        object_type="feature",
        object_id=str(fid),
        payload={"collection": col.id, "fid": str(fid), **(audit_extra or {})},
    )
    return fid


@router.post("/collections/{collection_id}/items", status_code=201, response_model=None)
def create_feature(
    collection_id: str,
    payload: dict[str, Any],
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None),
    x_gs_offline_created_at: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    relations: Any = Depends(get_relation_hooks),
) -> dict[str, Any]:
    col = _get_writable(session, user, collection_id)
    # L8 : rejeu d'une saisie hors-ligne. Réservé AVANT la validation (un rejeu ne doit pas
    # être refusé par un schéma qui a évolué depuis) et dans la même transaction que
    # l'écriture : tout échec ultérieur annule aussi la réservation.
    op_key = collect_ops.parse_key(idempotency_key)
    claimed = None
    if op_key:
        claimed, replay = collect_ops.claim(
            session,
            tenant_id=col.tenant_id,
            collection_id=col.id,
            actor_id=user.id,
            kind="feature",
            client_op_id=op_key,
        )
        if replay:
            fid = (claimed.result or {}).get("fid")
            if fid is None:  # réservation sans résultat : ne peut pas être committée
                raise ApiError(
                    409,
                    ErrorCode.IDEMPOTENT_OPERATION_IN_PROGRESS,
                    "idempotent operation in progress",
                )
            response.status_code = 200
            response.headers["Idempotent-Replay"] = "true"
            response.headers["Location"] = str(
                request.url_for("get_single_feature", collection_id=col.id, fid=str(fid))
            )
            return {"id": fid}
    audit_extra: dict[str, Any] = {}
    if op_key:
        audit_extra["clientOpId"] = op_key
    if x_gs_offline_created_at:  # informatif, jamais fiable (horodatage client)
        audit_extra["offline"] = {"createdAt": x_gs_offline_created_at[:40]}
    fid = insert_feature_core(
        session,
        user,
        col,
        payload,
        introspect=introspect,
        repo=repo,
        rls=rls,
        relations=relations,
        response=response,
        audit_extra=audit_extra,
    )
    if claimed is not None:
        collect_ops.record_result(session, claimed, {"fid": fid})
    response.headers["Location"] = str(
        request.url_for("get_single_feature", collection_id=col.id, fid=str(fid))
    )
    return {"id": fid}


@router.put("/collections/{collection_id}/items/{fid}", status_code=204)
def put_feature(
    collection_id: str,
    fid: str,
    payload: dict[str, Any],
    response: Response,
    if_match: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
    relations: Any = Depends(get_relation_hooks),
) -> None:
    col = _get_writable(session, user, collection_id)
    replace_feature_core(
        col,
        fid,
        payload,
        response,
        if_match,
        user,
        session,
        introspect,
        repo,
        rls,
        masked,
        "update",
        relations,
    )


def replace_feature_core(
    col: Collection,
    fid: str,
    payload: dict[str, Any],
    response: Response,
    if_match: str | None,
    user: User,
    session: Session,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    masked: bool,
    op: str,
    relations: Any,
) -> None:
    masked = unmask_for_owner(masked, user, col)
    # GAP-22 : le PUT remplace tout — sans ça, un utilisateur masqué mettrait à
    # NULL les colonnes sensibles qu'il n'a jamais vues. Retirées de `info`,
    # elles ne sont ni validées ni écrites (donc conservées en base).
    info = with_attribute_rules(introspect(session, col.table_name), col)
    full_info = info  # journal ARC-15 : instantanés complets (masqués à la lecture)
    # Vue de l'ETag = celle de GET /items/{fid} (masquage inclus).
    view_info = hide_sensitive_columns(info, col.sensitive_fields) if masked else info
    # Même chose pour un lecteur autorisé (propriétaire, REV-276) : une colonne
    # sensible absente du corps est conservée, pas remise à NULL.
    sent = payload.get("properties") or {}
    info = hide_sensitive_columns(
        info, [f for f in col.sensitive_fields if masked or f not in sent]
    )
    if errors := validate_for_write(info, payload):
        raise _validation_error(errors)
    relations.check_write(session, user, col, sent, fid, rls)
    relations.before_update(session, user, col, fid, sent, rls)  # AUD-166 : parent_key changé
    try:
        with rls(session, col.tenant_id):
            _enforce_if_match(session, repo, view_info, fid, if_match)
        before = _snapshot(session, repo, full_info, fid)
        with rls(session, col.tenant_id):
            ok = repo.replace_feature(
                session,
                info,
                fid=fid,
                properties=payload.get("properties") or {},
                geometry=payload.get("geometry"),
            )
            if ok:
                _set_etag(response, session, repo, view_info, fid)
        if ok:
            after = _snapshot(session, repo, full_info, fid)
    except IntegrityError as exc:
        # Même réponse qu'à la création : une collision avec une ligne cachée par une
        # limite géographique est indiscernable d'une collision avec une ligne visible.
        raise ApiError(
            409,
            ErrorCode.FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW,
            "feature conflicts with an existing row",
        ) from exc
    except DBAPIError as exc:
        _raise_if_outside_geo_limit(exc)
        raise
    if not ok:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    history.record_change(
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
        op=op,
        before=before,
        after=after,
        actor_id=user.id,
    )
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.update" if op == "update" else "feature.restore",
        object_type="feature",
        object_id=fid,
        payload={"collection": col.id, "fid": fid},
    )


@router.post(
    "/collections/{collection_id}/items/{fid}/history/{version_id}/restore", status_code=204
)
def restore_feature_version(
    collection_id: str,
    fid: str,
    version_id: int,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
    relations: Any = Depends(get_relation_hooks),
) -> None:
    """ARC-15 : ré-applique l'état APRÈS d'une version (écriture normale : droit
    d'écriture, validation, RLS ; journalisée `restore`). Une suppression n'est pas
    restaurable (409) : la PK ne peut pas être ré-imposée."""
    col = _get_writable(session, user, collection_id)
    # Fail-closed, comme la lecture du journal : une version n'est pas découpée.
    refuse_if_geo_limited(geo_limits, col.table_name, path="entity restore")
    version = history.get_version(
        session, tenant_id=col.tenant_id, collection_id=col.id, fid=fid, version_id=version_id
    )
    if version is None:
        raise ApiError(404, ErrorCode.VERSION_NOT_FOUND, "version not found")
    if version.after is None:
        raise ApiError(
            409, ErrorCode.A_DELETION_CANNOT_BE_RESTORED, "a deletion cannot be restored"
        )
    hidden = (
        frozenset() if not unmask_for_owner(masked, user, col) else frozenset(col.sensitive_fields)
    )
    target = history.mask_snapshot(version.after, hidden) or {}
    # Seules les colonnes écrivables aujourd'hui : ni `unsupported` (lecture seule), ni
    # réservées, ni supprimées depuis la version.
    info = introspect(session, col.table_name)
    reserved = {info.pk_column, "tenant_id", info.geometry_column}
    writable = {c.name for c in info.columns if c.type != "unsupported" and c.name not in reserved}
    payload = {
        "type": "Feature",
        "properties": {k: v for k, v in (target.get("properties") or {}).items() if k in writable},
        "geometry": target.get("geometry"),
    }
    replace_feature_core(
        col,
        fid,
        payload,
        response,
        None,
        user,
        session,
        introspect,
        repo,
        rls,
        masked,
        "restore",
        relations,
    )


@router.delete("/collections/{collection_id}/items/{fid}", status_code=204)
def remove_feature(
    collection_id: str,
    fid: str,
    if_match: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
    s3: Any = Depends(get_s3_client),
    masked: bool = Depends(get_masked_for_user),
    relations: Any = Depends(get_relation_hooks),
) -> None:
    col = _get_writable(session, user, collection_id)
    delete_feature_core(
        session, user, col, fid, if_match, introspect, repo, rls, masked, relations, s3
    )


def delete_feature_core(
    session: Session,
    user: User,
    col: Collection,
    fid: str,
    if_match: str | None,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    masked: bool,
    relations: Any,
    s3: Any,
    *,
    check: bool = False,
) -> None:
    """DELETE /collections/{id}/items/{fid}, partagé avec l'outil MCP `delete_feature`.
    `check=True` : vérifie seulement (404/412 sous RLS), sans cascade ni suppression."""
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    view_info = hide_sensitive_columns(info, col.sensitive_fields) if masked else info
    if not check:
        relations.before_delete(session, user, col, fid, rls, s3)  # ARC-21 : restrict / cascade
    with rls(session, col.tenant_id):
        _enforce_if_match(session, repo, view_info, fid, if_match)
        if check and repo.get_feature(session, view_info, fid=fid) is None:
            raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    if check:
        return
    before = _snapshot(session, repo, info, fid)
    with rls(session, col.tenant_id):
        ok = repo.delete_feature(session, info, fid=fid)
    if not ok:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    history.record_change(
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
        op="delete",
        before=before,
        after=None,
        actor_id=user.id,
    )
    session.execute(
        text("UPDATE collections SET feature_count = feature_count - 1 WHERE id = :id"),
        {"id": col.id},
    )
    attachments_repo.delete_all_for_feature(
        session,
        s3,
        get_attachments_bucket(),
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
    )
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.delete",
        object_type="feature",
        object_id=fid,
        payload={"collection": col.id, "fid": fid},
    )
