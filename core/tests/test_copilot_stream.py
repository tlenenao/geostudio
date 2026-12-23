# SPDX-License-Identifier: Apache-2.0
"""GEO-19 : le tour du copilote est diffusé en SSE (étapes, puis résultat)."""

import asyncio
import contextlib
import json
import time

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.copilot.llm_provider import (
    FakeLLMProvider,
    LLMTurn,
    OpenAICompatibleLLMProvider,
    ToolCall,
)
from app.copilot.mcp_loopback import McpLoopbackError, ToolCallResult
from app.db import make_engine
from app.ratelimit.limiter import route_group
from tests.test_copilot_routes import _make_copilot_app

STREAM = "/v1/copilot/turn/stream"


def _events(raw: str) -> list[tuple[str, dict]]:
    out = []
    for frame in raw.strip().split("\n\n"):
        if frame.startswith(":"):  # commentaire de maintien
            continue
        lines = dict(line.split(": ", 1) for line in frame.splitlines() if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def _body(message: str) -> dict:
    return {"message": message, "history": [], "mcpToken": "x", "currentConfig": {}}


class _FakeMcp:
    """Remplace `McpLoopbackSession` : outils simulés, sans aller-retour /mcp."""

    tools: dict[str, object] = {}

    def __init__(self, mcp_token: str, **_: object) -> None:
        self.turn_id: str | None = None

    async def list_tools(self) -> list[dict]:
        return [{"name": n, "description": "", "inputSchema": {}} for n in self.tools]

    async def call_tool(self, name: str, arguments: dict) -> ToolCallResult:
        result = self.tools[name]
        if isinstance(result, Exception):
            raise result
        return ToolCallResult(str(result), False)

    async def aclose(self) -> None:
        pass


@pytest.fixture()
def harness(core_db, monkeypatch):
    import app.copilot.routes as routes_module

    app = _make_copilot_app(core_db, monkeypatch)
    _FakeMcp.tools = {}
    monkeypatch.setattr(routes_module, "McpLoopbackSession", _FakeMcp)
    engine = make_engine(core_db)

    def script_llm(provider):
        monkeypatch.setattr(routes_module, "get_llm_provider", lambda: provider)

    def audit_payloads() -> list[dict]:
        with engine.connect() as conn:
            rows = conn.execute(
                text("SELECT payload FROM audit_log WHERE action = 'copilot.turn'")
            ).all()
        return [r[0] for r in rows]

    def usage_tokens() -> list[tuple[int, int]]:
        with engine.connect() as conn:
            sql = "SELECT prompt_tokens, completion_tokens FROM llm_usage ORDER BY created_at"
            return [(r[0], r[1]) for r in conn.execute(text(sql)).all()]

    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer mock:alice"
        yield client, app, script_llm, audit_payloads, usage_tokens
    engine.dispose()


def test_stream_emits_a_step_per_tool_then_the_result(harness):
    client, _, script_llm, _, _ = harness
    script_llm(
        FakeLLMProvider(
            [
                LLMTurn(text="", tool_calls=[ToolCall(id="c1", name="list_items", arguments={})]),
                LLMTurn(text="Voici tes items."),
            ]
        )
    )
    _FakeMcp.tools = {"list_items": "[]"}
    resp = client.post(STREAM, json=_body("liste mes items"))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["cache-control"] == "no-cache"
    assert resp.headers["x-accel-buffering"] == "no"
    events = _events(resp.text)
    assert events[0] == ("step", {"tool": "list_items"})
    assert events[-1] == ("result", {"reply": "Voici tes items.", "clientOps": []})


def test_step_is_announced_before_the_tool_runs(harness):
    client, _, script_llm, _, _ = harness
    script_llm(
        FakeLLMProvider(
            [LLMTurn(text="", tool_calls=[ToolCall(id="c1", name="list_items", arguments={})])]
        )
    )
    _FakeMcp.tools = {"list_items": McpLoopbackError("boom")}
    events = _events(client.post(STREAM, json=_body("x")).text)
    assert [kind for kind, _ in events] == ["step", "error"]
    assert events[1][1]["status"] == 502


def test_stream_reports_errors_as_an_event(harness, monkeypatch):
    import app.copilot.routes as routes_module

    client = harness[0]

    def _unconfigured():
        raise ValueError("CORE_LLM_PROVIDER absent")

    # fournisseur non configuré -> 503 dans la route non diffusée
    monkeypatch.setattr(routes_module, "get_llm_provider", _unconfigured)
    kind, data = _events(client.post(STREAM, json=_body("x")).text)[-1]
    assert kind == "error" and data["status"] == 503


@pytest.mark.parametrize(
    ("header", "expected"), [("30", 30), ("Wed, 21 Oct 2026 07:28:00 GMT", None)]
)
def test_stream_error_forwards_a_numeric_retry_after_only(harness, monkeypatch, header, expected):
    """Suivi revue t14 (nit) : un Retry-After en date HTTP ne fait plus échouer l'événement."""
    from fastapi import HTTPException

    import app.copilot.routes as routes_module

    def _throttled():
        raise HTTPException(429, detail="limité", headers={"Retry-After": header})

    monkeypatch.setattr(routes_module, "get_llm_provider", _throttled)
    kind, data = _events(harness[0].post(STREAM, json=_body("x")).text)[-1]
    assert kind == "error" and data["status"] == 429
    assert data.get("retryAfter") == expected


def test_illegible_llm_message_is_a_502_event(harness):
    """Suivi revue t12 : une forme de réponse illisible donne le 502 lisible, pas un 500."""
    client, _, script_llm, _, _ = harness

    def handler(request: httpx.Request) -> httpx.Response:
        message = {"content": "", "tool_calls": [{"function": "whoami"}]}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    script_llm(
        OpenAICompatibleLLMProvider(
            api_url="http://llm.test/v1/chat/completions",
            api_key="",
            model="m",
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
    )
    kind, data = _events(client.post(STREAM, json=_body("x")).text)[-1]
    assert kind == "error" and data["status"] == 502


def test_stream_quota_exhausted_is_a_429_event(harness, monkeypatch):
    client, _, script_llm, audit_payloads, _ = harness
    script_llm(FakeLLMProvider([LLMTurn(text="jamais")]))
    monkeypatch.setenv("CORE_LLM_DAILY_TOKENS", "0")
    kind, data = _events(client.post(STREAM, json=_body("x")).text)[-1]
    assert kind == "error" and data["status"] == 429
    # ErrorCode catalogué, comme le problem+json de la route non diffusée
    assert data["code"] == "quota_quotidien_de_jetons_llm_atteint_pour_cette_organisation"
    assert [p["outcome"] for p in audit_payloads()] == ["error"]


def test_stream_openapi_declares_event_stream(harness):
    _, app, _, _, _ = harness
    spec = app.openapi()["paths"][STREAM]["post"]["responses"]["200"]
    assert "text/event-stream" in spec["content"]


def test_stream_writes_the_turn_audit(harness):
    client, _, script_llm, audit_payloads, _ = harness
    script_llm(FakeLLMProvider([LLMTurn(text="ok")]))
    client.post(STREAM, json=_body("x"))
    assert [p["outcome"] for p in audit_payloads()] == ["ok"]


def test_stream_is_under_the_llm_rate_limit_group():
    import re

    assert route_group(STREAM, "POST", re.compile(r"^$")) == "llm"


def test_stream_emits_tokens_before_the_result(harness):
    """REV-543 : le texte de la réponse arrive mot à mot (événements `token`)."""
    client, _, script_llm, _, _ = harness
    script_llm(FakeLLMProvider([LLMTurn(text="Voici tes items.")]))
    events = _events(client.post(STREAM, json=_body("x")).text)
    assert events == [
        ("token", {"text": "Voici tes items."}),
        ("result", {"reply": "Voici tes items.", "clientOps": []}),
    ]


def test_unstreamed_route_never_asks_for_tokens(harness):
    client, _, script_llm, _, _ = harness
    seen: list[object] = []

    class _Records:
        async def chat(self, messages, tools, on_token=None) -> LLMTurn:
            seen.append(on_token)
            return LLMTurn(text="ok")

    script_llm(_Records())
    assert client.post("/v1/copilot/turn", json=_body("x")).json()["reply"] == "ok"
    assert seen == [None]


class _HangsAfterFirstTurn:
    """Premier tour : un appel d'outil (jetons comptés) ; second : bloque jusqu'à annulation."""

    def __init__(self) -> None:
        self.cancelled = False
        self.calls = 0

    async def chat(self, messages, tools, on_token=None) -> LLMTurn:
        self.calls += 1
        if self.calls == 1:
            return LLMTurn(
                text="",
                tool_calls=[ToolCall(id="c1", name="list_items", arguments={})],
                prompt_tokens=7,
                model="m",
            )
        assert on_token is not None
        await on_token("Je cherche")  # REV-548 : jetons reçus avant la coupure
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        raise AssertionError("jamais atteint")


@pytest.mark.parametrize("spec", ["2.3", "2.4"])
def test_disconnect_cancels_the_turn_but_keeps_quota_and_audit(harness, monkeypatch, spec):
    """P8 : à la déconnexion, le tour est annulé ; quota consommé et audit sont écrits —
    et la réponse attend cet audit (session encore ouverte), même lent."""
    import app.copilot.routes as routes_module

    client, app, script_llm, audit_payloads, usage_tokens = harness
    real_audit = routes_module._write_turn_audit

    def slow_audit(*args):
        time.sleep(0.5)
        real_audit(*args)

    monkeypatch.setattr(routes_module, "_write_turn_audit", slow_audit)
    provider = _HangsAfterFirstTurn()
    script_llm(provider)
    _FakeMcp.tools = {"list_items": "[]"}
    body = json.dumps(_body("x")).encode()

    async def drive() -> list[bytes]:
        chunks: list[bytes] = []
        first_frame = anyio.Event()
        body_sent = False

        async def receive() -> dict:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await first_frame.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            if first_frame.is_set():  # client parti
                if (
                    spec == "2.3"
                ):  # uvicorn : send silencieux, l'annulation vient de http.disconnect
                    return
                raise OSError("client disconnected")  # ASGI 2.4 : l'envoi échoue
            if message["type"] == "http.response.body" and message.get("body"):
                chunks.append(message["body"])
                first_frame.set()

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": spec},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": STREAM,
            "raw_path": STREAM.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": [
                (b"authorization", b"Bearer mock:alice"),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }
        # Bien en deçà des 60 s du fournisseur bloqué ; l'OSError de l'envoi remonte au serveur.
        with anyio.fail_after(10), contextlib.suppress(OSError):
            await app(scope, receive, send)
        return chunks

    chunks = client.portal.call(drive)
    events = _events(b"".join(chunks).decode())
    assert events[0] == ("step", {"tool": "list_items"})
    assert all(e == ("token", {"text": "Je cherche"}) for e in events[1:])
    assert provider.cancelled
    # REV-548 : l'appel interrompu n'a pas rapporté d'usage ; il est estimé (prompt envoyé,
    # jetons déjà reçus) plutôt que perdu.
    prompt, completion = zip(*usage_tokens(), strict=True)
    assert prompt[0] == 7 and completion[0] == 0
    assert prompt[1] > 0 and completion[1] > 0
    assert [p["outcome"] for p in audit_payloads()] == ["cancelled"]


# ─── Suivi revue t14 (Minor 5) : usage et audit dans des transactions distinctes ─────────


def _db(core_db):
    from app.db import init_db, make_session_factory
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    engine = make_engine(core_db)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="sub-usage",
            username="usage",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        s.expunge(user)
    return engine, factory, tenant.id, user


def _count(engine, sql: str) -> int:
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar_one()


def test_turn_audit_never_commits_the_request_session(core_db):
    """L'audit passe par sa propre session : une ligne en attente dans la session de la requête
    n'est ni validée ni perdue par lui (elle suit le sort de sa propre transaction)."""
    import app.copilot.routes as routes_module
    from app.copilot.governance import record_usage
    from app.copilot.routes import CopilotTurnRequest

    engine, factory, tenant_id, user = _db(core_db)
    try:
        with factory() as request_session:
            turn = LLMTurn(text="", tool_calls=[], prompt_tokens=3, model="m")
            record_usage(request_session, tenant_id, user.id, "builder", turn)  # flush, pas commit
            body = CopilotTurnRequest(**_body("x"))
            routes_module._write_turn_audit(request_session, user, body, [], "ok", "turn-1")
            request_session.rollback()
        assert _count(engine, "SELECT count(*) FROM llm_usage") == 0
        assert _count(engine, "SELECT count(*) FROM audit_log WHERE action = 'copilot.turn'") == 1
    finally:
        engine.dispose()


def test_usage_is_committed_even_if_the_turn_is_cancelled_mid_record(core_db, monkeypatch):
    """Une annulation tombée entre l'écriture de la consommation et son commit ne laisse plus
    de ligne en attente : les deux s'exécutent dans le même fil, mené à son terme."""
    import app.copilot.routes as routes_module
    from app.copilot import governance

    engine, factory, tenant_id, user = _db(core_db)
    real_record = governance.record_usage

    def slow_record(*args):
        real_record(*args)
        time.sleep(0.3)  # l'annulation arrive ici, avant le commit

    monkeypatch.setattr(governance, "record_usage", slow_record)
    turn = LLMTurn(text="", tool_calls=[], prompt_tokens=5, model="m")

    async def drive() -> None:
        with factory() as session:
            task = asyncio.ensure_future(
                routes_module._in_thread_to_completion(
                    routes_module._record_usage_and_commit,
                    session,
                    tenant_id,
                    user.id,
                    "builder",
                    turn,
                )
            )
            await asyncio.sleep(0.1)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            session.rollback()  # fin de portée de la requête annulée

    try:
        asyncio.run(drive())
        assert _count(engine, "SELECT count(*) FROM llm_usage") == 1
    finally:
        engine.dispose()
