# SPDX-License-Identifier: Apache-2.0
"""Document `EphemeralUi` (ADR 0043 § 1) : `AppConfig` restreint, rendu dans le chat du copilote.

Validateur structurel pur (aucune base) : même modèle `BuilderConfig` et mêmes contrôles de
document qu'une app, plus les bornes de l'ADR. La lisibilité des sources (`can()`) est vérifiée
par l'appelant (outil MCP `compose_ui`), qui a la session et l'utilisateur. Signature compatible
avec le `Validator` de `app.genui.adapter` (ADR 0043 § 7)."""

import json
from typing import Any

from pydantic import ValidationError

from app.configs.component_manifests import native_manifests
from app.configs.document_validation import document_warnings, widget_nodes
from app.configs.schemas import BuilderConfig

MAX_UI_CHARS = 32_000  # moitié de MAX_CONFIG_CHARS du copilote
MAX_WIDGETS = 12
MAX_SOURCES = 4
MAX_VARIABLES = 8

# Natifs sans effet du manifeste v2, moins `map` (crée un item carte en édition, ADR 0043 § 1) et
# `swipe` (couches de collections et styles externes hors `dataSources`, donc hors contrôle de
# lecture). Extensions : liste blanche du tenant, vide tant qu'elle n'existe pas (tâche B12).
_EXCLUDED_NATIVES = frozenset({"map", "swipe"})
_SOURCE_TYPES = frozenset({"features", "statistics"})
# Charges des autres kinds : jamais dans un dashboard éphémère.
_FOREIGN_PAYLOADS = (
    "map",
    "dataset",
    "bookmark",
    "pipeline",
    "alert",
    "report",
    "tileset3d",
    "terrain3d",
    "printLayout",
)


COMPOSABLE_WIDGETS = (
    frozenset(t for t, m in native_manifests().items() if not m.capabilities.effects)
    - _EXCLUDED_NATIVES
)


def ephemeral_ui_errors(document: Any) -> list[str]:
    """Erreurs du document (liste vide = accepté). Taille bornée avant toute analyse."""
    if not isinstance(document, dict):
        return ["document must be a JSON object"]
    if len(json.dumps(document, ensure_ascii=False)) > MAX_UI_CHARS:
        return [f"document exceeds {MAX_UI_CHARS} characters"]
    try:
        config = BuilderConfig.model_validate(document)
    except ValidationError as exc:
        return [
            f"{'.'.join(str(p) for p in e['loc']) or 'document'}: {e['msg']}" for e in exc.errors()
        ]

    errors: list[str] = []
    if config.kind != "dashboard":
        errors.append("kind must be 'dashboard'")
    if config.itemId is not None:
        errors.append("itemId is not allowed")
    if config.pages:
        errors.append("a single page only: use `layout`, not `pages`")
    errors += [f"'{f}' is not allowed" for f in _FOREIGN_PAYLOADS if getattr(config, f) is not None]
    if len(config.variables) > MAX_VARIABLES:
        errors.append(f"at most {MAX_VARIABLES} variables")
    if len(config.dataSources) > MAX_SOURCES:
        errors.append(f"at most {MAX_SOURCES} data sources")
    for ds in config.dataSources:
        if ds.type not in _SOURCE_TYPES:
            errors.append(f"data source '{ds.id}': type must be one of {sorted(_SOURCE_TYPES)}")
        if ds.service != "core":
            errors.append(f"data source '{ds.id}': service must be 'core'")
        if not ds.layer and not ds.datasetId:
            errors.append(f"data source '{ds.id}': needs a collection (layer) or a datasetId")

    nodes = widget_nodes(config.layout.model_dump() if config.layout else [])
    if len(nodes) > MAX_WIDGETS:
        errors.append(f"at most {MAX_WIDGETS} widgets")
    errors += [
        f"widget '{n.get('id') or '?'}': type '{n['widget']}' is not composable"
        for n in nodes
        if n["widget"] not in COMPOSABLE_WIDGETS
    ]
    return errors + document_warnings(config)
