# SPDX-License-Identifier: Apache-2.0
"""Analyse des paramètres de requête OGC API Features (bbox, crs, sortby,
geom_intersects, filtres simples) et liens de pagination : fonctions pures."""

import json
from typing import Any

from fastapi import Request
from shapely.geometry import shape

from app.bbox import parse_bbox_floats
from app.errors import ValidationHTTPException
from app.features.repository import FeaturePage
from app.filter_values import fold_query_filters
from app.ogc_crs import SUPPORTED_EPSG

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
