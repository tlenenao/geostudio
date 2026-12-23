# SPDX-License-Identifier: Apache-2.0
"""XML sans schéma (defusedxml, parcours en flux) : premier élément répété = un
enregistrement."""

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import defusedxml.ElementTree
from defusedxml.common import DefusedXmlException
from shapely.geometry.base import BaseGeometry

from app.ingestion.parsers.base import (
    GeometryMode,
    IngestionParseError,
    Source,
    _rename_reserved_property_keys,
    _resolve_latlon_mode_from_fields,
    extract_geometry,
)


def _local_name(tag: str) -> str:
    """Retire un préfixe d'espace de noms ('{uri}local' -> 'local') —
    ElementTree qualifie les tags par l'URI complète dès qu'un xmlns est
    déclaré."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _xml_source(content: Source) -> Path | io.BytesIO:
    # iterparse ouvre et ferme lui-même un chemin ; seuls les octets passent par BytesIO.
    return content if isinstance(content, Path) else io.BytesIO(content)


def _find_repeated_path(content: Source):
    """Premier passage en flux (AUD-014) : même règle que l'ancien BFS DOM — le premier parent
    (profondeur croissante, puis ordre du document) dont un même nom d'enfant apparaît >= 2
    fois. Retourne (chemin du parent, numéro d'ordre du parent, tag répété) ou None.
    Mémoire bornée : aucune arborescence conservée, seulement un compteur par niveau ouvert."""
    best = None  # (profondeur, ordre, chemin, tag)
    stack: list[tuple[str, int, dict[str, int]]] = []
    seq = 0
    for event, elem in defusedxml.ElementTree.iterparse(_xml_source(content), ("start", "end")):
        if event == "start":
            tag = _local_name(elem.tag)
            if stack:
                counts = stack[-1][2]
                counts[tag] = counts.get(tag, 0) + 1
            stack.append((tag, seq, {}))
            seq += 1
        else:
            tag, order, counts = stack.pop()
            repeated = next((t for t, n in counts.items() if n >= 2), None)
            if repeated is not None:
                key = (len(stack), order)
                if best is None or key < best[:2]:
                    best = (len(stack), order, tuple(t for t, _o, _c in stack) + (tag,), repeated)
            elem.clear()
    return None if best is None else (best[2], best[1], best[3])


def parse_xml_generic(
    content: Source,
    mode: GeometryMode,
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    """Aucun schéma n'est supposé : le premier élément dont un même nom
    d'enfant se répète (>= 2 fois) est considéré comme « un enregistrement »
    (_find_repeated_path, parcours en flux). Seuls les enfants feuilles (sans propre
    enfant) deviennent des propriétés scalaires — un enfant structuré
    (imbriqué) est ignoré, pas aplati. `defusedxml.ElementTree` est
    obligatoire ici (jamais `xml.etree.ElementTree` bare) : c'est le seul
    parseur de ce module qui lit du XML non fiable sans GDAL en dessous,
    risque XXE réel sur un contenu uploadé par un utilisateur.

    `defusedxml.ElementTree.ParseError` est en réalité le même objet que
    `xml.etree.ElementTree.ParseError` (ré-exporté tel quel, vérifié par
    exécution réelle) — mais une entité externe (XXE) ou un DOCTYPE interdit
    lève `defusedxml.common.DefusedXmlException` (hérite de `ValueError`,
    PAS de `ParseError`), sans quoi une charge XXE traverserait cette
    fonction sans jamais devenir un IngestionParseError propre."""
    try:
        found = _find_repeated_path(content)
        if found is None:
            raise IngestionParseError("aucun élément répété détecté — format non reconnu")
        parent_path, parent_order, tag = found
        target = (*parent_path, tag)
        effective_mode: GeometryMode | None = None
        # Les éléments hors du sous-arbre d'un enregistrement sont retirés de leur parent dès
        # leur fermeture : seul le fil courant reste en mémoire.
        stack: list[tuple[str, int, Any]] = []
        seq = 0
        i = 0
        for event, elem in defusedxml.ElementTree.iterparse(_xml_source(content), ("start", "end")):
            if event == "start":
                stack.append((_local_name(elem.tag), seq, elem))
                seq += 1
                continue
            path = tuple(t for t, _o, _e in stack)
            _t, _o, _e = stack.pop()
            parent_elem = stack[-1][2] if stack else None
            is_record = path == target and len(stack) >= 1 and stack[-1][1] == parent_order
            inside = len(path) > len(target) and path[: len(target)] == target
            if is_record:
                i += 1
                row: dict = dict(elem.attrib)
                for child in elem:
                    if len(child) == 0:  # feuille texte, pas un sous-élément structuré
                        row[_local_name(child.tag)] = (child.text or "").strip()
                row = _rename_reserved_property_keys(row, "xml")
                # Auto-détection lat/lon résolue contre les clés (déjà renommées) du
                # premier élément répété — même correctif que parse_jsonlines
                # (revue finale GAP-29, C1).
                if effective_mode is None:
                    effective_mode = _resolve_latlon_mode_from_fields(mode, list(row.keys()))
                try:
                    result = extract_geometry(row, effective_mode)
                except IngestionParseError as exc:
                    raise IngestionParseError(f"ligne {i} : {exc}") from exc
                yield result
            if not inside and parent_elem is not None:
                elem.clear()
                parent_elem.remove(elem)
    except (defusedxml.ElementTree.ParseError, DefusedXmlException) as exc:
        raise IngestionParseError(f"XML invalide : {exc}") from exc


def read_xml_header_fields(content: Source) -> list[str]:
    fields: dict[str, None] = {}
    for _geom, props in parse_xml_generic(content, GeometryMode(kind="none")):
        for key in props:
            fields.setdefault(key, None)
    return list(fields.keys())
