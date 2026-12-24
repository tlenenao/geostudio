# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501 (fixtures XML)
"""REV-541 : import d'un projet QGIS (`.qgs`) -> couches transportables + symbologie."""

import pytest

from app.styles.qgs_import import QgsImportError, _source_name, qgs_to_layers


def _opt(name: str, value: str) -> str:
    return f'<Option name="{name}" type="QString" value="{value}"/>'


def _symbol(name: str, kind: str, cls: str, opts: str) -> str:
    return (
        f'<symbol name="{name}" type="{kind}" alpha="1"><layer class="{cls}" enabled="1">'
        f'<Option type="Map">{opts}</Option></layer></symbol>'
    )


COMMUNES = (
    '<maplayer type="vector" geometry="Polygon"><id>communes_1</id>'
    "<datasource>dbname='gis' host=10.0.0.5 user='bob' password='s3cret' table=\"public\".\"communes\" (geom)</datasource>"
    "<layername>Communes</layername><provider>postgres</provider>"
    '<renderer-v2 type="categorizedSymbol" attr="type"><categories>'
    '<category value="urbain" symbol="0" label="Urbain" render="true"/>'
    '<category value="rural" symbol="1" label="Rural" render="true"/>'
    '<category value="" symbol="2" label="" render="true"/></categories><symbols>'
    + _symbol(
        "0",
        "fill",
        "SimpleFill",
        _opt("color", "255,0,0,255,rgb:1,0,0,1")
        + _opt("outline_color", "35,35,35,255")
        + _opt("style", "solid"),
    )
    + _symbol("1", "fill", "SimpleFill", _opt("color", "0,128,0,128") + _opt("style", "solid"))
    + _symbol("2", "fill", "SimpleFill", _opt("color", "200,200,200,255") + _opt("style", "solid"))
    + "</symbols></renderer-v2></maplayer>"
)
ROUTES = (
    '<maplayer type="vector"><id>routes_2</id>'
    "<datasource>/home/bob/data/routes.gpkg|layername=troncons</datasource>"
    "<layername>Routes</layername><provider>ogr</provider>"
    '<renderer-v2 type="graduatedSymbol" attr="trafic"><ranges>'
    '<range lower="1000" upper="5000" symbol="1" label="b" render="true"/>'
    '<range lower="0" upper="1000" symbol="0" label="a" render="true"/></ranges><symbols>'
    # Ancien format QGIS (< 3.26) : <prop k v>.
    + '<symbol name="0" type="line"><layer class="SimpleLine"><prop k="line_color" v="0,0,255,255"/>'
    '<prop k="line_width" v="0.5"/><prop k="line_width_unit" v="MM"/></layer></symbol>'
    '<symbol name="1" type="line"><layer class="SimpleLine"><prop k="line_color" v="255,0,0,255"/>'
    '<prop k="line_width" v="0.5"/><prop k="line_width_unit" v="MM"/></layer></symbol>'
    "</symbols></renderer-v2></maplayer>"
)
ECOLES = (
    '<maplayer type="vector"><id>ecoles_3</id>'
    "<datasource>C:/data/ecoles.shp</datasource><layername>Écoles</layername><provider>ogr</provider>"
    '<renderer-v2 type="singleSymbol"><symbols>'
    + _symbol(
        "0",
        "marker",
        "SimpleMarker",
        _opt("color", "255,255,0,255")
        + _opt("outline_color", "0,0,0,255")
        + _opt("size", "4")
        + _opt("size_unit", "Pixel"),
    )
    + "</symbols></renderer-v2></maplayer>"
)
OSM = (
    '<maplayer type="raster"><id>osm_4</id>'
    "<datasource>type=xyz&amp;url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&amp;zmax=19&amp;zmin=0</datasource>"
    "<layername>OSM</layername><provider>wms</provider></maplayer>"
)
ORTHO = (
    '<maplayer type="raster"><id>ortho_5</id>'
    "<datasource>contextualWMSLegend=0&amp;crs=EPSG:2154&amp;dpiMode=7&amp;featureCount=10&amp;format=image/jpeg&amp;layers=ORTHOIMAGERY.ORTHOPHOTOS&amp;styles&amp;url=https://data.geopf.fr/wms-r</datasource>"
    "<layername>Ortho</layername><provider>wms</provider></maplayer>"
)
DEM = (
    '<maplayer type="raster"><id>dem_6</id><datasource>/data/mnt.tif</datasource>'
    "<layername>MNT</layername><provider>gdal</provider></maplayer>"
)
TREE = (
    '<layer-tree-group><layer-tree-layer id="ecoles_3" checked="Qt::Checked"/>'
    '<layer-tree-group name="g"><layer-tree-layer id="routes_2" checked="Qt::Unchecked"/>'
    '<layer-tree-layer id="communes_1" checked="Qt::Checked"/></layer-tree-group>'
    '<layer-tree-layer id="ortho_5" checked="Qt::Checked"/>'
    '<layer-tree-layer id="osm_4" checked="Qt::Checked"/>'
    '<layer-tree-layer id="dem_6" checked="Qt::Checked"/></layer-tree-group>'
)
PROJECT = (
    '<?xml version="1.0"?><qgis version="3.34.0" projectname="p">'
    + TREE
    + "<projectlayers>"
    + COMMUNES
    + ROUTES
    + ECOLES
    + OSM
    + ORTHO
    + DEM
    + "</projectlayers></qgis>"
)


@pytest.fixture
def parsed():
    layers, skipped = qgs_to_layers(PROJECT)
    return {lyr["name"]: lyr for lyr in layers}, layers, skipped


def test_layers_follow_the_tree_bottom_first_and_keep_visibility(parsed):
    by_name, layers, skipped = parsed
    # Arbre QGIS : haut = dessus ; MapLibre : dernier = dessus. Le MNT local est ignoré.
    assert [lyr["name"] for lyr in layers] == ["OSM", "Ortho", "Communes", "Routes", "Écoles"]
    assert by_name["Routes"]["visible"] is False and by_name["Communes"]["visible"] is True
    assert skipped == ["MNT : source raster locale (gdal) non transportable"]


def test_xyz_and_wms_become_raster_tiles(parsed):
    by_name = parsed[0]
    assert by_name["OSM"]["tilesUrl"] == "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    wms = by_name["Ortho"]["tilesUrl"]
    assert wms.startswith("https://data.geopf.fr/wms-r?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap")
    assert "LAYERS=ORTHOIMAGERY.ORTHOPHOTOS" in wms and "FORMAT=image%2Fjpeg" in wms
    assert wms.endswith("CRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={bbox-epsg-3857}")
    assert by_name["Ortho"]["kind"] == "raster"


def test_vector_sources_expose_a_match_key_never_paths_or_credentials(parsed):
    by_name, layers, _ = parsed
    assert by_name["Communes"]["sourceName"] == "communes"
    assert by_name["Routes"]["sourceName"] == "troncons"
    assert by_name["Écoles"]["sourceName"] == "ecoles"
    dump = repr(layers)
    for leak in ("s3cret", "bob", "10.0.0.5", "/home", "C:/"):
        assert leak not in dump
    # Chaînes de connexion OGR sans `layername`/`table` : jamais renvoyées.
    assert _source_name("ogr", "PG:dbname='gis' host=db user=bob password=s3cret") is None
    assert _source_name("ogr", "MSSQL:server=db;database=gis;uid=sa;pwd=s3cret") is None
    assert _source_name("ogr", "/data/routes.gpkg") == "routes"


def test_categorized_renderer_becomes_a_match_with_else(parsed):
    lyr = parsed[0]["Communes"]
    assert lyr["geometryKind"] == "polygon"
    assert lyr["paint"]["fill-color"] == [
        "match",
        ["to-string", ["get", "type"]],
        "urbain",
        "rgba(255, 0, 0, 1)",
        "rural",
        "rgba(0, 128, 0, 0.502)",
        "rgba(200, 200, 200, 1)",
    ]
    assert lyr["paint"]["fill-outline-color"] == "rgba(35, 35, 35, 1)"


def test_graduated_renderer_becomes_a_step_sorted_by_lower_bound(parsed):
    lyr = parsed[0]["Routes"]
    assert lyr["geometryKind"] == "line"
    assert lyr["paint"]["line-color"] == [
        "step",
        ["to-number", ["get", "trafic"]],
        "rgba(0, 0, 255, 1)",
        1000.0,
        "rgba(255, 0, 0, 1)",
    ]
    assert lyr["paint"]["line-width"] == pytest.approx(1.89, abs=0.01)  # 0,5 mm à 96 dpi


def test_single_marker_symbol_in_pixels(parsed):
    lyr = parsed[0]["Écoles"]
    assert lyr["geometryKind"] == "point"
    assert lyr["paint"] == {
        "circle-color": "rgba(255, 255, 0, 1)",
        "circle-radius": 2.0,
        "circle-stroke-color": "rgba(0, 0, 0, 1)",
    }


def test_unsupported_renderer_and_unsafe_urls_are_reported():
    project = (
        "<qgis><projectlayers>"
        '<maplayer type="vector"><id>a</id><datasource>x.shp</datasource><layername>A</layername>'
        '<provider>ogr</provider><renderer-v2 type="RuleRenderer"/></maplayer>'
        '<maplayer type="raster"><id>b</id><datasource>type=xyz&amp;url=javascript:alert(1)</datasource>'
        "<layername>B</layername><provider>wms</provider></maplayer>"
        '<maplayer type="raster"><id>c</id><datasource>type=xyz&amp;url=https://u:p@h/{z}/{x}/{y}</datasource>'
        "<layername>C</layername><provider>wms</provider></maplayer>"
        "</projectlayers></qgis>"
    )
    layers, skipped = qgs_to_layers(project)
    assert [lyr["name"] for lyr in layers] == ["A"]
    assert layers[0]["paint"] is None
    assert layers[0]["skipped"] == ["renderer RuleRenderer non converti"]
    assert len(skipped) == 2 and all("URL refusée" in s for s in skipped)
    assert "u:p" not in repr(skipped)


def test_hostile_or_non_project_xml_is_refused():
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><qgis>&b;</qgis>'
    )
    with pytest.raises(QgsImportError, match="illisible"):
        qgs_to_layers(bomb)
    with pytest.raises(QgsImportError, match="projet QGIS"):
        qgs_to_layers("<StyledLayerDescriptor/>")


@pytest.fixture
def client(core_db):
    from fastapi.testclient import TestClient

    from app.auth.dependency import get_current_user
    from app.main import create_app

    app = create_app()
    c = TestClient(app)
    assert c.post("/v1/styles/qgs/import", json={"qgs": "<qgis/>"}).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: object()
    return c


def test_route_converts_a_project_and_refuses_garbage(client):
    r = client.post("/v1/styles/qgs/import", json={"qgs": PROJECT})
    assert r.status_code == 200
    body = r.json()
    assert [lyr["name"] for lyr in body["layers"]][:2] == ["OSM", "Ortho"]
    assert body["skipped"] == ["MNT : source raster locale (gdal) non transportable"]
    assert client.post("/v1/styles/qgs/import", json={"qgs": "<x/>"}).status_code == 422
