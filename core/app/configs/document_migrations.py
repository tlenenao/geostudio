# SPDX-License-Identifier: Apache-2.0
"""Migrateurs montants des documents déclaratifs (GEO-04, ADR 0030).

`schemaVersion` absent = 1 (forme écrite par la 0.2). Règles d'une étape `STEPS[n]` (n → n+1) :
pure (aucune I/O), idempotente sur un document déjà au format n+1 (un client peut omettre le
tampon), testée sur le corpus `tests/fixtures/documents_v0_2/`. `upgrade_document` copie le
document avant la première étape : les étapes peuvent muter leur argument.

Hors périmètre du migrateur : le widget carte inline de la 0.2 (props `center`/`zoom`…) devient un
item `map` référencé (D13) par la migration de DONNÉES 0251, qui crée des items (I/O, tenant,
propriétaire) : une étape pure n'en est pas capable. Le corpus inline est volontairement accepté
tel quel par le contrat courant (le document reste valide avant ou sans passage de 0251).
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

LEGACY_SCHEMA_VERSION = 1
CURRENT_SCHEMA_VERSION = 2


class SchemaVersionError(ValueError):
    pass


class UnsupportedSchemaVersion(SchemaVersionError):
    """Document plus récent que ce serveur : 422 à l'écriture, 409 à la relecture (ADR 0030)."""

    def __init__(self, version: int) -> None:
        super().__init__(
            f"schemaVersion {version} is newer than the supported {CURRENT_SCHEMA_VERSION}"
        )
        self.version = version


# Props déclarées par widget natif au gel des props (v0.6). FIGÉ : ne jamais régénérer ; une prop
# retirée plus tard d'un modèle se migre par une étape 2→3.
_V2_WIDGET_KEYS: dict[str, frozenset[str]] = {
    widget: frozenset(keys)
    for widget, keys in json.loads(
        (Path(__file__).parent / "document_migrations_v2_widget_keys.json").read_text(
            encoding="utf-8"
        )
    ).items()
}


# Sous-formes à extra=forbid (widget_props.py) au gel v0.6 : mêmes clés, FIGÉES (un modèle qui
# évolue plus tard se migre par une étape 2→3, pas en relisant le modèle courant).
_FORM_FIELD_KEYS = frozenset(
    "name type label order hidden required maxLength values min max pattern hint labels hints "
    "visibleWhen options multiple kind".split()
)
_V2_SUBFORM_KEYS: dict[tuple[str, str], frozenset[str]] = {
    ("form", "fields"): _FORM_FIELD_KEYS,
    ("table", "columns"): frozenset({"label", "expr"}),  # CalculatedColumn (les str restent)
    ("tabs", "tabs"): frozenset({"id", "label", "items"}),
}
_OPTION_KEYS = frozenset({"value", "label"})


def _widget_dicts(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Nœuds widget des layouts réels (layout, pages[].layout, puis props.items des
    tiroirs/modales et props.tabs[].items) : jamais un dict libre (paramètre de pipeline, prop
    d'extension) qui aurait la forme `{widget, props}`. Ce module n'importe rien de app.configs."""
    found: list[dict[str, Any]] = []

    def walk(items: object) -> None:
        for node in items if isinstance(items, list) else []:
            if not (isinstance(node, dict) and isinstance(node.get("widget"), str)):
                continue
            found.append(node)
            props = node.get("props")
            if isinstance(props, dict):
                walk(props.get("items"))
                for tab in props["tabs"] if isinstance(props.get("tabs"), list) else []:
                    walk(tab.get("items") if isinstance(tab, dict) else None)

    layouts = [doc.get("layout")] + [
        p.get("layout") for p in doc.get("pages") or [] if isinstance(p, dict)
    ]
    for lay in layouts:
        if isinstance(lay, dict):
            walk(lay.get("items"))
    return found


def _v1_to_v2(doc: dict[str, Any]) -> dict[str, Any]:
    # La clé `version` de la 0.2 valait toujours 1 et n'était jamais lue : elle prêtait à
    # confusion avec la révision stockée (`ConfigRead.version`, If-Match).
    # Remplacée par schemaVersion.
    doc.pop("version", None)
    # SHELL-10 : gel des props. Une clé qu'aucun widget natif ne lit est retirée (les widgets
    # d'extension, absents de l'instantané, sont laissés tels quels).
    for node in _widget_dicts(doc):
        keys = _V2_WIDGET_KEYS.get(node["widget"])
        props = node.get("props")
        if keys is not None and isinstance(props, dict):
            node["props"] = props = {k: v for k, v in props.items() if k in keys}
            for (widget, prop), sub_keys in _V2_SUBFORM_KEYS.items():
                found = props.get(prop) if node["widget"] == widget else None
                entries: list[Any] = found if isinstance(found, list) else []
                for i, entry in enumerate(entries):
                    if isinstance(entry, dict):
                        entries[i] = entry = {k: v for k, v in entry.items() if k in sub_keys}
                        options = entry.get("options")
                        if prop == "fields" and isinstance(options, list):
                            entry["options"] = [
                                {k: v for k, v in o.items() if k in _OPTION_KEYS}
                                if isinstance(o, dict)
                                else o
                                for o in options
                            ]
    return doc


STEPS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {1: _v1_to_v2}


def upgrade_document(data: dict[str, Any]) -> dict[str, Any]:
    version = data.get("schemaVersion", LEGACY_SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int) or version < LEGACY_SCHEMA_VERSION:
        raise SchemaVersionError(f"schemaVersion must be an integer >= {LEGACY_SCHEMA_VERSION}")
    if version > CURRENT_SCHEMA_VERSION:
        raise UnsupportedSchemaVersion(version)
    if version == CURRENT_SCHEMA_VERSION and "schemaVersion" in data:
        return data
    doc = copy.deepcopy(data)
    while version < CURRENT_SCHEMA_VERSION:
        doc = STEPS[version](doc)
        version += 1
    doc["schemaVersion"] = CURRENT_SCHEMA_VERSION
    return doc
