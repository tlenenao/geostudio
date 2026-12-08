# SPDX-License-Identifier: Apache-2.0
"""GEO-04 : chaque document écrit par la 0.2 se migre, se valide STRICTEMENT à l'écriture et
round-trippe. Le corpus est figé (tests/fixtures/documents_v0_2/_dump.py) : ne jamais le régénérer
avec le code courant."""

import json
import pathlib

import pytest

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION, upgrade_document
from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig

CORPUS_DIR = pathlib.Path(__file__).parent / "fixtures" / "documents_v0_2"
DOCS = sorted(CORPUS_DIR.glob("*.json"))
KINDS_02 = {
    "app",
    "dashboard",
    "map",
    "site",
    "dataset",
    "bookmark",
    "pipeline",
    "alert",
    "report",
    "tileset3d",
    "terrain3d",
}


def _load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_corpus_covers_every_kind_of_02():
    assert {_load(p)["kind"] for p in DOCS} == KINDS_02


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_02_document_upgrades_and_validates_strictly(path):
    raw = _load(path)
    assert "schemaVersion" not in raw  # le corpus est bien de la 0.2
    cfg = BuilderConfig.model_validate(raw)  # strict : ce que ferait un PUT ou un outil MCP
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION
    assert document_warnings(cfg) == []


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_02_document_round_trips_and_upgrade_is_idempotent(path):
    upgraded = upgrade_document(_load(path))
    assert "version" not in upgraded and upgraded["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert upgrade_document(upgraded) == upgraded
    dumped = BuilderConfig.model_validate(upgraded).model_dump(mode="json", by_alias=True)
    assert BuilderConfig.model_validate(dumped).model_dump(mode="json", by_alias=True) == dumped


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.stem)
def test_1_to_2_only_swaps_version_for_schema_version(path):
    """Suivi revue t5 : une étape qui altérerait silencieusement des données serait rouge."""
    raw = _load(path)
    expected = {k: v for k, v in raw.items() if k != "version"} | {
        "schemaVersion": CURRENT_SCHEMA_VERSION
    }
    assert upgrade_document(raw) == _strip_known_dead(expected)


# Clés mortes retirées par l'étape 1→2 (gel des props, SHELL-10) : (widget, prop) que le corpus
# porte et qu'aucun widget natif ne lit. `modal.open` : le modal s'ouvre par l'action de bus `open`.
KNOWN_DEAD = {("modal", "open")}


def _strip_known_dead(node):
    if isinstance(node, dict):
        out = {k: _strip_known_dead(v) for k, v in node.items()}
        props = out.get("props")
        if isinstance(out.get("widget"), str) and isinstance(props, dict):
            out["props"] = {k: v for k, v in props.items() if (out["widget"], k) not in KNOWN_DEAD}
        return out
    if isinstance(node, list):
        return [_strip_known_dead(v) for v in node]
    return node


def test_sparse_documents_migrate_to_frozen_expectation():
    """Contenu migré comparé à un attendu écrit à la main (indépendant du corpus)."""
    assert upgrade_document(_load(CORPUS_DIR / "sparse-app.json")) == {
        "kind": "app",
        "layout": {"type": "grid"},
        "schemaVersion": 2,
    }
    assert upgrade_document(_load(CORPUS_DIR / "sparse-map.json")) == {
        "kind": "map",
        "map": {"basemap": {"style": "s"}, "view": {"center": [0, 0], "zoom": 1}},
        "schemaVersion": 2,
    }
    cfg = BuilderConfig.model_validate(_load(CORPUS_DIR / "sparse-pipeline.json"))
    assert cfg.pipeline is not None and [n.id for n in cfg.pipeline.nodes] == ["r", "w"]
