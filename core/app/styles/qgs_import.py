# SPDX-License-Identifier: Apache-2.0
"""Import d'un projet QGIS `.qgs` (REV-541). Fonction pure : aucune écriture, aucune
requête sortante. Sont transportés : les fonds raster distants (XYZ, WMS -> modèle de
tuile `{bbox-epsg-3857}`), et pour chaque couche vecteur sa symbologie (rendus symbole
unique, catégorisé, gradué) + une clé de rapprochement (`sourceName` : table PostGIS, couche
ou fichier OGR) que le shell compare aux collections publiées. Les chemins, hôtes et
identifiants de la source ne sortent jamais. XML non fiable : defusedxml."""

import re
from typing import Any, Literal
from urllib.parse import parse_qs, urlencode, urlsplit

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

from app.styles.sld_import import _num, rules_to_paint

GeometryKind = Literal["point", "line", "polygon"]
MAX_QGS_CHARS = 10_000_000
MAX_LAYERS = 500
_KIND: dict[str, GeometryKind] = {"fill": "polygon", "line": "line", "marker": "point"}
_GEOM: dict[str, GeometryKind] = {"Point": "point", "Line": "line", "Polygon": "polygon"}
# QGIS -> px CSS (96 dpi) ; les unités carte/mètres n'ont pas d'équivalent fixe.
_UNIT_PX = {"MM": 96 / 25.4, "Pixel": 1.0, "Point": 96 / 72}
_IDENT = re.compile(r"^[\w ]+$")


class QgsImportError(ValueError):
    pass


def _text(node, tag: str) -> str:
    child = node.find(tag)
    return (child.text or "").strip() if child is not None else ""


def _props(layer) -> dict[str, str]:
    """Propriétés d'une couche de symbole : `<Option>` (QGIS >= 3.26) ou `<prop k v>`."""
    out = {p.get("k"): p.get("v", "") for p in layer.iter("prop") if p.get("k")}
    out.update({o.get("name"): o.get("value", "") for o in layer.iter("Option") if o.get("name")})
    return out


def _color(value: str | None) -> str | None:
    """ "r,g,b,a[,rgb:...]" -> rgba() ; alpha 0-255."""
    parts = (value or "").split(",")
    try:
        r, g, b, a = (int(x) for x in parts[:4])
    except ValueError:
        return None
    return f"rgba({r}, {g}, {b}, {round(a / 255, 3):g})"


def _px(props: dict[str, str], key: str) -> float | None:
    factor = _UNIT_PX.get(props.get(f"{key}_unit") or "MM")
    try:
        return round(float(props[key]) * factor, 2) if factor and key in props else None
    except ValueError:
        return None


def _symbol(sym) -> tuple[GeometryKind | None, dict[str, Any] | None]:
    kind = _KIND.get(sym.get("type", ""))
    layer = sym.find("layer")
    if kind is None or layer is None:
        return kind, None
    p = _props(layer)
    if kind == "line":
        color = _color(p.get("line_color") or p.get("color"))
        return kind, {
            "color": color,
            "opacity": None,
            "stroke": None,
            "width": _px(p, "line_width"),
            "size": None,
        }
    color = "rgba(0, 0, 0, 0)" if p.get("style") == "no" else _color(p.get("color"))
    stroke = None if p.get("outline_style") == "no" else _color(p.get("outline_color"))
    return kind, {
        "color": color,
        "opacity": None,
        "stroke": stroke,
        "width": _px(p, "outline_width"),
        "size": _px(p, "size"),
    }


def _renderer(
    node, geometry: GeometryKind | None
) -> tuple[GeometryKind | None, dict[str, Any] | None, list[str]]:
    r = node.find("renderer-v2")
    if r is None:
        return geometry, None, ["aucun rendu"]
    rtype = r.get("type", "")
    syms = {s.get("name"): _symbol(s) for s in r.findall("symbols/symbol")}
    kinds = {k for k, _ in syms.values() if k}
    kind = geometry or (next(iter(kinds)) if len(kinds) == 1 else None)
    field = (r.get("attr") or "").strip().strip('"')
    if rtype == "singleSymbol":
        tests: list[tuple[tuple, str | None]] = [(("none",), "0")]
    elif rtype in ("categorizedSymbol", "graduatedSymbol") and _IDENT.match(field):
        tests = []
        for c in r.findall("categories/category"):
            if c.get("render", "true") == "true":
                v = c.get("value", "")
                tests.append((("else",) if v == "" else ("eq", field, v), c.get("symbol")))
        for g in r.findall("ranges/range"):
            if g.get("render", "true") == "true":
                lo, hi = _num(g.get("lower")), _num(g.get("upper"))
                tests.append((("range", field, lo, hi), g.get("symbol")))
    else:
        return kind, None, [f"renderer {rtype or '?'} non converti"]
    if kind is None:
        return None, None, ["type de géométrie inconnu"]
    skipped: list[str] = []
    parsed = []
    for i, (test, name) in enumerate(tests):
        sym = syms.get(name, (None, None))[1]
        if sym is None or not sym["color"]:
            skipped.append(f"règle {i + 1}")
        else:
            parsed.append((test, sym))
    if not parsed:
        return kind, None, [*skipped, "aucun symbole exploitable"]
    return kind, rules_to_paint(parsed, kind, skipped), skipped


_SOURCE_NAME = re.compile(r"^[\w .-]+$")


def _source_name(provider: str, ds: str) -> str | None:
    """Clé de rapprochement sans chemin ni identifiant : nom de table ou de couche.

    Seul un identifiant simple sort : une chaîne de connexion OGR (`PG:…`, `MSSQL:…`), qui
    n'a pas de séparateur de chemin, reviendrait sinon entière, mot de passe compris.
    """
    name = _raw_source_name(provider, ds)
    return name if name and _SOURCE_NAME.match(name) else None


def _raw_source_name(provider: str, ds: str) -> str | None:
    if provider == "postgres":
        m = re.search(r'table="?[^".\s]*"?\."?([^"\s(]+)"?', ds)
        return m.group(1) if m else None
    if provider in ("ogr", "spatialite"):
        m = re.search(r"\|layername=([^|]+)", ds) or re.search(r"table=\"?([^\"\s]+)", ds)
        if m:
            return m.group(1)
        stem = re.split(r"[\\/]", ds.split("|", 1)[0])[-1]
        return stem.rsplit(".", 1)[0] or None
    return None


def _safe_url(url: str) -> str | None:
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        return None
    return url


def _raster(provider: str, ds: str) -> tuple[str | None, str]:
    """(tilesUrl, motif de refus)."""
    if provider != "wms":
        return None, f"source raster locale ({provider or '?'}) non transportable"
    q = {k: v[0] for k, v in parse_qs(ds, keep_blank_values=True).items()}
    url = _safe_url(q.get("url", ""))
    if url is None:
        return None, "URL refusée (schéma http(s) sans identifiants attendu)"
    if q.get("type") == "xyz":
        if "{-y}" in url:
            return None, "tuiles TMS ({-y}) non prises en charge"
        return url, ""
    if "tileMatrixSet" in q or not q.get("layers"):
        return None, "WMTS non pris en charge"
    params = urlencode(
        {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetMap",
            "LAYERS": q["layers"],
            "STYLES": q.get("styles", ""),
            "FORMAT": q.get("format") or "image/png",
            "TRANSPARENT": "true",
        }
    )
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{params}&CRS=EPSG:3857&WIDTH=256&HEIGHT=256&BBOX={{bbox-epsg-3857}}", ""


def qgs_to_layers(xml: str) -> tuple[list[dict[str, Any]], list[str]]:
    if len(xml) > MAX_QGS_CHARS:
        raise QgsImportError("projet trop volumineux")
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, DefusedXmlException) as exc:
        raise QgsImportError(f"projet illisible : {exc}") from exc
    if root.tag != "qgis":
        raise QgsImportError("ce fichier n'est pas un projet QGIS (.qgs)")
    nodes = {_text(m, "id"): m for m in root.findall("projectlayers/maplayer")}
    tree = [t for t in root.iter("layer-tree-layer") if t.get("id") in nodes]
    checked = {t.get("id"): t.get("checked") != "Qt::Unchecked" for t in tree}
    # Arbre QGIS : haut = dessus ; MapLibre : dernière couche = dessus.
    order = [t.get("id") for t in reversed(tree)]
    order = [i for i in nodes if i not in checked] + order
    layers: list[dict[str, Any]] = []
    skipped: list[str] = []
    for lid in order[:MAX_LAYERS]:
        node = nodes[lid]
        name = _text(node, "layername") or lid
        provider, ds = _text(node, "provider"), _text(node, "datasource")
        base = {"name": name, "visible": checked.get(lid, True)}
        if node.get("type") == "raster":
            url, why = _raster(provider, ds)
            if url is None:
                skipped.append(f"{name} : {why}")
            else:
                layers.append({**base, "kind": "raster", "tilesUrl": url})
        elif node.get("type") == "vector":
            geom = _GEOM.get(node.get("geometry", ""))
            kind, paint, notes = _renderer(node, geom)
            layers.append(
                {
                    **base,
                    "kind": "vector",
                    "geometryKind": kind,
                    "paint": paint,
                    "sourceName": _source_name(provider, ds),
                    "skipped": notes,
                }
            )
        else:
            skipped.append(f"{name} : couche {node.get('type') or '?'} non prise en charge")
    return layers, skipped
