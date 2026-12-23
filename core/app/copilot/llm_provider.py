# SPDX-License-Identifier: Apache-2.0
"""Fournisseur LLM enfichable pour le copilote (SP-20), même convention que
app.search.providers.EmbeddingProvider (SP-7) : un provider HTTP compatible
OpenAI pour la production, un provider déterministe sans réseau pour
dev/test/mock (CORE_LLM_PROVIDER=fake, ou absent)."""

import contextlib
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.copilot.egress import build_guarded_async_client
from app.settings import get_settings

# Plafond par appel, sous le budget global du tour (app.copilot.routes).
LLM_CALL_TIMEOUT_SECONDS = 30.0

# REV-543 : rappel reçu pour chaque fragment de texte diffusé par le fournisseur.
OnToken = Callable[[str], Awaitable[None]]


# REV-548 : ~4 caractères par jeton, ordre de grandeur courant des tokenizers BPE.
CHARS_PER_ESTIMATED_TOKEN = 4


def estimated_usage(
    messages: list[dict[str, Any]], tools: list[dict[str, Any]], completion: str
) -> dict[str, int]:
    """Usage estimé quand le fournisseur n'en rapporte pas : prompt envoyé (messages + outils)
    et texte reçu, arrondis au jeton supérieur."""
    prompt_chars = len(json.dumps([messages, tools], ensure_ascii=False))
    return {
        "prompt_tokens": -(-prompt_chars // CHARS_PER_ESTIMATED_TOKEN),
        "completion_tokens": -(-len(completion) // CHARS_PER_ESTIMATED_TOKEN),
    }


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


def _reassemble_stream_chunk(
    chunk: dict[str, Any], text: list[str], calls: dict[int, dict[str, Any]]
) -> list[str]:
    """Fusionne un fragment `chat.completion.chunk` ; rend les morceaux de texte à relayer.
    Les `tool_calls` arrivent par morceaux indexés : id et nom au premier, arguments concaténés."""
    pieces: list[str] = []
    for choice in chunk.get("choices") or []:
        delta = choice.get("delta") or {}
        piece = delta.get("content")
        if isinstance(piece, str) and piece:
            text.append(piece)
            pieces.append(piece)
        for tc in delta.get("tool_calls") or []:
            slot = calls.setdefault(
                int(tc.get("index") or 0), {"id": None, "function": {"name": "", "arguments": ""}}
            )
            slot["id"] = tc.get("id") or slot["id"]
            fn = tc.get("function") or {}
            # Nom jamais découpé en pratique ; certains serveurs le répètent à chaque morceau.
            slot["function"]["name"] = slot["function"]["name"] or fn.get("name") or ""
            raw = fn.get("arguments")
            slot["function"]["arguments"] += json.dumps(raw) if isinstance(raw, dict) else raw or ""
    return pieces


class LLMProvider(Protocol):
    # Asynchrone par contrat : un `chat` bloquant gèlerait la boucle
    # d'événements de tout le process (la stack tourne sans `--workers`) et
    # ne serait pas annulable, donc l'échéance du tour ne ferait que cesser
    # de l'attendre au lieu de l'interrompre.
    async def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn: ...


class FakeLLMProvider:
    """Réponses scriptées, consommées dans l'ordre ; la dernière est
    réutilisée si l'appelant en demande plus qu'il n'y en a — permet de
    scripter une boucle multi-tours (ex. un tool_call puis une réponse
    texte) sans dépendre du contenu réel des messages."""

    def __init__(self, responses: list[LLMTurn] | None = None):
        self._responses = responses or [LLMTurn(text="(réponse simulée)")]
        self._i = 0

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMTurn:
        turn = self._responses[min(self._i, len(self._responses) - 1)]
        self._i += 1
        return turn

    async def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_token: OnToken
    ) -> LLMTurn:
        turn = await self.chat(messages, tools)
        for piece in re.findall(r"\S*\s*", turn.text):
            if piece:
                await on_token(piece)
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

    def _payload(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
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
        return payload

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    def _client_scope(self) -> contextlib.AbstractAsyncContextManager[httpx.AsyncClient]:
        # Client injectable (même couture que McpLoopbackSession), sinon client gardé éphémère.
        if self._client is not None:
            return contextlib.nullcontext(self._client)
        return build_guarded_async_client(timeout=LLM_CALL_TIMEOUT_SECONDS, instance=self._instance)

    def _turn(self, text: str, tool_calls: list[ToolCall], usage: dict[str, Any]) -> LLMTurn:
        return LLMTurn(
            text=text,
            tool_calls=tool_calls,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            model=self._model,
        )

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMTurn:
        async with self._client_scope() as client:
            response = await client.post(
                self._api_url, headers=self._headers(), json=self._payload(messages, tools)
            )
        response.raise_for_status()
        body = response.json()
        text, tool_calls = parse_chat_message(body["choices"][0]["message"])
        return self._turn(text, tool_calls, body.get("usage") or {})

    async def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_token: OnToken
    ) -> LLMTurn:
        """REV-543 : `stream: true` ; chaque fragment de texte est relayé à `on_token`, les
        `tool_calls` partiels réassemblés, l'usage lu sur le dernier fragment (`include_usage`).
        Un fournisseur qui ignore `stream` et répond en JSON est lu comme `chat`."""
        payload = self._payload(messages, tools) | {
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        async with (
            self._client_scope() as client,
            client.stream("POST", self._api_url, headers=self._headers(), json=payload) as response,
        ):
            response.raise_for_status()
            if not response.headers.get("content-type", "").startswith("text/event-stream"):
                await response.aread()
                body = response.json()
                text, tool_calls = parse_chat_message(body["choices"][0]["message"])
                if text:
                    await on_token(text)
                return self._turn(text, tool_calls, body.get("usage") or {})
            parts: list[str] = []
            calls: dict[int, dict[str, Any]] = {}
            usage: dict[str, Any] = {}
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                if not isinstance(chunk, dict):
                    raise ValueError("fragment LLM illisible")
                usage = chunk.get("usage") or usage
                for piece in _reassemble_stream_chunk(chunk, parts, calls):
                    await on_token(piece)
        text, tool_calls = parse_chat_message(
            {"content": "".join(parts), "tool_calls": [calls[i] for i in sorted(calls)]}
        )
        if not (usage.get("prompt_tokens") or usage.get("completion_tokens")):
            # Suivi revue P17 : `include_usage` ignoré ou flux tronqué ; 0 jeton contournerait
            # le quota (`governance.check_quota`), l'usage est donc estimé.
            usage = estimated_usage(messages, tools, "".join(parts))
        return self._turn(text, tool_calls, usage)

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
