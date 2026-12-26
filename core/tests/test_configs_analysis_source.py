# SPDX-License-Identifier: Apache-2.0
"""Source de données `analysis` (analyse spatiale liée à la carte) : forme du document et
surfaces qui résolvent les collections lues par une app (export, lien de partage, extensions,
lignage, interface composée par un agent)."""

import pytest
from pydantic import ValidationError

from app.appexport.guard import check_export_guard
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.ephemeral_ui import ephemeral_ui_errors
from app.configs.extension_permissions import (
    ExtensionPermissionError,
    validate_extension_permissions,
)
from app.configs.guest_access import resolve_guest_scope
from app.configs.schemas import BuilderConfig
from app.extensions import repository as ext_repo
from app.lineage.service import DANGLING_KEYS, iter_refs
from app.sharing.share_links import ShareLinkTokenClaims
from tests.test_appexport_guard import _public_collection
from tests.test_configs_guest_access import _create_app_item

ORACLE_FEATURES = (
    "automatisation-construire-un-pipeline-etl-no-code-graphe-reader-transform-writer",
)


def _input(**extra) -> dict:
    return {"id": "src", "type": "features", "service": "core", "layer": "communes", **extra}


def _analysis(analysis: dict | None = None, **extra) -> dict:
    return {
        "id": "an",
        "type": "analysis",
        "service": "core",
        "layer": "",
        "analysis": {
            "inputSourceId": "src",
            "tool": "nearest",
            "params": {"count": 1},
            "otherCollectionId": "ecoles",
            **(analysis or {}),
        },
        **extra,
    }


def _config(*sources, items=()) -> BuilderConfig:
    return BuilderConfig.model_validate(
        {
            "kind": "app",
            "dataSources": list(sources),
            "layout": {"type": "grid", "items": list(items)},
        }
    )


def test_a_valid_analysis_source_round_trips():
    config = _config(_analysis(), _input())  # l'ordre des sources n'a pas d'importance
    again = BuilderConfig.model_validate(config.model_dump(mode="json"))
    assert again.dataSources[0].analysis.model_dump() == _analysis()["analysis"]
    assert again.dataSources[1].analysis is None
    _config(_analysis({"otherCollectionId": None}), _input(layer="", datasetId="d1"))


@pytest.mark.parametrize(
    ("sources", "message"),
    [
        ([_input(), {**_analysis(), "analysis": None}], "requires"),
        ([_input(analysis=_analysis()["analysis"])], "only allowed"),
        ([_analysis()], "not found"),
        ([_analysis(), _input(type="static")], "core collection"),
        ([_analysis(), _input(type="statistics")], "core collection"),
        ([_analysis(), _input(service="arcgis")], "core collection"),
        ([_analysis({"inputSourceId": "an"}), _input()], "core collection"),
        ([_analysis(layer="secret"), _input()], "layer"),
        ([_analysis(datasetId="d1"), _input()], "layer"),
        ([_analysis({"tool": ""}), _input()], "at least 1"),
        ([_analysis({"inconnu": 1}), _input()], "unknown keys"),
    ],
)
def test_an_inconsistent_analysis_source_is_refused(sources, message):
    with pytest.raises(ValidationError, match=message):
        _config(*sources)


@pytest.mark.parametrize("mode", ["static", "connected", "standalone"])
def test_export_is_refused_in_every_mode_and_names_the_source(core_db, session_factory, mode):
    with session_factory() as s:
        tenant_id, col = _public_collection(s)
        config = _config(_input(layer=col.id), _analysis())
        result = check_export_guard(s, tenant_id=tenant_id, config=config, mode=mode)
    assert not result.allowed
    [reason] = result.reasons
    assert "'an'" in reason and "analyse" in reason


def test_a_share_link_never_opens_the_second_dataset(session_factory):
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    with session_factory() as s:
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="o",
            username="owner",
            email=None,
            first_name="",
            last_name="",
        )
        app_id = _create_app_item(
            s, tenant_id=tenant.id, owner_id=owner.id, data_sources=[_input(), _analysis()]
        )
        claims = ShareLinkTokenClaims(share_link_id="l", tenant_id=tenant.id, item_id=app_id)
        guest = resolve_guest_scope(s, claims, created_by=owner.id)
        assert guest is not None and guest.allowed_collection_ids == {"communes"}


def test_an_extension_needs_both_collections_of_an_analysis(session_factory):
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    widget = {"widget": "x.w", "x": 0, "y": 0, "w": 1, "h": 1, "props": {"dataSourceId": "an"}}
    with session_factory() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="o",
            username="owner",
            email=None,
            first_name="",
            last_name="",
        )
        ext = ext_repo.create_extension(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            id="x.w",
            tag="x-w",
            label="W",
            module_url="https://x/w.js",
            props=[],
            events=None,
            actions=None,
            default_size={"w": 1, "h": 1},
            permissions={"collections": ["communes"]},
        )
        s.flush()
        both = _config(_input(), _analysis(), items=[widget])
        with pytest.raises(ExtensionPermissionError, match="ecoles"):
            validate_extension_permissions(s, both, tenant_id=tenant.id)
        single = _config(_input(), _analysis({"otherCollectionId": None}), items=[widget])
        validate_extension_permissions(s, single, tenant_id=tenant.id)
        ext.permissions = {"collections": ["ecoles"]}
        s.flush()
        with pytest.raises(ExtensionPermissionError, match="communes"):
            validate_extension_permissions(s, both, tenant_id=tenant.id)
        ext.permissions = {"collections": ["communes", "ecoles"]}
        s.flush()
        validate_extension_permissions(s, both, tenant_id=tenant.id)


def test_the_second_dataset_is_a_lineage_reference():
    refs = set(iter_refs(_config(_input(), _analysis()).model_dump(mode="json")))
    assert ("otherCollectionId", "ecoles") in refs and "otherCollectionId" in DANGLING_KEYS


def test_an_agent_composed_ui_cannot_carry_an_analysis():
    document = {
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "kind": "dashboard",
        "dataSources": [_input(), _analysis()],
        "layout": {"type": "grid", "items": []},
    }
    errors = ephemeral_ui_errors(document)
    assert any("'an'" in e and "type must be" in e for e in errors), errors
