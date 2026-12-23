# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501 (fixtures XML)
"""REV-541 : import d'un projet QGIS (.qgs/.qgz) en couches de carte transportables."""

import base64
import io
import zipfile

import pytest

from app.styles.qgs_import import MAX_QGS_BYTES, QgsImportError, qgs_to_layers

QGS = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="demo" version="3.34.0-Prizren">
  <layer-tree-group>
    <layer-tree-layer id="osm" name="OSM" checked="Qt::Checked" providerKey="wms"/>
    <layer-tree-group name="Référentiels" checked="Qt::Unchecked">
      <layer-tree-layer id="cad" name="Cadastre" checked="Qt::Checked" providerKey="wms"/>
    </layer-tree-group>
    <layer-tree-layer id="local" name="Parcelles" checked="Qt::Checked" providerKey="ogr"/>
    <layer-tree-layer id="pg" name="Réseau" checked="Qt::Checked" providerKey="postgres"/>
    <layer-tree-layer id="secured" name="Privé" checked="Qt::Checked" providerKey="wms"/>
    <layer-tree-layer id="geo" name="Communes" checked="Qt::Unchecked" providerKey="ogr"/>
    <layer-tree-layer id="wmts" name="Ortho" checked="Qt::Checked" providerKey="wms"/>
  </layer-tree-group>
  <projectlayers>
    <maplayer type="raster"><id>osm</id>
      <datasource>type=xyz&amp;url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png%3Fa%3D1+b&amp;zmax=19&amp;zmin=0</datasource>
      <layername>OSM</layername><provider encoding="">wms</provider>
      <pipe><rasterrenderer opacity="0.6" type="singlebandcolordata"/></pipe></maplayer>
    <maplayer type="raster"><id>cad</id>
      <datasource>contextualWMSLegend=0&amp;crs=EPSG:2154&amp;format=image/png&amp;layers=CADASTRALPARCELS.PARCELLAIRE_EXPRESS&amp;layers=LIMITES&amp;styles=PCI%20vecteur&amp;styles=&amp;url=https://data.geopf.fr/wms-r/wms</datasource>
      <layername>Cadastre</layername><provider>wms</provider></maplayer>
    <maplayer type="vector"><id>local</id>
      <datasource>/home/moi/parcelles.gpkg|layername=parcelles</datasource>
      <layername>Parcelles</layername><provider>ogr</provider></maplayer>
    <maplayer type="vector"><id>pg</id>
      <datasource>dbname='gis' host=localhost port=5432 user='moi' password='secret' table="public"."reseau" (geom)</datasource>
      <layername>Réseau</layername><provider>postgres</provider></maplayer>
    <maplayer type="raster"><id>secured</id>
      <datasource>authcfg=abc123&amp;format=image/png&amp;layers=x&amp;url=https://wms.example.org/wms</datasource>
      <layername>Privé</layername><provider>wms</provider></maplayer>
    <maplayer type="vector"><id>geo</id>
      <datasource>https://example.org/communes.geojson</datasource>
      <layername>Communes</layername><provider>ogr</provider></maplayer>
    <maplayer type="raster"><id>wmts</id>
      <datasource>crs=EPSG:3857&amp;format=image/jpeg&amp;layers=ORTHO&amp;styles=normal&amp;tileMatrixSet=PM&amp;url=https://data.geopf.fr/wmts</datasource>
      <layername>Ortho</layername><provider>wms</provider></maplayer>
  </projectlayers>
</qgis>"""


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def test_transportable_layers_in_render_order_with_visibility():
    layers, skipped = qgs_to_layers(_b64(QGS.encode()))
    # QGIS : première de l'arbre = dessus ; GeoStudio : dernière = dessus.
    assert [la["title"] for la in layers] == ["Communes", "Cadastre", "OSM"]
    communes, cadastre, osm = layers
    assert osm["kind"] == "raster" and osm["visible"] is True and osm["opacity"] == 0.6
    # `+` d'URL conservé (pas un espace), gabarit {z}/{x}/{y} décodé.
    assert osm["tilesUrl"] == "https://tile.openstreetmap.org/{z}/{x}/{y}.png?a=1+b"
    # Groupe décoché => couche masquée, même cochée elle-même.
    assert cadastre["visible"] is False
    assert cadastre["tilesUrl"].startswith("https://data.geopf.fr/wms-r/wms?SERVICE=WMS&")
    assert "LAYERS=CADASTRALPARCELS.PARCELLAIRE_EXPRESS,LIMITES" in cadastre["tilesUrl"]
    assert "STYLES=PCI%20vecteur," in cadastre["tilesUrl"]
    assert cadastre["tilesUrl"].endswith("&BBOX={bbox-epsg-3857}")
    assert communes == {
        "id": communes["id"],
        "title": "Communes",
        "visible": False,
        "kind": "feature",
        "url": "https://example.org/communes.geojson",
    }
    assert {s["title"]: s["reason"] for s in skipped} == {
        "Parcelles": "local_source",
        "Réseau": "local_source",
        "Privé": "authentication",
        "Ortho": "unsupported",
    }
    # Aucun secret du projet ne ressort (mot de passe PostGIS, authcfg).
    assert "secret" not in repr((layers, skipped)) and "abc123" not in repr((layers, skipped))


def test_qgz_archive_is_unzipped():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("demo.qgd", b"\x00")
        zf.writestr("demo.qgs", QGS)
    layers, _ = qgs_to_layers(_b64(buf.getvalue()))
    assert len(layers) == 3


def test_zip_bomb_is_bounded():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("bomb.qgs", b"<qgis>" + b" " * MAX_QGS_BYTES + b"</qgis>")
    with pytest.raises(QgsImportError, match="volumineux"):
        qgs_to_layers(_b64(buf.getvalue()))


@pytest.mark.parametrize(
    "raw",
    [
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><qgis>&b;</qgis>',
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><qgis>&e;</qgis>',
        b"<qgis",
        b"<StyledLayerDescriptor/>",
        b"PK\x03\x04broken",
    ],
)
def test_hostile_or_foreign_content_is_refused(raw):
    with pytest.raises(QgsImportError):
        qgs_to_layers(_b64(raw))


def test_non_base64_is_refused():
    with pytest.raises(QgsImportError, match="base64"):
        qgs_to_layers("pas du base64 !")


def test_non_http_and_tms_sources_are_skipped():
    qgs = """<qgis><projectlayers>
      <maplayer><id>a</id><layername>A</layername><provider>wms</provider>
        <datasource>type=xyz&amp;url=javascript:alert(1)</datasource></maplayer>
      <maplayer><id>b</id><layername>B</layername><provider>wms</provider>
        <datasource>type=xyz&amp;url=https://t.example.org/%7Bz%7D/%7Bx%7D/%7B-y%7D.png</datasource></maplayer>
      <maplayer><id>c</id><layername>C</layername><provider>wms</provider>
        <datasource>type=xyz&amp;url=https://u:p@t.example.org/%7Bz%7D/%7Bx%7D/%7By%7D.png</datasource></maplayer>
      <maplayer><id>d</id><layername>D</layername><provider>arcgismapserver</provider>
        <datasource>url=https://x.example.org/MapServer</datasource></maplayer>
    </projectlayers></qgis>"""
    layers, skipped = qgs_to_layers(_b64(qgs.encode()))
    assert layers == []
    assert [s["reason"] for s in skipped] == [
        "unsupported",
        "unsupported",
        "authentication",
        "unsupported",
    ]


@pytest.fixture
def client(core_db):
    from fastapi.testclient import TestClient

    from app.auth.dependency import get_current_user
    from app.main import create_app

    app = create_app()
    c = TestClient(app)
    assert c.post("/v1/styles/qgs/import", json={"data": _b64(QGS.encode())}).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: object()
    return c


def test_route_imports_a_project(client):
    r = client.post("/v1/styles/qgs/import", json={"data": _b64(QGS.encode())})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [la["title"] for la in body["layers"]] == ["Communes", "Cadastre", "OSM"]
    assert {"title": "Privé", "provider": "wms", "reason": "authentication"} in body["skipped"]


def test_route_refuses_hostile_and_oversized_input(client):
    r = client.post("/v1/styles/qgs/import", json={"data": _b64(b"<qgis")})
    assert r.status_code == 422 and "illisible" in r.text
    r = client.post("/v1/styles/qgs/import", json={"data": "A" * 14_000_000})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "provider,datasource",
    [
        # Clé d'API dans le gabarit XYZ : elle finirait dans la MapConfig partagée.
        (
            "wms",
            "type=xyz&amp;url=https://api.maptiler.com/%7Bz%7D/%7Bx%7D/%7By%7D.png?key%3DSECRET",
        ),
        ("wms", "format=image/png&amp;layers=x&amp;url=https://w.example.org/wms?token%3DSECRET"),
        (
            "wms",
            "type=xyz&amp;url=https://t.example.org/%7Bz%7D/%7Bx%7D/%7By%7D.png?Access_Token%3DSECRET",
        ),
        # En-tête HTTP (Bearer...) : la couche partirait cassée sans rien signaler.
        (
            "wms",
            "http-header:Authorization=Bearer%20SECRET&amp;format=image/png&amp;layers=x&amp;url=https://w.example.org/wms",
        ),
        (
            "wms",
            "http-header:referer=https://moi.example.org&amp;type=xyz&amp;url=https://t.example.org/%7Bz%7D/%7Bx%7D/%7By%7D.png",
        ),
        # authcfg après `|` côté OGR.
        ("ogr", "https://example.org/a.geojson|authcfg=SECRET"),
        ("ogr", "https://example.org/a.geojson?apikey=SECRET"),
    ],
)
def test_authenticated_sources_are_skipped_without_leaking(provider, datasource):
    qgs = f"""<qgis><projectlayers><maplayer><id>a</id><layername>A</layername>
      <provider>{provider}</provider><datasource>{datasource}</datasource></maplayer>
    </projectlayers></qgis>"""
    layers, skipped = qgs_to_layers(_b64(qgs.encode()))
    assert layers == []
    assert skipped == [{"title": "A", "provider": provider, "reason": "authentication"}]
    assert "SECRET" not in repr((layers, skipped))


def test_harmless_query_parameters_are_kept():
    qgs = """<qgis><projectlayers><maplayer><id>a</id><layername>A</layername><provider>ogr</provider>
      <datasource>https://example.org/a.geojson?keyword=x&amp;monkey=1</datasource></maplayer>
    </projectlayers></qgis>"""
    layers, _ = qgs_to_layers(_b64(qgs.encode()))
    assert layers[0]["url"] == "https://example.org/a.geojson?keyword=x&monkey=1"
