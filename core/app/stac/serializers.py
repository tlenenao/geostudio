# SPDX-License-Identifier: Apache-2.0
"""Serializers STAC purs : construisent des dicts (Catalog / Collection / Item /
ItemCollection / conformance) à partir de primitives. Zéro I/O, aucune
dépendance runtime à stac-pydantic (qui reste une dépendance de test). Les
liens sont construits depuis `base` = racine du serveur sans slash final."""

from urllib.parse import quote

from app.catalog.metadata import resolve_license
from app.features.conformance import announced

STAC_VERSION = "1.0.0"

# Collection STAC des COG hébergés (GEO-10), servie par app.raster.stac quand CORE_RASTER_ENABLED.
RASTER_COLLECTION_ID = "geostudio-rasters"


def conformance() -> dict:
    return {"conformsTo": announced("stac")}


def catalog(*, base: str, root: str, collection_ids: list[str]) -> dict:
    links = [
        {"rel": "self", "type": "application/json", "href": f"{base}/stac"},
        {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
        {"rel": "conformance", "type": "application/json", "href": f"{base}/stac/conformance"},
        {"rel": "data", "type": "application/json", "href": f"{base}/stac/collections"},
        {"rel": "search", "type": "application/geo+json", "href": f"{base}/stac/search"},
        # stac-api-validator (REV-098/GAP-04) exige ces deux liens sur la page
        # d'atterrissage (Core conformance). `root` (jamais `base`) : le
        # document OpenAPI et Swagger UI sont montés hors du préfixe /v1, sur
        # l'app FastAPI racine — app/main.py ne les nested pas sous v1_router.
        {"rel": "service-desc", "type": "application/json", "href": f"{root}/openapi.json"},
        {"rel": "service-doc", "type": "text/html", "href": f"{root}/docs"},
    ]
    for cid in collection_ids:
        links.append(
            {"rel": "child", "type": "application/json", "href": f"{base}/stac/collections/{cid}"}
        )
    return {
        "type": "Catalog",
        "stac_version": STAC_VERSION,
        "id": "geostudio",
        "title": "GeoStudio STAC catalog",
        "description": "Catalogue de données GeoStudio exposé en STAC (lecture seule).",
        "conformsTo": announced("stac"),
        "links": links,
    }


WORLD_BBOX = [-180.0, -90.0, 180.0, 90.0]


def collection(
    *,
    base: str,
    collection_id: str,
    title: str,
    description: str,
    bbox: list[float] | None,
    temporal_start: str | None,
    license: str = "",
    license_uri: str = "",
    providers: list[dict] | None = None,
    temporal_end: str | None = None,
) -> dict:
    entry = resolve_license(license) if license else None
    doc = {
        "type": "Collection",
        "stac_version": STAC_VERSION,
        "id": collection_id,
        "title": title,
        "description": description or title or "No description provided.",
        # STAC 1.0 : SPDX, sinon "proprietary"/"various" — jamais "other" (j07-012).
        "license": entry.spdx_id if entry and entry.spdx_id != "other" else "proprietary",
        "extent": {
            "spatial": {"bbox": [bbox if bbox is not None else list(WORLD_BBOX)]},
            "temporal": {"interval": [[temporal_start, temporal_end]]},
        },
        "links": [
            {
                "rel": "self",
                "type": "application/json",
                "href": f"{base}/stac/collections/{collection_id}",
            },
            {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
            {"rel": "parent", "type": "application/json", "href": f"{base}/stac"},
            {
                "rel": "items",
                "type": "application/geo+json",
                "href": f"{base}/stac/collections/{collection_id}/items",
            },
        ],
    }
    if license_uri:
        doc["links"].append({"rel": "license", "href": license_uri})
    if providers:
        doc["providers"] = providers
    if bbox is None:
        doc["note"] = "Emprise indisponible (pas de géométrie ou table vide) : repli emprise monde."
    return doc


def _iter_coords(coords):
    # coords est soit une paire [x, y(, z)], soit une liste imbriquée.
    if coords and isinstance(coords[0], (int, float)):
        yield coords
        return
    for sub in coords:
        yield from _iter_coords(sub)


def _geojson_bbox(geometry: dict | None) -> list[float] | None:
    if not geometry or not geometry.get("coordinates"):
        return None
    xs, ys = [], []
    for x, y, *_ in _iter_coords(geometry["coordinates"]):
        xs.append(float(x))
        ys.append(float(y))
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def item(
    *,
    base: str,
    collection_id: str,
    feature: dict,
    datetime_value: str,
    end_datetime: str | None = None,
) -> dict:
    fid = str(feature["id"])
    fid_q = quote(fid, safe="")
    geometry = feature.get("geometry")
    properties = dict(feature.get("properties") or {})
    properties["datetime"] = datetime_value  # clé réservée : écrase un homonyme (§2.2)
    if end_datetime:
        properties["start_datetime"] = datetime_value
        properties["end_datetime"] = end_datetime
    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "id": fid,
        "collection": collection_id,
        "geometry": geometry,
        "bbox": _geojson_bbox(geometry),
        "properties": properties,
        # GEO-10 : l'entité est servie par OGC API Features (can(), RLS, masquage GAP-22).
        "assets": {
            "data": {
                "href": f"{base}/collections/{collection_id}/items/{fid_q}",
                "type": "application/geo+json",
                "roles": ["data"],
                "title": "Entité (GeoJSON, OGC API Features)",
            }
        },
        "links": [
            {
                "rel": "self",
                "type": "application/geo+json",
                "href": f"{base}/stac/collections/{collection_id}/items/{fid_q}",
            },
            {
                "rel": "parent",
                "type": "application/json",
                "href": f"{base}/stac/collections/{collection_id}",
            },
            {
                "rel": "collection",
                "type": "application/json",
                "href": f"{base}/stac/collections/{collection_id}",
            },
            {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
        ],
    }


def item_collection(
    *, items: list[dict], links: list[dict], number_matched: int | None = None
) -> dict:
    """STAC API ItemCollection : `numberReturned` toujours, `numberMatched` quand le
    total est connu (REV-323 B : il n'était jamais exposé, un client ne pouvait
    pas paginer avec un total)."""
    body = {
        "type": "FeatureCollection",
        "features": items,
        "numberReturned": len(items),
        "links": links,
    }
    if number_matched is not None:
        body["numberMatched"] = number_matched
    return body
