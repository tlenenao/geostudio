# SPDX-License-Identifier: Apache-2.0
"""Formes de réponse des fournisseurs « OpenAI-compatibles » (Ollama, Mistral, segments).

Fixtures écrites en dur, aucun appel réseau. Formes : documentation publique d'Ollama
(`/api/chat`, `arguments` en objet), de Mistral (`tool_calls` parfois sans `id`) et contenu
segmenté `[{"type": "text", ...}]` de la spec chat-completions ; à re-vérifier au banc réel."""

import re

import httpx
import pytest

from app.copilot.llm_provider import OpenAICompatibleLLMProvider, parse_chat_message

CASES = {
    "openai": {
        "content": None,
        "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "whoami", "arguments": "{}"}}
        ],
    },
    "ollama-arguments-objet": {
        "content": "",
        "tool_calls": [
            {"id": "c1", "function": {"name": "search_catalog", "arguments": {"q": "eau"}}}
        ],
    },
    "mistral-sans-id": {
        "content": "",
        "tool_calls": [{"function": {"name": "whoami", "arguments": "{}"}}],
    },
    "segments": {"content": [{"type": "text", "text": "Bon"}, {"type": "text", "text": "jour"}]},
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("name", CASES)
def test_parse_variants(name):
    text, calls = parse_chat_message(CASES[name])
    assert isinstance(text, str)
    for c in calls:
        assert c.id and c.name and isinstance(c.arguments, dict)
    if name == "segments":
        assert text == "Bonjour"
    if name == "ollama-arguments-objet":
        assert calls[0].arguments == {"q": "eau"}
    if name == "mistral-sans-id":
        assert re.fullmatch(r"[a-zA-Z0-9]{9}", calls[0].id)


def test_fallback_ids_are_unique_per_call():
    ids = {parse_chat_message(CASES["mistral-sans-id"])[1][0].id for _ in range(20)}
    assert len(ids) == 20


ILLEGIBLE = {
    "message-non-dict": ["x"],
    "tool_calls-non-liste": {"content": "", "tool_calls": {"a": 1}},
    "tc-non-dict": {"content": "", "tool_calls": ["x"]},
    "function-non-dict": {"content": "", "tool_calls": [{"function": "whoami"}]},
    "name-absent": {"content": "", "tool_calls": [{"function": {"arguments": "{}"}}]},
    "arguments-liste": {"tool_calls": [{"function": {"name": "w", "arguments": "[1]"}}]},
    "arguments-nombre": {"tool_calls": [{"function": {"name": "w", "arguments": "5"}}]},
    "content-nombre": {"content": 5},
}


@pytest.mark.parametrize("name", ILLEGIBLE)
def test_illegible_shapes_raise_value_error(name):
    # ValueError -> 502 lisible dans la route du copilote (et son flux SSE), jamais un 500.
    with pytest.raises(ValueError):
        parse_chat_message(ILLEGIBLE[name])


@pytest.mark.anyio
async def test_provider_handles_object_arguments_end_to_end():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": CASES["ollama-arguments-objet"]}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    provider = OpenAICompatibleLLMProvider(
        api_url="http://llm.test/v1/chat/completions",
        api_key="",
        model="m",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    turn = await provider.chat([{"role": "user", "content": "x"}], [])
    assert turn.tool_calls[0].arguments == {"q": "eau"} and turn.prompt_tokens == 3
