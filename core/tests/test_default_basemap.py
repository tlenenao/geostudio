# SPDX-License-Identifier: Apache-2.0
"""SEC-19 / D2 : les nouvelles cartes partent du Plan IGN (souverain), plus de la démo MapLibre."""

from app.ingestion.importer import IGN_PLAN_STYLE, default_basemap_style

# Identique à IGN_PLAN_STYLE de shell/src/map/basemaps.ts (basemaps.test.ts le fige aussi).
EXPECTED = (
    "xyz:https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal"
    "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}"
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png"
)


def test_new_maps_default_to_ign_plan(monkeypatch):
    monkeypatch.delenv("CORE_EXTERNAL_BASEMAPS_ENABLED", raising=False)
    assert IGN_PLAN_STYLE == EXPECTED
    assert default_basemap_style() == EXPECTED


def test_sovereign_mode_keeps_the_blank_basemap(monkeypatch):
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    assert default_basemap_style() == "/basemaps/blank.json"
