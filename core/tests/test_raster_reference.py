# SPDX-License-Identifier: Apache-2.0
"""E08 : COG référencé sans copie — garde d'URL, lecture Range des métadonnées, route
d'enregistrement, tuiles/point/téléchargement/zonal sur la source distante revalidée."""

import pytest
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles
from sqlalchemy import select

from app.audit.models import AuditLog
from app.raster import ingest, service
from app.raster import routes as raster_routes
from app.raster.models import RasterAsset
from app.raster.service import RasterReferenceError, check_reference_url
from app.roles.repository import ensure_built_in_roles
from app.users.repository import set_user_role
from tests import test_raster_routes
from tests.range_server import RangeServer
from tests.raster_fixtures import write_tif

env = test_raster_routes.env  # fixture partagée (base, faux S3/TiTiler)
PUBLIC = "https://1.1.1.1/ortho.tif"  # IP publique littérale : aucune résolution DNS


@pytest.fixture()
def files(tmp_path):
    server = RangeServer(tmp_path / "served")
    yield server
    server.close()


def _cog_bytes(tmp_path, *, size: int = 64, cog: bool = True) -> bytes:
    raw = str(tmp_path / f"raw-{size}.tif")
    write_tif(raw, size=size)
    if not cog:
        return open(raw, "rb").read()
    out = str(tmp_path / f"cog-{size}.tif")
    cog_translate(raw, out, cog_profiles.get("deflate"), quiet=True)
    return open(out, "rb").read()


# --- garde d'URL -----------------------------------------------------------------------------


def test_reference_closed_by_default(monkeypatch):
    monkeypatch.delenv("CORE_RASTER_REFERENCE_ALLOWLIST", raising=False)
    with pytest.raises(RasterReferenceError, match="désactivé"):
        check_reference_url(PUBLIC)


@pytest.mark.parametrize(
    "url",
    [
        "http://1.1.1.1/ortho.tif",  # https seul
        "https://u:p@1.1.1.1/ortho.tif",  # identifiants
        "https://1.1.1.1/ortho.png",  # extension lue par GDAL/TiTiler
        "https://1.0.0.1/ortho.tif",  # hors allowlist
        "https://127.0.0.1/ortho.tif",  # interne, même allowlisté
        "file:///etc/passwd.tif",
    ],
)
def test_reference_url_refused(monkeypatch, url):
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "1.1.1.1,127.0.0.1")
    with pytest.raises(RasterReferenceError):
        check_reference_url(url)


def test_reference_url_accepted(monkeypatch):
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "1.1.1.1")
    check_reference_url(PUBLIC)
    check_reference_url("https://1.1.1.1/a/b.TIFF?sig=x")


# --- lecture Range des métadonnées -----------------------------------------------------------


def test_reference_metadata_read_by_range_without_copy(files, tmp_path):
    url = files.serve("c.tif", _cog_bytes(tmp_path))
    meta = ingest.read_reference_metadata(url)
    assert meta.srid == 4326 and (meta.width, meta.height) == (64, 64)
    assert meta.bounds == pytest.approx([2.0, 48.36, 2.64, 49.0])
    assert meta.bands[0]["max"] == 4095.0
    # GDAL a lu par plages (206), jamais le fichier entier d'un bloc
    assert files.ranges()


def test_reference_metadata_refuses_non_cog_and_non_tiff(files, tmp_path):
    not_cog = files.serve("big.tif", _cog_bytes(tmp_path, size=600, cog=False))
    with pytest.raises(ingest.RasterIngestError, match="COG"):
        ingest.read_reference_metadata(not_cog)
    vrt = files.serve("x.tif", b"<VRTDataset rasterXSize='1'></VRTDataset>")
    with pytest.raises(ingest.RasterIngestError):
        ingest.read_reference_metadata(vrt)


def test_open_asset_revalidates_then_reads_reference(files, tmp_path, monkeypatch):
    url = files.serve("c.tif", _cog_bytes(tmp_path))
    asset = RasterAsset(source_key=url)
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "127.0.0.1,localhost")
    with pytest.raises(RasterReferenceError):  # http + loopback : revalidation à l'usage
        with service.open_asset(asset):
            pass
    monkeypatch.setattr(service, "check_reference_url", lambda u: None)
    with service.open_asset(asset) as ds:
        assert ds.read(1).shape == (64, 64)


# --- route d'enregistrement et lectures --------------------------------------------------------


def test_register_reference_creates_item_without_copy_and_audits(env, files, tmp_path):
    url = files.serve("c.tif", _cog_bytes(tmp_path))
    env.app.dependency_overrides[raster_routes.get_reference_reader] = lambda: (
        ingest.read_reference_metadata
    )
    r = env.client.post("/v1/raster/references", json={"url": url, "title": "Ortho distante"})
    assert r.status_code == 201, r.text
    item_id = r.json()["itemId"]
    with env.Session() as s:
        asset = s.get(RasterAsset, item_id)
        assert asset.source_key == url and asset.size_bytes == 0
        assert asset.width == 64 and asset.srid == 4326
        audit = s.scalars(select(AuditLog).where(AuditLog.object_id == item_id)).one()
        assert audit.action == "item.create" and audit.payload["reference"] == url
    info = env.client.get(f"/v1/raster/{item_id}").json()
    assert info["bounds"] == pytest.approx([2.0, 48.36, 2.64, 49.0])


def test_register_reference_refused(env, monkeypatch):
    monkeypatch.delenv("CORE_RASTER_REFERENCE_ALLOWLIST", raising=False)
    r = env.client.post("/v1/raster/references", json={"url": PUBLIC, "title": "t"})
    assert r.status_code == 422 and r.json()["code"] == "invalid_raster_reference"
    with env.Session() as s:
        roles = ensure_built_in_roles(s, tenant_id=env.ids.tenant)
        set_user_role(
            s,
            tenant_id=env.ids.tenant,
            user_id=env.users["bob"].id,
            role_id=roles["reader"].id,
            role_slug="reader",
        )
        s.commit()
        env.who["user"] = s.get(type(env.users["bob"]), env.users["bob"].id)
        s.expunge(env.who["user"])
    r = env.client.post("/v1/raster/references", json={"url": PUBLIC, "title": "t"})
    assert r.status_code == 403


def _as_reference(env, url: str) -> None:
    with env.Session() as s:
        s.get(RasterAsset, env.ids.raster).source_key = url
        s.commit()


def test_reads_go_to_the_revalidated_reference(env, monkeypatch):
    _as_reference(env, PUBLIC)
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "1.1.1.1")
    env.httpserver.expect_request(
        "/cog/tiles/5/10/12.png", query_string={"url": PUBLIC}
    ).respond_with_data(b"\x89PNG-ref", content_type="image/png")
    tile = env.client.get(f"/v1/raster/{env.ids.raster}/tiles/5/10/12")
    assert tile.status_code == 200 and tile.content == b"\x89PNG-ref"
    env.httpserver.expect_request(
        "/cog/point/2.3,48.8", query_string={"url": PUBLIC}
    ).respond_with_json({"values": [7.0], "band_names": ["b1"]})
    pt = env.client.get(f"/v1/raster/{env.ids.raster}/point", params={"lon": 2.3, "lat": 48.8})
    assert pt.status_code == 200 and pt.json()["values"] == [7.0]
    cog = env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False)
    assert cog.status_code == 307 and cog.headers["location"] == PUBLIC


def test_ogc_map_and_coverage_read_the_revalidated_reference(env, monkeypatch):
    """Jumelles OGC Maps/Coverages (I02) des tuiles : la source TiTiler d'un COG référencé
    est son URL revalidée, jamais `s3://<bucket>/<url>`."""
    _as_reference(env, PUBLIC)
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "1.1.1.1")
    env.httpserver.expect_request(
        "/cog/bbox/2.0,48.36,2.64,49.0/1024x1024.png",
        query_string={"url": PUBLIC, "dst_crs": "epsg:4326"},
    ).respond_with_data(b"\x89PNG-ref-map", content_type="image/png")
    m = env.client.get(f"/v1/raster/{env.ids.raster}/map")
    assert m.status_code == 200 and m.content == b"\x89PNG-ref-map"
    env.httpserver.expect_request(
        "/cog/bbox/2.0,48.36,2.64,49.0.tif",
        query_string={"url": PUBLIC, "dst_crs": "epsg:4326", "max_size": "4096"},
    ).respond_with_data(b"II*-ref", content_type="image/tiff")
    c = env.client.get(f"/v1/raster/{env.ids.raster}/coverage")
    assert c.status_code == 200 and c.content == b"II*-ref"


def test_reads_refused_when_reference_no_longer_allowed(env, monkeypatch):
    _as_reference(env, PUBLIC)
    monkeypatch.setenv("CORE_RASTER_REFERENCE_ALLOWLIST", "other.example")
    for path in ("tiles/5/10/12", "point?lon=2.3&lat=48.8", "map", "coverage"):
        r = env.client.get(f"/v1/raster/{env.ids.raster}/{path}")
        assert r.status_code == 502 and r.json()["code"] == "invalid_raster_reference", path
    assert env.httpserver.log == []  # TiTiler jamais appelé


def test_remote_file_replaced_at_the_same_url_is_read_again(files, tmp_path):
    """Le cache /vsicurl/ de GDAL est global au processus : sans désactivation, un fichier
    remplacé gardait ses anciennes métadonnées jusqu'au redémarrage."""
    url = files.serve("swap.tif", _cog_bytes(tmp_path, size=64))
    assert ingest.read_reference_metadata(url).width == 64
    files.serve("swap.tif", _cog_bytes(tmp_path, size=128))
    assert ingest.read_reference_metadata(url).width == 128
