# SPDX-License-Identifier: Apache-2.0
"""GEO-10 : COG hébergés téléchargeables et décrits en STAC, sous can() et limites géographiques."""

from datetime import UTC, datetime

import pytest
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


from app.raster.stac import RasterStacCatalog as _Cat  # noqa: E402
from app.stac import routes as stac_routes  # noqa: E402


def _with_catalog(env):  # noqa: F811
    env.app.dependency_overrides[stac_routes.get_raster_catalog] = lambda: _Cat()


def test_raster_collection_is_listed_and_browsable(env):  # noqa: F811
    _with_catalog(env)
    c = env.client
    assert any(
        link["href"].endswith("/stac/collections/geostudio-rasters")
        for link in c.get("/v1/stac").json()["links"]
        if link["rel"] == "child"
    )
    ids = [x["id"] for x in c.get("/v1/stac/collections").json()["collections"]]
    assert ids[-1] == "geostudio-rasters"
    paged = c.get("/v1/stac/collections", params={"limit": 1, "offset": ids.index(ids[-1])})
    assert [x["id"] for x in paged.json()["collections"]] == ["geostudio-rasters"]
    assert not any(link["rel"] == "next" for link in paged.json()["links"])
    coll = c.get("/v1/stac/collections/geostudio-rasters").json()
    assert coll["item_assets"]["cog"]["roles"] == ["data"]
    items = c.get("/v1/stac/collections/geostudio-rasters/items").json()
    assert [f["id"] for f in items["features"]] == [env.ids.raster] and items["numberMatched"] == 1
    one = c.get(f"/v1/stac/collections/geostudio-rasters/items/{env.ids.raster}")
    assert one.status_code == 200 and one.headers["content-type"].startswith("application/geo+json")


def test_raster_items_hidden_from_a_reader_without_access(env):  # noqa: F811
    _with_catalog(env)
    env.who["user"] = env.users["bob"]
    body = env.client.get("/v1/stac/collections/geostudio-rasters/items").json()
    assert body["features"] == [] and body["numberMatched"] == 0
    assert (
        env.client.get(f"/v1/stac/collections/geostudio-rasters/items/{env.ids.raster}").status_code
        == 404
    )


def test_search_includes_rasters_unless_filtered_out(env):  # noqa: F811
    _with_catalog(env)
    c = env.client
    got = {f["collection"] for f in c.get("/v1/stac/search").json()["features"]}
    assert "geostudio-rasters" in got
    only = c.get("/v1/stac/search", params={"collections": "geostudio-rasters"}).json()["features"]
    assert [f["id"] for f in only] == [env.ids.raster]
    far = c.get(
        "/v1/stac/search", params={"collections": "geostudio-rasters", "bbox": "10,10,11,11"}
    )
    assert far.json()["features"] == []
    spatial = c.get(
        "/v1/stac/search", params={"intersects": '{"type":"Point","coordinates":[2.1,48.5]}'}
    )
    assert "geostudio-rasters" not in {f["collection"] for f in spatial.json()["features"]}


def test_search_next_token_paginates_into_the_raster_collection(env):  # noqa: F811
    _with_catalog(env)
    r = env.client.post("/v1/stac/search", json={"collections": ["geostudio-rasters"], "limit": 1})
    assert [f["id"] for f in r.json()["features"]] == [env.ids.raster]
    assert not any(link["rel"] == "next" for link in r.json()["links"])


def test_without_catalog_the_raster_collection_does_not_exist(env):  # noqa: F811
    env.app.dependency_overrides[stac_routes.get_raster_catalog] = lambda: None
    assert env.client.get("/v1/stac/collections/geostudio-rasters").status_code == 404


def test_search_datetime_filters_rasters_on_their_item_datetime(env):  # noqa: F811
    _with_catalog(env)
    c = env.client
    params = {"collections": "geostudio-rasters"}
    old = c.get(
        "/v1/stac/search",
        params={**params, "datetime": "2020-01-01T00:00:00Z/2020-12-31T00:00:00Z"},
    )
    assert old.json()["features"] == []
    now = c.get("/v1/stac/search", params={**params, "datetime": "2020-01-01T00:00:00Z/.."})
    assert [f["id"] for f in now.json()["features"]] == [env.ids.raster]


@pytest.mark.parametrize(
    ("bounds", "seen"),
    [([178, -18, 180, -16], True), ([-179, -18, -175, -16], True), ([0, -18, 10, -16], False)],
)
def test_bbox_across_the_antimeridian_matches_both_sides(bounds, seen):
    """#349 : minx > maxx = rectangle à cheval sur ±180, pas une fenêtre vide."""
    from app.raster.stac import _intersects

    assert _intersects(bounds, (170.0, -20.0, -170.0, -10.0)) is seen
