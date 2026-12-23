# SPDX-License-Identifier: Apache-2.0
"""Traducteur A2UI 1.0 (catalogue de base) -> sous-ensemble ``EphemeralUi`` (ADR 0043 § 7, C03).

Écrit d'après la spécification publique (``a2ui-project/a2ui@e5b34f59902b`` :
``specification/v1_0/json/agent_to_renderer.json``, ``common_types.json``,
``catalogs/basic/v1/catalog.json``) ; table exacte et règles dans
``docs/superpowers/specs/2026-12-22-spike-openui-a2ui.md`` § 5 et § 7.

Entrée : liste JSON de messages ``createSurface`` puis ``updateComponents`` (même surface).
Sortie : une page ``dashboard`` en grille de 12 colonnes ; les conteneurs (``Column``, ``Row``,
``List``, ``Card``) sont aplatis, seuls ``Text``, ``Divider`` et ``Tabs`` deviennent des widgets.
Fermé par défaut : tout le reste (données inline, liaisons, actions, URL, nœud ou propriété
inconnus) est refusé, et tous les refus sont listés dans l'ordre du parcours.
"""

from __future__ import annotations

import json
from typing import Any

from app.genui.adapter import (
    MAX_DEPTH,
    TRANSLATORS,
    RefusalReason,
    RefusedNode,
    Translation,
    TranslationRefused,
)

BASIC_CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
GRID_COLUMNS = 12
_Items = list[dict[str, Any]]
TEXT_HEIGHT = 2

_REFUSED: dict[str, RefusalReason] = {
    "Image": "url",
    "Video": "url",
    "AudioPlayer": "url",
    "Button": "action",
    "Modal": "action",
    "Icon": "unknown_node",  # aucun natif équivalent
    # Saisie liée au dataModel de l'agent (liaison bidirectionnelle).
    "TextField": "binding",
    "CheckBox": "binding",
    "ChoicePicker": "binding",
    "Slider": "binding",
    "DateTimeInput": "binding",
}
_ALIGN = {"start", "center", "end", "stretch"}
_JUSTIFY = {"start", "center", "end", "spaceBetween", "spaceAround", "spaceEvenly", "stretch"}
# Propriétés admises par nœud -> valeurs admises (None = contrôlée par le rendu du nœud).
_PROPS: dict[str, dict[str, set[str] | None]] = {
    "Text": {"text": None, "variant": {"caption", "body"}},
    "Column": {"children": None, "justify": _JUSTIFY, "align": _ALIGN},
    "Row": {"children": None, "justify": _JUSTIFY, "align": _ALIGN},
    "List": {"children": None, "direction": {"vertical", "horizontal"}, "align": _ALIGN},
    "Card": {"child": None},
    "Tabs": {"tabs": None},
    "Divider": {"axis": {"horizontal"}},
}
# @accessibility est absorbé (le natif porte son propre nom accessible) sur la présentation.
_PRESENTATION = {"Text", "Tabs", "Divider"}


_MAX_WEIGHT = 1e6  # au-delà : somme inf/NaN ou OverflowError (int géant) dans _row


def _weight(value: Any) -> float | None:
    # Comparaison int/float exacte en Python, sans conversion : NaN, inf et entiers géants exclus.
    ok = isinstance(value, int | float) and not isinstance(value, bool)
    return float(value) if ok and 0 < value <= _MAX_WEIGHT else None


class _Walker:
    def __init__(self, components: dict[str, dict[str, Any]]) -> None:
        self.components = components
        self.refusals: list[RefusedNode] = []
        self.seen: set[str] = set()
        self.stack: set[str] = set()
        self.depth = 0

    def refuse(self, path: str, type_: str, reason: RefusalReason, detail: str = "") -> int:
        self.refusals.append(RefusedNode(path, type_, reason, detail))
        return 0

    def place(self, cid: str, parent: str, depth: int, x: int, w: int, y: int, out: _Items) -> int:
        """Place le nœud ``cid`` en (x, y) sur ``w`` colonnes dans ``out`` ; rend sa hauteur."""
        path = f"{parent}/{cid}" if parent else cid
        comp = self.components.get(cid)
        name = comp["component"] if comp else cid
        if depth > MAX_DEPTH:  # arrêt immédiat : jamais de récursion au-delà de la borne
            limit = RefusedNode(path, name, "limit", f"depth exceeds {MAX_DEPTH}")
            raise TranslationRefused([*self.refusals, limit])
        if comp is None:
            return self.refuse(path, cid, "syntax", "unknown component id")
        if cid in self.stack:
            return self.refuse(path, name, "syntax", "cycle")
        if cid in self.seen:
            return self.refuse(path, name, "syntax", "component referenced more than once")
        self.seen.add(cid)
        self.depth = max(self.depth, depth)
        if name in _REFUSED:
            return self.refuse(path, name, _REFUSED[name])
        if name not in _PROPS:
            return self.refuse(path, name, "unknown_node")
        self._check_props(comp, name, path)
        self.stack.add(cid)
        try:
            return self._render(comp, name, path, depth, x, w, y, out)
        finally:
            self.stack.discard(cid)

    def _check_props(self, comp: dict[str, Any], name: str, path: str) -> None:
        allowed = _PROPS[name]
        for key, value in comp.items():
            if key in ("id", "component"):
                continue
            if key == "@catalogId":
                if value != BASIC_CATALOG_ID:
                    self.refuse(f"{path}/{key}", name, "envelope", "only the basic catalog")
            elif key == "@accessibility" and name in _PRESENTATION and isinstance(value, dict):
                continue
            elif key == "weight":
                if _weight(value) is None:
                    self.refuse(f"{path}/{key}", name, "unsupported_prop", "number in ]0, 1e6]")
            elif key not in allowed:
                self.refuse(f"{path}/{key}", name, "unsupported_prop")
            elif (values := allowed[key]) is not None and not (
                isinstance(value, str) and value in values
            ):
                self.refuse(f"{path}/{key}", name, "unsupported_prop", f"value {value!r}")

    def _render(
        self,
        comp: dict[str, Any],
        name: str,
        path: str,
        depth: int,
        x: int,
        w: int,
        y: int,
        out: _Items,
    ) -> int:
        cid = comp["id"]
        if name == "Text":
            text = comp.get("text")
            if isinstance(text, dict):
                return self.refuse(f"{path}/text", name, "binding")
            if not isinstance(text, str):
                return self.refuse(f"{path}/text", name, "unsupported_prop", "literal string")
            out.append(_item(cid, "text", x, y, w, TEXT_HEIGHT, {"text": text}))
            return TEXT_HEIGHT
        if name == "Divider":
            out.append(_item(cid, "richSection", x, y, w, 1, {"markdown": "---"}))
            return 1
        if name == "Card":
            child = comp.get("child")
            if not isinstance(child, str):
                return self.refuse(f"{path}/child", name, "unsupported_prop", "component id")
            return self.place(child, path, depth + 1, x, w, y, out)
        if name == "Tabs":
            return self._tabs(comp, path, depth, x, w, y, out)
        children = comp.get("children")
        if isinstance(children, dict):  # gabarit {componentId, path} sur le dataModel
            return self.refuse(f"{path}/children", name, "binding")
        if not (isinstance(children, list) and all(isinstance(c, str) for c in children)):
            return self.refuse(f"{path}/children", name, "unsupported_prop", "list of ids")
        if name == "Row" or comp.get("direction") == "horizontal":
            return self._row(name, children, path, depth, x, w, y, out)
        height = 0
        for child in children:
            height += self.place(child, path, depth + 1, x, w, y + height, out)
        return height

    def _row(
        self,
        name: str,
        children: list[str],
        path: str,
        depth: int,
        x: int,
        w: int,
        y: int,
        out: _Items,
    ) -> int:
        if len(children) > w:
            return self.refuse(path, name, "limit", f"{len(children)} children on {w} columns")
        weights = [_weight(self.components.get(c, {}).get("weight", 1)) or 1.0 for c in children]
        total, acc, left, height = sum(weights), 0.0, 0, 0
        for i, (child, weight) in enumerate(zip(children, weights, strict=True)):
            acc += weight
            # Bord droit au prorata, au moins une colonne par enfant (déjà placés et restants).
            right = min(max(round(w * acc / total), left + 1), w - (len(children) - 1 - i))
            height = max(height, self.place(child, path, depth + 1, x + left, right - left, y, out))
            left = right
        return height

    def _tabs(
        self, comp: dict[str, Any], path: str, depth: int, x: int, w: int, y: int, out: _Items
    ) -> int:
        tabs = comp.get("tabs")
        if not (isinstance(tabs, list) and tabs):
            return self.refuse(f"{path}/tabs", "Tabs", "unsupported_prop", "non-empty list")
        result, inner_height = [], 0
        for i, tab in enumerate(tabs):
            tp = f"{path}/tabs/{i}"
            if not (isinstance(tab, dict) and set(tab) == {"title", "child"}):
                self.refuse(tp, "Tabs", "unsupported_prop", "{title, child}")
                continue
            title, child = tab["title"], tab["child"]
            if isinstance(title, dict):
                self.refuse(f"{tp}/title", "Tabs", "binding")
            elif not isinstance(title, str):
                self.refuse(f"{tp}/title", "Tabs", "unsupported_prop", "literal string")
            if not isinstance(child, str):
                self.refuse(f"{tp}/child", "Tabs", "unsupported_prop", "component id")
                continue
            items: list[dict[str, Any]] = []
            inner_height = max(
                inner_height, self.place(child, path, depth + 1, 0, GRID_COLUMNS, 0, items)
            )
            result.append({"id": child, "label": title, "items": items})
        height = inner_height + 1  # barre d'onglets
        out.append(_item(comp["id"], "tabs", x, y, w, height, {"tabs": result}))
        return height


def _item(
    cid: str, widget: str, x: int, y: int, w: int, h: int, props: dict[str, Any]
) -> dict[str, Any]:
    return {"id": cid, "widget": widget, "x": x, "y": y, "w": w, "h": h, "props": props}


def _envelope(data: Any) -> tuple[dict[str, dict[str, Any]], list[RefusedNode]]:
    """Valide les messages ; rend les composants fusionnés (upsert par id, dans l'ordre)."""
    refusals: list[RefusedNode] = []
    components: dict[str, dict[str, Any]] = {}

    def refuse(path: str, type_: str, reason: RefusalReason, detail: str = "") -> None:
        refusals.append(RefusedNode(path, type_, reason, detail))

    if not isinstance(data, list):
        refuse("$", "a2ui", "syntax", "expected a list of messages")
        return components, refusals
    if not data:
        refuse("$", "a2ui", "envelope", "no createSurface message")
    surface: Any = None
    for i, msg in enumerate(data):
        mp = f"$/{i}"
        kinds = [k for k in msg if k != "version"] if isinstance(msg, dict) else []
        if len(kinds) != 1:
            refuse(mp, "message", "envelope")
            continue
        kind = kinds[0]
        expected = "createSurface" if i == 0 else "updateComponents"
        if kind != expected:
            refuse(mp, kind, "envelope", f"expected {expected}")
            continue
        if msg.get("version") != "1.0":
            refuse(f"{mp}/version", kind, "envelope", "only version 1.0")
            continue
        body, bp = msg[kind], f"{mp}/{kind}"
        if not isinstance(body, dict):
            refuse(bp, kind, "syntax")
            continue
        if kind == "createSurface":
            surface = body.get("surfaceId")
            if not isinstance(surface, str):
                refuse(f"{bp}/surfaceId", kind, "syntax")
            if body.get("catalogId") != BASIC_CATALOG_ID:
                refuse(f"{bp}/catalogId", kind, "envelope", "only the basic catalog")
            for key, value in body.items():
                if key == "dataModel" and value != {}:
                    refuse(f"{bp}/{key}", kind, "inline_data")
                elif key == "sendDataModel" and value is not False:
                    refuse(f"{bp}/{key}", kind, "unsupported_prop")
                elif key not in {
                    "surfaceId",
                    "catalogId",
                    "components",
                    "dataModel",
                    "sendDataModel",
                }:
                    refuse(f"{bp}/{key}", kind, "unsupported_prop")
        else:
            if body.get("surfaceId") != surface:
                refuse(f"{bp}/surfaceId", kind, "envelope", "single surface only")
            for key in body.keys() - {"surfaceId", "components"}:
                refuse(f"{bp}/{key}", kind, "unsupported_prop")
        comps = body.get("components", [])
        if not isinstance(comps, list):
            refuse(f"{bp}/components", kind, "syntax")
            continue
        for j, comp in enumerate(comps):
            if not (
                isinstance(comp, dict)
                and isinstance(comp.get("id"), str)
                and isinstance(comp.get("component"), str)
            ):
                refuse(f"{bp}/components/{j}", kind, "syntax", "component needs id and component")
                continue
            components[comp["id"]] = comp
    return components, refusals


def translate_a2ui(source: str) -> Translation:
    try:
        data = json.loads(source)
    except (ValueError, RecursionError):
        raise TranslationRefused([RefusedNode("$", "a2ui", "syntax", "invalid JSON")]) from None
    components, refusals = _envelope(data)
    if refusals:
        raise TranslationRefused(refusals)
    if "root" not in components:
        raise TranslationRefused([RefusedNode("$", "a2ui", "syntax", "no root component")])
    walker = _Walker(components)
    items: list[dict[str, Any]] = []
    walker.place("root", "", 1, 0, GRID_COLUMNS, 0, items)
    if not walker.refusals:  # aucun nœud ignoré en silence
        for cid, comp in components.items():
            if cid not in walker.seen:
                walker.refuse(cid, comp["component"], "syntax", "unreachable component")
    if walker.refusals:
        raise TranslationRefused(walker.refusals)
    document = {"kind": "dashboard", "layout": {"type": "grid", "items": items}}
    return Translation(document, depth=walker.depth)


TRANSLATORS["a2ui"] = translate_a2ui
