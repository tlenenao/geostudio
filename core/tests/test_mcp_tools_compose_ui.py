# SPDX-License-Identifier: Apache-2.0
"""Outil MCP `compose_ui` (ADR 0043 § 2, tâche B09) : lecture seule, validation, `can()` sur
les sources, audit `mcp.tool_call`, bornes."""

import base64

from sqlalchemy import select

from app.audit.models import AuditLog
from app.collections import repository as collections_repo
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.extensions import repository as extensions_repo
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


# --- Liste blanche d'extensions du tenant (ADR 0043 § 2, § 4 ; tâche B12) --------------------

_SRI = "sha384-" + base64.b64encode(b"\x00" * 48).decode()


def _extension(app_client, *, composable: bool, enabled: bool = True, hosts=()):  # noqa: F811
    with app_client.session_factory() as session:
        ext = extensions_repo.create_extension(
            session,
            tenant_id=app_client.tenant.id,
            owner_id=app_client.mock_user.id,
            id="acme.gauge",
            tag="acme-gauge",
            label="Jauge",
            module_url="https://example.com/gauge.js",
            props=[{"name": "max", "type": "number", "label": "Max", "default": 1}],
            events=[],
            actions=[],
            default_size={"w": 4, "h": 3},
            permissions={"collections": "all"},
            integrity=_SRI,
            connect_hosts=list(hosts),
        )
        ext.composable = composable
        ext.enabled = enabled
        session.commit()


def test_extension_is_refused_unless_the_tenant_admin_made_it_composable(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="ext_ui")
    _extension(app_client, composable=False)
    with app_client:
        text = call_tool_expecting_error(
            app_client, "compose_ui", {"document": _doc(col, widget="acme.gauge")}
        )
    assert "type 'acme.gauge' is not composable" in text


def test_disabled_extension_is_refused_even_if_composable(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="ext_ui_off")
    _extension(app_client, composable=True, enabled=False)
    with app_client:
        text = call_tool_expecting_error(
            app_client, "compose_ui", {"document": _doc(col, widget="acme.gauge")}
        )
    assert "type 'acme.gauge' is not composable" in text


def test_composable_extension_is_accepted_and_listed_without_mount_when_inert(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="ext_ui_ok")
    _extension(app_client, composable=True)
    doc = _doc(col, widget="acme.gauge")
    doc["layout"]["items"][0]["props"] = {"max": 3}
    with app_client:
        result = call_tool(app_client, "compose_ui", {"document": doc})
    assert result["extensionIds"] == ["acme.gauge"]
    assert result["mounts"] == []


def test_extension_contacting_hosts_requires_a_confirmed_mount(app_client):  # noqa: F811
    col = _collection(app_client, owner=app_client.mock_user, public=True, table="ext_ui_net")
    _extension(app_client, composable=True, hosts=["https://api.example.com"])
    doc = _doc(col, widget="acme.gauge")
    doc["layout"]["items"][0]["props"] = {"max": 3}
    with app_client:
        result = call_tool(app_client, "compose_ui", {"document": doc})
    assert result["mounts"] == [
        {"extensionId": "acme.gauge", "connectHosts": ["https://api.example.com"], "effects": []}
    ]


# --- Descriptions étrangères traduites (ADR 0043 § 2 et § 7 ; tâche B15) ----------------------

_A2UI = (
    '[{"version": "1.0", "createSurface": {"surfaceId": "s", '
    '"catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json", '
    '"components": [{"id": "root", "component": "Text", "text": "Bonjour", "variant": "body"}]}}]'
)


def test_translates_an_openui_source(app_client):  # noqa: F811
    with app_client:
        result = call_tool(
            app_client,
            "compose_ui",
            {"format": "openui", "source": 'root = TextContent("Bonjour", "large")'},
        )
    assert result["document"]["kind"] == "dashboard"
    assert result["document"]["schemaVersion"] == CURRENT_SCHEMA_VERSION
    [item] = result["document"]["layout"]["items"]
    assert (item["widget"], item["props"]["text"]) == ("text", "Bonjour")
    assert len(result["uiSha256"]) == 64


def test_translates_an_a2ui_source(app_client):  # noqa: F811
    with app_client:
        result = call_tool(app_client, "compose_ui", {"format": "a2ui", "source": _A2UI})
    [item] = result["document"]["layout"]["items"]
    assert (item["widget"], item["props"]["text"]) == ("text", "Bonjour")


def test_refused_translation_lists_the_unsupported_nodes(app_client):  # noqa: F811
    with app_client:
        text = call_tool_expecting_error(
            app_client,
            "compose_ui",
            {"format": "openui", "source": 'root = Button("Go")'},
        )
        unknown = call_tool_expecting_error(
            app_client, "compose_ui", {"format": "html", "source": "<p>x</p>"}
        )
    assert "compose_ui: refused" in text and "Button" in text
    assert "unsupported_format" in unknown


def test_requires_exactly_one_input_form(app_client):  # noqa: F811
    with app_client:
        both = call_tool_expecting_error(
            app_client,
            "compose_ui",
            {"document": _doc("x"), "format": "openui", "source": "root = Separator()"},
        )
        none = call_tool_expecting_error(app_client, "compose_ui", {})
        no_source = call_tool_expecting_error(app_client, "compose_ui", {"format": "openui"})
    for text in (both, none, no_source):
        assert "either `document`, or `format` with `source`" in text
