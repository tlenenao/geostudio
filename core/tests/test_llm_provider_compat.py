# SPDX-License-Identifier: Apache-2.0
"""Formes de réponse des fournisseurs « OpenAI-compatibles » (Ollama, Mistral, segments).

Fixtures écrites en dur, aucun appel réseau. Formes : documentation publique d'Ollama
(`/api/chat`, `arguments` en objet), de Mistral (`tool_calls` parfois sans `id`) et contenu
segmenté `[{"type": "text", ...}]` de la spec chat-completions ; à re-vérifier au banc réel."""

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
        assert calls[0].id == "call_0"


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
