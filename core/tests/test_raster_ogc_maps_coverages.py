# SPDX-License-Identifier: Apache-2.0
"""I02 : OGC API Maps et Coverages (sous-ensemble) sur les rasters, via le proxy TiTiler.

`GET /raster/{id}/map` (Maps Part 1 core : bbox CRS84, width/height, PNG/JPEG) et
`GET /raster/{id}/coverage` (Coverages : GeoTIFF des valeurs brutes, bbox, width/height).
Mêmes gardes que les tuiles (lecture de l'item, limites géographiques), URL S3 côté serveur."""

from app.collections.models import Collection
from app.configs.geo_limits_dep import get_request_geo_limits
from app.raster.models import RasterAsset
from tests.test_raster_routes import BUCKET, _box, env  # noqa: F401  (fixture partagée)

_CRS84 = "<http://www.opengis.net/def/crs/OGC/1.3/CRS84>"


def _src(env):  # noqa: F811
    return f"url=s3%3A%2F%2F{BUCKET}%2F{env.ids.tenant}%2Fjob%2Fcog.tif"


def test_map_defaults_to_raster_extent_in_crs84_png(env):  # noqa: F811
    env.httpserver.expect_request(
        "/cog/bbox/2.0,48.36,2.64,49.0/1024x1024.png",
        query_string=f"{_src(env)}&dst_crs=epsg%3A4326",
    ).respond_with_data(b"\x89PNG-map", content_type="image/png")
    r = env.client.get(f"/v1/raster/{env.ids.raster}/map", params={"url": "s3://evil/x.tif"})
    assert r.status_code == 200 and r.content == b"\x89PNG-map"
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-crs"] == _CRS84
    assert r.headers["content-bbox"] == "2.0,48.36,2.64,49.0"


def test_map_bbox_size_format_and_render_params(env):  # noqa: F811
    env.httpserver.expect_request(
        "/cog/bbox/2.1,48.5,2.3,48.6/400x200.jpeg",
        query_string=f"{_src(env)}&dst_crs=epsg%3A4326&rescale=0%2C4000",
    ).respond_with_data(b"JPEG", content_type="image/jpeg")
    r = env.client.get(
        f"/v1/raster/{env.ids.raster}/map",
        params={
            "bbox": "2.1,48.5,2.3,48.6",
            "width": 400,
            "height": 200,
            "f": "jpeg",
            "rescale": "0,4000",
        },
    )
    assert r.status_code == 200 and r.content == b"JPEG"
    assert r.headers["content-type"] == "image/jpeg"


def test_map_height_follows_bbox_aspect_when_only_width_given(env):  # noqa: F811
    env.httpserver.expect_request("/cog/bbox/2.0,48.0,3.0,48.5/512x256.png").respond_with_data(b"p")
    r = env.client.get(
        f"/v1/raster/{env.ids.raster}/map", params={"bbox": "2,48,3,48.5", "width": 512}
    )
    assert r.status_code == 200


def test_map_rejects_invalid_parameters_with_400(env):  # noqa: F811
    base = f"/v1/raster/{env.ids.raster}/map"
    for params in (
        {"bbox": "2,48,3"},
        {"bbox": "3,48,2,49"},  # minx > maxx
        {"bbox": "2,48,2,49"},  # emprise vide
        {"bbox": "2,48,3,95"},  # hors CRS84
        {"width": 5000},
        {"height": 0},
        {"f": "gif"},
        {"bbox-crs": "http://www.opengis.net/def/crs/EPSG/0/2154"},
        {"rescale": "0;rm"},
    ):
        assert env.client.get(base, params=params).status_code == 400, params


def test_coverage_returns_native_geotiff_capped(env):  # noqa: F811
    env.httpserver.expect_request(
        "/cog/bbox/2.0,48.36,2.64,49.0.tif",
        query_string=f"{_src(env)}&dst_crs=epsg%3A4326&max_size=4096",
    ).respond_with_data(b"II*\x00cov", content_type="image/tiff")
    r = env.client.get(f"/v1/raster/{env.ids.raster}/coverage")
    assert r.status_code == 200 and r.content == b"II*\x00cov"
    assert r.headers["content-type"] == "image/tiff; application=geotiff"
    assert r.headers["content-crs"] == "<http://www.opengis.net/def/crs/EPSG/0/4326>"


def test_coverage_is_reprojected_to_native_crs_not_titiler_wgs84_default(env):  # noqa: F811
    # rio-tiler Reader.part : sans dst_crs, la sortie suit coord_crs (WGS84) ; il faut donc
    # demander explicitement le CRS natif pour que l'en-tête Content-Crs dise vrai.
    with env.Session() as s:
        s.get(RasterAsset, env.ids.raster).srid = 2154
        s.commit()
    env.httpserver.expect_request(
        "/cog/bbox/2.0,48.36,2.64,49.0.tif",
        query_string=f"{_src(env)}&dst_crs=epsg%3A2154&max_size=4096",
    ).respond_with_data(b"II*\x00l93", content_type="image/tiff")
    r = env.client.get(f"/v1/raster/{env.ids.raster}/coverage")
    assert r.status_code == 200 and r.content == b"II*\x00l93"
    assert r.headers["content-crs"] == "<http://www.opengis.net/def/crs/EPSG/0/2154>"


def test_coverage_subset_by_bbox_and_size(env):  # noqa: F811
    env.httpserver.expect_request(
        "/cog/bbox/2.1,48.5,2.3,48.6/20x10.tif", query_string=f"{_src(env)}&dst_crs=epsg%3A4326"
    ).respond_with_data(b"II*\x00sub")
    r = env.client.get(
        f"/v1/raster/{env.ids.raster}/coverage",
        params={"bbox": "2.1,48.5,2.3,48.6", "width": 20, "height": 10},
    )
    assert r.status_code == 200 and r.content == b"II*\x00sub"


def test_coverage_rejects_non_geotiff_format_and_bad_bbox(env):  # noqa: F811
    base = f"/v1/raster/{env.ids.raster}/coverage"
    assert env.client.get(base, params={"f": "png"}).status_code == 400
    assert env.client.get(base, params={"bbox": "a,b,c,d"}).status_code == 400
    assert env.client.get(base, params={"width": 10}).status_code == 400  # width sans height


def test_map_and_coverage_titiler_failures_are_502(env):  # noqa: F811
    env.httpserver.expect_request("/cog/bbox/2.0,48.36,2.64,49.0.tif").respond_with_json(
        {}, status=500
    )
    assert env.client.get(f"/v1/raster/{env.ids.raster}/coverage").status_code == 502


def test_map_and_coverage_are_404_for_unreadable_or_non_raster_item(env):  # noqa: F811
    env.who["user"] = env.users["bob"]  # pas de partage
    for kind in ("map", "coverage"):
        assert env.client.get(f"/v1/raster/{env.ids.raster}/{kind}").status_code == 404
    env.who["user"] = env.users["alice"]
    for kind in ("map", "coverage"):
        assert env.client.get(f"/v1/raster/{env.ids.other}/{kind}").status_code == 404


def test_map_and_coverage_refused_under_geo_limit(env):  # noqa: F811
    with env.Session() as s:
        s.add(
            Collection(
                id="parcelles",
                tenant_id=env.ids.tenant,
                owner_id=env.users["alice"].id,
                table_name="parcelles_t",
                title="Parcelles",
                pk_column="id",
            )
        )
        s.get(RasterAsset, env.ids.raster).limit_collection_id = "parcelles"
        s.commit()
    env.app.dependency_overrides[get_request_geo_limits] = lambda: {
        "parcelles_t": [_box(2.0, 48.5, 2.1, 48.6)]
    }
    for kind in ("map", "coverage"):
        assert env.client.get(f"/v1/raster/{env.ids.raster}/{kind}").status_code == 403
