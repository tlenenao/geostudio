# SPDX-License-Identifier: Apache-2.0
"""E07 : export GeoPackage multi-couches d'une carte, styles QGIS (QML) + SLD dans
`layer_styles` (convention QGIS, lue au chargement de la couche)."""

import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

import pyogrio
import pytest
from sqlalchemy import text

from app.dataexport.map_gpkg import ExportLayer, layer_table_names, write_map_gpkg
from app.styles.model import style_from_symbology
from app.styles.qml import style_to_qml
from tests.test_mcp_tools_query_features import (  # noqa: F401
    _register_incidents_collection,
    _register_incidents_collection_with_sensitive_salary,
    app_client,
)
from tests.test_mcp_tools_render_map import _layer, _make_map

CATEGORIES = {
    "color": {
        "field": "type",
        "palette": "categorical-a",
        "domain": {"kind": "categorical", "values": ["a", "b"]},
    }
}


def _point(x, y, **props):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [x, y]},
        "properties": props,
    }


# --- QML ---------------------------------------------------------------------------------


def test_qml_categories_rule_renderer_with_else():
    qml = style_to_qml(style_from_symbology(CATEGORIES, "polygon"))
    root = ET.fromstring(qml.split("\n", 1)[1])  # saute le DOCTYPE
    renderer = root.find("renderer-v2")
    assert renderer is not None and renderer.get("type") == "RuleRenderer"
    rules = renderer.findall("rules/rule")
    assert [r.get("filter") for r in rules] == ["\"type\" = 'a'", "\"type\" = 'b'", "ELSE"]
    symbols = renderer.findall("symbols/symbol")
    assert [s.get("type") for s in symbols] == ["fill"] * 3
    props = {p.get("k"): p.get("v") for p in symbols[0].findall("layer/prop")}
    assert props["color"] == "37,99,235,153"  # #2563eb, opacité 0,6 par défaut des polygones
    assert props["outline_style"] == "solid"


def test_qml_ranges_and_escaping():
    sym = {
        "color": {
            "field": 'pop"x',
            "domain": {"kind": "numeric-classed", "breaks": [0, 10, 20]},
        }
    }
    qml = style_to_qml(style_from_symbology(sym, "point"))
    root = ET.fromstring(qml.split("\n", 1)[1])
    filters = [r.get("filter") for r in root.findall("renderer-v2/rules/rule")]
    assert filters == ['"pop""x" < 10', '"pop""x" >= 10']
    layer = root.find("renderer-v2/symbols/symbol/layer")
    assert layer is not None and layer.get("class") == "SimpleMarker"


def test_qml_single_line_symbol_has_no_filter():
    qml = style_to_qml(style_from_symbology(None, "line"))
    root = ET.fromstring(qml.split("\n", 1)[1])
    (rule,) = root.findall("renderer-v2/rules/rule")
    assert rule.get("filter") is None
    assert root.find("renderer-v2/symbols/symbol/layer").get("class") == "SimpleLine"


# --- écriture --------------------------------------------------------------------------


def test_table_names_are_unique_and_safe():
    assert layer_table_names(["Routes", "Routes", "", "gpkg_x", "layer_styles", "Église"]) == [
        "routes",
        "routes_2",
        "layer",
        "l_gpkg_x",
        "l_layer_styles",
        "eglise",
    ]


def test_write_map_gpkg_one_table_per_layer_and_default_styles(tmp_path: Path):
    out = tmp_path / "m.gpkg"
    write_map_gpkg(
        out,
        [
            ExportLayer("pts", "Points", "point", CATEGORIES, [_point(1, 2, type="a")]),
            ExportLayer("vide", "Vide", "polygon", None, []),
        ],
    )
    assert [n for n, _ in pyogrio.list_layers(out)] == ["pts", "vide", "layer_styles"]
    with sqlite3.connect(out) as c:
        rows = c.execute(
            "SELECT f_table_catalog, f_table_schema, f_table_name, f_geometry_column, styleName, "
            "useAsDefault, type, styleQML LIKE '%RuleRenderer%', styleSLD LIKE '%StyledLayer%' "
            "FROM layer_styles ORDER BY f_table_name"
        ).fetchall()
    assert rows == [
        ("", "", "pts", "geom", "Points", 1, "Point", 1, 1),
        ("", "", "vide", "geom", "Vide", 1, "Polygon", 1, 1),
    ]


# --- route --------------------------------------------------------------------------------


def _get(client, item_id):
    return client.get(
        f"/v1/maps/{item_id}/export/gpkg", headers={"Authorization": "Bearer anything"}
    )


def _gpkg(tmp_path: Path, content: bytes) -> Path:
    p = tmp_path / "out.gpkg"
    p.write_bytes(content)
    return p


@pytest.mark.postgis
def test_route_exports_collection_layers_with_styles(app_client, tmp_path):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(
            app_client,
            [
                _layer("l1", cid, title="Incidents", symbology=CATEGORIES),
                _layer("l2", cid, title="Incidents", visible=False),
                _layer("ghost", "does-not-exist"),
                _layer("图层:a,b\r\n", "does-not-exist"),
                {"id": "ext", "title": "ext", "kind": "raster", "tilesUrl": "https://x/{z}.png"},
            ],
        )
        res = _get(app_client, item_id)
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/geopackage+sqlite3"
    assert res.headers["content-disposition"].endswith('.gpkg"')
    assert res.headers["x-skipped-layers"] == (
        "ghost:unavailable,%E5%9B%BE%E5%B1%82%3Aa%2Cb%0D%0A:unavailable,ext:unsupported"
    )
    out = _gpkg(tmp_path, res.content)
    assert [n for n, _ in pyogrio.list_layers(out)] == ["incidents", "incidents_2", "layer_styles"]
    frame = pyogrio.read_dataframe(out, layer="incidents")
    assert list(frame["titre"]) == ["Nid de poule"]
    assert list(frame.columns)[0] == "id" and frame["id"].notna().all()  # #334 : la clé survit
    with sqlite3.connect(out) as c:
        styles = dict(c.execute("SELECT f_table_name, styleQML FROM layer_styles").fetchall())
    filters = {
        t: [r.get("filter") for r in ET.fromstring(q.split("\n", 1)[1]).iter("rule")]
        for t, q in styles.items()
    }
    assert filters == {
        "incidents": ["\"type\" = 'a'", "\"type\" = 'b'", "ELSE"],
        "incidents_2": [None],
    }


@pytest.mark.postgis
def test_route_masks_sensitive_columns(app_client, tmp_path):  # noqa: F811
    from app.auth.dependency import get_current_user
    from app.users.models import User

    # Le mock REST promeut admin (qui voit le sensible) : on sert le `creator` du fixture.
    reader = app_client.session_factory()
    app_client.app.dependency_overrides[get_current_user] = lambda: reader.get(
        User, app_client.mock_user.id
    )
    with app_client:
        cid = _register_incidents_collection_with_sensitive_salary(app_client)
        item_id = _make_map(app_client, [_layer("l1", cid)])
        res = _get(app_client, item_id)
    assert res.status_code == 200, res.text
    reader.close()
    frame = pyogrio.read_dataframe(_gpkg(tmp_path, res.content), layer="l1")
    assert "salary" not in frame.columns and "titre" in frame.columns


@pytest.mark.postgis
def test_route_refuses_unreadable_item_and_non_map(app_client):  # noqa: F811
    with app_client:
        assert _get(app_client, "nope").status_code == 404
        item_id = _make_map(app_client, [{"id": "ext", "title": "e", "kind": "raster"}])
        res = _get(app_client, item_id)
    assert res.status_code == 422
    assert res.json()["code"] == "unprocessable_content"


@pytest.mark.postgis
def test_route_413_above_sync_cap(app_client, monkeypatch):  # noqa: F811
    from app.dataexport import map_gpkg

    monkeypatch.setattr(map_gpkg, "export_sync_max", lambda: 1)
    with app_client:
        cid = _register_incidents_collection(app_client)
        with app_client.session_factory() as s:
            s.execute(
                text(
                    "INSERT INTO incidents (tenant_id, titre, geom) VALUES "
                    "(:tid, 'b', ST_SetSRID(ST_MakePoint(2.4, 48.8), 4326))"
                ),
                {"tid": app_client.tenant.id},
            )
            s.commit()
        item_id = _make_map(app_client, [_layer("l1", cid)])
        res = _get(app_client, item_id)
    assert res.status_code == 413


def test_map_export_shares_the_jobs_rate_limit_budget():
    """Jumelle de `export/items` (piège n°14) : même groupe de débit `jobs`."""
    from app.main import _EXPORT_PATH_RE
    from app.ratelimit.limiter import route_group

    assert route_group("/v1/maps/m1/export/gpkg", "GET", _EXPORT_PATH_RE) == "jobs"
