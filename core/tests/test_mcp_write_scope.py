# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: F811  (fixture pytest importée puis reçue en argument)
"""GEO-05 : un agent externe n'écrit via /mcp que s'il porte le scope `mcp:write`."""

import anyio
from mcp.server.auth.provider import AccessToken
from sqlalchemy import select

from app.audit.models import AuditLog
from app.mcp import auth as mcp_auth
from tests.test_mcp_read_only_mode import (  # noqa: F401  (fixture importée)
    app_client,
    call_tool,
    call_tool_expecting_error,
)

APP_CONFIG = {"kind": "app", "layout": {"type": "grid", "items": []}}
CREATE = {"kind": "app", "title": "X", "config": APP_CONFIG}


def _scopes(monkeypatch, scopes: list[str]) -> None:
    async def verify(self, token):
        return AccessToken(
            token=token,
            client_id="external-agent",
            scopes=scopes,
            expires_at=None,
            resource="geostudio-mcp",
            subject="mock-sub",
            claims={
                "sub": "mock-sub",
                "preferred_username": "mockuser",
                "given_name": "Mock",
                "family_name": "User",
            },
        )

    monkeypatch.setattr(mcp_auth.MockTokenVerifier, "verify_token", verify)


def test_write_tool_without_mcp_write_is_refused_and_audited(app_client, monkeypatch):
    _scopes(monkeypatch, ["openid"])
    with app_client:
        error_text = call_tool_expecting_error(app_client, "create_item", CREATE)
    assert "[403]" in error_text and "mcp:write" in error_text
    with app_client.session_factory() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.action == "mcp.tool_call")).all()
    assert any(r.object_id == "create_item" and r.payload["outcome"] == "denied" for r in rows)


def test_read_tool_without_mcp_write_still_answers(app_client, monkeypatch):
    _scopes(monkeypatch, [])
    with app_client:
        result = call_tool(app_client, "list_items", {})
    assert isinstance(result, dict)


def test_write_tool_with_mcp_write_succeeds(app_client, monkeypatch):
    _scopes(monkeypatch, ["openid", "mcp:write"])
    with app_client:
        result = call_tool(app_client, "create_item", CREATE)
    assert result["title"] == "X"


def test_mock_verifier_grants_mcp_write_so_dev_and_e2e_keep_writing():
    token = anyio.run(mcp_auth.MockTokenVerifier().verify_token, "t")
    assert "mcp:write" in token.scopes
