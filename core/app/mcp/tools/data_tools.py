# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : outils « données » d'un agent — jumeaux de POST /collections/empty,
GET /collections/{id}/export/items (mode job) et GET /stac/search ; mêmes fonctions de
service, mêmes privilèges, même RLS et même masquage. REV-545 : `get_export` rend le statut
et, pour un CSV/GeoJSON d'au plus EXPORT_INLINE_MAX_BYTES, le contenu inline — jamais l'URL
présignée (lien anonyme qui resterait dans le contexte de l'agent). P6 : création et export
partagent le budget du limiteur REST correspondant (groupes `collections_empty` et `jobs`, même clé,
compteur Postgres partagé si configuré : `rest_budget`), le middleware HTTP ne voyant
que /mcp."""

import functools
from types import SimpleNamespace

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.analytics.export import export_job_max
from app.auth.dependency import is_raster_enabled, is_read_only_mode
from app.bbox import parse_bbox_floats
from app.collections.access import get_collection_for_read
from app.collections.ddl import apply_collection_ddl
from app.collections.introspection import hide_sensitive_columns
from app.collections.introspection_pg import introspect_table
from app.collections.provisioning import create_empty_collection
from app.collections.schemas import EmptyCollectionCreate
from app.collections.sensitive import may_read_sensitive
from app.dataexport.jobs import exports_bucket, s3_client_from_env
from app.dataexport.routes import job_for_read, start_export
from app.db import request_scoped_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features import repository as features_repository
from app.features.analytics_routes import EXPORT_FORMATS_ITEMS
from app.features.deps import get_masked_for_user
from app.features.rls import rls_scope
from app.ingestion.storage import ObjectTooLarge, download_object
from app.mcp.tools.identity import (
    McpToolError,
    http_exception_to_value_error,
    resolve_actor,
    rest_budget,
    user_geo_limits,
)
from app.mcp.tools.write_tools import write_tool
from app.raster.stac import RasterStacCatalog
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.stac.routes import _run_search

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."
EXPORT_INLINE_MAX_BYTES = 256 * 1024
_INLINE_FORMATS = {"csv", "geojson"}


def register(server: FastMCP, session_factory) -> None:
    consume_budget = rest_budget()

    @server.tool()
    @write_tool
    async def create_collection(
        ctx: Context, title: str, columns: list[dict] | None = None, geometryType: str | None = None
    ) -> dict:
        """Create an empty collection (PostGIS table) — mirrors POST /collections/empty.
        columns: [{"name", "sqlType"}] with sqlType one of text, integer, bigint, double
        precision, boolean, date, timestamptz (or the same suffixed with [] for arrays);
        geometryType: Point, LineString, Polygon (or Multi*), or null for a table without
        geometry. Requires the data.manage privilege."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        body = EmptyCollectionCreate.model_validate(
            {"title": title, "columns": columns or [], "geometryType": geometryType}
        )
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            consume_budget("collections_empty", user)
            try:
                require_privilege(session, user, Privilege.DATA_MANAGE.value)
                col = create_empty_collection(
                    session,
                    tenant_id=user.tenant_id,
                    owner_id=user.id,
                    title=body.title,
                    columns=body.columns,
                    geometry_type=body.geometryType,
                    srid=body.srid,
                    introspect=introspect_table,
                    apply_ddl=apply_collection_ddl,
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": col.id, "title": col.title}

    @server.tool()
    @write_tool
    async def export_collection(
        ctx: Context, collectionId: str, format: str = "geojson", bbox: list[float] | None = None
    ) -> dict:
        """Start an asynchronous export of a collection (csv, xlsx, geojson, gpkg, parquet,
        fgb, pmtiles), optionally restricted to bbox [minx, miny, maxx, maxy] (WGS84) — same job as
        the REST export, same masking of sensitive fields and same size ceiling. Returns
        {"jobId", "statusPath"}; the file is downloaded by a human or an HTTP client from
        statusPath."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        if format not in EXPORT_FORMATS_ITEMS:
            raise ValueError(f"unsupported format '{format}'")
        try:  # même validation que le paramètre bbox de la route REST
            parsed_bbox = (
                parse_bbox_floats(",".join(str(v) for v in bbox)) if bbox is not None else None
            )
        except ValueError:
            raise McpToolError(400, "bbox must be [minx, miny, maxx, maxy] in WGS84") from None
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            consume_budget("jobs", user)
            try:
                col = get_collection_for_read(session, user, collectionId)
                masked = not may_read_sensitive(session, user, col)
                info = introspect_table(session, col.table_name)
                if masked:
                    info = hide_sensitive_columns(info, col.sensitive_fields)
                job_max = export_job_max(format)
                with rls_scope(
                    session, col.tenant_id, masked=masked, geo_limits=user_geo_limits(session, user)
                ):
                    page = features_repository.select_features(
                        session,
                        info,
                        limit=1,
                        offset=0,
                        bbox=parsed_bbox,
                        count_mode="capped",
                        count_cap=job_max,
                    )
                if page.number_matched_lower_bound or (page.number_matched or 0) > job_max:
                    raise ApiError(
                        413,
                        ErrorCode.TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS,
                        "too many entities matched, refine your filters",
                    )
                job_id = start_export(
                    session,
                    tenant_id=col.tenant_id,
                    collection_id=col.id,
                    user_id=user.id,
                    fmt=format,
                    masked=masked,
                    query={"bbox": list(parsed_bbox)} if parsed_bbox else {},
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"jobId": job_id, "statusPath": f"/v1/collections/{col.id}/export/jobs/{job_id}"}

    @server.tool()
    async def get_export(ctx: Context, collectionId: str, jobId: str) -> dict:
        """Status of an export started by export_collection — mirrors GET statusPath, same
        permissions. When done, a csv/geojson file of at most 256 KiB is returned inline in
        `content`; larger or binary files (xlsx, gpkg, parquet, fgb) are not: a human or an
        HTTP client downloads them from statusPath. Never returns a download link."""
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            try:
                job = job_for_read(session, user, collectionId, jobId)
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            status = {
                "id": job.id,
                "status": job.status,
                "error": job.error,
                "filename": job.filename,
                "content": None,
                "note": None,
            }
            if job.status != "done" or not job.result_key:
                return status
            path = f"/v1/collections/{collectionId}/export/jobs/{jobId}"
            if job.format not in _INLINE_FORMATS:
                return {**status, "note": f"binary format: download it from statusPath {path}"}
            try:
                data = download_object(
                    s3_client_from_env(),
                    bucket=exports_bucket(),
                    key=job.result_key,
                    max_bytes=EXPORT_INLINE_MAX_BYTES,
                )
            except ObjectTooLarge:
                return {**status, "note": f"file too large to inline: statusPath {path}"}
            return {**status, "content": data.decode("utf-8", errors="replace")}

    @server.tool()
    async def search_stac(
        ctx: Context,
        bbox: list[float] | None = None,
        collections: list[str] | None = None,
        datetime: str | None = None,
        limit: int = 10,
    ) -> dict:
        """STAC item search over the collections you can read — mirrors GET /stac/search
        (bbox [minx,miny,maxx,maxy] WGS84, RFC 3339 datetime or interval). Read-only."""
        base = get_settings().core_base_url.rstrip("/")
        request = SimpleNamespace(base_url=f"{base}/", url=f"{base}/v1/stac/search")
        if bbox is not None and len(bbox) != 4:
            raise ValueError("bbox must be [minx, miny, maxx, maxy]")
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            consume_budget("discovery", user)  # REV-571 : même budget que GET /stac/search
            geo_limits = user_geo_limits(session, user)
            try:
                return _run_search(
                    request,
                    session,
                    user,
                    bbox=tuple(bbox) if bbox else None,
                    intersects=None,
                    datetime_param=datetime,
                    collections=collections,
                    ids=None,
                    limit=max(1, min(limit, 100)),
                    token=None,
                    introspect=introspect_table,
                    repo=features_repository,
                    rls=functools.partial(rls_scope, geo_limits=geo_limits),
                    masked=get_masked_for_user(user=user, session=session),
                    raster=RasterStacCatalog() if is_raster_enabled() else None,
                    limits=geo_limits,
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
