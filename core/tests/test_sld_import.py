# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501 (fixtures XML)
"""UX-24 : import d'un SLD (1.0 CssParameter ou 1.1 SvgParameter) en paint MapLibre."""

import pytest

from app.styles.model import style_from_symbology
from app.styles.sld import style_to_sld
from app.styles.sld_import import SldImportError, sld_to_paint

SLD10_CATEGORIES = """<?xml version="1.0"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld"
  xmlns:ogc="http://www.opengis.net/ogc"><NamedLayer><Name>l</Name><UserStyle><FeatureTypeStyle>
  <Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>type</ogc:PropertyName>
    <ogc:Literal>forêt</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>
    <PolygonSymbolizer><Fill><CssParameter name="fill">#00aa00</CssParameter>
    <CssParameter name="fill-opacity">0.5</CssParameter></Fill>
    <Stroke><CssParameter name="stroke">#003300</CssParameter></Stroke></PolygonSymbolizer></Rule>
  <Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>type</ogc:PropertyName>
    <ogc:Literal>eau</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>
    <PolygonSymbolizer><Fill><CssParameter name="fill">#0000ff</CssParameter></Fill></PolygonSymbolizer></Rule>
</FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"""


def test_categorized_polygons_become_a_match_expression():
    paint, skipped = sld_to_paint(SLD10_CATEGORIES, "polygon")
    assert paint["fill-color"] == [
        "match",
        ["to-string", ["get", "type"]],
        "forêt",
        "#00aa00",
        "eau",
        "#0000ff",
        "#00aa00",
    ]
    assert paint["fill-opacity"] == 0.5
    assert paint["fill-outline-color"] == "#003300"
    assert skipped == []


def test_round_trip_of_our_own_graduated_export():
    symbology = {
        "color": {
            "field": "pop",
            "mode": "numeric",
            "palette": "sequential-blue",
            "domain": {"kind": "numeric-classed", "breaks": [0, 10, 20, 30]},
        },
    }
    xml = style_to_sld(style_from_symbology(symbology, "point"), layer_name="l")
    paint, _ = sld_to_paint(xml, "point")
    expr = paint["circle-color"]
    assert expr[0] == "step" and expr[1] == ["to-number", ["get", "pop"]]
    assert expr[3] == 10 and expr[5] == 20  # bornes intermédiaires conservées


def test_single_line_symbol():
    xml = (
        '<StyledLayerDescriptor xmlns="http://www.opengis.net/sld" xmlns:se="http://www.opengis.net/se">'
        "<NamedLayer><UserStyle><se:FeatureTypeStyle><se:Rule><se:LineSymbolizer><se:Stroke>"
        '<se:SvgParameter name="stroke">#ff0000</se:SvgParameter>'
        '<se:SvgParameter name="stroke-width">3</se:SvgParameter>'
        "</se:Stroke></se:LineSymbolizer></se:Rule></se:FeatureTypeStyle></UserStyle></NamedLayer>"
        "</StyledLayerDescriptor>"
    )
    assert sld_to_paint(xml, "line")[0] == {"line-color": "#ff0000", "line-width": 3.0}


def test_hostile_or_broken_xml_is_refused():
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><x>&b;</x>'
    with pytest.raises(SldImportError, match="illisible"):  # refusé au parse, pas faute de règle
        sld_to_paint(bomb, "polygon")
    with pytest.raises(SldImportError):
        sld_to_paint("<not-closed", "polygon")


XXE = (
    '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
    "<StyledLayerDescriptor>&e;</StyledLayerDescriptor>"
)
BOMB = (
    '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
    "<StyledLayerDescriptor>&b;</StyledLayerDescriptor>"
)


@pytest.fixture
def client(core_db):
    from fastapi.testclient import TestClient

    from app.auth.dependency import get_current_user
    from app.main import create_app

    app = create_app()
    c = TestClient(app)
    assert c.post("/v1/styles/sld/import", json={"sld": "<x/>"}).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: object()
    return c


def test_route_refuses_xxe_billion_laughs_and_oversize(client):
    for body in (XXE, BOMB, "<x/>", "x" * 1_000_001):
        r = client.post("/v1/styles/sld/import", json={"sld": body, "geometryKind": "polygon"})
        assert r.status_code == 422, (body[:30], r.status_code)
    for body in (XXE, BOMB):
        r = client.post("/v1/styles/sld/import", json={"sld": body})
        assert "illisible" in r.text


def test_route_converts_a_valid_sld(client):
    r = client.post(
        "/v1/styles/sld/import", json={"sld": SLD10_CATEGORIES, "geometryKind": "polygon"}
    )
    assert r.status_code == 200
    assert r.json()["paint"]["fill-opacity"] == 0.5


def test_nested_rules_are_ignored_to_bound_cost():
    """Suivi revue t5 : seules les Rule de premier niveau sous FeatureTypeStyle sont lues ;
    des Rule imbriquées feraient relire chaque sous-arbre par chaque règle (quadratique)."""
    nested = (
        "".join(
            f"<Rule><Filter><PropertyIsEqualTo><PropertyName>x</PropertyName><Literal>{i}</Literal>"
            f'</PropertyIsEqualTo></Filter><PolygonSymbolizer><Fill><CssParameter name="fill">#{i:06d}'
            "</CssParameter></Fill></PolygonSymbolizer>"
            for i in range(300)
        )
        + "</Rule>" * 300
    )
    xml = (
        '<StyledLayerDescriptor xmlns="http://www.opengis.net/sld"><NamedLayer><UserStyle>'
        '<FeatureTypeStyle><Rule><PolygonSymbolizer><Fill><CssParameter name="fill">#111111'
        f"</CssParameter></Fill></PolygonSymbolizer>{nested}</Rule></FeatureTypeStyle>"
        "</UserStyle></NamedLayer></StyledLayerDescriptor>"
    )
    paint, skipped = sld_to_paint(xml, "polygon")
    assert paint["fill-color"] == "#111111"
    assert skipped == []


def test_feature_type_style_nested_in_a_rule_is_ignored():
    """Suivi revue t5b : seuls les FeatureTypeStyle enfants directs de UserStyle sont lus."""
    xml = (
        '<StyledLayerDescriptor xmlns="http://www.opengis.net/sld"><NamedLayer><UserStyle>'
        '<FeatureTypeStyle><Rule><PolygonSymbolizer><Fill><CssParameter name="fill">#111111'
        "</CssParameter></Fill></PolygonSymbolizer>"
        '<FeatureTypeStyle><Rule><PolygonSymbolizer><Fill><CssParameter name="fill">#222222'
        "</CssParameter></Fill></PolygonSymbolizer></Rule></FeatureTypeStyle>"
        "</Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"
    )
    paint, skipped = sld_to_paint(xml, "polygon")
    assert paint["fill-color"] == "#111111" and skipped == []


@pytest.mark.parametrize(
    "inner", ["<ogc:Literal>5</ogc:Literal>", "<ogc:PropertyName>pop</ogc:PropertyName>"]
)
def test_range_rule_without_property_or_literal_is_a_clean_error(inner):
    xml = (
        '<StyledLayerDescriptor xmlns="http://www.opengis.net/sld" xmlns:ogc="http://www.opengis.net/ogc">'
        "<NamedLayer><UserStyle><FeatureTypeStyle><Rule><ogc:Filter>"
        f"<ogc:PropertyIsGreaterThanOrEqualTo>{inner}</ogc:PropertyIsGreaterThanOrEqualTo></ogc:Filter>"
        '<PolygonSymbolizer><Fill><CssParameter name="fill">#fff</CssParameter></Fill></PolygonSymbolizer>'
        "</Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>"
    )
    with pytest.raises(SldImportError):
        sld_to_paint(xml, "polygon")


def _sym(c):
    return {"color": c, "opacity": None, "stroke": None, "width": None, "size": None}


def test_duplicate_match_labels_keep_the_first():
    from app.styles.sld_import import rules_to_paint

    parsed = [(("eq", "t", "a"), _sym("#111111")), (("eq", "t", "a"), _sym("#222222"))]
    expr = rules_to_paint(parsed, "polygon", [])["fill-color"]
    assert expr == ["match", ["to-string", ["get", "t"]], "a", "#111111", "#111111"]


def test_step_ignores_open_lower_bound_after_first_and_duplicate_thresholds():
    from app.styles.sld_import import rules_to_paint

    parsed = [
        (("range", "n", None), _sym("#111111")),
        (("range", "n", None), _sym("#222222")),
        (("range", "n", 10), _sym("#333333")),
        (("range", "n", 10), _sym("#444444")),
    ]
    expr = rules_to_paint(parsed, "polygon", [])["fill-color"]
    assert expr == ["step", ["to-number", ["get", "n"]], "#111111", 10, "#333333"]


def test_sld_export_declares_utf8(client):
    r = client.post("/v1/styles/sld", json={"geometryKind": "polygon"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.ogc.sld+xml; charset=utf-8"
