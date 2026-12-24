# SPDX-License-Identifier: Apache-2.0
"""Q03 : routeurs Features/Collections minces, services importables et testables sans HTTP."""

import pathlib
from datetime import date
from types import SimpleNamespace

import pytest

from app.collections.patching import apply_collection_patch
from app.collections.schemas import CollectionPatch
from app.errors import ApiError, ValidationHTTPException
from app.features.params import parse_crs, parse_sortby
from app.ogc_crs import resolve_crs

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
SPLIT = {
    "features": ["routes", "deps", "params", "writes", "write_routes", "analytics_routes"],
    "collections": [
        "routes",
        "deps",
        "access",
        "patching",
        "registration_routes",
        "sharing_routes",
        "system_tables",
    ],
}


def test_split_modules_stay_under_500_lines():
    sizes = {
        f"{pkg}/{mod}.py": len((APP / pkg / f"{mod}.py").read_text().splitlines())
        for pkg, mods in SPLIT.items()
        for mod in mods
    }
    assert max(sizes.values()) <= 500, sizes


def test_params_are_pure_functions():
    assert parse_sortby("-nom,+id") == [("nom", True), ("id", False)]
    assert parse_crs("http://www.opengis.net/def/crs/OGC/1.3/CRS84", "crs") == 4326
    with pytest.raises(ValidationHTTPException):
        parse_crs("EPSG:999999", "crs")
    # #320 : Part 2 sert lon,lat ; toute forme qui impose lat,lon est refusée.
    assert parse_crs("CRS:84", "crs") == parse_crs("EPSG:4326", "crs") == 4326
    for latlon in ("urn:ogc:def:crs:EPSG::4326", "http://www.opengis.net/def/crs/epsg/0/4326"):
        with pytest.raises(ValidationHTTPException):
            parse_crs(latlon, "crs")


def test_resolve_crs_axis_order_by_identifier_form():
    """#320 : l'ordre des axes dépend de la forme de l'identifiant, pas du code."""
    lonlat = ("urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:OGC::CRS84", "CRS:84",
              "http://www.opengis.net/def/crs/OGC/1.3/CRS84", "EPSG:4326", "epsg:4326")  # fmt: skip
    latlon = ("urn:ogc:def:crs:EPSG::4326", "urn:x-ogc:def:crs:EPSG:4326",
              "http://www.opengis.net/def/crs/EPSG/0/4326")  # fmt: skip
    assert all(resolve_crs(r) == (4326, False) for r in lonlat)
    assert all(resolve_crs(r) == (4326, True) for r in latlon)
    assert resolve_crs("EPSG:4326", short_latlon=True) == (4326, True)  # WMS 1.3.0
    assert resolve_crs("CRS:84", short_latlon=True) == (4326, False)
    assert resolve_crs("urn:ogc:def:crs:EPSG::2154") == (2154, False)
    assert resolve_crs("EPSG:27572") is None and resolve_crs("CRS:83") is None


def test_apply_collection_patch_rejects_inverted_period_without_http():
    col = SimpleNamespace(is_public=False, temporal_start=None, temporal_end=None)
    body = CollectionPatch(temporalStart=date(2026, 2, 1), temporalEnd=date(2026, 1, 1))
    with pytest.raises(ApiError) as exc:
        apply_collection_patch(None, None, col, body, introspect=None)
    assert exc.value.status_code == 422
