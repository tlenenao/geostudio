# SPDX-License-Identifier: Apache-2.0
"""GEO-22 : événements de webhook item.deleted/item.published/feature.changed, émis dans la
transaction de l'écriture ; P5 : livrés aux seuls créateurs pouvant lire l'objet."""

import pytest
from sqlalchemy import select, text

from app.configs.routes import _delete_config_and_item
from app.db import Base, make_engine, make_session_factory, request_scoped_session
from app.history.service import record_change
from app.items import repository as items_repo
from app.outbox.emit import EVENT_TYPES
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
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
