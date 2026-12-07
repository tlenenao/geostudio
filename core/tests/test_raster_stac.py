# SPDX-License-Identifier: Apache-2.0
"""GEO-10 : COG hébergés téléchargeables et décrits en STAC, sous can() et limites géographiques."""

from datetime import UTC, datetime

from stac_pydantic import Item

from app.configs.geo_limits_dep import get_request_geo_limits
from app.raster.models import RasterAsset
from app.raster.stac import COG_MEDIA_TYPE, RasterStacCatalog, raster_item
from tests.test_raster_routes import _box, env  # noqa: F401  (fixture)


def _asset(item_id="r1"):
    return RasterAsset(
        item_id=item_id,
        tenant_id="t",
        source_key="t/j/cog.tif",
        srid=2154,
        bounds=[2.0, 48.36, 2.64, 49.0],
        width=64,
        height=64,
        dtype="float32",
        nodata=-9999.0,
        bands=[{"index": 1, "min": 1.0, "max": 9.0, "mean": 5.0, "std": 2.0}],
        size_bytes=10,
    )


def test_raster_item_is_valid_stac_with_a_cog_asset():
    doc = raster_item(
        base="http://t/v1",
        item_id="r1",
        title="Ortho",
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
        asset=_asset(),
    )
    Item(**doc)
    cog = doc["assets"]["cog"]
    assert cog["href"] == "http://t/v1/raster/r1/cog" and cog["type"] == COG_MEDIA_TYPE
    assert cog["roles"] == ["data"]
    assert doc["properties"]["proj:epsg"] == 2154
    assert cog["raster:bands"][0]["nodata"] == -9999.0
    assert doc["bbox"] == [2.0, 48.36, 2.64, 49.0]
    assert doc["collection"] == "geostudio-rasters"


def test_cog_download_redirects_to_a_presigned_url(env):  # noqa: F811
    r = env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"].endswith("/cog.tif")
    assert r.headers["cache-control"] == "private, no-store"


def test_cog_download_is_404_for_unreadable_or_non_raster(env):  # noqa: F811
    env.who["user"] = env.users["bob"]
    assert (
        env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False).status_code
        == 404
    )
    env.who["user"] = env.users["alice"]
    assert (
        env.client.get(f"/v1/raster/{env.ids.other}/cog", follow_redirects=False).status_code == 404
    )


def test_cog_download_refused_under_geo_limit(env):  # noqa: F811
    env.app.dependency_overrides[get_request_geo_limits] = lambda: {"x": [_box(0, 0, 1, 1)]}
    r = env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False)
    assert (
        r.status_code == 403
    )  # raster sans collection de référence + appelant limité : fail-closed


def test_catalog_lists_only_readable_rasters(env):  # noqa: F811
    cat = RasterStacCatalog()
    with env.Session() as s:
        items, total = cat.items(
            s,
            env.users["alice"],
            None,
            {},
            base="http://t/v1",
            bbox=None,
            ids=None,
            limit=10,
            offset=0,
        )
        assert total == 1 and items[0]["id"] == env.ids.raster
        assert cat.items(
            s,
            env.users["bob"],
            None,
            {},
            base="http://t/v1",
            bbox=None,
            ids=None,
            limit=10,
            offset=0,
        ) == ([], 0)
        assert cat.items(
            s,
            env.users["alice"],
            None,
            {},
            base="http://t/v1",
            bbox=(10.0, 10.0, 11.0, 11.0),
            ids=None,
            limit=10,
            offset=0,
        ) == ([], 0)
        assert (
            cat.item(s, env.users["bob"], None, {}, base="http://t/v1", item_id=env.ids.raster)
            is None
        )
        assert cat.items(
            s,
            env.users["alice"],
            None,
            {"x": [_box(0, 0, 1, 1)]},
            base="http://t/v1",
            bbox=None,
            ids=None,
            limit=10,
            offset=0,
        ) == ([], 0)
