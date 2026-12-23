# SPDX-License-Identifier: Apache-2.0
"""REV-542 : clients natifs Anthropic (`/v1/messages`), Ollama (`/api/chat`) et Mistral.

Fixtures écrites en dur d'après la documentation publique des API, aucun appel réseau ;
à re-vérifier au banc réel (REV-484)."""

import json

import httpx
import pytest

from app.copilot.llm_provider import (
    AnthropicLLMProvider,
    MistralLLMProvider,
    OllamaLLMProvider,
    get_llm_provider,
    instance_api_url,
)
from app.settings import reset_settings

TOOLS = [{"name": "whoami", "description": "Qui suis-je", "inputSchema": {"type": "object"}}]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client(handler, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return httpx.AsyncClient(transport=httpx.MockTransport(wrapped))


def _sse(events: list[dict]) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


# --- Anthropic ---------------------------------------------------------------------------

ANTHROPIC_TOOL_REPLY = {
    "content": [
        {"type": "thinking", "thinking": "", "signature": "sig1"},
        {"type": "text", "text": "Je regarde."},
        {"type": "tool_use", "id": "toolu_1", "name": "whoami", "input": {"x": 1}},
    ],
    "stop_reason": "tool_use",
    "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 2},
}


def _anthropic(handler, seen, **kw) -> AnthropicLLMProvider:
    return AnthropicLLMProvider(
        api_url="https://api.anthropic.test/v1/messages",
        api_key="sk-ant",
        model="claude-opus-5-5",
        http_client=_client(handler, seen),
        **kw,
    )


@pytest.mark.anyio
async def test_anthropic_request_shape_and_tool_loop_replays_native_blocks():
    seen: list[httpx.Request] = []
    replies = iter([ANTHROPIC_TOOL_REPLY, {"content": [{"type": "text", "text": "Fini."}]}])
    provider = _anthropic(lambda r: httpx.Response(200, json=next(replies)), seen, temperature=0.0)
    messages = [
        {"role": "system", "content": "Tu es le copilote."},
        {"role": "user", "content": "Qui suis-je ?"},
    ]
    turn = await provider.chat(messages, TOOLS)
    assert turn.text == "Je regarde."
    assert [(c.id, c.name, c.arguments) for c in turn.tool_calls] == [
        ("toolu_1", "whoami", {"x": 1})
    ]
    assert (turn.prompt_tokens, turn.completion_tokens) == (12, 5)

    first = seen[0]
    assert first.headers["x-api-key"] == "sk-ant"
    assert first.headers["anthropic-version"] == "2026-10-21"
    assert "authorization" not in first.headers
    body = json.loads(first.content)
    assert body["system"] == "Tu es le copilote."
    assert body["messages"] == [{"role": "user", "content": "Qui suis-je ?"}]
    assert body["tools"] == [
        {"name": "whoami", "description": "Qui suis-je", "input_schema": {"type": "object"}}
    ]
    assert body["max_tokens"] > 0
    # Refusé en 400 par l'API 2026-10-21 : la température des générateurs n'est pas envoyée.
    assert "temperature" not in body

    # Tour suivant, historique en forme OpenAI (routes.py) : les blocs natifs (dont la
    # réflexion signée) sont rejoués tels quels, les résultats d'outils groupés en un message.
    messages += [
        {
            "role": "assistant",
            "content": "Je regarde.",
            "tool_calls": [
                {
                    "id": "toolu_1",
                    "type": "function",
                    "function": {"name": "whoami", "arguments": '{"x": 1}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "toolu_1", "content": "alice"},
    ]
    turn2 = await provider.chat(messages, TOOLS)
    assert turn2.text == "Fini." and not turn2.tool_calls
    body2 = json.loads(seen[1].content)
    assert body2["messages"][1] == {"role": "assistant", "content": ANTHROPIC_TOOL_REPLY["content"]}
    assert body2["messages"][2] == {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "alice"}],
    }


@pytest.mark.anyio
async def test_anthropic_rebuilds_tool_use_blocks_it_did_not_produce():
    seen: list[httpx.Request] = []
    provider = _anthropic(lambda r: httpx.Response(200, json={"content": []}), seen)
    await provider.chat(
        [
            {"role": "user", "content": "a"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "t1", "function": {"name": "whoami", "arguments": "{}"}},
                    {"id": "t2", "function": {"name": "whoami", "arguments": '{"y": 2}'}},
                ],
            },
            {"role": "tool", "tool_call_id": "t1", "content": "r1"},
            {"role": "tool", "tool_call_id": "t2", "content": "r2"},
            {"role": "user", "content": "et ensuite ?"},
        ],
        [],
    )
    body = json.loads(seen[0].content)
    assert "tools" not in body
    assert body["messages"][1]["content"] == [
        {"type": "tool_use", "id": "t1", "name": "whoami", "input": {}},
        {"type": "tool_use", "id": "t2", "name": "whoami", "input": {"y": 2}},
    ]
    assert body["messages"][2] == {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "r1"},
            {"type": "tool_result", "tool_use_id": "t2", "content": "r2"},
            {"type": "text", "text": "et ensuite ?"},
        ],
    }


@pytest.mark.anyio
async def test_anthropic_stream_emits_tokens_and_reassembles_tool_input():
    events = [
        {"type": "message_start", "message": {"usage": {"input_tokens": 7, "output_tokens": 1}}},
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "thinking", "thinking": "", "signature": ""},
        },
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "signature_delta", "signature": "sig"},
        },
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Bon"}},
        {
            "type": "content_block_delta",
            "index": 1,
            "delta": {"type": "text_delta", "text": "jour"},
        },
        {
            "type": "content_block_start",
            "index": 2,
            "content_block": {"type": "tool_use", "id": "toolu_9", "name": "whoami", "input": {}},
        },
        {
            "type": "content_block_delta",
            "index": 2,
            "delta": {"type": "input_json_delta", "partial_json": '{"q": '},
        },
        {
            "type": "content_block_delta",
            "index": 2,
            "delta": {"type": "input_json_delta", "partial_json": '"eau"}'},
        },
        {
            "type": "message_delta",
            "delta": {"stop_reason": "tool_use"},
            "usage": {"output_tokens": 9},
        },
        {"type": "message_stop"},
    ]
    seen: list[httpx.Request] = []
    provider = _anthropic(
        lambda r: httpx.Response(
            200, content=_sse(events), headers={"content-type": "text/event-stream"}
        ),
        seen,
    )
    tokens: list[str] = []

    async def on_token(t: str) -> None:
        tokens.append(t)

    turn = await provider.chat([{"role": "user", "content": "x"}], TOOLS, on_token=on_token)
    assert tokens == ["Bon", "jour"]
    assert turn.text == "Bonjour"
    assert turn.tool_calls[0].arguments == {"q": "eau"}
    assert (turn.prompt_tokens, turn.completion_tokens) == (7, 9)
    assert json.loads(seen[0].content)["stream"] is True
    # Les blocs reconstitués du flux sont rejoués au tour suivant (signature comprise).
    assert provider._native["toolu_9"][0] == {
        "type": "thinking",
        "thinking": "",
        "signature": "sig",
    }
    assert provider._native["toolu_9"][2] == {
        "type": "tool_use",
        "id": "toolu_9",
        "name": "whoami",
        "input": {"q": "eau"},
    }


@pytest.mark.anyio
async def test_anthropic_stream_error_event_raises_value_error():
    events = [{"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}]
    provider = _anthropic(
        lambda r: httpx.Response(
            200, content=_sse(events), headers={"content-type": "text/event-stream"}
        ),
        [],
    )

    async def on_token(t: str) -> None:
        pass

    with pytest.raises(ValueError, match="overloaded_error"):
        await provider.chat([{"role": "user", "content": "x"}], [], on_token=on_token)


# --- Ollama ------------------------------------------------------------------------------


def _ollama(handler, seen, **kw) -> OllamaLLMProvider:
    return OllamaLLMProvider(
        api_url="http://ollama.test:11434/api/chat",
        api_key="",
        model="qwen3",
        http_client=_client(handler, seen),
        **kw,
    )


@pytest.mark.anyio
async def test_ollama_native_request_and_response():
    seen: list[httpx.Request] = []
    reply = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "whoami", "arguments": {"q": "eau"}}}],
        },
        "done": True,
        "prompt_eval_count": 11,
        "eval_count": 4,
    }
    provider = _ollama(
        lambda r: httpx.Response(200, json=reply), seen, temperature=0.0, max_tokens=50
    )
    turn = await provider.chat(
        [
            {"role": "user", "content": "a"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c1", "function": {"name": "whoami", "arguments": '{"k": 1}'}}
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "r"},
        ],
        TOOLS,
    )
    assert turn.tool_calls[0].arguments == {"q": "eau"}
    assert (turn.prompt_tokens, turn.completion_tokens) == (11, 4)
    body = json.loads(seen[0].content)
    assert body["stream"] is False  # défaut d'Ollama : flux
    assert body["options"] == {"temperature": 0.0, "num_predict": 50}
    assert "authorization" not in seen[0].headers
    # Ollama attend des arguments objets et le nom de l'outil sur son résultat.
    assert body["messages"][1]["tool_calls"][0]["function"]["arguments"] == {"k": 1}
    assert body["messages"][1]["content"] == ""
    assert body["messages"][2] == {"role": "tool", "content": "r", "tool_name": "whoami"}
    assert body["tools"][0]["function"]["parameters"] == {"type": "object"}


@pytest.mark.anyio
async def test_ollama_ndjson_stream():
    lines = [
        {"message": {"role": "assistant", "content": "Bon"}, "done": False},
        {"message": {"role": "assistant", "content": "jour"}, "done": False},
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "whoami", "arguments": {}}}],
            },
            "done": False,
        },
        {
            "message": {"role": "assistant", "content": ""},
            "done": True,
            "prompt_eval_count": 3,
            "eval_count": 2,
        },
    ]
    content = "\n".join(json.dumps(x) for x in lines).encode()
    seen: list[httpx.Request] = []
    provider = _ollama(
        lambda r: httpx.Response(
            200, content=content, headers={"content-type": "application/x-ndjson"}
        ),
        seen,
    )
    tokens: list[str] = []

    async def on_token(t: str) -> None:
        tokens.append(t)

    turn = await provider.chat([{"role": "user", "content": "x"}], [], on_token=on_token)
    assert tokens == ["Bon", "jour"] and turn.text == "Bonjour"
    assert [c.name for c in turn.tool_calls] == ["whoami"]
    assert (turn.prompt_tokens, turn.completion_tokens) == (3, 2)
    body = json.loads(seen[0].content)
    assert body["stream"] is True and "stream_options" not in body


# --- Mistral -----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_mistral_streams_without_stream_options():
    seen: list[httpx.Request] = []
    chunks = (
        'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
        'data: {"choices":[],"usage":{"prompt_tokens":2,"completion_tokens":1}}\n\n'
        "data: [DONE]\n\n"
    )
    provider = MistralLLMProvider(
        api_url="https://api.mistral.test/v1/chat/completions",
        api_key="k",
        model="mistral-large-latest",
        http_client=_client(
            lambda r: httpx.Response(
                200, content=chunks.encode(), headers={"content-type": "text/event-stream"}
            ),
            seen,
        ),
    )

    async def on_token(t: str) -> None:
        pass

    turn = await provider.chat([{"role": "user", "content": "x"}], [], on_token=on_token)
    assert turn.text == "ok" and turn.prompt_tokens == 2
    assert len(seen) == 1  # pas de rejeu sur 400 : `stream_options` n'est jamais envoyé
    body = json.loads(seen[0].content)
    assert body["stream"] is True and "stream_options" not in body
    assert seen[0].headers["authorization"] == "Bearer k"


# --- Sélection d'instance ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "cls", "url"),
    [
        ("anthropic", AnthropicLLMProvider, "https://api.anthropic.com/v1/messages"),
        ("mistral", MistralLLMProvider, "https://api.mistral.ai/v1/chat/completions"),
    ],
)
def test_get_llm_provider_native_kinds_have_default_urls(monkeypatch, kind, cls, url):
    monkeypatch.setenv("CORE_LLM_PROVIDER", kind)
    monkeypatch.delenv("CORE_LLM_API_URL", raising=False)
    reset_settings()
    try:
        provider = get_llm_provider()
        assert type(provider) is cls and provider._api_url == url and provider._instance
        assert instance_api_url() == url
        # Copies (générateurs, modèle du tenant) : même client natif.
        assert type(provider.with_model("m")) is cls
        assert type(provider.with_params(temperature=0.0, max_tokens=5)) is cls
    finally:
        reset_settings()


def test_get_llm_provider_ollama_requires_url(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "ollama")
    monkeypatch.delenv("CORE_LLM_API_URL", raising=False)
    reset_settings()
    try:
        with pytest.raises(KeyError):  # 503 « non configuré » côté route
            get_llm_provider()
        monkeypatch.setenv("CORE_LLM_API_URL", "http://ollama:11434/api/chat")
        reset_settings()
        assert type(get_llm_provider()) is OllamaLLMProvider
        assert instance_api_url() == "http://ollama:11434/api/chat"
    finally:
        reset_settings()
