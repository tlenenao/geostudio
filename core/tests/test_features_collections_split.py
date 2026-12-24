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


def test_apply_collection_patch_rejects_inverted_period_without_http():
    col = SimpleNamespace(is_public=False, temporal_start=None, temporal_end=None)
    body = CollectionPatch(temporalStart=date(2026, 2, 1), temporalEnd=date(2026, 1, 1))
    with pytest.raises(ApiError) as exc:
        apply_collection_patch(None, None, col, body, introspect=None)
    assert exc.value.status_code == 422
