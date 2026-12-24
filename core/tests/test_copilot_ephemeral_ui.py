# SPDX-License-Identifier: Apache-2.0
"""Relais `compose_ui` -> opération client réservée `renderEphemeralUi` (ADR 0043 § 2, B10)."""

import json

import pytest
from sqlalchemy import select

from app import db
from app.audit.context import args_sha256
from app.audit.models import AuditLog
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.copilot.confirm_token import ConfirmTokenError, sign_confirmation, verify_confirmation
from app.copilot.llm_provider import LLMTurn, ToolCall
from app.copilot.routes import MOUNT_EXTENSION_OP, RENDER_EPHEMERAL_UI_OP, _ephemeral_ui_op
from app.copilot.surfaces import SURFACES
from tests.test_copilot_routes import CapturingLLMProvider, client  # noqa: F401

_DOC = {
    "schemaVersion": CURRENT_SCHEMA_VERSION,
    "kind": "dashboard",
    "layout": {
        "type": "grid",
        "items": [{"id": "w0", "widget": "text", "x": 0, "y": 0, "w": 4, "h": 2, "props": {}}],
    },
}


def _turn(client, monkeypatch, responses, **over):  # noqa: F811
    provider = CapturingLLMProvider(responses)
    monkeypatch.setattr("app.copilot.routes.get_llm_provider", lambda: provider)
    body = {
        "message": "montre-moi",
        "history": [],
        "mcpToken": "x",
        "currentConfig": {},
        "clientTools": [],
        "surface": "reader",
    }
    body.update(over)
    r = client.post("/v1/copilot/turn", json=body)
    assert r.status_code == 200, r.text
    return r.json(), provider


def _compose(doc, call_id="c1"):
    return ToolCall(id=call_id, name="compose_ui", arguments={"document": doc})


def _audit(client):  # noqa: F811
    s = next(client.app.dependency_overrides[db.get_session]())
    rows = s.scalars(select(AuditLog).where(AuditLog.action == "copilot.turn")).all()
    return rows[-1].payload


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_compose_ui_is_offered_only_where_the_surface_table_allows(client, monkeypatch, surface):  # noqa: F811
    offered: set[str] = set()

    class _P:
        async def chat(self, messages, tools):
            offered.update(t["name"] for t in tools)
            return LLMTurn(text="ok")

    monkeypatch.setattr("app.copilot.routes.get_llm_provider", lambda: _P())
    r = client.post(
        "/v1/copilot/turn",
        json={
            "message": "x",
            "history": [],
            "mcpToken": "x",
            "currentConfig": {},
            "clientTools": [],
            "surface": surface,
        },
    )
    assert r.status_code == 200, r.text
    assert ("compose_ui" in offered) is SURFACES[surface].compose_ui


def test_accepted_document_is_relayed_as_the_reserved_client_op_and_audited(client, monkeypatch):  # noqa: F811
    body, _ = _turn(client, monkeypatch, [LLMTurn(text="voici", tool_calls=[_compose(_DOC)])])
    [op] = body["clientOps"]
    assert op["op"] == RENDER_EPHEMERAL_UI_OP
    doc = op["args"]["document"]
    assert doc["kind"] == "dashboard" and doc["layout"]["items"][0]["widget"] == "text"
    assert op["args"]["uiSha256"] == args_sha256(doc)
    audit = _audit(client)
    assert audit["uiSha256"] == args_sha256(doc)
    assert audit["extensionIds"] == []
    assert "compose_ui" in audit["tools"]


def test_turn_without_ui_audits_null_fingerprint(client, monkeypatch):  # noqa: F811
    _turn(client, monkeypatch, [LLMTurn(text="ok")])
    audit = _audit(client)
    assert audit["uiSha256"] is None and audit["extensionIds"] == []


def test_invalid_document_errors_go_back_to_the_llm_which_can_fix_it(client, monkeypatch):  # noqa: F811
    bad = {**_DOC, "kind": "app"}
    body, provider = _turn(
        client,
        monkeypatch,
        [
            LLMTurn(text="", tool_calls=[_compose(bad, "c1")]),
            LLMTurn(text="corrigé", tool_calls=[_compose(_DOC, "c2")]),
        ],
    )
    assert [o["op"] for o in body["clientOps"]] == [RENDER_EPHEMERAL_UI_OP]
    tool_msgs = [m for m in provider.calls[1] if m["role"] == "tool"]
    assert "kind must be 'dashboard'" in tool_msgs[-1]["content"]


def test_llm_cannot_call_the_reserved_name(client, monkeypatch):  # noqa: F811
    forged = ToolCall(id="f1", name=RENDER_EPHEMERAL_UI_OP, arguments={"document": {"x": 1}})
    body, provider = _turn(
        client,
        monkeypatch,
        [LLMTurn(text="", tool_calls=[forged]), LLMTurn(text="fini")],
    )
    assert body == {"reply": "fini", "clientOps": []}
    tool_msgs = [m for m in provider.calls[1] if m["role"] == "tool"]
    assert tool_msgs and "reserved" in tool_msgs[-1]["content"]


def test_reserved_name_is_never_offered_even_if_the_shell_declares_it(client, monkeypatch):  # noqa: F811
    offered: list[str] = []

    class _P:
        async def chat(self, messages, tools):
            offered.extend(t.get("name", "") for t in tools)
            return LLMTurn(text="ok")

    monkeypatch.setattr("app.copilot.routes.get_llm_provider", lambda: _P())
    tool = {"name": RENDER_EPHEMERAL_UI_OP, "description": "x", "inputSchema": {}}
    r = client.post(
        "/v1/copilot/turn",
        json={
            "message": "x",
            "history": [],
            "mcpToken": "x",
            "currentConfig": {},
            "clientTools": [tool, {"name": "addWidget", "description": "y", "inputSchema": {}}],
        },
    )
    assert r.status_code == 200, r.text
    assert RENDER_EPHEMERAL_UI_OP not in offered and "addWidget" in offered


def test_a_single_ephemeral_surface_per_turn(client, monkeypatch):  # noqa: F811
    body, _ = _turn(
        client,
        monkeypatch,
        [LLMTurn(text="", tool_calls=[_compose(_DOC, "c1"), _compose(_DOC, "c2")])],
    )
    assert [o["op"] for o in body["clientOps"]] == [RENDER_EPHEMERAL_UI_OP]


# --- Montage confirmé d'une extension (ADR 0043 § 4 ; tâche B12) ---------------------------


def _mount_result(doc=_DOC) -> str:
    mount = {"extensionId": "acme.gauge", "connectHosts": ["https://api.example.com"]}
    return json.dumps(
        {"document": doc, "extensionIds": ["acme.gauge"], "mounts": [{**mount, "effects": []}]}
    )


def test_each_mount_gets_a_token_bound_to_user_extension_and_fingerprint():
    op = _ephemeral_ui_op(_mount_result(), "u1")
    assert op is not None
    [mount] = op.args["mounts"]
    assert mount["extensionId"] == "acme.gauge"
    assert mount["connectHosts"] == ["https://api.example.com"]
    args = {"extensionId": "acme.gauge", "uiSha256": op.args["uiSha256"]}
    verify_confirmation(mount["mountToken"], "u1", MOUNT_EXTENSION_OP, args)
    for user, bad in (
        ("u2", args),
        ("u1", {**args, "uiSha256": "0" * 64}),
        ("u1", {**args, "extensionId": "other.ext"}),
    ):
        with pytest.raises(ConfirmTokenError):
            verify_confirmation(mount["mountToken"], user, MOUNT_EXTENSION_OP, bad)


def _alice_id(client) -> str:  # noqa: F811
    """Acteur du dernier tour audité (l'utilisateur authentifié du client de test)."""
    s = next(client.app.dependency_overrides[db.get_session]())
    actor = s.scalars(select(AuditLog.actor_id).where(AuditLog.action == "copilot.turn")).all()
    return actor[-1]


def _confirm_mount(client, token, args, surface="reader"):  # noqa: F811
    return client.post(
        "/v1/copilot/turn",
        json={
            "message": "ok",
            "history": [],
            "mcpToken": "x",
            "currentConfig": {},
            "clientTools": [],
            "surface": surface,
            "confirmWrite": {"name": MOUNT_EXTENSION_OP, "arguments": args, "confirmToken": token},
        },
    )


def test_confirmed_mount_is_verified_returned_and_audited(client, monkeypatch):  # noqa: F811
    _turn(client, monkeypatch, [LLMTurn(text="ok")])  # crée l'utilisateur
    args = {"extensionId": "acme.gauge", "uiSha256": "a" * 64}
    token = sign_confirmation(_alice_id(client), MOUNT_EXTENSION_OP, args)
    r = _confirm_mount(client, token, args)
    assert r.status_code == 200, r.text
    assert r.json()["clientOps"] == [{"op": MOUNT_EXTENSION_OP, "args": args}]
    audit = _audit(client)
    assert audit["confirmedWrite"] == MOUNT_EXTENSION_OP
    assert audit["argsSha256"] == args_sha256(args)


def test_mount_with_a_forged_or_foreign_token_is_refused(client, monkeypatch):  # noqa: F811
    _turn(client, monkeypatch, [LLMTurn(text="ok")])
    args = {"extensionId": "acme.gauge", "uiSha256": "a" * 64}
    foreign = sign_confirmation("someone-else", MOUNT_EXTENSION_OP, args)
    assert _confirm_mount(client, foreign, args).status_code == 403
    mine = sign_confirmation(_alice_id(client), MOUNT_EXTENSION_OP, args)
    swapped = {**args, "extensionId": "evil.ext"}
    assert _confirm_mount(client, mine, swapped).status_code == 403
    # Un jeton d'écriture (create_item) ne vaut pas montage, et inversement.
    write = sign_confirmation(_alice_id(client), "create_item", args)
    assert _confirm_mount(client, write, args).status_code == 403


def test_mount_is_refused_on_a_surface_without_compose_ui(client, monkeypatch):  # noqa: F811
    _turn(client, monkeypatch, [LLMTurn(text="ok")])
    args = {"extensionId": "acme.gauge", "uiSha256": "a" * 64}
    token = sign_confirmation(_alice_id(client), MOUNT_EXTENSION_OP, args)
    off = next(s for s, caps in SURFACES.items() if not caps.compose_ui)
    assert _confirm_mount(client, token, args, surface=off).status_code == 403


def test_llm_cannot_call_the_mount_name(client, monkeypatch):  # noqa: F811
    forged = ToolCall(id="f1", name=MOUNT_EXTENSION_OP, arguments={"extensionId": "x"})
    body, provider = _turn(
        client, monkeypatch, [LLMTurn(text="", tool_calls=[forged]), LLMTurn(text="fini")]
    )
    assert body == {"reply": "fini", "clientOps": []}
    tool_msgs = [m for m in provider.calls[1] if m["role"] == "tool"]
    assert tool_msgs and "reserved" in tool_msgs[-1]["content"]


# --- B13 : « Enregistrer comme application » hors builder (ADR 0043 § 5) ---
def _save_as(client, monkeypatch, message="tableau des incidents"):  # noqa: F811
    body, _ = _turn(
        client, monkeypatch, [LLMTurn(text="voici", tool_calls=[_compose(_DOC)])], message=message
    )
    return body["clientOps"][0]["args"]


def _confirm(client, write, surface="reader"):  # noqa: F811
    return client.post(
        "/v1/copilot/turn",
        json={
            "message": "ok",
            "history": [],
            "mcpToken": "x",
            "currentConfig": {},
            "clientTools": [],
            "surface": surface,
            "confirmWrite": write,
        },
    )


def test_relayed_document_carries_a_signed_create_item_proposal(client, monkeypatch):  # noqa: F811
    args = _save_as(client, monkeypatch)
    save = args["saveAs"]
    assert save["name"] == "create_item"
    assert save["arguments"] == {
        "kind": "dashboard",
        "title": "tableau des incidents",
        "config": args["document"],
    }
    verify_confirmation(save["confirmToken"], _alice_id(client), "create_item", save["arguments"])


def test_reader_confirms_the_save_and_the_dashboard_is_created(client, monkeypatch):  # noqa: F811
    save = _save_as(client, monkeypatch)["saveAs"]
    r = _confirm(client, save)
    assert r.status_code == 200, r.text
    [op] = r.json()["clientOps"]
    assert op["op"] == "openCreatedItem" and op["args"]["resourceType"] == "dashboard"
    audit = _audit(client)
    assert audit["confirmedWrite"] == "create_item"
    assert audit["argsSha256"] == args_sha256(save["arguments"])


def test_save_audit_links_the_created_app_to_the_rendered_document(client, monkeypatch):  # noqa: F811
    """P01 : la conversion est traçable de bout en bout. L'audit du tour de confirmation porte le
    `uiSha256` du document rendu (celui du tour d'origine) ; l'appel MCP `create_item` du même tour
    est audité (même `turnId`)."""
    rendered = _save_as(client, monkeypatch)
    assert _confirm(client, rendered["saveAs"]).status_code == 200
    turn = _audit(client)
    assert turn["uiSha256"] == rendered["uiSha256"]
    s = next(client.app.dependency_overrides[db.get_session]())
    calls = s.scalars(
        select(AuditLog).where(
            AuditLog.action == "mcp.tool_call", AuditLog.object_id == "create_item"
        )
    ).all()
    assert [c.payload.get("turnId") for c in calls] == [turn["turnId"]]


def test_reader_save_refuses_tampered_or_other_writes(client, monkeypatch):  # noqa: F811
    save = _save_as(client, monkeypatch)
    save = save["saveAs"]
    tampered = {**save, "arguments": {**save["arguments"], "title": "autre"}}
    assert _confirm(client, tampered).status_code == 403
    # Le lecteur n'admet create_item que pour un dashboard, avec ces seules clés.
    alice = _alice_id(client)
    for arguments in (
        {**save["arguments"], "kind": "app"},
        {**save["arguments"], "template": "x"},
    ):
        write = {
            "name": "create_item",
            "arguments": arguments,
            "confirmToken": sign_confirmation(alice, "create_item", arguments),
        }
        r = _confirm(client, write)
        assert r.status_code == 403 and "hors de la surface" in r.json()["detail"]
    form = {"name": "create_form_app", "arguments": save["arguments"]}
    form["confirmToken"] = sign_confirmation(alice, "create_form_app", form["arguments"])
    assert _confirm(client, form).status_code == 403


def test_save_is_refused_on_a_read_only_surface_without_compose_ui(client, monkeypatch):  # noqa: F811
    save = _save_as(client, monkeypatch)["saveAs"]
    assert _confirm(client, save, surface="map_editor").status_code == 403
