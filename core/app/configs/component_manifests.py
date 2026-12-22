# SPDX-License-Identifier: Apache-2.0
"""Manifestes de composant v2 (ADR 0042) : adaptateur des extensions v1 (spec C0 § 4).

Vit dans `app.configs` (au-dessus d'`app.extensions` dans les couches lint-imports).
"""

from app.configs.widget_props import extension_props_model
from app.extensions.manifest import ComponentManifest
from app.extensions.models import Extension
from app.extensions.schemas import effective_isolation, is_valid_integrity

# v1 ne porte pas de version de composant : « 0.0.0 » = non versionné (limite de v1).
_V1_COMPONENT_VERSION = "0.0.0"


def manifest_v1_to_v2(ext: Extension) -> ComponentManifest:
    """Fonction pure, sans écriture en base. Lève `ValidationError` sur un écart hérité autre
    qu'integrity/isolation (normalisés ici) ; la tolérance relève de `widget_catalog()`."""
    props = ext.props or []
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
                "selection": {"emits": False, "consumes": False},
                "events": [{"name": n, "payload": None} for n in ext.events or []],
                "actions": [{"name": n, "payload": None} for n in ext.actions or []],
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
                "domContract": ext.sdk_version,
            },
        }
    )
