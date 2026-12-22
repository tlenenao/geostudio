# SPDX-License-Identifier: Apache-2.0
"""Outil MCP `compose_ui` (ADR 0043 § 2, tâche B09) : lecture seule, validation, `can()` sur
les sources, audit `mcp.tool_call`, bornes."""

from sqlalchemy import select

from app.audit.models import AuditLog
from app.collections import repository as collections_repo
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.mcp.tools.write_tools import WRITE_TOOL_NAMES
from app.users.repository import get_or_create_user
from tests.test_mcp_tools_create import (  # noqa: F401
    app_client,
    call_tool,
    call_tool_expecting_error,
)


def _collection(app_client, *, owner, public: bool, table: str) -> str:  # noqa: F811
    with app_client.session_factory() as session:
        col = collections_repo.create_collection(
            session,
            tenant_id=app_client.tenant.id,
            owner_id=owner.id,
            table_name=table,
            title=table,
            description="",
            is_public=public,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        session.commit()
        return col.id


def _other_user(app_client):  # noqa: F811
    with app_client.session_factory() as session:
        user = get_or_create_user(
            session,
            tenant_id=app_client.tenant.id,
            oidc_sub="other-compose-sub",
            username="other-compose",
            email=None,
            first_name="O",
            last_name="U",
        )
        session.commit()
        return user


def _doc(layer: str, widget: str = "table") -> dict:
    return {
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "kind": "dashboard",
        "dataSources": [{"id": "s1", "type": "features", "service": "core", "layer": layer}],
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "w1",
                    "widget": widget,
                    "x": 0,
                    "y": 0,
                    "w": 6,
                    "h": 4,
                    "props": {"dataSourceId": "s1"},
                }
            ],
        },
    }


def test_compose_ui_is_a_read_tool():
    assert "compose_ui" not in WRITE_TOOL_NAMES


def test_accepts_a_readable_collection_and_audits_the_call(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=False, table="incidents_ui")
    with app_client:
        result = call_tool(app_client, "compose_ui", {"document": _doc(col)})
    assert result["document"]["kind"] == "dashboard"
    assert result["document"]["dataSources"][0]["layer"] == col
    assert len(result["uiSha256"]) == 64
    with app_client.session_factory() as session:
        rows = session.scalars(select(AuditLog).where(AuditLog.action == "mcp.tool_call")).all()
    assert [(r.object_id, r.payload["outcome"]) for r in rows] == [("compose_ui", "ok")]
    assert len(rows[0].payload["argsSha256"]) == 64


def test_refuses_an_unreadable_collection_without_leaking_it(app_client):  # noqa: F811
    other = _other_user(app_client)
    col = _collection(app_client, owner=other, public=False, table="secret_ui")
    with app_client:
        text = call_tool_expecting_error(app_client, "compose_ui", {"document": _doc(col)})
        missing = call_tool_expecting_error(app_client, "compose_ui", {"document": _doc("nope")})
    assert "data source 's1': collection or dataset not found" in text
    assert text.replace(col, "") == missing.replace("nope", "")
    with app_client.session_factory() as session:
        outcomes = session.scalars(
            select(AuditLog.payload).where(AuditLog.action == "mcp.tool_call")
        ).all()
    assert [p["outcome"] for p in outcomes] == ["error", "error"]


def test_refuses_an_effectful_widget(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="pub_ui")
    with app_client:
        text = call_tool_expecting_error(
            app_client, "compose_ui", {"document": _doc(col, widget="form")}
        )
    assert "type 'form' is not composable" in text
