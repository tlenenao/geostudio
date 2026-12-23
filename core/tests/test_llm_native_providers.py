# SPDX-License-Identifier: Apache-2.0
"""REV-542 : clients natifs Anthropic (Messages API), Mistral et Ollama (`/api/chat`).

Fixtures écrites d'après la documentation publique de chaque API, aucun appel réseau ;
les historiques arrivent au format chat-completions construit par `copilot.routes`."""

import json

import httpx
import pytest

from app.copilot import governance
from app.copilot.llm_provider import (
    AnthropicLLMProvider,
    MistralLLMProvider,
    OllamaLLMProvider,
    OpenAICompatibleLLMProvider,
    ToolCall,
    get_llm_provider,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


TOOLS = [{"name": "search_catalog", "description": "Cherche", "inputSchema": {"type": "object"}}]

# Historique d'un tour d'outil, tel que copilot.routes le réinjecte.
HISTORY = [
    {"role": "system", "content": "Tu es le copilote."},
    {"role": "user", "content": "Trouve l'eau"},
    {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "toolu_1",
                "type": "function",
                "function": {"name": "search_catalog", "arguments": '{"q": "eau"}'},
            },
            {
                "id": "toolu_2",
                "type": "function",
                "function": {"name": "whoami", "arguments": "{}"},
            },
        ],
    },
    {"role": "tool", "tool_call_id": "toolu_1", "content": "3 items"},
    {"role": "tool", "tool_call_id": "toolu_2", "content": "alice"},
]


def _on(cls, handler, **kw):
    return cls(
        api_url="https://llm.example/v1/x",
        api_key="k",
        model="m",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        **kw,
    )


def _stream_response(lines: list[str], content_type: str) -> httpx.Response:
    return httpx.Response(
        200, headers={"content-type": content_type}, content="\n".join(lines).encode()
    )


async def _collect(provider, messages, tools):
    tokens: list[str] = []

    async def on_token(piece: str) -> None:
        tokens.append(piece)

    turn = await provider.chat_stream(messages, tools, on_token)
    return turn, tokens


# ---------------------------------------------------------------- Anthropic


@pytest.mark.anyio
async def test_anthropic_chat_converts_history_tools_and_reads_tool_use():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = request.headers
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Je cherche."},
                    {"type": "tool_use", "id": "toolu_9", "name": "search_catalog", "input": {}},
                ],
                "usage": {"input_tokens": 12, "output_tokens": 5},
            },
        )

    turn = await _on(AnthropicLLMProvider, handler).chat(HISTORY, TOOLS)

    h = captured["headers"]
    assert h["x-api-key"] == "k" and h["anthropic-version"] == "2023-06-01"
    assert "authorization" not in h
    p = captured["payload"]
    assert p["system"] == "Tu es le copilote."
    assert p["max_tokens"] > 0  # obligatoire côté Anthropic
    assert p["tools"] == [
        {"name": "search_catalog", "description": "Cherche", "input_schema": {"type": "object"}}
    ]
    assert p["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "Trouve l'eau"}]},
        {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "search_catalog",
                    "input": {"q": "eau"},
                },
                {"type": "tool_use", "id": "toolu_2", "name": "whoami", "input": {}},
            ],
        },
        # Les deux résultats fusionnés dans un seul message user (rôles alternés exigés).
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "toolu_1", "content": "3 items"},
                {"type": "tool_result", "tool_use_id": "toolu_2", "content": "alice"},
            ],
        },
    ]
    assert turn.text == "Je cherche."
    assert turn.tool_calls == [ToolCall(id="toolu_9", name="search_catalog", arguments={})]
    assert (turn.prompt_tokens, turn.completion_tokens) == (12, 5)


def _sse(*events: dict) -> list[str]:
    lines: list[str] = []
    for e in events:
        lines += [f"event: {e['type']}", f"data: {json.dumps(e)}", ""]
    return lines


@pytest.mark.anyio
async def test_anthropic_stream_relays_text_and_reassembles_tool_input():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return _stream_response(
            _sse(
                {"type": "message_start", "message": {"usage": {"input_tokens": 20}}},
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text"}},
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "Je "},
                },
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "cherche."},
                },
                {
                    "type": "content_block_start",
                    "index": 1,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_3",
                        "name": "search_catalog",
                        "input": {},
                    },
                },
                {
                    "type": "content_block_delta",
                    "index": 1,
                    "delta": {"type": "input_json_delta", "partial_json": '{"q": '},
                },
                {
                    "type": "content_block_delta",
                    "index": 1,
                    "delta": {"type": "input_json_delta", "partial_json": '"eau"}'},
                },
                {"type": "message_delta", "delta": {}, "usage": {"output_tokens": 7}},
                {"type": "message_stop"},
            ),
            "text/event-stream",
        )

    turn, tokens = await _collect(_on(AnthropicLLMProvider, handler), HISTORY[:2], TOOLS)
    assert captured["payload"]["stream"] is True
    assert tokens == ["Je ", "cherche."]
    assert turn.text == "Je cherche."
    assert turn.tool_calls == [
        ToolCall(id="toolu_3", name="search_catalog", arguments={"q": "eau"})
    ]
    assert (turn.prompt_tokens, turn.completion_tokens) == (20, 7)


@pytest.mark.anyio
async def test_anthropic_stream_error_event_is_a_readable_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return _stream_response(
            _sse({"type": "error", "error": {"type": "overloaded_error", "message": "x"}}),
            "text/event-stream",
        )

    with pytest.raises(ValueError, match="overloaded_error"):
        await _collect(_on(AnthropicLLMProvider, handler), HISTORY[:2], [])


# ---------------------------------------------------------------- Ollama


@pytest.mark.anyio
async def test_ollama_chat_uses_native_shape():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"function": {"name": "whoami", "arguments": {}}}],
                },
                "done": True,
                "prompt_eval_count": 30,
                "eval_count": 4,
            },
        )

    provider = _on(OllamaLLMProvider, handler).with_params(temperature=0.0, max_tokens=99)
    turn = await provider.chat(HISTORY, TOOLS)

    p = captured["payload"]
    assert p["stream"] is False  # Ollama diffuse par défaut
    assert p["options"] == {"temperature": 0.0, "num_predict": 99}
    assert "temperature" not in p and "max_tokens" not in p
    assistant = p["messages"][2]
    assert assistant["tool_calls"][0]["function"]["arguments"] == {"q": "eau"}  # objet, pas chaîne
    assert assistant["content"] == ""
    assert p["messages"][3]["tool_name"] == "search_catalog"
    assert p["messages"][4]["tool_name"] == "whoami"
    assert turn.tool_calls[0].name == "whoami"
    assert (turn.prompt_tokens, turn.completion_tokens) == (30, 4)


@pytest.mark.anyio
async def test_ollama_stream_reads_ndjson():
    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream"] is True
        chunks = [
            {"message": {"content": "Bon"}, "done": False},
            {"message": {"content": "jour"}, "done": False},
            {
                "message": {
                    "content": "",
                    "tool_calls": [{"function": {"name": "whoami", "arguments": {}}}],
                },
                "done": False,
            },
            {"message": {"content": ""}, "done": True, "prompt_eval_count": 8, "eval_count": 3},
        ]
        return _stream_response([json.dumps(c) for c in chunks], "application/x-ndjson")

    turn, tokens = await _collect(_on(OllamaLLMProvider, handler), HISTORY[:2], TOOLS)
    assert tokens == ["Bon", "jour"]
    assert turn.text == "Bonjour"
    assert [c.name for c in turn.tool_calls] == ["whoami"]
    assert (turn.prompt_tokens, turn.completion_tokens) == (8, 3)


@pytest.mark.anyio
async def test_ollama_stream_error_line_is_a_readable_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return _stream_response([json.dumps({"error": "model not found"})], "application/x-ndjson")

    with pytest.raises(ValueError, match="model not found"):
        await _collect(_on(OllamaLLMProvider, handler), HISTORY[:2], [])


# ---------------------------------------------------------------- Mistral


@pytest.mark.anyio
async def test_mistral_stream_omits_stream_options():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return _stream_response(
            [
                "data: " + json.dumps({"choices": [{"delta": {"content": "ok"}}]}),
                "data: "
                + json.dumps(
                    {"choices": [], "usage": {"prompt_tokens": 2, "completion_tokens": 1}}
                ),
                "data: [DONE]",
            ],
            "text/event-stream",
        )

    turn, tokens = await _collect(_on(MistralLLMProvider, handler), HISTORY[:2], [])
    assert captured["payload"]["stream"] is True
    assert "stream_options" not in captured["payload"]  # hors schéma Mistral
    assert tokens == ["ok"] and (turn.prompt_tokens, turn.completion_tokens) == (2, 1)


# ---------------------------------------------------------------- fabrique et gouvernance


@pytest.mark.parametrize(
    ("kind", "cls", "url"),
    [
        ("anthropic", AnthropicLLMProvider, "https://api.anthropic.com/v1/messages"),
        ("mistral", MistralLLMProvider, "https://api.mistral.ai/v1/chat/completions"),
    ],
)
def test_factory_defaults_hosted_api_url(monkeypatch, kind, cls, url):
    monkeypatch.setenv("CORE_LLM_PROVIDER", kind)
    monkeypatch.delenv("CORE_LLM_API_URL", raising=False)
    provider = get_llm_provider()
    assert type(provider) is cls
    assert provider._api_url == url


def test_factory_ollama_requires_api_url(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "ollama")
    monkeypatch.delenv("CORE_LLM_API_URL", raising=False)
    with pytest.raises(KeyError):
        get_llm_provider()
    monkeypatch.setenv("CORE_LLM_API_URL", "http://ollama:11434/api/chat")
    assert type(get_llm_provider()) is OllamaLLMProvider


@pytest.mark.parametrize("cls", [AnthropicLLMProvider, MistralLLMProvider, OllamaLLMProvider])
def test_tenant_model_and_generator_params_keep_the_native_class(cls):
    """governance.resolve_provider applique with_model / with_params : la classe native doit
    survivre (sinon le copilote parle OpenAI à une API qui ne le comprend pas)."""
    provider = cls(api_url="https://x", api_key="", model="a")
    assert isinstance(provider, OpenAICompatibleLLMProvider)
    assert type(provider.with_model("b")) is cls
    assert type(provider.with_params(temperature=0.0, max_tokens=10)) is cls


class _NoRowSession:
    def get(self, *_a, **_k):
        return None


@pytest.mark.parametrize(
    ("kind", "host"), [("anthropic", "api.anthropic.com"), ("mistral", "api.mistral.ai")]
)
def test_effective_provider_host_shows_native_default_host(monkeypatch, kind, host):
    """SEC-22 : l'utilisateur voit l'hôte réel, même quand l'URL est celle par défaut."""
    monkeypatch.setenv("CORE_LLM_PROVIDER", kind)
    monkeypatch.delenv("CORE_LLM_API_URL", raising=False)
    assert governance.effective_provider_host(_NoRowSession(), "t") == host  # type: ignore[arg-type]
