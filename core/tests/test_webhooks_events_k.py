# SPDX-License-Identifier: Apache-2.0
"""GEO-22 : événements de webhook item.deleted/item.published/feature.changed, émis dans la
transaction de l'écriture ; P5 : livrés aux seuls créateurs pouvant lire l'objet."""

import uuid

import pytest
from sqlalchemy import select, text

from app.configs.routes import _delete_config_and_item
from app.db import Base, make_engine, make_session_factory, request_scoped_session
from app.history.service import record_change
from app.items import repository as items_repo
from app.outbox.emit import EVENT_TYPES
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.sharing.models import CollectionGeoLimit, CollectionShare, Group, GroupMember, ItemShare
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user
from app.webhooks.delivery import deliver_one
from app.webhooks.routes import EventType

pytestmark = pytest.mark.postgis

ALL = ["item.deleted", "item.published", "feature.changed", "alert.fired"]


def test_event_catalogue_is_extended_and_in_sync():
    for ev in ALL:
        assert ev in EVENT_TYPES
    assert set(EventType.__args__) == set(EVENT_TYPES)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        t = get_or_create_default_tenant(s)

        def user(sub, admin=False):
            return get_or_create_user(
                s,
                tenant_id=t.id,
                oidc_sub=sub,
                username=sub,
                email=None,
                first_name="",
                last_name="",
                bootstrap_admin=admin,
            )

        owner, stranger = user("owner", True), user("stranger")
        for hid, u in (("h-owner", owner), ("h-stranger", stranger)):
            s.add(
                OutboundWebhook(
                    id=hid,
                    tenant_id=t.id,
                    url="https://example.invalid/h",
                    event_types=ALL,
                    secret_name="x",
                    created_by=u.id,
                )
            )
        s.execute(
            text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, description,"
                " pk_column, geometry_column, is_public, editable, created_at, updated_at) VALUES "
                "('c1', :t, :o, 'c1', 'C1', '', 'id', 'geometry', false, true, now(), now())"
            ),
            {"t": t.id, "o": owner.id},
        )
        s.commit()
        ids = (t.id, owner.id)
    yield factory, *ids
    engine.dispose()


def _events(factory):
    with factory() as s:
        return s.scalars(select(OutboxEvent).order_by(OutboxEvent.webhook_id)).all()


def test_feature_changed_only_for_creators_who_can_read(env):
    factory, tenant_id, _ = env
    with request_scoped_session(factory) as s:
        record_change(
            s,
            tenant_id=tenant_id,
            collection_id="c1",
            fid="7",
            op="update",
            before={"properties": {"secret": 1}},
            after={"properties": {"secret": 2}},
            actor_id=None,
        )
    evs = _events(factory)
    assert [e.webhook_id for e in evs] == ["h-owner"]  # le tiers ne lit pas c1 (P5)
    p = evs[0].payload
    assert {k: p[k] for k in ("event", "collectionId", "fid", "op")} == {
        "event": "feature.changed",
        "collectionId": "c1",
        "fid": "7",
        "op": "update",
    }
    assert "secret" not in str(p)  # identifiants seuls (GAP-22)


def test_item_published_only_on_transition(env):
    factory, tenant_id, owner_id = env

    def publish(item_id):
        with factory() as s:
            items_repo.update_item(
                s,
                tenant_id=tenant_id,
                item_id=item_id,
                title=None,
                abstract=None,
                keywords=None,
                is_published=True,
            )
            s.commit()

    with factory() as s:
        item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="m"
        )
        s.commit()
    publish(item.id)
    publish(item.id)  # déjà publié : rien
    pub = [e for e in _events(factory) if e.event_type == "item.published"]
    # publié => lisible de tous : les deux webhooks, une seule fois chacun
    assert sorted(e.webhook_id for e in pub) == ["h-owner", "h-stranger"]


def test_item_deleted_emitted_for_readers_only(env):
    factory, tenant_id, owner_id = env
    with factory() as s:
        item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="m"
        )
        _delete_config_and_item(s, "no-config", item.id, tenant_id)
        s.commit()
    evs = [e for e in _events(factory) if e.event_type == "item.deleted"]
    assert [(e.webhook_id, e.payload["itemId"]) for e in evs] == [("h-owner", item.id)]


# --- suivi revue t8 -------------------------------------------------------------------------


def _disable(factory, sub):
    with factory() as s:
        s.execute(
            text(
                "UPDATE users SET disabled_at = now(), disabled_source = 'admin' "
                "WHERE oidc_sub = :s"
            ),
            {"s": sub},
        )
        s.commit()


def _new_item(factory, tenant_id, owner_id):
    with factory() as s:
        for hook in s.scalars(select(OutboundWebhook)):
            hook.event_types = list(EVENT_TYPES)  # le fixture n'abonne pas item.created/updated
        item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="m"
        )
        s.commit()
        return item.id


def _update(factory, tenant_id, item_id, is_published=None):
    with factory() as s:
        items_repo.update_item(
            s,
            tenant_id=tenant_id,
            item_id=item_id,
            title=None,
            abstract=None,
            keywords=None,
            is_published=is_published,
        )
        s.commit()


def _hooks_for(factory, event_type):
    return sorted(e.webhook_id for e in _events(factory) if e.event_type == event_type)


def test_item_created_and_updated_only_for_creators_who_can_read(env):
    factory, tenant_id, owner_id = env
    item_id = _new_item(factory, tenant_id, owner_id)  # privé : le tiers ne le lit pas
    _update(factory, tenant_id, item_id)
    assert _hooks_for(factory, "item.created") == ["h-owner"]
    assert _hooks_for(factory, "item.updated") == ["h-owner"]


def test_item_published_skips_a_deactivated_creator(env):
    factory, tenant_id, owner_id = env
    item_id = _new_item(factory, tenant_id, owner_id)
    _disable(factory, "stranger")  # publié = lisible de tous, sauf compte désactivé
    _update(factory, tenant_id, item_id, is_published=True)
    assert _hooks_for(factory, "item.published") == ["h-owner"]


def _share_with(factory, tenant_id, owner_id, member_sub, *, item_id=None, collection_id=None):
    with factory() as s:
        member = s.scalar(select(User).where(User.oidc_sub == member_sub))
        group = Group(id=uuid.uuid4().hex, tenant_id=tenant_id, name="g", created_by=owner_id)
        s.add(group)
        s.flush()
        s.add(GroupMember(group_id=group.id, user_id=member.id, tenant_id=tenant_id))
        if item_id:
            s.add(ItemShare(item_id=item_id, group_id=group.id, tenant_id=tenant_id, role="viewer"))
        if collection_id:
            s.add(
                CollectionShare(
                    collection_id=collection_id,
                    group_id=group.id,
                    tenant_id=tenant_id,
                    role="viewer",
                )
            )
        s.commit()
        return group.id


def test_read_granted_by_a_share_receives_the_event(env):
    factory, tenant_id, owner_id = env
    item_id = _new_item(factory, tenant_id, owner_id)
    _share_with(factory, tenant_id, owner_id, "stranger", item_id=item_id)
    _update(factory, tenant_id, item_id)
    assert _hooks_for(factory, "item.updated") == ["h-owner", "h-stranger"]


def _record(factory, tenant_id, collection_id="c1"):
    with request_scoped_session(factory) as s:
        record_change(
            s,
            tenant_id=tenant_id,
            collection_id=collection_id,
            fid="7",
            op="update",
            before=None,
            after=None,
            actor_id=None,
        )


def test_feature_changed_skips_a_geo_limited_creator(env):
    factory, tenant_id, owner_id = env
    group_id = _share_with(factory, tenant_id, owner_id, "stranger", collection_id="c1")
    _record(factory, tenant_id)
    assert _hooks_for(factory, "feature.changed") == ["h-owner", "h-stranger"]
    with factory() as s:
        s.execute(text("DELETE FROM outbox"))
        s.add(
            CollectionGeoLimit(
                id="gl",
                tenant_id=tenant_id,
                collection_id="c1",
                target_type="group",
                target_id=group_id,
                geometry={"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                created_by=owner_id,
            )
        )
        s.commit()
    _record(factory, tenant_id)
    assert _hooks_for(factory, "feature.changed") == ["h-owner"]


def test_rollback_leaves_no_event(env):
    factory, tenant_id, owner_id = env
    with factory() as s:
        items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="m"
        )
        s.rollback()
    assert _events(factory) == []


def test_webhook_of_another_tenant_never_receives(env):
    factory, tenant_id, _ = env
    with factory() as s:
        other = Tenant(id="t-other", slug="other", name="Other")
        s.add(other)
        s.flush()
        u = get_or_create_user(
            s,
            tenant_id=other.id,
            oidc_sub="other-admin",
            username="other-admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.add(
            OutboundWebhook(
                id="h-other",
                tenant_id=other.id,
                url="https://example.invalid/h",
                event_types=ALL,
                secret_name="x",
                created_by=u.id,
            )
        )
        s.commit()
    _record(factory, tenant_id)
    assert _hooks_for(factory, "feature.changed") == ["h-owner"]


def test_delivery_abandons_when_the_creator_lost_read(env):
    """P5 réévalué à la livraison : partage retiré entre émission et livraison."""
    factory, tenant_id, owner_id = env
    item_id = _new_item(factory, tenant_id, owner_id)
    _share_with(factory, tenant_id, owner_id, "stranger", item_id=item_id)
    _update(factory, tenant_id, item_id)
    with factory() as s:
        s.execute(text("DELETE FROM item_shares"))
        s.commit()
        event = s.scalar(
            select(OutboxEvent).where(
                OutboxEvent.webhook_id == "h-stranger", OutboxEvent.event_type == "item.updated"
            )
        )
        posted = []
        hook = s.get(OutboundWebhook, "h-stranger")
        assert deliver_one(s, event, hook, post=lambda *a: posted.append(a)) is False
        s.commit()
        s.refresh(event)
        s.refresh(hook)
        assert (event.status, posted, hook.consecutive_failures) == ("forbidden", [], 0)


def test_unknown_object_closes_the_filter(env):
    """Suivi revue t8 (3) : pas de facts (objet introuvable) = aucune destination."""
    from app.sharing.emit_filter import creator_can_read

    factory, _, _ = env
    with factory() as s:
        assert creator_can_read(s, None)(s.get(OutboundWebhook, "h-owner")) is False
