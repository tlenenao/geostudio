# SPDX-License-Identifier: Apache-2.0
"""Tools MCP du domaine catalogue : list_items, search_catalog, get_item,
query_features (SP-43 Étape 8 — extrait de app/mcp/tools.py). get_item
appelle désormais app.items.service.get_item_service, partagée avec
GET /items/{id} (première couche de service partagée entre route REST et
tool MCP de ce dépôt, avec app.items.service.get_sharing_service/
set_sharing_service et app.configs.service.create_config_service)."""

from typing import Annotated

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel, Field

from app.auth.dependency import is_read_only_mode
from app.bbox import parse_bbox_floats
from app.collections import repository as collections_repo
from app.collections.introspection import (
    TableNotFound,
    UnsupportedTable,
    hide_sensitive_columns,
)
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import may_read_sensitive
from app.db import request_scoped_session
from app.features.etag import feature_etag
from app.features.repository import FilterError, select_features
from app.features.rls import rls_scope
from app.filter_values import normalize_filters
from app.items import repository as items_repo
from app.items.schemas import ContentStatus, ItemPage, ItemRead, ItemUpdatePatch
from app.items.service import get_item_service, parse_if_match, update_item_service
from app.mcp.tools.identity import (
    http_exception_to_value_error,
    require_collection_read,
    resolve_actor,
    user_geo_limits,
    without_thumbnail_url,
    without_thumbnail_urls,
)
from app.mcp.tools.write_tools import write_tool
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege

# Mêmes bornes que les routes REST (Query ge=1 / ge=0) : sans elles, page=0 ou
# un OFFSET négatif atteignait PostgreSQL (c08-003, j11-002).
Page = Annotated[int, Field(ge=1)]
Limit = Annotated[int, Field(ge=1)]
Offset = Annotated[int, Field(ge=0)]


class CollectionSearchResult(BaseModel):
    id: str
    title: str
    description: str


def _parse_bbox_tuple(raw: str) -> tuple[float, float, float, float]:
    try:
        parsed = parse_bbox_floats(raw)
    except ValueError:
        raise ValueError("bbox must be minx,miny,maxx,maxy") from None
    assert parsed is not None
    return parsed


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    async def list_items(
        ctx: Context,
        q: str | None = None,
        type: str | None = None,
        scope: str = "all",
        page: Page = 1,
        pageSize: Page = 12,
        sort: str | None = None,
        owner: str | None = None,
        keyword: list[str] | None = None,
        bbox: str | None = None,
        status: ContentStatus | None = None,
    ) -> ItemPage:
        """List catalog items — mirrors GET /items. scope: all|mine|shared|public."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            return without_thumbnail_urls(
                items_repo.list_items(
                    session,
                    tenant_id=user.tenant_id,
                    current_user_id=user.id,
                    q=q,
                    resource_type=type,
                    scope=scope,
                    page=page,
                    page_size=pageSize,
                    sort=sort,
                    owner=owner,
                    keywords=keyword,
                    bbox=_parse_bbox_tuple(bbox) if bbox else None,
                    status=status,
                )
            )

    @server.tool()
    async def search_catalog(
        ctx: Context,
        q: str | None = None,
        type: str | None = None,
        scope: str = "all",
        page: Page = 1,
        pageSize: Page = 12,
        sort: str | None = None,
        owner: str | None = None,
        keyword: list[str] | None = None,
        bbox: str | None = None,
        status: ContentStatus | None = None,
    ) -> ItemPage:
        """Search the catalog (hybrid trigram + vector ranking on q) — items
        only, not collections. Same permissions/parameters as list_items;
        registered as its own tool for agent discoverability of the search
        capability (SP-7 MCP v1)."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            return without_thumbnail_urls(
                items_repo.list_items(
                    session,
                    tenant_id=user.tenant_id,
                    current_user_id=user.id,
                    q=q,
                    resource_type=type,
                    scope=scope,
                    page=page,
                    page_size=pageSize,
                    sort=sort,
                    owner=owner,
                    keywords=keyword,
                    bbox=_parse_bbox_tuple(bbox) if bbox else None,
                    status=status,
                )
            )

    @server.tool()
    @write_tool
    async def update_item(
        ctx: Context,
        itemId: str,
        expectedUpdatedAt: str,
        title: str | None = None,
        abstract: str | None = None,
        keywords: list[str] | None = None,
        license: str | None = None,
        language: str | None = None,
        contentStatus: ContentStatus | None = None,
        categories: list[str] | None = None,
    ) -> ItemRead:
        """Update an item's catalog metadata — mirrors PATCH /items/{id}
        (same privilege guards: write access, kind privilege, and
        catalog.manage for `contentStatus`/`categories`). `expectedUpdatedAt`
        is REQUIRED (the item's `updatedAt` as last read): the write is refused
        if the item changed in between (same guard as the REST If-Match
        header, REV-383). Publication and sharing stay
        on `set_sharing`."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            try:
                result = update_item_service(
                    session,
                    item_id=itemId,
                    user=user,
                    patch=ItemUpdatePatch(
                        title=title,
                        abstract=abstract,
                        keywords=keywords,
                        license=license,
                        language=language,
                        contentStatus=contentStatus,
                        categories=categories,
                    ),
                    expected_updated_at=parse_if_match(expectedUpdatedAt),
                    actor_kind="agent",
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return without_thumbnail_url(result)

    @server.tool()
    async def search_collections(
        ctx: Context, q: str | None = None, page: Page = 1, pageSize: Page = 12
    ) -> list[CollectionSearchResult]:
        """Search collections (hybrid trigram + vector ranking on q, same
        mechanism as search_catalog for items) — collections were never
        searchable from an agent before this tool (GAP-40/47)."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            can_see_all = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
            cols = collections_repo.list_visible_collections(
                session,
                tenant_id=user.tenant_id,
                user_id=user.id,
                can_see_all=can_see_all,
                q=q,
            )
            pageSize = min(pageSize, items_repo.MAX_PAGE_SIZE)
            start = (page - 1) * pageSize
            page_cols = cols[start : start + pageSize]
            return [
                CollectionSearchResult(id=c.id, title=c.title, description=c.description)
                for c in page_cols
            ]

    @server.tool()
    async def query_features(
        ctx: Context,
        collectionId: str,
        bbox: str | None = None,
        geomIntersects: dict | None = None,
        filters: dict[str, str | list[str]] | None = None,
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> dict:
        """Read features from a collection — mirrors GET
        /collections/{id}/items (bbox, attribute filters, pagination), same
        permissions/RLS. No natural-language-to-filter translation: filters
        are structured field=value pairs, like any OGC client (SP-7 MCP v1). A `<field>__in`
        filter takes a list of literal values (commas allowed) or, legacy, a
        comma-separated string (`\\,` = literal comma) — REV-313.
        geomIntersects: a GeoJSON geometry object (already parsed, unlike the
        REST route's query-string form) — relayed to select_features exactly
        like bbox/filters (GAP-47). Each feature carries its `etag` (pass it to
        update_feature as expectedEtag)."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            col = require_collection_read(session, user=user, collection_id=collectionId)
            try:
                info = introspect_table(session, col.table_name)
            except TableNotFound as exc:
                raise ValueError("collection backing table not found") from exc
            except UnsupportedTable as exc:
                raise ValueError(exc.reason) from exc
            parsed_bbox = _parse_bbox_tuple(bbox) if bbox else None
            masked = not may_read_sensitive(session, user, col)
            # GAP-22 : sync_masked_role_grants (Task 3) only REVOKEs column-level
            # SELECT for gis_rls_masked — it never grants table-level SELECT
            # (§1.2/§3.3 of the design doc: a table-level GRANT would make any
            # later column REVOKE a no-op). That means a SELECT list that still
            # *names* a revoked column fails the whole statement with
            # "permission denied for table" under the masked role — verified
            # empirically against a real Postgres in this session, it does not
            # gracefully drop just that column. select_features() builds its
            # column list from `info.columns` (introspected before entering the
            # masked scope, so it always includes sensitive columns) — the
            # sensitive columns must be stripped from `info` itself before the
            # masked query runs, not just relied on the GRANT/REVOKE alone.
            if masked:
                info = hide_sensitive_columns(info, col.sensitive_fields)
            try:
                with rls_scope(
                    session,
                    col.tenant_id,
                    masked=masked,
                    geo_limits=user_geo_limits(session, user),
                ):
                    page = select_features(
                        session,
                        info,
                        limit=min(limit, 1000),
                        offset=offset,
                        bbox=parsed_bbox,
                        geom_intersects=geomIntersects,
                        filters=normalize_filters(filters),
                        count_mode="capped",
                    )
            except FilterError as exc:
                raise ValueError(f"unknown filter field: {exc.field}") from exc
            return {
                "type": "FeatureCollection",
                # Même vue que GET /items/{fid} (stockage, masquée) : etag passable à
                # update_feature.
                "features": [{**f, "etag": feature_etag(f)} for f in page.features],
                "numberMatched": page.number_matched,
                "numberMatchedLowerBound": page.number_matched_lower_bound,
                "numberReturned": page.number_returned,
            }

    @server.tool()
    async def get_item(ctx: Context, itemId: str) -> ItemRead:
        """Get one catalog item by id — mirrors GET /items/{id}."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            try:
                result = get_item_service(session, item_id=itemId, user=user)
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return without_thumbnail_url(result)
