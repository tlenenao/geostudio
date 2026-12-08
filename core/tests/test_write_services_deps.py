# SPDX-License-Identifier: Apache-2.0
"""DEPS tâche 4 : les écritures réutilisées par les correctifs gardent les gardes de leurs routes
et acceptent un complément d'audit (`fixedFrom`)."""

import uuid

import pytest
from sqlalchemy import select

from app.audit.models import AuditLog
from app.collections.models import Collection
from app.collections.sharing import set_collection_sharing_service
from app.configs.models import Config, ConfigRevision
from app.configs.routes import save_config_by_item
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.errors import ApiError
from app.items.models import Item
from app.items.schemas import ItemUpdatePatch
from app.items.service import update_item_service
from app.roles.repository import ensure_built_in_roles
from app.sharing import repository as sharing_repo
from app.sharing.schemas import GroupShare, Sharing
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role

MAP = {
    "kind": "map",
    "map": {"basemap": {"style": "streets"}, "view": {"center": [2.0, 46.0], "zoom": 5}},
}


@pytest.fixture()
def w(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session, "tenant": tenant.id}
        for key, slug in (("alice", "creator"), ("bob", "reader")):
            u = get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=key,
                username=key,
                email=None,
                first_name="",
                last_name="",
            )
            set_user_role(
                s, tenant_id=tenant.id, user_id=u.id, role_id=roles[slug].id, role_slug=slug
            )
            ids[key] = u.id
        ids["group"] = sharing_repo.create_group(
            s, tenant_id=tenant.id, name="terrain", created_by=ids["alice"]
        ).id
        s.add(
            Collection(
                id="parcelles",
                tenant_id=tenant.id,
                owner_id=ids["alice"],
                table_name="parcelles",
                title="Parcelles",
                pk_column="id",
            )
        )
        ids["map"] = uuid.uuid4().hex
        s.add(
            Item(
                id=ids["map"],
                tenant_id=tenant.id,
                owner_id=ids["alice"],
                resource_type="map",
                title="Carte",
            )
        )
        s.flush()
        cfg = uuid.uuid4().hex
        s.add(
            Config(id=cfg, tenant_id=tenant.id, kind="map", item_id=ids["map"], current_version=1)
        )
        s.add(ConfigRevision(tenant_id=tenant.id, config_id=cfg, version=1, data=MAP))
        s.commit()
    yield ids
    engine.dispose()


def _last_audit(s, action):
    return s.scalars(
        select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc())
    ).first()


def test_collection_sharing_service_adds_group_and_audits_extra_payload(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        col = s.get(Collection, "parcelles")
        set_collection_sharing_service(
            s,
            user=alice,
            col=col,
            sharing=Sharing(public=False, groups=[GroupShare(groupId=w["group"], role="viewer")]),
            extra_payload={"fixedFrom": "app-1"},
        )
        s.commit()
        audit = _last_audit(s, "collection.share")
        assert audit.payload["fixedFrom"] == "app-1"
        assert [g["groupId"] for g in audit.payload["groups"]] == [w["group"]]


def test_collection_sharing_service_refuses_without_share_or_publish(w):
    with w["Session"]() as s:
        bob = s.get(User, w["bob"])
        col = s.get(Collection, "parcelles")
        with pytest.raises(ApiError) as exc:
            set_collection_sharing_service(
                s, user=bob, col=col, sharing=Sharing(public=False, groups=[])
            )
        assert exc.value.status_code == 403
        col.owner_id = w["bob"]  # propriétaire mais sans items.publish
        with pytest.raises(ApiError) as exc:
            set_collection_sharing_service(
                s, user=bob, col=col, sharing=Sharing(public=True, groups=[])
            )
        assert exc.value.status_code == 403


def test_update_item_service_merges_extra_payload(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        update_item_service(
            s,
            item_id=w["map"],
            user=alice,
            patch=ItemUpdatePatch(isPublished=True),
            extra_payload={"fixedFrom": "app-1"},
        )
        s.commit()
        assert _last_audit(s, "item.publish").payload == {"fixedFrom": "app-1"}


def test_save_config_by_item_keeps_if_match_and_audits(w):
    with w["Session"]() as s:
        alice = s.get(User, w["alice"])
        cfg = BuilderConfig.model_validate(MAP)
        saved = save_config_by_item(
            s,
            user=alice,
            item_id=w["map"],
            config=cfg,
            if_match='"1"',
            extra_payload={"fixedFrom": "app-1"},
        )
        assert saved.version == 2
        with pytest.raises(ApiError) as exc:  # version périmée
            save_config_by_item(s, user=alice, item_id=w["map"], config=cfg, if_match='"1"')
        assert exc.value.status_code == 412
        s.commit()
        assert _last_audit(s, "config.update").payload == {"fixedFrom": "app-1"}
