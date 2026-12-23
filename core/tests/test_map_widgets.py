# SPDX-License-Identifier: Apache-2.0
"""D13 : le widget carte référence un item map ; les surfaces du cœur suivent la référence."""

import pytest

from app.configs import repository as configs_repo
from app.configs.map_widgets import inline_map_widgets, map_item_ids, tenant_map_loader
from app.configs.schemas import BaseMap, BuilderConfig, MapConfig, MapView
from app.db import make_engine, make_session_factory
from app.items import repository as items_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _app(*widgets: dict, pages: list | None = None) -> BuilderConfig:
    return BuilderConfig.model_validate(
        {"kind": "app", "layout": {"type": "grid", "items": list(widgets)}, "pages": pages or []}
    )


def _map_widget(wid: str, **props) -> dict:
    return {"id": wid, "widget": "map", "x": 0, "y": 0, "w": 6, "h": 6, "props": props}


def _map_config(collection_id: str = "c-map") -> BuilderConfig:
    return BuilderConfig.model_validate(
        {
            "kind": "map",
            "map": {
                "basemap": {"style": "s.json"},
                "view": {"center": [1.0, 2.0], "zoom": 7},
                "layers": [
                    {"id": "l1", "title": "L", "kind": "vector", "collectionId": collection_id}
                ],
            },
        }
    )


def test_map_item_ids_walks_pages_and_nested_widgets_without_duplicates():
    nested = {
        "id": "m",
        "widget": "modal",
        "x": 0,
        "y": 0,
        "w": 2,
        "h": 2,
        "props": {"items": [_map_widget("w2", mapItemId="B")]},
    }
    page = {
        "id": "p2",
        "name": "P2",
        "layout": {"type": "grid", "items": [_map_widget("w3", mapItemId="A")]},
    }
    config = _app(_map_widget("w1", mapItemId="A"), nested, pages=[page])
    assert map_item_ids(config) == ["A", "B"]


def test_inline_map_widgets_replaces_the_reference_by_the_map_config():
    m = MapConfig(
        basemap=BaseMap(style="s.json"), view=MapView(center=(1.0, 2.0), zoom=7, pitch=10)
    )
    out = inline_map_widgets(
        _app(_map_widget("w1", mapItemId="A", dataSourceId="ds")), {"A": m}.get
    )
    props = out.layout.items[0].props
    assert "mapItemId" not in props
    assert props["basemapStyle"] == "s.json" and props["center"] == [1.0, 2.0]
    assert props["zoom"] == 7 and props["cameraPitch"] == 10 and props["dataSourceId"] == "ds"


def test_inline_map_widgets_drops_an_unloadable_reference_without_inlining():
    out = inline_map_widgets(_app(_map_widget("w1", mapItemId="gone")), lambda _id: None)
    assert out.layout.items[0].props == {}


def test_inline_map_widgets_freezes_the_fallback_basemap_where_none_is_set():
    """REV-369 : le bundle exporté ne peut pas interroger /instance ; sans fond figé, le shell
    retombe sur le fond tiers par défaut, même sur une instance souveraine."""
    out = inline_map_widgets(
        _app(
            _map_widget("w1"),
            _map_widget("w2", basemapStyle="mine.json"),
            _map_widget("w3", mapItemId="gone"),
        ),
        lambda _id: None,
        fallback_basemap_style="/basemaps/blank.json",
    )
    styles = [item.props.get("basemapStyle") for item in out.layout.items]
    assert styles == ["/basemaps/blank.json", "mine.json", "/basemaps/blank.json"]


@pytest.mark.postgis
def test_deleting_a_map_used_by_an_app_is_refused(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="a",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        map_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=alice.id, resource_type="map", title="M"
        )
        other_map = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=alice.id, resource_type="map", title="M2"
        )
        app_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=alice.id, resource_type="app", title="A"
        )
        configs_repo.create_config(
            s, _app(_map_widget("w1", mapItemId=map_item.id)), app_item.id, tenant_id=tenant.id
        )
        kinds = configs_repo.find_referencing_config_kinds(
            s, tenant_id=tenant.id, item_id=map_item.id
        )
        assert kinds == ["app"]
        assert "une application" in configs_repo.referencing_message(kinds)
        assert (
            configs_repo.find_referencing_config_kinds(s, tenant_id=tenant.id, item_id=other_map.id)
            == []
        )


@pytest.mark.postgis
def test_tenant_map_loader_only_returns_maps_the_user_can_read(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        owner, other = (
            get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=sub,
                username=sub,
                email=None,
                first_name="",
                last_name="",
            )
            for sub in ("owner", "other")
        )
        map_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=owner.id, resource_type="map", title="Privée"
        )
        configs_repo.create_config(s, _map_config(), map_item.id, tenant_id=tenant.id)
        s.commit()
        assert tenant_map_loader(s, tenant.id, user_id=owner.id)(map_item.id) is not None
        assert tenant_map_loader(s, tenant.id, user_id=other.id)(map_item.id) is None
        assert tenant_map_loader(s, "another-tenant", user_id=owner.id)(map_item.id) is None
