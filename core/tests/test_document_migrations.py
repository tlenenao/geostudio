# SPDX-License-Identifier: Apache-2.0
"""GEO-04 : les documents déclaratifs portent schemaVersion, migrés à toute lecture/écriture."""

import copy

import pytest
from pydantic import ValidationError

from app.configs.document_migrations import (
    CURRENT_SCHEMA_VERSION,
    LEGACY_SCHEMA_VERSION,
    STEPS,
    SchemaVersionError,
    upgrade_document,
)
from app.configs.schemas import BuilderConfig

MAP = {
    "basemap": {"style": "https://example.org/style.json"},
    "view": {"center": [2.0, 46.0], "zoom": 5},
}


def test_every_step_up_to_current_is_registered():
    assert sorted(STEPS) == list(range(LEGACY_SCHEMA_VERSION, CURRENT_SCHEMA_VERSION))


def test_legacy_document_is_upgraded_and_stamped():
    cfg = BuilderConfig.model_validate({"version": 1, "kind": "map", "map": MAP})
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION
    dumped = cfg.model_dump(by_alias=True)
    assert dumped["schemaVersion"] == CURRENT_SCHEMA_VERSION
    assert "version" not in dumped


def test_document_without_any_version_is_legacy():
    assert upgrade_document({"kind": "map", "map": MAP})["schemaVersion"] == CURRENT_SCHEMA_VERSION


def test_unknown_key_is_still_rejected_after_upgrade():
    with pytest.raises(ValidationError, match="unknown keys: nope"):
        BuilderConfig.model_validate({"kind": "map", "map": MAP, "nope": 1})


def test_lenient_read_upgrades_too():
    cfg = BuilderConfig.model_validate(
        {"version": 1, "kind": "map", "map": MAP, "retired": True}, context={"lenient": True}
    )
    assert cfg.schemaVersion == CURRENT_SCHEMA_VERSION


def test_keyword_construction_upgrades_too():
    # Constructeurs Python (MCP, jobs, importeur) : même validateur `before`.
    assert BuilderConfig(kind="map", map=MAP).schemaVersion == CURRENT_SCHEMA_VERSION


@pytest.mark.parametrize("bad", [CURRENT_SCHEMA_VERSION + 1, 0, "2", True])
def test_unsupported_schema_version_is_refused(bad):
    with pytest.raises(SchemaVersionError):
        upgrade_document({"schemaVersion": bad, "kind": "map", "map": MAP})
    with pytest.raises(ValidationError):
        BuilderConfig.model_validate({"schemaVersion": bad, "kind": "map", "map": MAP})


def test_newer_document_is_refused_even_on_lenient_read():
    # Un document plus récent que le cœur n'est jamais réinterprété en silence (ADR 0030).
    with pytest.raises(ValidationError, match="newer than the supported"):
        BuilderConfig.model_validate(
            {"schemaVersion": CURRENT_SCHEMA_VERSION + 1, "kind": "map", "map": MAP},
            context={"lenient": True},
        )


def test_upgrade_never_mutates_the_stored_dict():
    stored = {"version": 1, "kind": "map", "map": copy.deepcopy(MAP)}
    snapshot = copy.deepcopy(stored)
    upgrade_document(stored)
    assert stored == snapshot


def test_upgrade_is_idempotent():
    once = upgrade_document({"version": 1, "kind": "map", "map": MAP})
    assert upgrade_document(once) == once
    # Un document courant sans tampon (client fautif) n'est pas abîmé par les étapes.
    unstamped = {k: v for k, v in once.items() if k != "schemaVersion"}
    assert upgrade_document(unstamped) == once


def test_current_document_is_returned_unchanged():
    current = {"schemaVersion": CURRENT_SCHEMA_VERSION, "kind": "map", "map": MAP}
    assert upgrade_document(current) is current
