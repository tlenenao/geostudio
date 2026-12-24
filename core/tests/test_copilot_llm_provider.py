# SPDX-License-Identifier: Apache-2.0
import json

import httpx
import pytest

from app.copilot.llm_provider import (
    FakeLLMProvider,
    LLMTurn,
    OpenAICompatibleLLMProvider,
    ToolCall,
    get_llm_provider,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _provider_on(handler) -> OpenAICompatibleLLMProvider:
    """Fournisseur câblé sur un transport factice : `chat` est asynchrone
    (l'échéance du tour doit pouvoir l'annuler, cf.
    test_copilot_routes.py), donc plus de `httpx.post` module-level à
    remplacer — on injecte le client, même couture que McpLoopbackSession."""
    return OpenAICompatibleLLMProvider(
        api_url="https://example/v1/chat",
        api_key="test-key",
        model="gpt-4o-mini",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


@pytest.mark.anyio
async def test_fake_provider_returns_scripted_responses_in_order():
    provider = FakeLLMProvider(
        responses=[
            LLMTurn(
                text="", tool_calls=[ToolCall(id="1", name="search_catalog", arguments={"q": "x"})]
            ),
            LLMTurn(text="Voici le résultat."),
        ]
    )
    first = await provider.chat(messages=[], tools=[])
    assert first.tool_calls[0].name == "search_catalog"
    second = await provider.chat(messages=[], tools=[])
    assert second.text == "Voici le résultat."


@pytest.mark.anyio
async def test_fake_provider_repeats_last_response_once_exhausted():
    provider = FakeLLMProvider(responses=[LLMTurn(text="unique")])
    await provider.chat(messages=[], tools=[])
    again = await provider.chat(messages=[], tools=[])
    assert again.text == "unique"


def test_get_llm_provider_defaults_to_fake(monkeypatch):
    monkeypatch.delenv("CORE_LLM_PROVIDER", raising=False)
    provider = get_llm_provider()
    assert isinstance(provider, FakeLLMProvider)


def test_get_llm_provider_rejects_unknown_kind(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "not-a-real-provider")
    with pytest.raises(ValueError, match="unknown CORE_LLM_PROVIDER"):
        get_llm_provider()


@pytest.mark.anyio
async def test_openai_compatible_provider_parses_tool_calls():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        import json as json_module

        assert json_module.loads(request.content)["model"] == "gpt-4o-mini"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "function": {
                                        "name": "search_catalog",
                                        "arguments": '{"q": "incidents"}',
                                    },
                                }
                            ],
                        },
                    }
                ],
            },
        )

    turn = await _provider_on(handler).chat(messages=[{"role": "user", "content": "hi"}], tools=[])
    assert turn.tool_calls == [
        ToolCall(id="call_1", name="search_catalog", arguments={"q": "incidents"})
    ]


@pytest.mark.anyio
async def test_openai_compatible_provider_sends_tools_in_openai_shape():
    """Les outils sont déclarés côté MCP/shell en forme {name, description,
    inputSchema} ; l'API chat-completions attend {name, description,
    parameters}. Un `inputSchema` laissé tel quel fait rejeter la requête
    (400) par un vrai fournisseur, à chaque tour (il y a toujours au moins
    les 6 outils MCP de l'allowlist)."""
    import json as json_module

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json_module.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    input_schema = {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}
    await _provider_on(handler).chat(
        messages=[{"role": "user", "content": "hi"}],
        tools=[{"name": "search_catalog", "description": "Cherche.", "inputSchema": input_schema}],
    )

    tool = captured["payload"]["tools"][0]
    assert tool["type"] == "function"
    assert tool["function"]["name"] == "search_catalog"
    assert tool["function"]["description"] == "Cherche."
    assert tool["function"]["parameters"] == input_schema
    assert "inputSchema" not in json_module.dumps(captured["payload"])


@pytest.mark.anyio
async def test_openai_compatible_provider_blocks_ssrf_target_when_unguarded():
    # http_client=None : chemin réellement emprunté en production, celui
    # que get_llm_provider() construit.
    provider = OpenAICompatibleLLMProvider(
        api_url="http://169.254.169.254/latest/meta-data/",
        api_key="test-key",
        model="gpt-4o-mini",
    )
    from app.copilot.egress import EgressBlockedError

    with pytest.raises(EgressBlockedError):
        await provider.chat(messages=[], tools=[])


@pytest.mark.anyio
async def test_openai_compatible_provider_tolerates_tools_without_description_or_schema():
    import json as json_module

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json_module.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    await _provider_on(handler).chat(messages=[], tools=[{"name": "addWidget"}])

    tool = captured["payload"]["tools"][0]["function"]
    assert tool == {
        "name": "addWidget",
        "description": "",
        "parameters": {"type": "object", "properties": {}},
    }


# ─── REV-543 : flux mot à mot des jetons ─────────────────────────────────────────────────


def _sse(*chunks: dict | str) -> bytes:
    return "".join(
        f"data: {c if isinstance(c, str) else json.dumps(c)}\n\n" for c in chunks
    ).encode()


@pytest.mark.anyio
async def test_streamed_chat_emits_each_token_and_reassembles_tool_calls():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        delta = lambda **d: {"choices": [{"index": 0, "delta": d}]}  # noqa: E731
        body = _sse(
            delta(role="assistant", content="Bon"),
            delta(content="jour"),
            delta(tool_calls=[{"index": 0, "id": "c1", "function": {"name": "list_items"}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": '{"q": '}}]),
            delta(tool_calls=[{"index": 0, "function": {"arguments": '"x"}'}}]),
            delta(tool_calls=[{"index": 1, "id": "c2", "function": {"name": "b"}}]),
            {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 4}},
            "[DONE]",
        )
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    tokens: list[str] = []

    async def on_token(t: str) -> None:
        tokens.append(t)

    turn = await _provider_on(handler).chat([], [], on_token=on_token)
    assert seen["stream"] is True
    assert seen["stream_options"] == {"include_usage": True}
    assert tokens == ["Bon", "jour"]
    assert turn.text == "Bonjour"
    assert [(c.id, c.name, c.arguments) for c in turn.tool_calls] == [
        ("c1", "list_items", {"q": "x"}),
        ("c2", "b", {}),
    ]
    assert (turn.prompt_tokens, turn.completion_tokens, turn.model) == (11, 4, "gpt-4o-mini")


@pytest.mark.anyio
async def test_streamed_chat_raises_on_http_error():
    provider = _provider_on(lambda r: httpx.Response(500, content=b"boom"))

    async def on_token(t: str) -> None:
        pass

    with pytest.raises(httpx.HTTPStatusError):
        await provider.chat([], [], on_token=on_token)


@pytest.mark.anyio
@pytest.mark.parametrize("status", [400, 422])
async def test_streamed_chat_falls_back_to_unstreamed_when_provider_rejects_stream(status):
    """Mistral, vieux vLLM/Ollama : `stream_options` inconnu → 4xx. Le tour
    doit aboutir en rejouant une fois sans flux, pas rendre 502."""
    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        payloads.append(payload)
        if "stream_options" in payload:
            return httpx.Response(status, json={"detail": "extra_forbidden"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 1},
            },
        )

    async def on_token(t: str) -> None:
        pass

    turn = await _provider_on(handler).chat([], [], on_token=on_token)
    assert (turn.text, turn.prompt_tokens, turn.completion_tokens) == ("ok", 3, 1)
    assert len(payloads) == 2
    assert "stream" not in payloads[1]


@pytest.mark.anyio
async def test_unstreamed_chat_does_not_ask_for_a_stream():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert (await _provider_on(handler).chat([], [])).text == "ok"
    assert "stream" not in seen


@pytest.mark.anyio
async def test_streamed_tool_calls_without_index_are_distinct_calls():
    """Ollama : appels entiers sans `index`, `arguments` déjà objet."""

    def handler(request: httpx.Request) -> httpx.Response:
        calls = [
            {"function": {"name": "a", "arguments": {"x": 1}}},
            {"function": {"name": "b", "arguments": {}}},
        ]
        body = _sse({"choices": [{"delta": {"tool_calls": calls}}]}, "[DONE]")
        return httpx.Response(200, content=body)

    async def on_token(t: str) -> None:
        pass

    turn = await _provider_on(handler).chat([], [], on_token=on_token)
    assert [(c.name, c.arguments) for c in turn.tool_calls] == [("a", {"x": 1}), ("b", {})]
