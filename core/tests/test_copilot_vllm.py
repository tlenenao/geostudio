# SPDX-License-Identifier: Apache-2.0
"""D7b : un vLLM auto-hébergé (API compatible OpenAI) est utilisable comme fournisseur du
copilote ; l'exception d'egress est bornée à l'hôte exact de CORE_LLM_API_URL."""

import asyncio
import json

import httpx
import pytest

from app.copilot import egress
from app.copilot.llm_provider import OpenAICompatibleLLMProvider, get_llm_provider
from app.settings import reset_settings

VLLM_TOOL_REPLY = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "model": "Qwen/Qwen2.5-7B-Instruct",
    "choices": [
        {
            "index": 0,
            "finish_reason": "tool_calls",
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "chatcmpl-tool-9f2",
                        "type": "function",
                        "function": {"name": "list_items", "arguments": '{"type": "map"}'},
                    }
                ],
            },
        }
    ],
    "usage": {"prompt_tokens": 812, "completion_tokens": 21, "total_tokens": 833},
}


def test_vllm_tool_call_reply_is_parsed():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=VLLM_TOOL_REPLY)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OpenAICompatibleLLMProvider(
        api_url="http://vllm:8000/v1/chat/completions",
        api_key="",
        model="Qwen/Qwen2.5-7B-Instruct",
        http_client=client,
    )
    turn = asyncio.run(
        provider.chat(
            [{"role": "user", "content": "mes cartes ?"}],
            [
                {
                    "name": "list_items",
                    "description": "x",
                    "inputSchema": {"type": "object", "properties": {}},
                }
            ],
        )
    )
    assert turn.text == "" and turn.tool_calls[0].name == "list_items"
    assert turn.tool_calls[0].arguments == {"type": "map"}
    assert turn.prompt_tokens == 812
    assert seen["auth"] is None  # vLLM sans --api-key : pas d'en-tête
    assert seen["body"]["tools"][0]["function"]["parameters"] == {
        "type": "object",
        "properties": {},
    }


def test_api_key_is_sent_when_set():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json=VLLM_TOOL_REPLY)

    provider = OpenAICompatibleLLMProvider(
        api_url="http://vllm:8000/v1/chat/completions",
        api_key="sk-x",
        model="m",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    asyncio.run(provider.chat([{"role": "user", "content": "x"}], []))
    assert seen["auth"] == "Bearer sk-x"


def test_missing_api_key_is_allowed_for_openai_kind(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CORE_LLM_API_URL", "http://vllm:8000/v1/chat/completions")
    monkeypatch.delenv("CORE_LLM_API_KEY", raising=False)
    reset_settings()
    assert isinstance(get_llm_provider(), OpenAICompatibleLLMProvider)


def test_private_endpoint_needs_explicit_opt_in(monkeypatch):
    url = "http://127.0.0.1:8000/v1/chat/completions"
    monkeypatch.setenv("CORE_LLM_API_URL", url)
    monkeypatch.delenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", raising=False)
    reset_settings()
    with pytest.raises(egress.EgressBlockedError):
        egress.assert_egress_allowed(url, instance=True)
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    reset_settings()
    assert egress.assert_egress_allowed(url, instance=True) == "127.0.0.1"


def test_private_exception_is_bound_to_the_instance_host(monkeypatch):
    monkeypatch.setenv("CORE_LLM_API_URL", "http://127.0.0.1:8000/v1/chat/completions")
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    reset_settings()
    for other in ("http://10.0.0.5/v1/chat/completions", "http://169.254.169.254/latest/meta-data"):
        with pytest.raises(egress.EgressBlockedError):
            egress.assert_egress_allowed(other, instance=True)


def test_link_local_instance_host_stays_blocked(monkeypatch):
    url = "http://169.254.169.254/v1/chat/completions"
    monkeypatch.setenv("CORE_LLM_API_URL", url)
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    reset_settings()
    with pytest.raises(egress.EgressBlockedError):
        egress.assert_egress_allowed(url, instance=True)


def _private_instance(monkeypatch):
    monkeypatch.setenv("CORE_LLM_API_URL", "http://127.0.0.1:8000/v1/chat/completions")
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    reset_settings()


def test_private_exception_is_bound_to_host_and_port(monkeypatch):
    _private_instance(monkeypatch)
    for other in (
        "http://127.0.0.1:9200/_search",
        "http://127.0.0.1/x",
    ):
        with pytest.raises(egress.EgressBlockedError):
            egress.assert_egress_allowed(other, instance=True)
    # même hôte, même port, autre chemin : l'exception vaut pour le couple
    assert egress.assert_egress_allowed("http://127.0.0.1:8000/autre", instance=True)


def test_tenant_provider_never_gets_the_private_exception(monkeypatch):
    _private_instance(monkeypatch)
    with pytest.raises(egress.EgressBlockedError):
        egress.assert_egress_allowed("http://127.0.0.1:8000/v1/chat/completions")


def test_only_the_instance_provider_is_flagged_private_capable(monkeypatch):
    monkeypatch.setenv("CORE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CORE_LLM_API_URL", "http://vllm:8000/v1/chat/completions")
    reset_settings()
    base = get_llm_provider()
    assert base._instance is True and base.with_model("m")._instance is True
    tenant = OpenAICompatibleLLMProvider(api_url="http://x/v1", api_key="k", model="m")
    assert tenant._instance is False


@pytest.mark.parametrize(
    "host", ["[::ffff:169.254.169.254]", "[::ffff:a9fe:a9fe]", "[::ffff:127.0.0.1]"]
)
def test_ipv4_mapped_ipv6_is_judged_on_its_ipv4(monkeypatch, host):
    url = f"http://{host}:8000/v1/chat/completions"
    monkeypatch.setenv("CORE_LLM_API_URL", url)
    monkeypatch.setenv("CORE_LLM_ALLOW_PRIVATE_ENDPOINT", "true")
    reset_settings()
    if "127" in host:  # loopback mappé : privé, exempté comme son homologue IPv4
        assert egress.assert_egress_allowed(url, instance=True)
        return
    with pytest.raises(egress.EgressBlockedError):
        egress.assert_egress_allowed(url, instance=True)
