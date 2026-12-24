# SPDX-License-Identifier: Apache-2.0
"""Routes analytiques d'une collection (agrégat, profil, exports, SQL Lab) : lac
DuckDB, jamais la base transactionnelle."""

from collections.abc import Callable
from types import ModuleType
from typing import Any

from duckdb import DuckDBPyConnection
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import metrics
from pydantic import BaseModel, Field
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
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional, read_post
from app.collections.access import get_collection_for_read
from app.collections.deps import get_introspector
from app.collections.introspection import (
    Introspector,
    TableNotFound,
    hide_sensitive_columns,
)
from app.collections.repository import list_visible_collections
from app.collections.sensitive import has_sensitive_privilege, masked_fields_for, unmask_for_owner
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.deps import (
    get_analytics_base_uri,
    get_duckdb_connection_factory,
    get_export_job_starter,
    get_features_repo,
    get_masked_for_user,
    get_rls_scope,
)
from app.features.params import (
    MAX_LIMIT,
    _collect_filters,
    _parse_geom_intersects,
    _validation_error,
    parse_bbox,
)
from app.features.repository import FilterError
from app.features.rls import RlsScope
from app.i18n_core import with_default_tz
from app.input_model import InputModel
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.geo_limits import GeoLimits, refuse_if_geo_limited
from app.users.models import User

router = APIRouter()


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
