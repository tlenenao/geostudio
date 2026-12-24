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
    # Mistral (REV-542) diffuse l'usage sans `stream_options` et le refuse en 400.
    _stream_usage_option = True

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

    def _bearer(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}

    async def _post(
        self, stack: contextlib.AsyncExitStack, headers: dict[str, str], payload: dict[str, Any]
    ) -> httpx.Response:
        """Réponse ouverte en flux, fermée avec `stack` ; client gardé (egress) par défaut."""
        client = self._client
        if client is None:
            client = await stack.enter_async_context(
                build_guarded_async_client(
                    timeout=LLM_CALL_TIMEOUT_SECONDS, instance=self._instance
                )
            )
        return await stack.enter_async_context(
            client.stream("POST", self._api_url, headers=headers, json=payload)
        )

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
            payload["stream"] = True
        if on_token is not None and self._stream_usage_option:
            # Sans `include_usage`, l'API OpenAI ne rapporte aucun usage en flux (quota faussé).
            payload["stream_options"] = {"include_usage": True}
        async with contextlib.AsyncExitStack() as stack:
            response = await self._post(stack, self._bearer(), payload)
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
        return type(self)(
            api_url=self._api_url,
            api_key=self._api_key,
            model=self._model,
            http_client=self._client,
            temperature=temperature,
            max_tokens=max_tokens,
            instance=self._instance,
        )

    def with_model(self, model: str) -> "OpenAICompatibleLLMProvider":
        return type(self)(
            api_url=self._api_url,
            api_key=self._api_key,
            model=model,
            http_client=self._client,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            instance=self._instance,
        )


class MistralLLMProvider(OpenAICompatibleLLMProvider):
    """API Mistral (`/v1/chat/completions`) : protocole chat-completions, usage diffusé sans
    `stream_options` ; identifiants d'appel à 9 caractères gérés par `parse_chat_message`."""

    _stream_usage_option = False


def _arguments(tc: dict[str, Any]) -> dict[str, Any]:
    raw = (tc.get("function") or {}).get("arguments")
    args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
    if not isinstance(args, dict):
        raise ValueError("arguments d'outil non objet")
    return args


class OllamaLLMProvider(OpenAICompatibleLLMProvider):
    """API native d'Ollama (`/api/chat`) : arguments d'outil en objet, flux NDJSON, options
    `temperature`/`num_predict`, usage `prompt_eval_count`/`eval_count`."""

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_token: OnToken | None = None,
    ) -> LLMTurn:
        names: dict[str, str] = {}
        native: list[dict[str, Any]] = []
        for m in messages:
            if m.get("tool_calls"):
                calls = []
                for tc in m["tool_calls"]:
                    names[tc.get("id", "")] = tc["function"]["name"]
                    calls.append(
                        {"function": {"name": tc["function"]["name"], "arguments": _arguments(tc)}}
                    )
                native.append(
                    {"role": "assistant", "content": m.get("content") or "", "tool_calls": calls}
                )
            elif m.get("role") == "tool":
                tool_msg = {"role": "tool", "content": m.get("content") or ""}
                if m.get("tool_call_id") in names:
                    tool_msg["tool_name"] = names[m["tool_call_id"]]
                native.append(tool_msg)
            else:
                native.append({"role": m["role"], "content": m.get("content") or ""})
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": native,
            "stream": on_token is not None,  # défaut d'Ollama : flux
        }
        if tools:
            payload["tools"] = [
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
        options: dict[str, Any] = {}
        if self._temperature is not None:
            options["temperature"] = self._temperature
        if self._max_tokens is not None:
            options["num_predict"] = self._max_tokens
        if options:
            payload["options"] = options
        text: list[str] = []
        calls_out: list[dict[str, Any]] = []
        last: dict[str, Any] = {}
        async with contextlib.AsyncExitStack() as stack:
            response = await self._post(stack, self._bearer(), payload)
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                last = json.loads(line)
                if last.get("error"):
                    raise ValueError(f"erreur Ollama : {last['error']}")
                msg = last.get("message") or {}
                if msg.get("content"):
                    text.append(msg["content"])
                    if on_token is not None:
                        await on_token(msg["content"])
                calls_out += msg.get("tool_calls") or []
        content, tool_calls = parse_chat_message(
            {"content": "".join(text), "tool_calls": calls_out}
        )
        return LLMTurn(
            text=content,
            tool_calls=tool_calls,
            prompt_tokens=int(last.get("prompt_eval_count") or 0),
            completion_tokens=int(last.get("eval_count") or 0),
            model=self._model,
        )


ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_MAX_TOKENS = 16_000  # obligatoire dans l'API Messages ; inclut la réflexion adaptative


class AnthropicLLMProvider(OpenAICompatibleLLMProvider):
    """API Messages d'Anthropic (`/v1/messages`), en HTTP brut sur le client gardé (egress)
    plutôt que le SDK : aucune dépendance de production nouvelle.

    L'historique reste en forme chat-completions (routes.py, query_generation.py) et est
    traduit à chaque appel. Les blocs natifs d'une réponse à outils (réflexion signée
    comprise) sont gardés par identifiant d'appel et rejoués tels quels au tour suivant :
    l'API exige les blocs de réflexion intacts dans une boucle d'outils. La boucle d'outils
    réutilise la même instance (un tour = un fournisseur), d'où un cache par instance.
    `temperature` n'est jamais envoyée : refusée en 400 par la version 2026-10-21."""

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self._native: dict[str, list[dict[str, Any]]] = {}

    def _to_native(self, messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
        system: list[str] = []
        out: list[dict[str, Any]] = []

        def user(block: dict[str, Any]) -> None:
            if out and out[-1]["role"] == "user":
                prev = out[-1]["content"]
                if isinstance(prev, str):
                    prev = out[-1]["content"] = [{"type": "text", "text": prev}]
                prev.append(block)
            else:
                out.append({"role": "user", "content": [block]})

        for m in messages:
            role, content = m.get("role"), m.get("content") or ""
            if role == "system":
                system.append(content)
            elif role == "tool":
                user({"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": content})
            elif role == "assistant" and m.get("tool_calls"):
                first = m["tool_calls"][0].get("id", "")
                blocks = self._native.get(first)
                if blocks is None:
                    blocks = [{"type": "text", "text": content}] if content else []
                    blocks += [
                        {
                            "type": "tool_use",
                            "id": tc["id"],
                            "name": tc["function"]["name"],
                            "input": _arguments(tc),
                        }
                        for tc in m["tool_calls"]
                    ]
                out.append({"role": "assistant", "content": blocks})
            elif role == "assistant":
                if content:  # un texte vide est refusé
                    out.append({"role": "assistant", "content": content})
            elif out and out[-1]["role"] == "user":
                user({"type": "text", "text": content})
            else:
                out.append({"role": "user", "content": content})
        return "\n\n".join(system), out

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_token: OnToken | None = None,
    ) -> LLMTurn:
        system, native = self._to_native(messages)
        payload: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_tokens or ANTHROPIC_MAX_TOKENS,
            "messages": native,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "input_schema": t.get("inputSchema", {"type": "object", "properties": {}}),
                }
                for t in tools
            ]
        if on_token is not None:
            payload["stream"] = True
        headers = {"x-api-key": self._api_key, "anthropic-version": ANTHROPIC_VERSION}
        async with contextlib.AsyncExitStack() as stack:
            response = await self._post(stack, headers, payload)
            response.raise_for_status()
            if on_token is None:
                body = json.loads(await response.aread())
                blocks, usage = body.get("content") or [], body.get("usage") or {}
            else:
                blocks, usage = await _read_anthropic_stream(response, on_token)
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        calls = [
            ToolCall(id=b["id"], name=b["name"], arguments=b.get("input") or {})
            for b in blocks
            if b.get("type") == "tool_use"
        ]
        if calls:
            self._native[calls[0].id] = blocks
        return LLMTurn(
            text=text,
            tool_calls=calls,
            prompt_tokens=sum(
                int(usage.get(k) or 0)
                for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
            ),
            completion_tokens=int(usage.get("output_tokens") or 0),
            model=self._model,
        )


async def _read_anthropic_stream(
    response: httpx.Response, on_token: OnToken
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Flux SSE de l'API Messages -> (blocs de contenu complets, usage)."""
    blocks: dict[int, dict[str, Any]] = {}
    partial: dict[int, str] = {}
    usage: dict[str, Any] = {}
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        event = json.loads(line[5:].strip())
        kind = event.get("type")
        if kind == "error":
            err = event.get("error") or {}
            raise ValueError(f"erreur Anthropic : {err.get('type')} {err.get('message', '')}")
        if kind == "message_start":
            usage.update((event.get("message") or {}).get("usage") or {})
        elif kind == "message_delta":
            usage.update(event.get("usage") or {})
        elif kind == "content_block_start":
            blocks[event["index"]] = dict(event["content_block"])
        elif kind == "content_block_delta":
            block, delta = blocks[event["index"]], event["delta"]
            if delta["type"] == "text_delta":
                block["text"] = block.get("text", "") + delta["text"]
                await on_token(delta["text"])
            elif delta["type"] == "input_json_delta":
                partial[event["index"]] = partial.get(event["index"], "") + delta["partial_json"]
            elif delta["type"] == "thinking_delta":
                block["thinking"] = block.get("thinking", "") + delta["thinking"]
            elif delta["type"] == "signature_delta":
                block["signature"] = delta["signature"]
    for i, raw in partial.items():
        blocks[i]["input"] = json.loads(raw or "{}")
    return [blocks[i] for i in sorted(blocks)], usage


# REV-542 : URL par défaut des fournisseurs publics ; Ollama est toujours auto-hébergé.
_DEFAULT_URLS = {
    "anthropic": "https://api.anthropic.com/v1/messages",
    "mistral": "https://api.mistral.ai/v1/chat/completions",
}
_NATIVE: dict[str, type[OpenAICompatibleLLMProvider]] = {
    "openai": OpenAICompatibleLLMProvider,
    "anthropic": AnthropicLLMProvider,
    "mistral": MistralLLMProvider,
    "ollama": OllamaLLMProvider,
}


def instance_api_url() -> str | None:
    """URL du fournisseur d'instance (CORE_LLM_API_URL, sinon défaut du fournisseur natif)."""
    settings = get_settings()
    if settings.core_llm_provider not in _NATIVE:
        return None
    return settings.core_llm_api_url or _DEFAULT_URLS.get(settings.core_llm_provider or "")


def get_llm_provider() -> LLMProvider:
    kind = get_settings().core_llm_provider
    if kind == "":
        raise LLMNotConfiguredError(
            "fournisseur LLM non configuré : un administrateur doit définir "
            "CORE_LLM_PROVIDER (ex. openai) puis redémarrer le cœur"
        )
    if kind is None or kind == "fake":
        return FakeLLMProvider()
    if kind in _NATIVE:
        return _NATIVE[kind](
            api_url=instance_api_url() or get_settings().required("core_llm_api_url"),
            api_key=get_settings().core_llm_api_key or "",
            model=get_settings().core_llm_model,
            instance=True,
        )
    raise ValueError(f"unknown CORE_LLM_PROVIDER: {kind}")
