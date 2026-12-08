# SPDX-License-Identifier: Apache-2.0
"""UX-03 : composer un tableau de bord à partir d'une carte. Le widget carte référence la carte
(D13) ; les indicateurs, le filtre, le graphique et la table lisent la première collection de la
carte. Les champs sensibles (GAP-22) ne sont jamais proposés."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as collections_repo
from app.collections.introspection_pg import introspect_table
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.configs.service import create_config_service
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.sharing.authorization import can
from app.starter.schemas import CreatedItem
from app.users.models import User


def _widget(wid: str, widget: str, x: int, y: int, w: int, h: int, props: dict) -> dict:
    return {"id": wid, "widget": widget, "x": x, "y": y, "w": w, "h": h, "props": props}


def derive_dashboard(
    session: Session, *, user: User, map_item_id: str, title: str | None
) -> CreatedItem:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=map_item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.NOT_FOUND, "item not found")
    record = configs_repo.get_config_by_item(session, map_item_id)
    if record is None or record.kind != "map" or record.config.map is None:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "seule une carte peut être dérivée")
    collection_id = next(
        (
            layer.collectionId
            for layer in record.config.map.layers
            if getattr(layer, "collectionId", None)
        ),
        None,
    )
    if collection_id is None:
        raise ApiError(
            422, ErrorCode.UNPROCESSABLE_CONTENT, "la carte n'affiche aucune collection du cœur"
        )
    col = collections_repo.get_collection(
        session, tenant_id=user.tenant_id, collection_id=collection_id
    )
    if col is None or not can(
        session,
        user_id=user.id,
        action="read",
        item=collections_repo.get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(404, ErrorCode.NOT_FOUND, "collection not found")
    info = introspect_table(session, col.table_name)
    hidden = set(col.sensitive_fields or []) | {info.pk_column, "tenant_id", info.geometry_column}
    columns = [c for c in info.columns if c.name not in hidden]
    numeric = next((c.name for c in columns if c.type in ("number", "integer")), None)
    category = next((c.name for c in columns if c.type == "string"), None)

    items = [
        _widget(
            "kpi-count",
            "indicator",
            0,
            0,
            3,
            2,
            {"dataSourceId": "ds", "agg": "count", "field": "", "label": "Nombre"},
        )
    ]
    if numeric:
        items.append(
            _widget(
                "kpi-sum",
                "indicator",
                3,
                0,
                3,
                2,
                {"dataSourceId": "ds", "agg": "sum", "field": numeric, "label": f"Total {numeric}"},
            )
        )
    if category:
        items.append(
            _widget("filter", "selectFilter", 6, 0, 3, 2, {"dataSourceId": "ds", "field": category})
        )
        # valueField vide = comptage par catégorie (chart.tsx)
        items.append(
            _widget(
                "chart",
                "chart",
                6,
                2,
                6,
                4,
                {
                    "dataSourceId": "ds",
                    "chartType": "bar",
                    "categoryField": category,
                    "valueField": "",
                },
            )
        )
    items.append(
        _widget("map", "map", 0, 2, 6, 6, {"dataSourceId": "ds", "mapItemId": map_item_id})
    )
    items.append(_widget("table", "table", 0, 8, 12, 4, {"dataSourceId": "ds"}))
    config = BuilderConfig.model_validate(
        {
            "version": 1,
            "kind": "dashboard",
            "dataSources": [
                {
                    "id": "ds",
                    "type": "features",
                    "service": "core",
                    "layer": collection_id,
                    "query": {},
                }
            ],
            "layout": {"type": "grid", "breakpoints": {}, "items": items},
        }
    )
    item = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=map_item_id)
    final_title = title or f"{item.title if item else 'Carte'} — tableau de bord"
    created = create_config_service(session, config, title=final_title, user=user)
    for action, object_type, object_id in (
        ("config.create", "config", created.config.id),
        ("item.create", "item", created.item.id),
    ):
        write_audit(
            session,
            tenant_id=user.tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action=action,
            object_type=object_type,
            object_id=object_id,
            payload={"title": final_title, "kind": "dashboard", "derivedFrom": map_item_id},
        )
    return CreatedItem(itemId=created.item.id, kind="dashboard")
