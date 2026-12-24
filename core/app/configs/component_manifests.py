# SPDX-License-Identifier: Apache-2.0
"""Manifestes de composant v2 (ADR 0042) : 30 natifs générés (spec C0 § 3) et adaptateur des
extensions v1 (§ 4).

Vit dans `app.configs` (au-dessus d'`app.extensions` dans les couches lint-imports).
"""

import json
import tomllib
from functools import cache
from pathlib import Path
from typing import Any

from app.configs.widget_props import WIDGET_PROPS, extension_props_model
from app.extensions.manifest import ComponentManifest
from app.extensions.models import Extension
from app.extensions.schemas import effective_isolation, is_valid_integrity

# Ses clés sont la liste des types natifs (BUILTIN_WIDGET_TYPES) ; tenu en parité avec le registre
# React par shell/src/builder/widgets/{builtinWidgetTypes,nativeManifestParity}.test.ts.
CAPABILITIES_PATH = Path(__file__).parent / "builtin_widget_capabilities.json"

# v1 ne porte pas de version de composant : « 0.0.0 » = non versionné (limite de v1).
_V1_COMPONENT_VERSION = "0.0.0"


def load_capabilities() -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = json.loads(CAPABILITIES_PATH.read_text(encoding="utf-8"))
    return data


def _core_version() -> str:
    # Jumelle de app.main._core_version (app.main est au-dessus des couches, non importable).
    path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    version: str = tomllib.loads(path.read_text(encoding="utf-8"))["project"]["version"]
    return version


def _admits_expr(prop: dict[str, Any]) -> bool:
    return any(
        str(alt.get("$ref", "")).endswith("/ExprBinding") for alt in prop.get("anyOf", [prop])
    )


def _native_props(widget: str) -> dict[str, Any]:
    schema = WIDGET_PROPS[widget].model_json_schema(by_alias=True)
    # Spec C0 § 1.4 : x-bindable dérivé, jamais écrit (refus d'une liaison $expr, ex. D13).
    for prop in schema.get("properties", {}).values():
        if not _admits_expr(prop):
            prop["x-bindable"] = False
    return {**schema, "additionalProperties": False}


@cache
def native_manifests() -> dict[str, ComponentManifest]:
    version = _core_version()
    return {
        t: ComponentManifest.model_validate(
            {
                "manifestVersion": 2,
                "id": t,
                "version": version,
                "props": _native_props(t),
                "runtime": {"kind": "builtin"},
                **caps,
            }
        )
        for t, caps in load_capabilities().items()
    }


def manifest_v1_to_v2(ext: Extension) -> ComponentManifest:
    """Fonction pure, sans écriture en base. Lève `ValidationError` sur un écart hérité autre
    qu'integrity/isolation (normalisés ici) ; la tolérance relève de `widget_catalog()`."""
    props = ext.props or []
    # P08 : capacités v2 servies au seul contrat 2 ; une ligne v1 garde le contrat gelé.
    v2 = ext.sdk_version == 2
    caps = (ext.capabilities or {}) if v2 else {}
    selection = caps.get("selection") or {"emits": False, "consumes": False}
    event_payloads = caps.get("eventPayloads") or {}
    action_payloads = caps.get("actionPayloads") or {}
    return ComponentManifest.model_validate(
        {
            "manifestVersion": 2,
            "id": ext.id,
            "version": _V1_COMPONENT_VERSION,
            "label": {"fr": ext.label, "en": ext.label},
            # Même modèle que la validation des configs (extra=forbid → additionalProperties false).
            "props": extension_props_model(ext.id, props).model_json_schema(by_alias=True),
            "defaultSize": ext.default_size,
            "capabilities": {
                "data": {
                    "sources": "one" if any(p["type"] == "dataSource" for p in props) else "none",
                    "kinds": ["features"],
                },
                "selection": selection,
                "events": [{"name": n, "payload": event_payloads.get(n)} for n in ext.events or []],
                "actions": [
                    {"name": n, "payload": action_payloads.get(n)} for n in ext.actions or []
                ],
                "variables": {"writes": False},
                "effects": [],
            },
            "rendering": {"minSize": {"w": 1, "h": 1}, "printable": False, "offline": False},
            "a11y": {"role": "region", "labelProp": None, "keyboard": False},
            "runtime": {
                "kind": "webComponent",
                "tag": ext.tag,
                "moduleUrl": ext.module_url,
                # Frontière de sécurité, jumelle de `_extension_json()` (extensions/routes.py).
                "integrity": ext.integrity if is_valid_integrity(ext.integrity) else None,
                "isolation": effective_isolation(ext),
                "connectHosts": ext.connect_hosts or [],
                "imgHosts": ext.img_hosts or [],
                "permissions": ext.permissions,
                "domContract": 2 if v2 else 1,
            },
        }
    )
