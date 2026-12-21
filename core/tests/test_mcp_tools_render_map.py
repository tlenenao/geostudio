# SPDX-License-Identifier: Apache-2.0
"""GEO-16 : rendu PNG d'une carte pour un agent multimodal."""

import base64
import json
from io import BytesIO

import pytest
from PIL import Image

from app.mcp.tools.render_map import view_bbox_3857
from tests.test_mcp_tools_create import call_tool_raw
from tests.test_mcp_tools_query_features import (  # noqa: F401
    _register_incidents_collection,
    app_client,
)


def test_view_bbox_matches_maplibre_world_at_zoom_zero():
    minx, miny, maxx, maxy = view_bbox_3857((0.0, 0.0), 0, 512, 512)
    assert minx == pytest.approx(-20037508.34, rel=1e-6)
    assert maxy == pytest.approx(20037508.34, rel=1e-6)


def _make_map(app_client, layers):  # noqa: F811
    from app.configs import repository as configs_repo
    from app.configs.schemas import BuilderConfig
    from app.items import repository as items_repo

    with app_client.session_factory() as s:
        item = items_repo.create_item(
            s,
            tenant_id=app_client.tenant.id,
            owner_id=app_client.mock_user.id,
            resource_type="map",
            title="Carte",
        )
        config = BuilderConfig.model_validate(
            {
                "version": 1,
                "kind": "map",
                "map": {
                    "basemap": {"style": "/basemaps/blank.json"},
                    "view": {"center": [2.3, 48.8], "zoom": 12},
                    "layers": layers,
                },
            }
        )
        configs_repo.create_config(s, config, tenant_id=app_client.tenant.id, item_id=item.id)
        s.commit()
        return item.id


def _layer(lid, cid, **extra):
    return {
        "id": lid,
        "title": lid,
        "kind": "vector",
        "collectionId": cid,
        "geometryKind": "point",
        **extra,
    }


def _pixels(block):
    assert block["type"] == "image" and block["mimeType"] == "image/png"
    png = base64.b64decode(block["data"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return list(Image.open(BytesIO(png)).convert("RGB").get_flattened_data())


@pytest.mark.postgis
def test_render_map_returns_a_png_with_the_feature(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(app_client, [_layer("l1", cid)])
        result = call_tool_raw(
            app_client, "render_map", {"itemId": item_id, "width": 256, "height": 256}
        )
    assert not result.get("isError"), result
    pixels = _pixels(result["content"][0])
    assert any(p != (255, 255, 255) for p in pixels)  # le point est dessiné
    meta = json.loads(result["content"][1]["text"])
    assert meta == {"skippedLayers": [], "truncatedLayers": []}


@pytest.mark.postgis
def test_render_map_skips_unreadable_and_hidden_layers_without_revealing_them(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(
            app_client,
            [
                _layer("ghost", "does-not-exist"),
                _layer("off", cid, visible=False),
                {"id": "ext", "title": "ext", "kind": "raster", "tilesUrl": "https://x/{z}.png"},
            ],
        )
        result = call_tool_raw(
            app_client, "render_map", {"itemId": item_id, "width": 128, "height": 128}
        )
    assert not result.get("isError"), result
    assert all(p == (255, 255, 255) for p in _pixels(result["content"][0]))
    meta = json.loads(result["content"][1]["text"])
    assert meta["skippedLayers"] == [
        {"id": "ghost", "reason": "unavailable"},
        {"id": "ext", "reason": "unsupported"},
    ]


@pytest.mark.postgis
def test_render_map_refuses_an_unreadable_item(app_client):  # noqa: F811
    with app_client:
        result = call_tool_raw(app_client, "render_map", {"itemId": "nope"})
    assert result.get("isError")
    assert "not found" in result["content"][0]["text"]


@pytest.fixture()
def one_ogc_read_per_minute(monkeypatch):
    from app.ratelimit import limiter

    # Doit précéder `app_client` : le limiteur copie _BUDGETS à sa création (register).
    monkeypatch.setitem(limiter._BUDGETS, "ogc-read", 1)


@pytest.mark.postgis
def test_render_map_consumes_the_ogc_read_budget(one_ogc_read_per_minute, app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(app_client, [_layer("l1", cid)])
        first = call_tool_raw(app_client, "render_map", {"itemId": item_id, "width": 64})
        second = call_tool_raw(app_client, "render_map", {"itemId": item_id, "width": 64})
    assert not first.get("isError"), first
    assert second.get("isError") and "[429]" in second["content"][0]["text"]


@pytest.mark.postgis
def test_render_map_matches_wms_getmap_with_the_map_style(app_client):  # noqa: F811
    """Parité REST↔MCP : même image que GetMap sur la même emprise avec le style de la carte."""
    from sqlalchemy import update

    from app.collections.models import Collection

    with app_client:
        cid = _register_incidents_collection(app_client)
        with app_client.session_factory() as s:
            s.execute(update(Collection).where(Collection.id == cid).values(ows_enabled=True))
            s.commit()
        sym = {"type": "simple", "color": "#d7191c", "radius": 6}
        item_id = _make_map(app_client, [_layer("l1", cid, symbology=sym)])
        mcp = call_tool_raw(
            app_client, "render_map", {"itemId": item_id, "width": 200, "height": 150}
        )
        bbox = view_bbox_3857((2.3, 48.8), 12, 200, 150)
        rest = app_client.get(
            "/v1/ows/wms",
            params={
                "service": "WMS",
                "version": "1.3.0",
                "request": "GetMap",
                "layers": cid,
                "styles": f"map:{item_id}:l1",
                "crs": "EPSG:3857",
                "bbox": ",".join(str(v) for v in bbox),
                "width": 200,
                "height": 150,
                "format": "image/png",
            },
            headers={"Authorization": "Bearer anything"},
        )
    assert rest.status_code == 200, rest.text
    wms_pixels = list(Image.open(BytesIO(rest.content)).convert("RGB").get_flattened_data())
    assert _pixels(mcp["content"][0]) == wms_pixels
    assert any(p != (255, 255, 255) for p in wms_pixels)


@pytest.mark.postgis
def test_render_map_skips_a_layer_whose_table_is_gone(app_client, monkeypatch):  # noqa: F811
    """Suivi revue t11 : une table disparue ne fait pas échouer toute l'image."""
    from app.collections.introspection import TableNotFound
    from app.mcp.tools import render_map as module

    real = module.introspect_table
    calls = []

    def first_table_gone(session, table):
        calls.append(table)
        if len(calls) == 1:
            raise TableNotFound(table)
        return real(session, table)

    monkeypatch.setattr(module, "introspect_table", first_table_gone)
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(app_client, [_layer("gone", cid), _layer("ok", cid)])
        result = call_tool_raw(
            app_client, "render_map", {"itemId": item_id, "width": 256, "height": 256}
        )
    assert not result.get("isError"), result
    assert any(p != (255, 255, 255) for p in _pixels(result["content"][0]))
    meta = json.loads(result["content"][1]["text"])
    assert meta["skippedLayers"] == [{"id": "gone", "reason": "unsupported"}]


@pytest.mark.postgis
def test_skipped_layers_follow_the_map_order_not_the_skip_order(app_client, monkeypatch):  # noqa: F811
    """Suivi revue t14 (nit) : une couche coupée au rendu (budget de motifs, signalée APRÈS la
    boucle) reprend sa place de couche dans `skippedLayers`."""
    import app.mcp.tools.render_map as render_map_module

    real = render_map_module.render_layers

    def all_unread(*args, **kwargs):
        png, truncated, _ = real(*args, **kwargs)
        return png, truncated, list(range(len(args[3])))

    monkeypatch.setattr(render_map_module, "render_layers", all_unread)
    with app_client:
        cid = _register_incidents_collection(app_client)
        item_id = _make_map(
            app_client,
            [
                _layer("first", cid),
                {"id": "ext", "title": "ext", "kind": "raster", "tilesUrl": "https://x/{z}.png"},
            ],
        )
        result = call_tool_raw(
            app_client, "render_map", {"itemId": item_id, "width": 64, "height": 64}
        )
    meta = json.loads(result["content"][1]["text"])
    assert meta["skippedLayers"] == [
        {"id": "first", "reason": "limit"},
        {"id": "ext", "reason": "unsupported"},
    ]
