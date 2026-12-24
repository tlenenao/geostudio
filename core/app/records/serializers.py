# SPDX-License-Identifier: Apache-2.0
"""OGC API Records Part 1 (OGC 20-004r1) : un item du catalogue = un record GeoJSON."""

from collections.abc import Sequence

from app.catalog.metadata import resolve_inspire_theme, resolve_license
from app.features.conformance import announced
from app.items.schemas import ItemRead

SPEC = "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf"
RECORD_CORE = f"{SPEC}/record-core"
CONFORMANCE = announced("records")
CATALOG_ID = "catalog"
DATASETS_ID = "datasets"  # I03 : les collections de données, alignées sur STAC et DCAT-AP


def _polygon(bbox: Sequence[float]) -> dict:
    minx, miny, maxx, maxy = bbox
    return {
        "type": "Polygon",
        "coordinates": [[[minx, miny], [maxx, miny], [maxx, maxy], [minx, maxy], [minx, miny]]],
    }


def record(*, base: str, item: ItemRead) -> dict:
    props: dict = {
        "type": item.resourceType,
        "title": item.title,
        "description": item.abstract,
        "keywords": list(item.keywords),
        "language": {"code": item.language},
        "created": item.date,
        "updated": item.updatedAt,
        # Revue L6 M2 : un moissonneur authentifié doit voir qu'un item est déprécié.
        "status": item.contentStatus,
    }
    lic = resolve_license(item.license) if item.license else None
    if lic is not None:
        props["license"] = lic.spdx_id
    items = f"{base}/records/collections/{CATALOG_ID}"
    return {
        "id": item.pk,
        "type": "Feature",
        "conformsTo": [RECORD_CORE],
        "time": None,
        "geometry": _polygon(item.bbox) if item.bbox else None,
        "properties": props,
        "links": [
            {"rel": "self", "type": "application/geo+json", "href": f"{items}/items/{item.pk}"},
            {"rel": "collection", "type": "application/json", "href": items},
            {
                "rel": "describedby",
                "type": "application/xml",
                "title": "ISO 19139",
                "href": f"{base}/items/{item.pk}/metadata",
            },
        ],
    }


def catalog(*, base: str) -> dict:
    href = f"{base}/records/collections/{CATALOG_ID}"
    return {
        "id": CATALOG_ID,
        "type": "Collection",
        "itemType": "record",
        "title": "Catalogue GeoStudio",
        "description": "Cartes, applications, tableaux de bord et jeux de données du catalogue.",
        "links": [
            {"rel": "self", "type": "application/ogc-catalog+json", "href": href},
            {"rel": "items", "type": "application/geo+json", "href": f"{href}/items"},
        ],
    }


def datasets_catalog(*, base: str) -> dict:
    href = f"{base}/records/collections/{DATASETS_ID}"
    return {
        "id": DATASETS_ID,
        "type": "Collection",
        "itemType": "record",
        "title": "Jeux de données GeoStudio",
        "description": "Collections de données, mêmes fiches que STAC et DCAT-AP.",
        "links": [
            {"rel": "self", "type": "application/ogc-catalog+json", "href": href},
            {"rel": "items", "type": "application/geo+json", "href": f"{href}/items"},
        ],
    }


def dataset_record(*, base: str, col, bbox: list[float] | None, created: str, updated: str) -> dict:
    """Une collection de données = un record. Mêmes champs source que app.dcat.serializers.dataset
    et app.stac.serializers.collection (licence au format STAC, dates au format DCAT)."""
    lic = resolve_license(col.license) if col.license else None
    props: dict = {
        "type": "dataset",
        "title": col.title,
        "description": col.description or col.title or "No description provided.",
        "keywords": list(col.keywords or []),
        "language": {"code": col.language},
        "created": created,
        "updated": updated,
        "license": lic.spdx_id if lic and lic.spdx_id != "other" else "proprietary",
    }
    theme = resolve_inspire_theme(col.inspire_theme) if col.inspire_theme else None
    if theme is not None:
        props["themes"] = [
            {
                "concepts": [{"id": theme.id, "url": theme.uri}],
                "scheme": "http://inspire.ec.europa.eu/theme",
            }
        ]
    if col.contact:
        props["contacts"] = [
            {"emails": [{"value": col.contact}]} if "@" in col.contact else {"name": col.contact}
        ]
    if col.producer:
        props.setdefault("contacts", []).append({"name": col.producer, "roles": ["producer"]})
    href = f"{base}/records/collections/{DATASETS_ID}"
    links = [
        {"rel": "self", "type": "application/geo+json", "href": f"{href}/items/{col.id}"},
        {"rel": "collection", "type": "application/json", "href": href},
        {
            "rel": "alternate",
            "type": "application/json",
            "title": "STAC Collection",
            "href": f"{base}/stac/collections/{col.id}",
        },
        {
            "rel": "alternate",
            "type": "application/ld+json",
            "title": "DCAT-AP Dataset",
            "href": f"{base}/dcat/datasets/{col.id}",
        },
        {
            "rel": "describedby",
            "type": "application/xml",
            "title": "ISO 19139",
            "href": f"{base}/collections/{col.id}/metadata",
        },
        {
            "rel": "items",
            "type": "application/geo+json",
            "href": f"{base}/collections/{col.id}/items",
        },
    ]
    if col.license_uri:
        links.append({"rel": "license", "href": col.license_uri})
    start = col.temporal_start.isoformat() if col.temporal_start else None
    end = col.temporal_end.isoformat() if col.temporal_end else None
    return {
        "id": col.id,
        "type": "Feature",
        "conformsTo": [RECORD_CORE],
        "time": {"interval": [start or "..", end or ".."]} if start or end else None,
        "geometry": _polygon(bbox) if bbox else None,
        "properties": props,
        "links": links,
    }
