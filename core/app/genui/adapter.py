# SPDX-License-Identifier: Apache-2.0
"""Interface d'adaptation des descriptions d'UI étrangères (ADR 0043 § 7, tâche C02).

``translate(format, source, validate=...)`` rend un document ``EphemeralUi`` (dict d'``AppConfig``
restreint) ou un ``Refusal`` listant les nœuds refusés (chemin, type, motif). Fermée par défaut :

- bornes appliquées ici, une seule fois pour tous les traducteurs : taille de l'entrée **avant**
  traduction, profondeur de l'arbre (déclarée par le traducteur) et nombre de widgets **après** ;
- un jeton ``{{…}}`` dans un widget ``text`` (interpolé au rendu) est refusé en liaison ;
- la sortie est **toujours** revalidée par ``validate`` (validateur ``EphemeralUi`` du § 1, fourni
  par l'appelant, jamais dupliqué ici) : un traducteur ne décide jamais seul de ce qui est admis ;
- toute exception non typée (traducteur ou validateur) devient un refus ``internal`` : rien ne sort
  de ``translate`` sauf un document validé ou un refus.

Ce module n'importe aucun paquet de domaine (contrat ``lint-imports``) : les traducteurs sont purs.
"""

from __future__ import annotations

import copy
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

logger = logging.getLogger(__name__)

# ADR 0043 § 1 et § 7 (décisions du 2026-12-22).
MAX_SOURCE_CHARS = 32_000
MAX_DEPTH = 8
MAX_WIDGETS = 12

RefusalReason = Literal[
    # Motifs des traducteurs (spike C01 § 7).
    "unknown_node",
    "unsupported_prop",
    "binding",
    "action",
    "url",
    "inline_data",
    "limit",
    "syntax",
    "envelope",
    # Motifs de l'adaptateur.
    "unsupported_format",
    "invalid_document",
    "internal",
]


@dataclass(frozen=True)
class RefusedNode:
    path: str
    type: str
    reason: RefusalReason
    detail: str = ""


@dataclass(frozen=True)
class Refusal:
    nodes: tuple[RefusedNode, ...]


@dataclass(frozen=True)
class Translation:
    """Sortie d'un traducteur : le document et la profondeur de l'arbre source traduit."""

    document: dict[str, Any]
    depth: int


class TranslationRefused(Exception):
    """Refus typé levé par un traducteur ; ``nodes`` dans un ordre déterministe."""

    def __init__(self, nodes: Sequence[RefusedNode]) -> None:
        super().__init__(f"{len(nodes)} refused node(s)")
        self.nodes = tuple(nodes)


Translator = Callable[[str], Translation]
Validator = Callable[[dict[str, Any]], Sequence[str]]

# Traducteurs enregistrés par format ("openui", "jsonforms").
TRANSLATORS: dict[str, Translator] = {}

# Géométrie partagée par les traducteurs (grille de 12 colonnes).
GRID_COLUMNS = 12
TEXT_HEIGHT = 2


def grid_item(
    cid: str, widget: str, x: int, y: int, w: int, h: int, props: dict[str, Any]
) -> dict[str, Any]:
    return {"id": cid, "widget": widget, "x": x, "y": y, "w": w, "h": h, "props": props}


def _count_widgets(node: Any) -> int:
    """Compte tout objet portant une clé ``widget`` (y compris imbriqué, ex. onglets)."""
    if isinstance(node, dict):
        own = 1 if isinstance(node.get("widget"), str) else 0
        return own + sum(_count_widgets(v) for v in node.values())
    if isinstance(node, list):
        return sum(_count_widgets(v) for v in node)
    return 0


# Jetons interpolés au rendu par le widget ``text`` (shell builder/widgets/index.tsx,
# ``interpolate``) : dans un texte étranger, ce serait une liaison cachée.
_TEMPLATE_TOKEN = re.compile(r"\{\{\s*(?:var:)?[\w.]+\s*\}\}")


def _template_bindings(node: Any) -> list[RefusedNode]:
    if isinstance(node, list):
        return [r for v in node for r in _template_bindings(v)]
    if not isinstance(node, dict):
        return []
    found = [r for v in node.values() for r in _template_bindings(v)]
    props = node.get("props")
    text = props.get("text") if node.get("widget") == "text" and isinstance(props, dict) else None
    if isinstance(text, str) and _TEMPLATE_TOKEN.search(text):
        found.insert(0, RefusedNode(f"$/{node.get('id')}", "text", "binding", "template token"))
    return found


def _limit(path: str, type_: str, detail: str) -> Refusal:
    return Refusal((RefusedNode(path, type_, "limit", detail),))


def translate(
    format: str,
    source: str,
    *,
    validate: Validator,
    translators: Mapping[str, Translator] = TRANSLATORS,
) -> dict[str, Any] | Refusal:
    translator = translators.get(format)
    if translator is None:
        return Refusal((RefusedNode("$", format, "unsupported_format"),))
    if not isinstance(source, str):
        return Refusal((RefusedNode("$", format, "syntax", "source must be a string"),))
    if len(source) > MAX_SOURCE_CHARS:
        return _limit("$", format, f"source exceeds {MAX_SOURCE_CHARS} characters")

    internal = Refusal((RefusedNode("$", format, "internal"),))
    try:
        result = translator(source)
        if not (
            isinstance(result, Translation)
            and isinstance(result.document, dict)
            and isinstance(result.depth, int)
        ):
            return internal
        if result.depth > MAX_DEPTH:
            return _limit("$", format, f"depth exceeds {MAX_DEPTH}")
        # Copie : le document validé est exactement celui rendu, hors d'atteinte du traducteur.
        document = copy.deepcopy(result.document)
        if _count_widgets(document) > MAX_WIDGETS:
            return _limit("$", format, f"more than {MAX_WIDGETS} widgets")
        if bindings := _template_bindings(document):
            return Refusal(tuple(bindings))
        errors = list(validate(document))
    except TranslationRefused as exc:
        return Refusal(exc.nodes)
    except Exception:  # noqa: BLE001 - échec fermé : toute erreur non typée est un refus
        logger.exception("genui translator %r failed", format)
        return internal
    if errors:
        return Refusal(
            tuple(RefusedNode("$", "document", "invalid_document", str(e)) for e in errors)
        )
    return document
