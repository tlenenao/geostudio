# SPDX-License-Identifier: Apache-2.0
"""Fournisseur LLM enfichable pour le copilote (SP-20), même convention que
app.search.providers.EmbeddingProvider (SP-7) : un provider HTTP compatible
OpenAI pour la production, un provider déterministe sans réseau pour
dev/test/mock (CORE_LLM_PROVIDER=fake, ou absent)."""

import contextlib
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.copilot.egress import build_guarded_async_client
from app.settings import get_settings

# Plafond par appel, sous le budget global du tour (app.copilot.routes).
LLM_CALL_TIMEOUT_SECONDS = 30.0

# REV-543 : reçoit chaque fragment de texte d'une réponse diffusée.
OnToken = Callable[[str], Awaitable[None]]


class LLMNotConfiguredError(ValueError):
    """CORE_LLM_PROVIDER défini mais vide (valeur du compose par défaut)."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMTurn:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    # AUD-106 : consommation lue sur la réponse fournisseur (0 = non fournie).
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


def parse_chat_message(message: dict[str, Any]) -> tuple[str, list[ToolCall]]:
    """Tolère les variantes « compatibles » : `arguments` déjà objet (`/api/chat` natif d'Ollama),
    `id` absent (Mistral), `content` en liste de segments ou null. Toute autre forme lève
    `ValueError` (502 lisible côté route, jamais un 500 opaque)."""
    if not isinstance(message, dict):
        raise ValueError("message LLM illisible")
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    elif content is None or isinstance(content, str):
        text = content or ""
    else:
        raise ValueError("content LLM illisible")
    raw_calls = message.get("tool_calls") or []
    if not isinstance(raw_calls, list):
        raise ValueError("tool_calls LLM illisible")
    calls: list[ToolCall] = []
    for tc in raw_calls:
        fn = tc.get("function") if isinstance(tc, dict) else None
        if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
            raise ValueError("appel d'outil LLM illisible")
        raw = fn.get("arguments")
        args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments d'outil LLM non objet")
        # Repli unique par appel : Mistral exige [a-zA-Z0-9]{9}, et un `call_{i}` se répétait
        # d'un tour à l'autre dans l'historique réinjecté.
        call_id = tc.get("id") or uuid.uuid4().hex[:9]
        calls.append(ToolCall(id=call_id, name=fn["name"], arguments=args))
    return text, calls


async def _read_stream(
    response: httpx.Response, on_token: OnToken
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Flux SSE chat-completions -> (message complet, usage). Les `tool_calls` arrivent en
    fragments indexés (id et nom au premier, `arguments` concaténés ensuite)."""
    text: list[str] = []
    calls: dict[int, dict[str, Any]] = {}
    usage: dict[str, Any] = {}
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        chunk = json.loads(data)
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            if delta.get("content"):
                text.append(delta["content"])
                await on_token(delta["content"])
            for tc in delta.get("tool_calls") or []:
                # Sans `index` (Ollama), chaque fragment est un appel entier.
                idx = tc["index"] if "index" in tc else len(calls)
                call = calls.setdefault(idx, {"function": {"arguments": ""}})
                if tc.get("id"):
                    call["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    call["function"]["name"] = fn["name"]
                args = fn.get("arguments")
                if isinstance(args, dict):  # objet déjà décodé, cf. parse_chat_message
                    call["function"]["arguments"] = args
                else:
                    call["function"]["arguments"] += args or ""
    message = {"content": "".join(text), "tool_calls": [calls[i] for i in sorted(calls)]}
    return message, usage


class LLMProvider(Protocol):
    # Asynchrone par contrat : un `chat` bloquant gèlerait la boucle
    # d'événements de tout le process (la stack tourne sans `--workers`) et
    # ne serait pas annulable, donc l'échéance du tour ne ferait que cesser
    # de l'attendre au lieu de l'interrompre.
    # `on_token` (REV-543) : réponse diffusée, chaque fragment de texte lui est passé avant le
    # retour du tour complet (même LLMTurn qu'en mode non diffusé).
    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_token: OnToken | None = None,
    ) -> LLMTurn: ...


class FakeLLMProvider:
    """Réponses scriptées, consommées dans l'ordre ; la dernière est
    réutilisée si l'appelant en demande plus qu'il n'y en a — permet de
    scripter une boucle multi-tours (ex. un tool_call puis une réponse
    texte) sans dépendre du contenu réel des messages."""

    def __init__(self, responses: list[LLMTurn] | None = None):
        self._responses = responses or [LLMTurn(text="(réponse simulée)")]
        self._i = 0

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_token: OnToken | None = None,
    ) -> LLMTurn:
        turn = self._responses[min(self._i, len(self._responses) - 1)]
        self._i += 1
        if on_token is not None and turn.text:
            await on_token(turn.text)
        return turn


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        *,
        api_url: str,
        api_key: str,
        model: str,
        http_client: httpx.AsyncClient | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        instance: bool = False,
    ):
        # instance : fournisseur d'instance (CORE_LLM_*), seul éligible à l'exception privée.
        self._instance = instance
        self._api_url = api_url
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        # Client injectable (même couture que McpLoopbackSession) : sinon un
        # client éphémère par appel — la réutilisation de connexion pèse
        # peu face à la latence d'un aller-retour LLM.
        self._client = http_client

    @property
    def model(self) -> str:
        return self._model

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_token: OnToken | None = None,
    ) -> LLMTurn:
        # Les outils arrivent en forme MCP/shell ({name, description,
        # inputSchema}) ; l'API chat-completions attend {name, description,
        # parameters}. Sans cette conversion, un vrai fournisseur rejette la
        # requête en 400 à chaque tour.
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("inputSchema", {"type": "object", "properties": {}}),
                },
            }
            for t in tools
        ]
        payload: dict[str, Any] = {"model": self._model, "messages": messages}
        if openai_tools:  # `tools: []` est refusé par certains fournisseurs compatibles
            payload["tools"] = openai_tools
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        if self._max_tokens is not None:
            payload["max_tokens"] = self._max_tokens
        if on_token is not None:
            # Sans `include_usage`, l'API OpenAI ne rapporte aucun usage en flux (quota faussé).
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        async with contextlib.AsyncExitStack() as stack:
            client = self._client
            if client is None:
                client = await stack.enter_async_context(
                    build_guarded_async_client(
                        timeout=LLM_CALL_TIMEOUT_SECONDS, instance=self._instance
                    )
                )
            response = await stack.enter_async_context(
                client.stream("POST", self._api_url, headers=headers, json=payload)
            )
            if on_token is not None and response.status_code in (400, 422):
                # Mistral, vieux vLLM/Ollama refusent `stream_options` (champ inconnu) :
                # un rejeu sans flux plutôt qu'un 502 à chaque tour.
                await response.aclose()
                return await self.chat(messages, tools)
            response.raise_for_status()
            # Un serveur qui ignore `stream` répond en JSON entier : lu comme tel.
            if on_token is None or response.headers.get("content-type", "").startswith(
                "application/json"
            ):
                body = json.loads(await response.aread())
                message = body["choices"][0]["message"]
                usage = body.get("usage") or {}
            else:
                message, usage = await _read_stream(response, on_token)
        text, tool_calls = parse_chat_message(message)
        return LLMTurn(
            text=text,
            tool_calls=tool_calls,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            model=self._model,
        )

    def with_params(
        self, *, temperature: float | None, max_tokens: int | None
    ) -> "OpenAICompatibleLLMProvider":
        """Copie bornée pour les générateurs (déterministes, réponses courtes)."""
        return OpenAICompatibleLLMProvider(
            api_url=self._api_url,
            api_key=self._api_key,
            model=self._model,
            http_client=self._client,
            temperature=temperature,
            max_tokens=max_tokens,
            instance=self._instance,
        )

    def with_model(self, model: str) -> "OpenAICompatibleLLMProvider":
        return OpenAICompatibleLLMProvider(
            api_url=self._api_url,
            api_key=self._api_key,
            model=model,
            http_client=self._client,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            instance=self._instance,
        )


def get_llm_provider() -> LLMProvider:
    kind = get_settings().core_llm_provider
    if kind == "":
        raise LLMNotConfiguredError(
            "fournisseur LLM non configuré : un administrateur doit définir "
            "CORE_LLM_PROVIDER (ex. openai) puis redémarrer le cœur"
        )
    if kind is None or kind == "fake":
        return FakeLLMProvider()
    if kind == "openai":
        return OpenAICompatibleLLMProvider(
            api_url=get_settings().required("core_llm_api_url"),
            api_key=get_settings().core_llm_api_key or "",
            model=get_settings().core_llm_model,
            instance=True,
        )
    raise ValueError(f"unknown CORE_LLM_PROVIDER: {kind}")
