# SPDX-License-Identifier: Apache-2.0
"""Traducteur JSON Forms (UI schema) -> sous-ensemble ``EphemeralUi`` (ADR 0043 § 7, I08).

Écrit d'après la spécification publique (``eclipsesource/jsonforms@0c1b50579755`` :
``packages/core/src/models/uischema.ts``, licence MIT) ; table exacte et règles dans
``docs/superpowers/specs/2026-12-23-spike-jsonforms.md``.

Entrée : objet JSON ``{"uischema": …, "schema"?: …, "data"?: {}}`` (forme des props de
``<JsonForms>``). Sortie : une page ``dashboard`` en grille de 12 colonnes ; les layouts sont
aplatis, ``Label`` devient ``text``, le libellé d'un ``Group`` ou d'une ``Categorization`` un
titre ``richSection``, une ``Categorization`` de ``Category`` des ``tabs``. ``Control`` (saisie
liée aux données du formulaire) et ``rule`` (condition sur ces données) sont des liaisons :
refusés, comme tout élément, propriété ou donnée inline hors table.
"""

from __future__ import annotations

import json
from typing import Any

from app.genui.adapter import (
    GRID_COLUMNS,
    MAX_DEPTH,
    TEXT_HEIGHT,
    TRANSLATORS,
    RefusalReason,
    RefusedNode,
    Translation,
    TranslationRefused,
    grid_item,
)
from app.genui.openui import _LINKISH, _escape

# Clés admises par élément, en plus de ``type`` (``rule``, ``options``, ``i18n`` : refusées).
_KEYS: dict[str, set[str]] = {
    "VerticalLayout": {"elements"},
    "HorizontalLayout": {"elements"},
    "Group": {"elements", "label"},
    "Categorization": {"elements", "label"},
    "Label": {"text"},
}
_COMMON: dict[str, RefusalReason] = {
    "rule": "binding",
    "options": "unsupported_prop",
    "i18n": "unsupported_prop",
}


class _Walker:
    def __init__(self) -> None:
        self.refusals: list[RefusedNode] = []
        self.depth = 0

    def refuse(self, path: str, type_: str, reason: RefusalReason, detail: str = "") -> int:
        self.refusals.append(RefusedNode(path, type_, reason, detail))
        return 0

    def place(
        self, el: Any, path: str, wid: str, depth: int, x: int, w: int, y: int, out: list[Any]
    ) -> int:
        """Place l'élément ``el`` en (x, y) sur ``w`` colonnes dans ``out`` ; rend sa hauteur."""
        if not isinstance(el, dict):
            return self.refuse(path, "element", "syntax", "object expected")
        name = el.get("type")
        if not isinstance(name, str):
            return self.refuse(f"{path}/type", "element", "syntax", "string type expected")
        if depth > MAX_DEPTH:  # arrêt immédiat : jamais de récursion au-delà de la borne
            limit = RefusedNode(path, name, "limit", f"depth exceeds {MAX_DEPTH}")
            raise TranslationRefused([*self.refusals, limit])
        self.depth = max(self.depth, depth)
        if name == "Control":
            return self.refuse(path, name, "binding")
        if name == "Category":  # seulement dans une Categorization
            return self.refuse(path, name, "syntax", "Category outside Categorization")
        if name not in _KEYS:
            return self.refuse(path, name, "unknown_node")
        before = len(self.refusals)
        for key in el:
            if key in _COMMON:
                self.refuse(f"{path}/{key}", name, _COMMON[key])
            elif key != "type" and key not in _KEYS[name]:
                self.refuse(f"{path}/{key}", name, "unsupported_prop")
        if name == "Label":
            text = el.get("text")
            if not isinstance(text, str):
                return self.refuse(f"{path}/text", name, "unsupported_prop", "string expected")
            if len(self.refusals) > before:
                return 0
            out.append(grid_item(wid, "text", x, y, w, TEXT_HEIGHT, {"text": text}))
            return TEXT_HEIGHT
        elements = el.get("elements")
        if not (isinstance(elements, list) and (elements or name != "Categorization")):
            return self.refuse(f"{path}/elements", name, "unsupported_prop", "list expected")
        height = 0
        if "label" in el:
            height = self._heading(el["label"], name, path, wid, x, w, y, out)
        if len(self.refusals) > before:
            return 0
        if name == "Categorization":
            return height + self._tabs(elements, path, wid, depth, x, w, y + height, out)
        if name == "HorizontalLayout":
            if len(elements) > w:
                return self.refuse(path, name, "limit", f"{len(elements)} children on {w} columns")
            for i, child in enumerate(elements):  # parts égales, au moins une colonne chacune
                left, right = w * i // len(elements), w * (i + 1) // len(elements)
                cp, cw = f"{path}/elements/{i}", f"{wid}-{i}"
                h = self.place(child, cp, cw, depth + 1, x + left, right - left, y, out)
                height = max(height, h)
            return height
        for i, child in enumerate(elements):
            cp, cw = f"{path}/elements/{i}", f"{wid}-{i}"
            height += self.place(child, cp, cw, depth + 1, x, w, y + height, out)
        return height

    def _heading(
        self, label: Any, name: str, path: str, wid: str, x: int, w: int, y: int, out: list[Any]
    ) -> int:
        if not isinstance(label, str):
            return self.refuse(f"{path}/label", name, "unsupported_prop", "string expected")
        if _LINKISH.search(label):  # ADR 0043 § 7 : pas d'URL étrangère
            return self.refuse(f"{path}/label", name, "url", "link, image or html")
        if not label:
            return 0
        out.append(grid_item(wid, "richSection", x, y, w, 1, {"markdown": f"## {_escape(label)}"}))
        return 1

    def _tabs(
        self, elements: list[Any], path: str, wid: str, depth: int, x: int, w: int, y: int, out: Any
    ) -> int:
        if depth + 1 > MAX_DEPTH:
            limit = RefusedNode(
                f"{path}/elements", "Category", "limit", f"depth exceeds {MAX_DEPTH}"
            )
            raise TranslationRefused([*self.refusals, limit])
        self.depth = max(self.depth, depth + 1)
        tabs, inner_height = [], 0
        for i, cat in enumerate(elements):
            cp, cw = f"{path}/elements/{i}", f"{wid}-{i}"
            ctype = cat.get("type") if isinstance(cat, dict) else None
            if ctype == "Categorization":  # arbre de catégories : aucun natif équivalent
                self.refuse(cp, ctype, "unknown_node", "nested Categorization")
                continue
            if ctype != "Category" or not isinstance(cat, dict):
                self.refuse(cp, str(ctype or "element"), "unsupported_prop", "Category expected")
                continue
            before = len(self.refusals)
            for key in cat:
                if key in _COMMON:
                    self.refuse(f"{cp}/{key}", ctype, _COMMON[key])
                elif key not in ("type", "label", "elements"):
                    self.refuse(f"{cp}/{key}", ctype, "unsupported_prop")
            label, children = cat.get("label"), cat.get("elements")
            if not isinstance(label, str):
                self.refuse(f"{cp}/label", ctype, "unsupported_prop", "string expected")
            elif _LINKISH.search(label):
                self.refuse(f"{cp}/label", ctype, "url", "link, image or html")
            if not isinstance(children, list):
                self.refuse(f"{cp}/elements", ctype, "unsupported_prop", "list expected")
            if len(self.refusals) > before:
                continue
            assert isinstance(children, list)
            items: list[Any] = []
            height = 0
            for j, child in enumerate(children):
                ep = f"{cp}/elements/{j}"
                height += self.place(
                    child, ep, f"{cw}-{j}", depth + 2, 0, GRID_COLUMNS, height, items
                )
            inner_height = max(inner_height, height)
            tabs.append({"id": cw, "label": label, "items": items})
        height = inner_height + 1  # barre d'onglets
        out.append(grid_item(f"{wid}-tabs", "tabs", x, y, w, height, {"tabs": tabs}))
        return height


def _envelope(data: Any) -> list[RefusedNode]:
    def refuse(path: str, reason: RefusalReason, detail: str = "") -> RefusedNode:
        return RefusedNode(path, "jsonforms", reason, detail)

    if not isinstance(data, dict):
        return [refuse("$", "syntax", "expected an object {uischema, schema?, data?}")]
    refusals: list[RefusedNode] = []
    for key, value in data.items():
        if key == "data" and value != {}:  # données inline du formulaire
            refusals.append(refuse("$/data", "inline_data"))
        elif key == "schema" and not isinstance(value, dict):
            refusals.append(refuse("$/schema", "syntax", "object expected"))
        elif key == "uischema" and not isinstance(value, dict):
            refusals.append(refuse("$/uischema", "syntax", "object expected"))
        elif key not in ("uischema", "schema", "data"):
            refusals.append(refuse(f"$/{key}", "envelope"))
    if "uischema" not in data:
        refusals.append(refuse("$/uischema", "envelope", "uischema required"))
    return refusals


def translate_jsonforms(source: str) -> Translation:
    try:
        data = json.loads(source)
    except (ValueError, RecursionError):
        raise TranslationRefused(
            [RefusedNode("$", "jsonforms", "syntax", "invalid JSON")]
        ) from None
    if refusals := _envelope(data):
        raise TranslationRefused(refusals)
    # ``schema`` n'est pas lu : il ne décrit que les données des ``Control``, tous refusés.
    walker = _Walker()
    items: list[dict[str, Any]] = []
    walker.place(data["uischema"], "$/uischema", "jf", 1, 0, GRID_COLUMNS, 0, items)
    if walker.refusals:
        raise TranslationRefused(walker.refusals)
    document = {"kind": "dashboard", "layout": {"type": "grid", "items": items}}
    return Translation(document, depth=walker.depth)


TRANSLATORS["jsonforms"] = translate_jsonforms
