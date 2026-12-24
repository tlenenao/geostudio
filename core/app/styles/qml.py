# SPDX-License-Identifier: Apache-2.0
"""E07 : `Style` -> QML QGIS (renderer à règles), pour la table `layer_styles` d'un
GeoPackage : QGIS applique `styleQML` au chargement de la couche (il ignore `styleSLD`).
Même sous-ensemble que `sld.py` ; écriture seule, chaînes échappées. Propriétés au format
`<prop k v>` (lu par QGIS 3.x, y compris les versions récentes qui écrivent `<Option>`)."""

from xml.sax.saxutils import quoteattr

from app.styles.model import Rule, Style
from app.styles.sld import _BAD_XML

_SYMBOL = {"point": "marker", "line": "line", "polygon": "fill"}


def _a(v: str) -> str:
    return quoteattr(v.translate(_BAD_XML))


def _rgba(hex_color: str, alpha: float = 1.0) -> str:
    v = int(hex_color[1:], 16)
    return f"{v >> 16},{(v >> 8) & 255},{v & 255},{round(alpha * 255)}"


def _field(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _expr(test: tuple | None) -> str | None:
    if test is None:
        return None
    if test[0] == "else":
        return "ELSE"
    if test[0] == "eq":
        return f"{_field(test[1])} = '" + test[2].replace("'", "''") + "'"
    parts = []
    if test[2] is not None:
        parts.append(f"{_field(test[1])} >= {test[2]:g}")
    if test[3] is not None:
        parts.append(f"{_field(test[1])} < {test[3]:g}")
    return " AND ".join(parts) or None


def _layer(kind: str, r: Rule) -> str:
    dash = ";".join(f"{x:g}" for x in r.dash) if r.dash else ""
    if kind == "line":
        cls, props = (
            "SimpleLine",
            {
                "line_color": _rgba(r.fill, r.fill_opacity),
                "line_width": f"{r.stroke_width:g}",
                "line_width_unit": "Pixel",
                "line_style": "solid",
                "use_custom_dash": "1" if dash else "0",
                "customdash": dash or "5;2",
                "customdash_unit": "Pixel",
            },
        )
    else:
        outline = {
            "outline_color": _rgba(r.stroke) if r.stroke else "0,0,0,0",
            "outline_style": ("dash" if dash else "solid") if r.stroke else "no",
            "outline_width": f"{r.stroke_width:g}",
            "outline_width_unit": "Pixel",
        }
        if kind == "polygon":
            cls, props = (
                "SimpleFill",
                {
                    "color": _rgba(r.fill, r.fill_opacity),
                    "style": "solid",
                    **outline,
                },
            )
        else:
            cls, props = (
                "SimpleMarker",
                {
                    "name": "circle",
                    "color": _rgba(r.fill, r.fill_opacity),
                    "size": f"{r.radius * 2:g}",
                    "size_unit": "Pixel",
                    **outline,
                },
            )
    body = "".join(f"<prop k={_a(k)} v={_a(v)}/>" for k, v in props.items())
    return f'<layer class="{cls}" enabled="1" pass="0" locked="0">{body}</layer>'


def style_to_qml(style: Style) -> str:
    kind = style.geometry_kind
    rules, symbols = [], []
    for i, r in enumerate(style.rules):
        expr = _expr(r.test)
        flt = f" filter={_a(expr)}" if expr else ""
        rules.append(f'<rule key="r{i}" symbol="{i}" label={_a(r.title)}{flt}/>')
        symbols.append(
            f'<symbol type="{_SYMBOL[kind]}" name="{i}" alpha="1" clip_to_extent="1" '
            f'force_rhr="0">{_layer(kind, r)}</symbol>'
        )
    return (
        "<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n"
        '<qgis version="3.28.0" styleCategories="Symbology">'
        '<renderer-v2 type="RuleRenderer" symbollevels="0" enableorderby="0" forceraster="0">'
        f'<rules key="root">{"".join(rules)}</rules><symbols>{"".join(symbols)}</symbols>'
        "</renderer-v2></qgis>"
    )
