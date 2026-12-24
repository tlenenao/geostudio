# SPDX-License-Identifier: Apache-2.0
"""CRS offerts par OGC API Features Part 2 (REV-367 a). Module feuille : importé
par `app.features` (paramètre `crs`, en-tête `Content-Crs`) et `app.collections`
(`storageCrs`/`crs` de la description de collection)."""

from typing import Any

# 4326 = lon/lat (CRS84) comme GeoJSON.
# AUD-127 : Lambert-93 + coniques conformes CC42..CC50 + UTM outre-mer (Guyane RGFG95/UTM22N,
# Réunion RGR92/UTM40S, Mayotte RGM04/UTM38S, Antilles RGAF09/UTM20N).
FRANCE_EPSG = (2972, 2975, 4471, 5490, *range(3942, 3951))
SUPPORTED_EPSG = (4326, 3857, 2154, *FRANCE_EPSG)
CRS84_URI = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
CRS84_URN = "urn:ogc:def:crs:OGC:1.3:CRS84"


def resolve_crs(raw: str, *, short_latlon: bool = False) -> tuple[int, bool] | None:
    """Identifiant CRS -> (code EPSG servi, axes lat,lon ?), ou None si non servi.

    Seul endroit où se décide l'ordre des axes (#320) : il dépend de la FORME de
    l'identifiant, pas du code. CRS84 (`urn:ogc:def:crs:OGC:1.3:CRS84`, son URI,
    `CRS:84`) = lon,lat ; les formes faisant autorité de l'EPSG (`urn:ogc:def:crs:EPSG::4326`,
    `urn:x-ogc:…`, URI `…/def/crs/EPSG/0/4326`) = lat,lon. Le raccourci `EPSG:4326` vaut
    lon,lat (API Features, WFS, WMS 1.1.1 — convention x,y usuelle) sauf `short_latlon`
    (WMS 1.3.0, qui l'impose lat,lon). Les CRS projetés servis sont tous est,nord."""
    s = raw.strip().rstrip("/")
    low = s.lower()
    tail = s.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if tail.upper() == "CRS84" or low == "crs:84":
        return 4326, False
    # Q12 : chiffres ASCII seulement ('²'.isdigit() est vrai mais int('²') lève -> 500).
    if not (tail.isascii() and tail.isdigit()) or int(tail) not in SUPPORTED_EPSG:
        return None
    code = int(tail)
    if code != 4326:
        return code, False
    authoritative = low.startswith(("urn:ogc:def:crs:epsg:", "urn:x-ogc:def:crs:epsg:")) or (
        "/def/crs/epsg/" in low
    )
    return code, authoritative or short_latlon


def crs_uri(srid: int) -> str:
    # Part 2 : l'URI EPSG/0/4326 impose lat/lon ; nous servons lon/lat -> CRS84.
    return CRS84_URI if srid == 4326 else f"http://www.opengis.net/def/crs/EPSG/0/{srid}"


def collection_crs_fields(storage_srid: int | None) -> dict[str, Any]:
    """`crs` (liste des CRS servis, dont le CRS de stockage) et `storageCrs`."""
    if not storage_srid:
        return {}
    offered = [crs_uri(s) for s in SUPPORTED_EPSG]
    storage = crs_uri(storage_srid)
    if storage not in offered:
        offered.append(storage)
    return {"crs": offered, "storageCrs": storage}
