# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : `render_map` — PNG d'une carte (couches de collections, symbologie déclarative)
par le renderer Pillow du WMS (ADR 0020), sur fond blanc : aucun fond tiers, donc aucune
requête sortante (pas de SSRF possible). Même lecture que GetMap : `can()` sur la carte puis
`get_collection_for_read` par couche, `_read` du WMS (RLS + limites géographiques, masquage
GAP-22, `statement_timeout`), mêmes plafonds (8 couches, 2 000 entités par couche, 6 000 par
image) et mêmes créneaux de rendu. Ne dépend ni de CORE_OWS_WMS_ENABLED ni de `owsEnabled`
(aucune route OGC exposée). P6 : budget `ogc-read` partagé avec GetMap. P7 : une couche
illisible est sautée et signalée (`skippedLayers`, raison `unavailable` identique pour une
collection absente ou interdite)."""

import functools
import math

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP, Image

from app.collections.introspection import hide_sensitive_columns
from app.collections.introspection_pg import introspect_table
from app.collections.routes import get_collection_for_read
from app.collections.sensitive import may_read_sensitive
from app.configs import repository as configs_repo
from app.db import request_scoped_session
from app.features import repository as features_repository
from app.features.rls import rls_scope
from app.mcp.tools.identity import (
    McpToolError,
    require_access,
    resolve_actor,
    rest_budget,
    user_geo_limits,
)
from app.ows import render
from app.ows.routes import _OwsError
from app.ows.wms_routes import (
    _RENDER_SLOTS,
    _RENDER_WAIT_S,
    EDGE_BUFFER_PX,
    MAX_FEATURES_PER_LAYER,
    MAX_FEATURES_PER_REQUEST,
    MAX_LAYERS,
    _query_bbox,
    _read,
)
from app.styles.model import kind_of_geometry_type, style_from_symbology

MIN_DIM, MAX_DIM = 64, 1600  # PNG borné (≤ 1600² px) pour un contenu image MCP
_HALF_WORLD = 20037508.342789244
_RES_Z0 = 2 * _HALF_WORLD / 512  # MapLibre : tuiles de 512 px
_WHITE = (255, 255, 255)


def view_bbox_3857(
    center: tuple[float, float], zoom: float, width: int, height: int
) -> tuple[float, float, float, float]:
    lon, lat = center
    lat = max(min(lat, 85.0511), -85.0511)
    x = lon * _HALF_WORLD / 180
    y = math.log(math.tan((90 + lat) * math.pi / 360)) * _HALF_WORLD / math.pi
    res = _RES_Z0 / (2**zoom)
    return (x - width * res / 2, y - height * res / 2, x + width * res / 2, y + height * res / 2)


def register(server: FastMCP, session_factory) -> None:
    consume_budget = rest_budget()

    @server.tool(structured_output=False)
    async def render_map(ctx: Context, itemId: str, width: int = 800, height: int = 600) -> list:
        """Render a saved map item to a PNG (its visible collection layers with their
        symbology, white background, no third-party basemap) so you can check the result
        visually. Returns the image, then {"skippedLayers": [{id, reason}], "truncatedLayers":
        [ids]} — reasons: unavailable (layer you cannot read), unsupported (non-collection
        layer), limit (more than 8 layers). Read-only."""
        width, height = max(MIN_DIM, min(width, MAX_DIM)), max(MIN_DIM, min(height, MAX_DIM))
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            consume_budget("ogc-read", user)
            if not _RENDER_SLOTS.acquire(timeout=_RENDER_WAIT_S):
                raise McpToolError(503, "server busy")
            try:
                return _render(session, user, itemId, width, height)
            except _OwsError as exc:
                raise McpToolError(exc.status, exc.message) from None
            finally:
                _RENDER_SLOTS.release()


def _render(session, user, item_id: str, width: int, height: int) -> list:
    require_access(session, user=user, item_id=item_id, action="read")
    cfg = configs_repo.get_config_by_item(session, item_id)
    if cfg is None or cfg.kind != "map" or cfg.config.map is None:
        raise McpToolError(422, "not a map item")
    mapcfg = cfg.config.map
    bbox = view_bbox_3857(mapcfg.view.center, mapcfg.view.zoom, width, height)
    qbox = _query_bbox(bbox, 3857, width, height, EDGE_BUFFER_PX)
    canvas = render.new_canvas(bbox, width, height)
    rls = functools.partial(rls_scope, geo_limits=user_geo_limits(session, user))
    skipped: list[dict] = []
    truncated: list[str] = []
    budget, drawn = MAX_FEATURES_PER_REQUEST, 0
    for layer in (ly for ly in mapcfg.layers if ly.visible):
        if not layer.collectionId:
            skipped.append({"id": layer.id, "reason": "unsupported"})
            continue
        if drawn >= MAX_LAYERS or budget <= 0:
            skipped.append({"id": layer.id, "reason": "limit"})
            continue
        try:
            col = get_collection_for_read(session, user, layer.collectionId)
        except HTTPException:
            skipped.append({"id": layer.id, "reason": "unavailable"})
            continue
        info = introspect_table(session, col.table_name)
        if info.geometry_column is None:
            skipped.append({"id": layer.id, "reason": "unsupported"})
            continue
        masked = not may_read_sensitive(session, user, col)
        if masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        feats, more = _read(
            session,
            rls,
            features_repository,
            col,
            info,
            masked,
            bbox=qbox,
            srid=3857,
            out_srid=3857,
            limit=min(MAX_FEATURES_PER_LAYER, budget),
        )
        drawn += 1
        budget -= len(feats)
        if more:
            truncated.append(layer.id)
        kind = layer.geometryKind or kind_of_geometry_type(col.geometry_type)
        render.draw_features(canvas, feats, style_from_symbology(layer.symbology, kind))
    png = render.to_png(canvas, _WHITE)
    return [Image(data=png, format="png"), {"skippedLayers": skipped, "truncatedLayers": truncated}]
