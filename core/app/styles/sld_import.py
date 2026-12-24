# SPDX-License-Identifier: Apache-2.0
"""Import SLD 1.0/1.1 -> paint MapLibre (UX-24). Sous-ensemble assumé, celui qu'exportent
QGIS, GeoServer et `app.styles.sld` : règles à filtre d'égalité sur UN champ (catégories),
à bornes >= / < sur UN champ (classes), ou sans filtre (symbole unique), + ElseFilter.
Le reste (icônes, étiquettes, échelles, filtres composés) est listé dans `skipped`.
XML non fiable : defusedxml (pas d'entités, pas de DTD)."""

from typing import Any, Literal

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

MAX_SLD_CHARS = 1_000_000
MAX_RULES = 200
_PREFIX = {"point": "circle", "line": "line", "polygon": "fill"}


class SldImportError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_all(node, name: str) -> list:
    return [e for e in node.iter() if _local(e.tag) == name]


def _params(node) -> dict[str, str]:
    """CssParameter (1.0) et SvgParameter (1.1) d'un Fill/Stroke."""
    out: dict[str, str] = {}
    for e in node.iter():
        if _local(e.tag) in ("CssParameter", "SvgParameter") and e.get("name"):
            out[e.get("name")] = (e.text or "").strip()
    return out


def _num(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _filter_of(rule) -> tuple:
    """("none",) | ("else",) | ("eq", champ, valeur) | ("range", champ, lo, hi) | ("other",)."""
    if _find_all(rule, "ElseFilter"):
        return ("else",)
    filters = [e for e in rule if _local(e.tag) == "Filter"]
    if not filters:
        return ("none",)
    eq = _find_all(filters[0], "PropertyIsEqualTo")
    if len(eq) == 1 and not _find_all(filters[0], "Or"):
        names, lits = _find_all(eq[0], "PropertyName"), _find_all(eq[0], "Literal")
        if names and lits:
            return ("eq", (names[0].text or "").strip(), (lits[0].text or "").strip())
    lo_nodes = _find_all(filters[0], "PropertyIsGreaterThanOrEqualTo")
    hi_nodes = _find_all(filters[0], "PropertyIsLessThan")
    if lo_nodes or hi_nodes:
        node = (lo_nodes or hi_nodes)[0]
        names = _find_all(node, "PropertyName")
        lo_lits = _find_all(lo_nodes[0], "Literal") if lo_nodes else None
        hi_lits = _find_all(hi_nodes[0], "Literal") if hi_nodes else None
        if not names or lo_lits == [] or hi_lits == []:
            return ("other",)
        field = (names[0].text or "").strip()
        lo = _num(lo_lits[0].text) if lo_lits else None
        hi = _num(hi_lits[0].text) if hi_lits else None
        return ("range", field, lo, hi)
    return ("other",)


def _symbol(rule, kind: str) -> dict[str, Any] | None:
    sym_name = {
        "point": "PointSymbolizer",
        "line": "LineSymbolizer",
        "polygon": "PolygonSymbolizer",
    }[kind]
    syms = _find_all(rule, sym_name)
    if not syms:
        return None
    fill = _find_all(syms[0], "Fill")
    stroke = _find_all(syms[0], "Stroke")
    fp = _params(fill[0]) if fill else {}
    sp = _params(stroke[0]) if stroke else {}
    size = _find_all(syms[0], "Size")
    return {
        "color": fp.get("fill") or sp.get("stroke"),
        "opacity": _num(fp.get("fill-opacity")),
        "stroke": sp.get("stroke"),
        "width": _num(sp.get("stroke-width")),
        "size": _num(size[0].text) if size else None,
    }


def sld_to_paint(
    xml: str, geometry_kind: Literal["point", "line", "polygon"]
) -> tuple[dict[str, Any], list[str]]:
    if len(xml) > MAX_SLD_CHARS:
        raise SldImportError("SLD trop volumineux")
    try:
        root = ET.fromstring(xml)
    except (ET.ParseError, DefusedXmlException) as exc:
        raise SldImportError(f"SLD illisible : {exc}") from exc
    # Règles de premier niveau seulement : des Rule imbriquées (hors schéma) feraient relire
    # chaque sous-arbre par chaque règle (coût quadratique) ; les sous-arbres restent disjoints.
    rules = [
        r
        for us in _find_all(root, "UserStyle")
        for fts in us
        if _local(fts.tag) == "FeatureTypeStyle"
        for r in fts
        if _local(r.tag) == "Rule"
    ][:MAX_RULES]
    skipped: list[str] = []
    parsed: list[tuple[tuple, dict[str, Any]]] = []
    for i, rule in enumerate(rules):
        test, sym = _filter_of(rule), _symbol(rule, geometry_kind)
        if sym is None or not sym["color"] or test == ("other",):
            skipped.append(f"règle {i + 1}")
            continue
        parsed.append((test, sym))
    if not parsed:
        raise SldImportError("aucune règle exploitable pour ce type de géométrie")
    return rules_to_paint(parsed, geometry_kind, skipped), skipped


def rules_to_paint(
    parsed: list[tuple[tuple, dict[str, Any]]],
    geometry_kind: Literal["point", "line", "polygon"],
    skipped: list[str],
) -> dict[str, Any]:
    """Règles (test, symbole) non vides -> paint MapLibre ; partagé avec l'import `.qgs`."""
    prefix = _PREFIX[geometry_kind]
    first = parsed[0][1]
    color: Any = first["color"]
    keyed = [(t, s) for t, s in parsed if t[0] in ("eq", "range")]
    fields = {t[1] for t, _ in keyed}
    if keyed and len(fields) == 1:
        field = fields.pop()
        fallback = next((s["color"] for t, s in parsed if t[0] == "else"), keyed[0][1]["color"])
        if all(t[0] == "eq" for t, _ in keyed):
            pairs: list[Any] = []
            seen: set[Any] = set()
            for t, s in keyed:
                if t[2] in seen:  # étiquette dupliquée : MapLibre refuse, la première gagne
                    continue
                seen.add(t[2])
                pairs += [t[2], s["color"]]
            color = ["match", ["to-string", ["get", field]], *pairs, fallback]
        elif all(t[0] == "range" for t, _ in keyed):
            ordered = sorted(keyed, key=lambda ts: float("-inf") if ts[0][2] is None else ts[0][2])
            color = ["step", ["to-number", ["get", field]], ordered[0][1]["color"]]
            last = None
            for t, s in ordered[1:]:
                # seuils strictement croissants exigés par MapLibre ; borne basse absente ignorée
                if t[2] is None or (last is not None and t[2] <= last):
                    continue
                last = t[2]
                color += [t[2], s["color"]]
        else:
            skipped.append("filtres mixtes : couleur de la première règle")
    elif len(parsed) > 1:
        skipped.append("filtres sur plusieurs champs : couleur de la première règle")
    paint: dict[str, Any] = {f"{prefix}-color": color}
    if geometry_kind == "polygon":
        if first["opacity"] is not None:
            paint["fill-opacity"] = first["opacity"]
        if first["stroke"]:
            paint["fill-outline-color"] = first["stroke"]
    elif geometry_kind == "line":
        if first["width"] is not None:
            paint["line-width"] = first["width"]
    else:
        if first["size"] is not None:
            paint["circle-radius"] = first["size"] / 2
        if first["stroke"]:
            paint["circle-stroke-color"] = first["stroke"]
    return paint
