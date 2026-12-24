# SPDX-License-Identifier: Apache-2.0
"""X05 : chaque extension d'exemple (dont le gabarit) est conforme au manifeste v2 (ADR 0042).

Un manifeste v1 accepté par `POST /v1/extensions` doit s'adapter en `ComponentManifest` v2, et son
module doit tenir ce qu'il déclare (tag, événements, actions, condensat SRI).
"""

import base64
import hashlib
import json
import re
from pathlib import Path

import pytest

from app.configs.component_manifests import manifest_v1_to_v2
from app.extensions.models import Extension
from app.extensions.schemas import ExtensionCreate

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = sorted(p.parent for p in (ROOT / "examples").glob("*/manifest.json"))


def test_template_is_covered():
    assert ROOT / "examples/extension-template" in EXAMPLES


@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda p: p.name)
def test_example_conforms_to_manifest_v2(folder: Path):
    body = ExtensionCreate.model_validate(json.loads((folder / "manifest.json").read_text()))
    # Mêmes champs que `register_extension` (extensions/routes.py), sans base.
    row = Extension(
        id=body.id,
        tag=body.tag,
        label=body.label,
        module_url=body.moduleUrl,
        props=[p.model_dump() for p in body.props],
        events=body.events,
        actions=body.actions,
        default_size=body.defaultSize.model_dump(),
        permissions=body.permissions.model_dump(),
        sdk_version=body.sdkVersion,
        integrity=body.integrity,
        connect_hosts=body.connectHosts,
        img_hosts=body.imgHosts,
        isolation=body.isolation,
    )
    v2 = manifest_v1_to_v2(row)
    assert v2.manifestVersion == 2
    assert v2.runtime.kind == "webComponent"
    assert v2.runtime.integrity == body.integrity
    assert set(v2.props["properties"]) == {p.name for p in body.props}

    source = (folder / "widget.js").read_bytes()
    algo, digest = body.integrity.split("-", 1)
    assert base64.b64decode(digest) == hashlib.new(algo, source).digest(), (
        "integrity périmé : recalculer le SRI de widget.js"
    )
    js = source.decode()
    assert "customElements.define(" in js and f'"{body.tag}"' in js
    for event in body.events or []:
        assert re.search(rf'new CustomEvent\(\s*"{re.escape(event)}"', js), f"événement {event}"
    for action in body.actions or []:
        assert re.search(rf"^\s+{re.escape(action)}\([^)]*\)\s*\{{", js, re.M), f"action {action}"
