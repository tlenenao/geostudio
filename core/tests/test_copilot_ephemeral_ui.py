# SPDX-License-Identifier: Apache-2.0
"""Relais `compose_ui` -> opération client réservée `renderEphemeralUi` (ADR 0043 § 2, B10)."""

import pytest
from sqlalchemy import select

from app import db
from app.audit.context import args_sha256
from app.audit.models import AuditLog
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.copilot.llm_provider import LLMTurn, ToolCall
from app.copilot.routes import RENDER_EPHEMERAL_UI_OP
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
