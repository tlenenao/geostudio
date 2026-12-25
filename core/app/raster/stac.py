# SPDX-License-Identifier: Apache-2.0
"""Catalogue STAC des COG hébergés (GEO-10, ADR 0032 § 5). Injecté dans app.stac.routes par
override de dépendance (app.main) : app.raster est au-dessus de app.stac dans le contrat de couches.

Visibilité = celle de l'item (`can_read_item`, jeton invité compris) ET les limites géographiques
(un raster ne se découpe pas : appelant limité => raster absent, fail-closed comme les tuiles)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configs.guest_access import can_read_item, read_tenant_id
from app.items.models import Item
from app.raster.models import RasterAsset
from app.raster.service import refuse_if_raster_geo_limited
from app.sharing.geo_limits import GeoLimitRefused
from app.stac import serializers
from app.stac.serializers import RASTER_COLLECTION_ID, STAC_VERSION

COG_MEDIA_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
STAC_EXTENSIONS = [
    "https://stac-extensions.github.io/projection/v1.1.0/schema.json",
    "https://stac-extensions.github.io/raster/v1.1.0/schema.json",
]


def _rfc3339(dt: datetime) -> str:
    dt = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def raster_item(
    *, base: str, item_id: str, title: str, created_at: datetime, asset: RasterAsset
) -> dict:
    w, s, e, n = (float(v) for v in asset.bounds)
    bands = [
        {
            "nodata": asset.nodata,
            "data_type": asset.dtype,
            "statistics": {
                "minimum": b.get("min"),
                "maximum": b.get("max"),
                "mean": b.get("mean"),
                "stddev": b.get("std"),
            },
        }
        for b in asset.bands
    ]
    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "stac_extensions": STAC_EXTENSIONS,
        "id": item_id,
        "collection": RASTER_COLLECTION_ID,
        "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]},
        "bbox": [w, s, e, n],
        "properties": {"datetime": _rfc3339(created_at), "title": title, "proj:epsg": asset.srid},
        "assets": {
            "cog": {
                "href": f"{base}/raster/{item_id}/cog",
                "type": COG_MEDIA_TYPE,
                "roles": ["data"],
                "title": title,
                "raster:bands": bands,
            }
        },
        "links": [
            {
                "rel": "self",
                "type": "application/geo+json",
                "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}/items/{item_id}",
            },
            {
                "rel": "parent",
                "type": "application/json",
                "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}",
            },
            {
                "rel": "collection",
                "type": "application/json",
                "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}",
            },
            {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
        ],
    }


def _intersects(bounds: list, bbox: tuple[float, float, float, float]) -> bool:
    w, s, e, n = (float(v) for v in bounds)
    minx, miny, maxx, maxy = bbox
    # minx > maxx : rectangle à cheval sur l'antiméridien (REV-364 a, #349).
    lon = (w <= maxx or e >= minx) if minx > maxx else (w <= maxx and e >= minx)
    return lon and s <= maxy and n >= miny


def _in_window(created_at: datetime, window) -> bool:
    """Item Search : `properties.datetime` (= created_at) doit tomber dans l'intervalle demandé."""
    if window is None:
        return True
    at = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
    start, end = window
    return (start is None or at >= start) and (end is None or at <= end)


class RasterStacCatalog:
    def collection(self, *, base: str) -> dict:
        doc = serializers.collection(
            base=base,
            collection_id=RASTER_COLLECTION_ID,
            title="Rasters hébergés (COG)",
            description="Rasters Cloud Optimized GeoTIFF hébergés par GeoStudio.",
            bbox=None,
            temporal_start=None,
        )
        doc.pop("note", None)
        doc["stac_extensions"] = STAC_EXTENSIONS
        doc["item_assets"] = {"cog": {"type": COG_MEDIA_TYPE, "roles": ["data"]}}
        return doc

    def _visible(self, session: Session, user, guest, limits, ids: list[str] | None):
        tenant_id = read_tenant_id(session, user, guest)
        query = (
            select(RasterAsset, Item.title, Item.created_at)
            .join(Item, Item.id == RasterAsset.item_id)
            .where(RasterAsset.tenant_id == tenant_id)
            .order_by(RasterAsset.item_id)
        )
        if ids:
            query = query.where(RasterAsset.item_id.in_(ids))
        # ponytail: filtre de visibilité en Python (can() par ligne) ; SQL si les rasters d'un
        # tenant se comptent un jour en milliers.
        for asset, title, created_at in session.execute(query).all():
            if not can_read_item(session, user, guest, asset.item_id):
                continue
            try:
                refuse_if_raster_geo_limited(session, asset, limits, "stac raster")
            except GeoLimitRefused:
                continue
            yield asset, title, created_at

    def items(self, session, user, guest, limits, *, base, bbox, ids, limit, offset, window=None):
        rows = [
            r
            for r in self._visible(session, user, guest, limits, ids)
            if (bbox is None or _intersects(r[0].bounds, bbox)) and _in_window(r[2], window)
        ]
        page = rows[offset : offset + limit]
        return (
            [
                raster_item(base=base, item_id=a.item_id, title=t, created_at=c, asset=a)
                for a, t, c in page
            ],
            len(rows),
        )

    def item(self, session, user, guest, limits, *, base, item_id):
        for a, t, c in self._visible(session, user, guest, limits, [item_id]):
            return raster_item(base=base, item_id=a.item_id, title=t, created_at=c, asset=a)
        return None
