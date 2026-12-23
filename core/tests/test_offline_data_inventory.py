# SPDX-License-Identifier: Apache-2.0
"""ADR 0038 option 1 (#278) : inventaire et classification des données de collecte hors ligne.

Garde le runbook contre la dérive du code : tout stockage local créé par `shell/src/offline/`
(stores IndexedDB, clés localStorage, caches du service worker) doit figurer dans l'inventaire,
et SECURITY.md doit renvoyer à la classification.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
OFFLINE = REPO / "shell/src/offline"
RUNBOOK = REPO / "docs/runbooks/2026-10-18-collecte-hors-ligne.md"
SW_TEMPLATE = REPO / "shell/sw/sw.template.js"


def _offline_sources() -> list[pathlib.Path]:
    return sorted(
        p for p in OFFLINE.glob("*.ts*") if ".test." not in p.name and p.suffix in {".ts", ".tsx"}
    )


def _inventory_section() -> str:
    text = RUNBOOK.read_text(encoding="utf-8")
    start = text.index("## Ce qui vit sur l'appareil")
    return text[start : text.index("\n## ", start + 1)]


def _local_storage_keys() -> set[str]:
    keys: set[str] = set()
    for path in _offline_sources():
        src = path.read_text(encoding="utf-8")
        consts = dict(re.findall(r"const (\w+) = \"([^\"]+)\"", src))
        for arg in re.findall(r"localStorage\.(?:get|set|remove)Item\(\s*([^,)]+)", src):
            arg = arg.strip()
            keys.add(arg.strip("\"'") if arg[0] in "\"'" else consts[arg])
    return keys


def test_every_indexeddb_store_is_inventoried_and_classified():
    db = (OFFLINE / "db.ts").read_text(encoding="utf-8")
    name = re.search(r'DB_NAME = "([^"]+)"', db)
    stores = re.search(r"STORES = \[([^\]]+)\]", db)
    assert name and stores
    section = _inventory_section()
    assert f"`{name.group(1)}`" in section
    for store in re.findall(r'"(\w+)"', stores.group(1)):
        row = next((line for line in section.splitlines() if f"`{store}`" in line), None)
        assert row, f"store IndexedDB `{store}` absent de l'inventaire du runbook"
        assert re.search(r"\bC[0-3]\b", row), f"store `{store}` sans classe de données"


def test_every_local_storage_key_is_inventoried_and_classified():
    keys = _local_storage_keys()
    assert keys, "aucune clé localStorage trouvée : l'extraction est cassée"
    section = _inventory_section()
    for key in keys:
        row = next((line for line in section.splitlines() if f"`{key}`" in line), None)
        assert row, f"clé localStorage `{key}` absente de l'inventaire du runbook"
        assert re.search(r"\bC[0-3]\b", row), f"clé `{key}` sans classe de données"


def test_service_worker_caches_are_inventoried():
    prefixes = re.findall(r'_CACHE = "([^"]+)" \+ BUILD_ID', SW_TEMPLATE.read_text("utf-8"))
    assert prefixes
    section = _inventory_section()
    for prefix in prefixes:
        assert f"`{prefix}<build>`" in section, f"cache `{prefix}` absent de l'inventaire"


def test_classification_defines_which_classes_may_go_offline():
    text = RUNBOOK.read_text(encoding="utf-8")
    assert "## Classes de données et hors ligne" in text
    for cls in ("C0", "C1", "C2", "C3"):
        assert re.search(rf"^\| {cls} ", text, re.M), f"classe {cls} non définie"


def test_security_policy_points_to_the_classification():
    security = (REPO / "SECURITY.md").read_text(encoding="utf-8")
    line = next(li for li in security.splitlines() if "Offline field collection" in li)
    para = security[security.index(line) : security.index("\n- **", security.index(line))]
    assert "2026-10-18-collecte-hors-ligne.md" in para
    assert "C3" in para
