# SPDX-License-Identifier: Apache-2.0
"""Document `EphemeralUi` (ADR 0043 § 1) : `AppConfig` restreint, rendu dans le chat du copilote.

Validateur structurel pur (aucune base) : même modèle `BuilderConfig` et mêmes contrôles de
document qu'une app, plus les bornes de l'ADR. La lisibilité des sources (`can()`) est vérifiée
par l'appelant (outil MCP `compose_ui`), qui a la session et l'utilisateur. Signature compatible
avec le `Validator` de `app.genui.adapter` (ADR 0043 § 7)."""

import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ValidationError

from app.configs.component_manifests import native_manifests
from app.configs.document_validation import document_warnings, widget_nodes
from app.configs.schemas import BuilderConfig
from app.extensions.manifest import ComponentManifest, WebComponentRuntime

MAX_UI_CHARS = 32_000  # moitié de MAX_CONFIG_CHARS du copilote
MAX_WIDGETS = 12
MAX_SOURCES = 4
MAX_VARIABLES = 8
# Profondeur JSON : bien au-delà d'un vrai document (onglets dans une modale ≈ 15), bien en
# deçà de la pile de sérialisation de pydantic (~255) qu'un document de 32 000 car. dépasse.
MAX_DEPTH = 64

# Natifs sans effet du manifeste v2, moins `map` (crée un item carte en édition, ADR 0043 § 1) et
# `swipe` (couches de collections et styles externes hors `dataSources`, donc hors contrôle de
# lecture). Extensions : liste blanche du tenant (`extensions` de `ephemeral_ui_errors`).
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


# (modèle de props, manifeste v2) d'une extension de la liste blanche du tenant (`widget_catalog`).
ExtensionEntry = tuple[type[BaseModel] | None, ComponentManifest | None]


def _extension_errors(config: BuilderConfig, node: dict, entry: ExtensionEntry) -> list[str]:
    name = node.get("id") or node["widget"]
    model, manifest = entry
    # Sans SRI vérifiable (ligne héritée), le module chargé n'est pas celui que l'admin a vu.
    if (
        model is None
        or manifest is None
        or not isinstance(manifest.runtime, WebComponentRuntime)
        or manifest.runtime.integrity is None
    ):
        return [f"widget '{name}': extension '{node['widget']}' has no valid manifest"]
    try:
        model.model_validate(node.get("props") or {})
    except ValidationError as exc:
        return [
            f"widget '{name}' props.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
            for e in exc.errors()
        ]
    # § 4 : une extension ne reçoit que les sources de son `permissions.collections`. Le pont de la
    # sandbox lui expose toutes les sources du document (setFilter) : toutes doivent y figurer.
    allowed = manifest.runtime.permissions.collections
    if allowed == "all":
        return []
    return [
        f"widget '{name}': data source '{ds.id}' is outside the extension's permissions"
        for ds in config.dataSources
        if ds.datasetId or ds.layer not in allowed
    ]


def _too_deep(value: dict | list) -> bool:
    """Itératif : une récursion échouerait précisément sur le document qu'on veut refuser."""
    stack = [(value, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_DEPTH:
            return True
        children = node.values() if isinstance(node, dict) else node
        stack += [(c, depth + 1) for c in children if isinstance(c, dict | list)]
    return False


def ephemeral_ui_errors(
    document: Any, *, extensions: Mapping[str, ExtensionEntry] | None = None
) -> list[str]:
    """Erreurs du document (liste vide = accepté). Profondeur et taille bornées avant analyse.
    `extensions` : extensions composables du tenant (activées et sur sa liste blanche), vide par
    défaut — l'appelant qui a la session les fournit (`compose_ui`)."""
    extensions = extensions or {}
    if not isinstance(document, dict):
        return ["document must be a JSON object"]
    if _too_deep(document):
        return [f"document exceeds depth {MAX_DEPTH}"]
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
    for n in nodes:
        if n["widget"] in COMPOSABLE_WIDGETS:
            continue
        if n["widget"] in extensions and n["widget"] not in native_manifests():
            errors += _extension_errors(config, n, extensions[n["widget"]])
        else:
            errors.append(f"widget '{n.get('id') or '?'}': type '{n['widget']}' is not composable")
    return errors + document_warnings(config)
