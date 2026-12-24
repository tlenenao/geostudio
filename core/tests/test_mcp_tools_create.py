# SPDX-License-Identifier: Apache-2.0
import json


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


def test_create_item_creates_and_owns_it_as_the_caller(app_client):
    with app_client:
        result = call_tool(
            app_client,
            "create_item",
            {
                "kind": "app",
                "title": "My App",
                "config": {"kind": "app", "layout": {"type": "grid", "items": []}},
            },
        )

    assert result["title"] == "My App"
    assert result["owner"] == "mockuser"

    with app_client.session_factory() as session:
        from app.items.models import Item

        item = session.get(Item, result["pk"])
        assert item.owner_id == app_client.mock_user.id


def test_create_item_ignores_any_owner_argument_and_uses_the_caller_identity(app_client):
    # create_item's tool signature has no `owner` parameter at all — the
    # owner is always _resolve_actor's identity. This test proves that
    # invariant holds even if a permissive MCP client tries to smuggle an
    # extra "owner" argument in: whether the SDK's argument validation
    # rejects the unknown field outright (is_error=True) or silently drops
    # it (call succeeds), no item is ever created with the spoofed owner —
    # that's the actual guarantee, independent of which validation behavior
    # the SDK has (not asserted here; if this needs pinning down, check by
    # running the call once with print(result) before finishing this test).
    with app_client:
        call_tool_raw(
            app_client,
            "create_item",
            {
                "kind": "app",
                "title": "My App",
                "owner": "someone-else",
                "config": {"kind": "app", "layout": {"type": "grid", "items": []}},
            },
        )

    with app_client.session_factory() as session:
        from sqlalchemy import select

        from app.items.models import Item

        spoofed = session.scalars(select(Item).where(Item.owner_id == "someone-else")).all()
        assert spoofed == []


def test_create_item_rejects_a_config_kind_that_diverges_from_the_tool_kind(
    app_client, monkeypatch
):
    """SP-43, revue de la Tâche 9 (1 Important) : create_item route
    désormais à travers app.configs.service.create_config_service, qui
    calcule resource_type et choisit ses gardes/validateurs depuis
    config.kind, jamais depuis le paramètre `kind` du tool (restreint par
    son type à Literal["app", "dashboard"]). Sans garde explicite, un
    appelant MCP pouvait satisfaire la contrainte de type du tool avec
    kind="app" tout en soumettant un config={"kind": "pipeline", ...}
    complet et VALIDE (graphe reader->writer sur deux collections réelles,
    CORE_ETL_ENABLED actif) : l'item créé aurait resource_type="pipeline"
    (pas "app"), et la ligne d'audit de ce tool (payload={"kind": kind})
    aurait décrit un kind différent de celui réellement créé — un défaut
    d'intégrité d'audit introduit PENDANT le découpage SP-43 (pas
    préexistant).

    Falsifié en commentant temporairement le garde
    (_require_create_item_kind_matches_config, appelé dans
    app/mcp/tools/configs.py::create_item) : ce test échouait alors — pas
    seulement "aucune erreur" mais l'appel réussissait bel et bien,
    renvoyant un ItemRead, et un item resource_type="pipeline" titré
    "Smuggled pipeline" existait réellement en base après coup (vérifié en
    relançant ce test avec le garde désactivé avant de l'écrire
    définitivement)."""
    monkeypatch.setenv("CORE_ETL_ENABLED", "true")
    with app_client.session_factory() as session:
        from app.collections import repository as collections_repo

        source = collections_repo.create_collection(
            session,
            tenant_id=app_client.tenant.id,
            owner_id=app_client.mock_user.id,
            table_name="villes_smuggle",
            title="Villes",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        target = collections_repo.create_collection(
            session,
            tenant_id=app_client.tenant.id,
            owner_id=app_client.mock_user.id,
            table_name="villes_propres_smuggle",
            title="Villes propres",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        session.commit()
        source_id, target_id = source.id, target.id

    pipeline_payload = {
        "nodes": [
            {
                "id": "r1",
                "kind": "reader",
                "op": "reader.collection",
                "params": {"collectionId": source_id},
            },
            {
                "id": "w1",
                "kind": "writer",
                "op": "writer.collection",
                "params": {"collectionId": target_id},
            },
        ],
        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
    }

    with app_client:
        error_text = call_tool_expecting_error(
            app_client,
            "create_item",
            {
                "kind": "app",
                "title": "Smuggled pipeline",
                "config": {"kind": "pipeline", "pipeline": pipeline_payload},
            },
        )
    assert "config.kind" in error_text

    with app_client.session_factory() as session:
        from sqlalchemy import select

        from app.items.models import Item

        smuggled = session.scalars(select(Item).where(Item.title == "Smuggled pipeline")).all()
        assert smuggled == [], (
            "aucun item ne doit être créé quand config.kind diverge du kind du tool"
        )

    with app_client.session_factory() as session:
        from sqlalchemy import select

        from app.items.models import Item

        smuggled = session.scalars(select(Item).where(Item.title == "Smuggled pipeline")).all()
        assert smuggled == []


def test_resolve_actor_bootstraps_admin_from_core_admin_subs(app_client, monkeypatch):
    # CORE_ADMIN_SUBS doit être appliquée (et rafraîchie) à chaque
    # get_or_create_user, y compris sur le chemin MCP — pas seulement sur le
    # chemin REST (get_current_user). mock-sub est le subject fixe que
    # MockTokenVerifier résout toujours (app/mcp/auth.py).
    monkeypatch.setenv("CORE_ADMIN_SUBS", "mock-sub")
    with app_client:
        call_tool(app_client, "whoami", {})

    with app_client.session_factory() as session:
        from app.users.models import User

        user = session.get(User, app_client.mock_user.id)
        assert user.is_admin is True


def test_resolve_actor_does_not_bootstrap_admin_without_core_admin_subs(app_client):
    with app_client:
        call_tool(app_client, "whoami", {})

    with app_client.session_factory() as session:
        from app.users.models import User

        user = session.get(User, app_client.mock_user.id)
        assert user.is_admin is False


def test_resolve_actor_bootstraps_analyst_from_core_analyst_subs(app_client, monkeypatch):
    # SP-42/F-securite-autorisation-03 : CORE_ANALYST_SUBS doit être
    # appliquée sur le chemin MCP exactement comme CORE_ADMIN_SUBS
    # ci-dessus — pas seulement sur le chemin REST (get_current_user).
    # mock-sub est le subject fixe que MockTokenVerifier résout toujours
    # (app/mcp/auth.py).
    monkeypatch.setenv("CORE_ANALYST_SUBS", "mock-sub")
    with app_client:
        call_tool(app_client, "whoami", {})

    with app_client.session_factory() as session:
        from app.roles.models import Role
        from app.users.models import User

        user = session.get(User, app_client.mock_user.id)
        role = session.get(Role, user.role_id)
        assert role.slug == "analyst"


def test_create_item_writes_audit_log_with_agent_actor(app_client):
    with app_client:
        call_tool(
            app_client,
            "create_item",
            {
                "kind": "app",
                "title": "My App",
                "config": {"kind": "app", "layout": {"type": "grid", "items": []}},
            },
        )

    with app_client.session_factory() as session:
        from sqlalchemy import select

        from app.audit.models import AuditLog

        actions = {r.action for r in session.scalars(select(AuditLog)).all()}
        rows = list(session.scalars(select(AuditLog)))
        assert "item.create" in actions
        assert "config.create" in actions
        assert all(r.actor_kind == "agent" for r in rows)
