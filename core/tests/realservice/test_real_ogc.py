# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : lecteurs WMS/WCS/WFS et transform.imageFetch/webMapTiler rejoués contre GeoServer
(données de démonstration topp:states et nurc:Arc_Sample), raster publié dans MinIO."""

import os

import boto3
import pytest

from app.configs.schemas import PipelinePayload
from app.pipelines import runtime
from app.pipelines.connector_runtime import PostgresSecretResolver
from app.pipelines.ops import gdal_readers, raster_processing, wfs
from app.roles.repository import ensure_built_in_roles
from app.settings import get_settings, reset_settings
from app.users.repository import set_user_role
from tests.realservice.conftest import real_url

pytestmark = pytest.mark.realservice
US = [-125.0, 24.0, -66.0, 50.0]


def _read(fn, duck, rs_session, rs_tenant, rs_user, params, view="out"):
    fn(
        duck,
        session=rs_session,
        tenant_id=rs_tenant.id,
        node_id="r",
        params=params,
        view_name=view,
        user=rs_user,
        base_uri="",
    )
    return duck.execute(f"SELECT count(*) FROM {view}").fetchone()[0]


def test_wfs_reads_states(duck, rs_session, rs_tenant, rs_user, loopback_egress):
    gs = real_url("geoserver")
    n = _read(
        wfs.read_wfs, duck, rs_session, rs_tenant, rs_user,
        {"url": f"{gs}/wfs", "typeName": "topp:states", "version": "2.0.0", "maxFeatures": 100},
    )  # fmt: skip
    assert n == 49


def test_wfs_reads_states_through_the_pipeline_graph(
    rs_session, rs_tenant, rs_user, loopback_egress
):
    """#279 : reader.wfs par le graphe (préparation, verrouillage, transform aval), pas l'appel
    direct seul."""
    gs = real_url("geoserver")
    payload = PipelinePayload.model_validate(
        {
            "nodes": [
                {"id": "r", "kind": "reader", "op": "reader.wfs",
                 "params": {"url": f"{gs}/wfs", "typeName": "topp:states", "version": "2.0.0",
                            "maxFeatures": 100}},
                {"id": "t", "kind": "transform", "op": "transform.filter",
                 "params": {"expr": "STATE_NAME = 'Texas'"}},
                {"id": "w", "kind": "writer", "op": "writer.export",
                 "params": {"format": "csv", "key": "o.csv"}},
            ],
            "edges": [{"id": "e1", "from": "r", "to": "t"}, {"id": "e2", "from": "t", "to": "w"}],
        }
    )  # fmt: skip
    out = runtime.preview_pipeline(
        session=rs_session, payload=payload, tenant_id=rs_tenant.id, user=rs_user, up_to="t",
        endpoint_url="http://localhost:9000", access_key="x", secret_key="y", base_uri="",
    )  # fmt: skip
    assert [r["STATE_NAME"] for r in out] == ["Texas"]
    assert out[0]["geometry"]["type"] in ("Polygon", "MultiPolygon")


def test_wms_returns_a_raster(duck, rs_session, rs_tenant, rs_user, loopback_egress):
    gs = real_url("geoserver")
    wms = _read(
        gdal_readers.READERS["reader.wms"], duck, rs_session, rs_tenant, rs_user,
        {"url": f"{gs}/wms", "layers": "topp:states", "bbox": US, "srid": 4326,
         "width": 256, "height": 128, "version": "1.3.0", "format": "image/png"},
    )  # fmt: skip
    assert wms == 256 * 128


def test_wcs_returns_a_raster(duck, rs_session, rs_tenant, rs_user, loopback_egress):
    gs = real_url("geoserver")
    wcs = _read(
        gdal_readers.READERS["reader.wcs"], duck, rs_session, rs_tenant, rs_user,
        {"url": f"{gs}/wcs", "coverage": "nurc:Arc_Sample", "version": "1.0.0",
         "bbox": [-180, -90, 180, 90], "srid": 4326, "width": 64, "height": 32}, "w2",
    )  # fmt: skip
    assert wcs >= 1


@pytest.fixture()
def raster_env(rs_session, rs_tenant, rs_user, monkeypatch):
    """Publication de raster : CORE_RASTER_ENABLED, S3 réel (MinIO), bucket raster, rôle admin."""
    monkeypatch.setenv("CORE_TEST_S3BLOB_URL", os.environ.get("CORE_TEST_S3_ENDPOINT", ""))
    endpoint = real_url("s3blob")  # même repli que test_real_blob.py
    for var, val in {
        "CORE_RASTER_ENABLED": "true",
        "S3_ENDPOINT_URL": endpoint,
        "S3_ACCESS_KEY": os.environ["CORE_TEST_S3_KEY"],
        "S3_SECRET_KEY": os.environ["CORE_TEST_S3_SECRET"],
    }.items():
        monkeypatch.setenv(var, val)
    reset_settings()
    s3 = boto3.client(
        "s3", endpoint_url=endpoint, aws_access_key_id=os.environ["CORE_TEST_S3_KEY"],
        aws_secret_access_key=os.environ["CORE_TEST_S3_SECRET"], region_name="us-east-1",
    )  # fmt: skip
    try:
        s3.create_bucket(Bucket=get_settings().s3_raster_bucket)
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    roles = ensure_built_in_roles(rs_session, tenant_id=rs_tenant.id)
    set_user_role(
        rs_session, tenant_id=rs_tenant.id, user_id=rs_user.id,
        role_id=roles["admin"].id, role_slug="admin",
    )  # fmt: skip
    yield PostgresSecretResolver(rs_session, rs_tenant.id, rs_user)
    reset_settings()


def _fetch_states_png(duck, raster_env):
    gs = real_url("geoserver")
    url = (
        f"{gs}/wms?service=WMS&version=1.1.1&request=GetMap&layers=topp:states&styles="
        f"&srs=EPSG:4326&bbox={','.join(map(str, US))}&width=256&height=128&format=image/png"
    )
    duck.execute(f"CREATE TABLE inp AS SELECT 1 AS id, '{url}' AS url")
    raster_processing.execute_image_fetch(
        duck, input_view="inp", view_name="img",
        params={"urlColumn": "url", "bounds": US, "srid": 4326}, secret_resolver=raster_env,
    )  # fmt: skip


def test_image_fetch_publishes_a_raster_item(duck, raster_env, loopback_egress):
    _fetch_states_png(duck, raster_env)
    item_id, err = duck.execute("SELECT raster_item_id, raster_error FROM img").fetchone()
    assert err is None and item_id


def test_web_map_tiler_cuts_png_tiles(duck, raster_env, loopback_egress):
    _fetch_states_png(duck, raster_env)  # préparation : un item raster publié
    raster_processing.execute_tiler(
        duck, input_view="img", view_name="tiles",
        params={"itemColumn": "raster_item_id", "minZoom": 0, "maxZoom": 1},
        secret_resolver=raster_env,
    )  # fmt: skip
    n, zooms, first = duck.execute(
        "SELECT count(*), count(DISTINCT z), min(tile) FROM tiles"
    ).fetchone()
    assert n >= 2 and zooms == 2 and bytes(first).startswith(b"\x89PNG")
