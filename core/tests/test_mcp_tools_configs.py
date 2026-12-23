# SPDX-License-Identifier: Apache-2.0
import json

import pytest
from fastapi.testclient import TestClient

from app import db
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


@pytest.fixture()
def app_client(core_db, monkeypatch, tmp_path):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_BASE_URL", "http://localhost:8200")
    # create_app() construit son propre moteur depuis DATABASE_URL : la fixture et
    # l'app partagent la même base de test (core_db).
    db_url = core_db
    monkeypatch.setenv("DATABASE_URL", db_url)
    engine = make_engine(db_url)
    init_db(engine)
    Session = make_session_factory(engine)

    with Session() as setup_session:
        tenant = get_or_create_default_tenant(setup_session)
        # CORE_AUTH_MODE=mock always resolves this exact identity (see
        # app/auth/dependency.py's mock branch and MockTokenVerifier).
        mock_user = get_or_create_user(
            setup_session,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
        )
        setup_session.commit()

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session

    test_client = TestClient(app, base_url="http://localhost:8200")
    test_client.session_factory = Session  # type: ignore[attr-defined]
    test_client.tenant = tenant  # type: ignore[attr-defined]
    test_client.mock_user = mock_user  # type: ignore[attr-defined]
    yield test_client
    engine.dispose()


def call_tool(test_client, name: str, arguments: dict) -> dict:
    """Drives one full MCP handshake (initialize -> notifications/initialized
    -> tools/call) and returns the parsed tool result. Raises AssertionError
    with the tool's error text if the call itself errored (is_error=True) —
    call helper for a SUCCESSFUL call; use call_tool_expecting_error below
    for tests that want to assert on failure."""
    result = call_tool_raw(test_client, name, arguments)
    if result.get("isError"):
        raise AssertionError(f"tool {name} errored: {result['content'][0]['text']}")
    return json.loads(result["content"][0]["text"])


def call_tool_expecting_error(test_client, name: str, arguments: dict) -> str:
    result = call_tool_raw(test_client, name, arguments)
    assert result.get("isError"), f"expected tool {name} to error, got: {result}"
    return result["content"][0]["text"]


def call_tool_raw(test_client, name: str, arguments: dict) -> dict:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": "Bearer anything",
    }
    init_response = test_client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
        headers=headers,
    )
    assert init_response.status_code == 200
    session_id = init_response.headers["mcp-session-id"]
    session_headers = {**headers, "mcp-session-id": session_id}

    notify_response = test_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers=session_headers,
    )
    assert notify_response.status_code == 202

    call_response = test_client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        headers=session_headers,
    )
    assert call_response.status_code == 200
    body_line = next(line for line in call_response.text.splitlines() if line.startswith("data: "))
    payload = json.loads(body_line.removeprefix("data: "))
    return payload["result"]


def _seed_item(test_client, *, owner_id, title="Item") -> str:
    with test_client.session_factory() as session:
        item = items_repo.create_item(
            session,
            tenant_id=test_client.tenant.id,
            owner_id=owner_id,
            resource_type="app",
            title=title,
        )
        session.commit()
        return item.id


def _config_body(widget="map") -> dict:
    return {
        "kind": "app",
        "layout": {"type": "grid", "items": [{"widget": widget, "x": 0, "y": 0, "w": 4, "h": 4}]},
    }


def _seed_config(test_client, *, owner_id, title="Item") -> tuple[str, str]:
    with test_client.session_factory() as session:
        item = items_repo.create_item(
            session,
            tenant_id=test_client.tenant.id,
            owner_id=owner_id,
            resource_type="app",
            title=title,
        )
        session.flush()
        config = configs_repo.create_config(
            session,
            BuilderConfig(**_config_body()),
            item_id=item.id,
            tenant_id=test_client.tenant.id,
        )
        session.commit()
        return item.id, config.id


def test_get_app_config_returns_owned_item_config(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)

    with app_client:
        result = call_tool(app_client, "get_app_config", {"itemId": item_id})

    assert result["config"]["layout"]["items"][0]["widget"] == "map"


def test_save_app_config_updates_and_bumps_version(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)

    with app_client:
        result = call_tool(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="table"), "expectedVersion": 1},
        )

    assert result["version"] == 2
    assert result["config"]["layout"]["items"][0]["widget"] == "table"


def test_save_app_config_rejects_unknown_widget_type(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)

    with app_client:
        error_text = call_tool_expecting_error(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="hologram"), "expectedVersion": 1},
        )

    assert "hologram" in error_text


def test_save_app_config_expected_version_guards_stale_writes(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)

    with app_client:
        read = call_tool(app_client, "get_app_config", {"itemId": item_id})
        assert read["version"] == 1

        # version lue = version courante : accepté, la version avance
        ok = call_tool(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="table"), "expectedVersion": 1},
        )
        assert ok["version"] == 2

        # même version lue rejouée : périmée, refusée, rien n'est écrit
        error_text = call_tool_expecting_error(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="map"), "expectedVersion": 1},
        )
        assert "stale version" in error_text
        assert "version 2" in error_text

        # REV-383 : expectedVersion est obligatoire (refus de schéma sans lui)
        last = call_tool(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="list"), "expectedVersion": 2},
        )
        assert last["version"] == 3

    with app_client.session_factory() as session:
        current = configs_repo.get_config_by_item(session, item_id)
    assert current is not None
    assert current.version == 3
    assert current.config.model_dump()["layout"]["items"][0]["widget"] == "list"


def test_save_app_config_by_group_viewer_errors(app_client):
    from app.sharing.models import Group, GroupMember, ItemShare

    with app_client.session_factory() as session:
        owner = get_or_create_user(
            session,
            tenant_id=app_client.tenant.id,
            oidc_sub="sub-owner",
            username="owner",
            email=None,
            first_name="",
            last_name="",
        )
        session.flush()
        item = items_repo.create_item(
            session,
            tenant_id=app_client.tenant.id,
            owner_id=owner.id,
            resource_type="app",
            title="Shared",
        )
        session.flush()
        configs_repo.create_config(
            session,
            BuilderConfig(**_config_body()),
            item_id=item.id,
            tenant_id=app_client.tenant.id,
        )
        group = Group(id="g1", tenant_id=app_client.tenant.id, name="G", created_by=owner.id)
        session.add(group)
        session.flush()
        session.add(
            GroupMember(
                group_id=group.id, user_id=app_client.mock_user.id, tenant_id=app_client.tenant.id
            )
        )
        session.add(
            ItemShare(
                item_id=item.id, group_id=group.id, tenant_id=app_client.tenant.id, role="viewer"
            )
        )
        session.commit()
        item_id = item.id

    with app_client:
        error_text = call_tool_expecting_error(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(widget="table"), "expectedVersion": 1},
        )

    assert "not allowed" in error_text.lower()


def test_save_app_config_writes_audit_log_with_agent_actor(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)

    with app_client:
        call_tool(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": _config_body(), "expectedVersion": 1},
        )

    with app_client.session_factory() as session:
        from sqlalchemy import select

        from app.audit.models import AuditLog

        rows = session.scalars(select(AuditLog).where(AuditLog.action == "config.update")).all()
        assert len(rows) == 1
        assert rows[0].actor_kind == "agent"


def test_save_app_config_requires_expected_version(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)
    with app_client:
        error_text = call_tool_expecting_error(
            app_client, "save_app_config", {"itemId": item_id, "config": _config_body()}
        )
    assert "expectedVersion" in error_text


def test_save_app_config_rejects_map_item_id_that_is_not_a_map(app_client):
    # Suivi revue T8 : jumelle MCP de PUT /configs (référence de carte validée à l'écriture).
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)
    body = _config_body()
    body["layout"]["items"][0]["props"] = {"mapItemId": item_id}

    with app_client:
        error_text = call_tool_expecting_error(
            app_client, "save_app_config", {"itemId": item_id, "config": body, "expectedVersion": 1}
        )

    assert "mapItemId" in error_text


def test_get_app_config_exposes_the_implicit_page(app_client):
    """REV-488 : sans `pages`, le `layout` racine EST la page implicite « page-1 » du shell."""
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)
    with app_client:
        result = call_tool(app_client, "get_app_config", {"itemId": item_id})
    assert result["effectivePages"] == [
        {"id": "page-1", "name": "Page 1", "implicit": True, "layoutPath": "config.layout"}
    ]


def test_get_app_config_lists_explicit_pages(app_client):
    item_id, _ = _seed_config(app_client, owner_id=app_client.mock_user.id)
    layout = _config_body()["layout"]
    body = {**_config_body(), "pages": [{"id": "p1", "name": "A", "layout": layout}]}
    with app_client:
        call_tool(
            app_client,
            "save_app_config",
            {"itemId": item_id, "config": body, "expectedVersion": 1},
        )
        result = call_tool(app_client, "get_app_config", {"itemId": item_id})
    assert result["effectivePages"] == [
        {"id": "p1", "name": "A", "implicit": False, "layoutPath": "config.pages[0].layout"}
    ]
