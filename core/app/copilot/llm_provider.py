# SPDX-License-Identifier: Apache-2.0
"""Fournisseur LLM enfichable pour le copilote (SP-20), même convention que
app.search.providers.EmbeddingProvider (SP-7) : un provider HTTP compatible
OpenAI pour la production, un provider déterministe sans réseau pour
dev/test/mock (CORE_LLM_PROVIDER=fake, ou absent)."""

import contextlib
import json
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, Self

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

    # Corps ajouté à la requête pour diffuser, et type de réponse qui signale une diffusion.
    _STREAM_FIELDS: dict[str, Any] = {"stream": True, "stream_options": {"include_usage": True}}
    _STREAM_CONTENT_TYPE = "text/event-stream"

    def _parse_body(self, body: dict[str, Any]) -> LLMTurn:
        text, tool_calls = parse_chat_message(body["choices"][0]["message"])
        return self._turn(text, tool_calls, body.get("usage") or {})

    async def _read_stream(
        self, lines: AsyncIterator[str], on_token: OnToken
    ) -> tuple[str, list[ToolCall], dict[str, Any]]:
        """Fragments `chat.completion.chunk` (SSE) -> texte, appels d'outil, usage."""
        parts: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        async for line in lines:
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
        return text, tool_calls, usage

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMTurn:
        async with self._client_scope() as client:
            response = await client.post(
                self._api_url, headers=self._headers(), json=self._payload(messages, tools)
            )
        response.raise_for_status()
        return self._parse_body(response.json())

    async def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_token: OnToken
    ) -> LLMTurn:
        """REV-543 : `stream: true` ; chaque fragment de texte est relayé à `on_token`, les
        `tool_calls` partiels réassemblés, l'usage lu sur le dernier fragment (`include_usage`).
        Un fournisseur qui ignore `stream` et répond en JSON est lu comme `chat`."""
        payload = self._payload(messages, tools) | self._STREAM_FIELDS
        async with (
            self._client_scope() as client,
            client.stream("POST", self._api_url, headers=self._headers(), json=payload) as response,
        ):
            response.raise_for_status()
            if not response.headers.get("content-type", "").startswith(self._STREAM_CONTENT_TYPE):
                await response.aread()
                turn = self._parse_body(response.json())
                if turn.text:
                    await on_token(turn.text)
                return turn
            text, tool_calls, usage = await self._read_stream(response.aiter_lines(), on_token)
        if not (usage.get("prompt_tokens") or usage.get("completion_tokens")):
            # Suivi revue P17 : `include_usage` ignoré ou flux tronqué ; 0 jeton contournerait
            # le quota (`governance.check_quota`), l'usage est donc estimé.
            usage = estimated_usage(messages, tools, text)
        return self._turn(text, tool_calls, usage)

    def with_params(self, *, temperature: float | None, max_tokens: int | None) -> Self:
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

    def with_model(self, model: str) -> Self:
        return type(self)(
            api_url=self._api_url,
            api_key=self._api_key,
            model=model,
            http_client=self._client,
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            instance=self._instance,
        )


def _arguments(raw: Any) -> dict[str, Any]:
    """`arguments` d'un appel d'outil de l'historique (chaîne JSON chat-completions) en objet."""
    args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
    if not isinstance(args, dict):
        raise ValueError("arguments d'outil LLM non objet")
    return args


class MistralLLMProvider(OpenAICompatibleLLMProvider):
    """REV-542 : chat completions de Mistral (même protocole). `stream_options` est hors de son
    schéma ; l'usage arrive de lui-même sur le dernier fragment (sinon : estimation)."""

    _STREAM_FIELDS: dict[str, Any] = {"stream": True}


ANTHROPIC_VERSION = "2023-06-01"
# `max_tokens` est obligatoire dans la Messages API.
ANTHROPIC_DEFAULT_MAX_TOKENS = 4_096


def _anthropic_messages(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Historique chat-completions -> (system, messages Anthropic). Les résultats d'outil
    deviennent des blocs `tool_result` côté user ; deux messages consécutifs du même rôle
    sont fusionnés (alternance user/assistant exigée)."""
    system: list[str] = []
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        blocks: list[dict[str, Any]] = []
        if role == "system":
            system.append(str(m.get("content") or ""))
            continue
        if role == "tool":
            role = "user"
            blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": m["tool_call_id"],
                    "content": str(m.get("content") or ""),
                }
            )
        else:
            if m.get("content"):  # bloc texte vide refusé
                blocks.append({"type": "text", "text": str(m["content"])})
            for tc in m.get("tool_calls") or []:
                fn = tc["function"]
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": tc["id"],
                        "name": fn["name"],
                        "input": _arguments(fn.get("arguments")),
                    }
                )
        if not blocks:
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": blocks})
    return "\n\n".join(system), out


class AnthropicLLMProvider(OpenAICompatibleLLMProvider):
    """REV-542 : Messages API d'Anthropic (`/v1/messages`), outils `tool_use`/`tool_result`."""

    _STREAM_FIELDS: dict[str, Any] = {"stream": True}

    def _payload(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        system, converted = _anthropic_messages(messages)
        payload: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_tokens or ANTHROPIC_DEFAULT_MAX_TOKENS,
            "messages": converted,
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
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        return payload

    def _headers(self) -> dict[str, str]:
        headers = {"anthropic-version": ANTHROPIC_VERSION}
        if self._api_key:
            headers["x-api-key"] = self._api_key
        return headers

    def _parse_body(self, body: dict[str, Any]) -> LLMTurn:
        text: list[str] = []
        calls: list[ToolCall] = []
        for block in body["content"]:
            if block.get("type") == "text":
                text.append(str(block.get("text") or ""))
            elif block.get("type") == "tool_use":
                calls.append(
                    ToolCall(
                        id=block["id"], name=block["name"], arguments=_arguments(block.get("input"))
                    )
                )
        usage = body.get("usage") or {}
        return self._turn(
            "".join(text),
            calls,
            {
                "prompt_tokens": usage.get("input_tokens"),
                "completion_tokens": usage.get("output_tokens"),
            },
        )

    async def _read_stream(
        self, lines: AsyncIterator[str], on_token: OnToken
    ) -> tuple[str, list[ToolCall], dict[str, Any]]:
        """Événements SSE : `message_start` (usage d'entrée), blocs `text_delta` relayés,
        `input_json_delta` concaténés par bloc, `message_delta` (usage de sortie cumulé)."""
        blocks: dict[int, dict[str, Any]] = {}
        partial: dict[int, str] = {}
        usage: dict[str, Any] = {}
        async for line in lines:
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:].strip())
            kind = event.get("type")
            if kind == "message_start":
                usage.update(event["message"].get("usage") or {})
            elif kind == "content_block_start":
                blocks[event["index"]] = dict(event["content_block"])
            elif kind == "content_block_delta":
                index, delta = event["index"], event["delta"]
                block = blocks.setdefault(index, {"type": "text"})
                if delta.get("type") == "text_delta":
                    block["text"] = str(block.get("text") or "") + delta["text"]
                    await on_token(delta["text"])
                elif delta.get("type") == "input_json_delta":
                    partial[index] = partial.get(index, "") + delta.get("partial_json", "")
            elif kind == "message_delta":
                usage.update(event.get("usage") or {})
            elif kind == "error":
                error = event.get("error") or {}
                raise ValueError(f"erreur LLM : {error.get('type')} {error.get('message')}")
            elif kind == "message_stop":
                break
        for index, raw in partial.items():
            blocks[index]["input"] = json.loads(raw or "{}")
        turn = self._parse_body({"content": [blocks[i] for i in sorted(blocks)], "usage": usage})
        return (
            turn.text,
            turn.tool_calls,
            {"prompt_tokens": turn.prompt_tokens, "completion_tokens": turn.completion_tokens},
        )


def _ollama_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`/api/chat` : arguments en objet, résultat d'outil nommé (`tool_name`), contenu jamais
    null."""
    names: dict[str, str] = {}
    out: list[dict[str, Any]] = []
    for m in messages:
        m = dict(m)
        if m.get("tool_calls"):
            calls = []
            for tc in m["tool_calls"]:
                fn = tc["function"]
                names[tc.get("id") or ""] = fn["name"]
                calls.append(
                    {"function": {"name": fn["name"], "arguments": _arguments(fn.get("arguments"))}}
                )
            m["tool_calls"] = calls
        if m.get("role") == "tool":
            m["tool_name"] = names.get(m.get("tool_call_id") or "", "")
        m["content"] = m.get("content") or ""
        out.append(m)
    return out


class OllamaLLMProvider(OpenAICompatibleLLMProvider):
    """REV-542 : API native d'Ollama (`/api/chat`), diffusion en NDJSON. Réglages
    d'échantillonnage dans `options` (`num_predict` = plafond de jetons)."""

    _STREAM_FIELDS: dict[str, Any] = {"stream": True}
    _STREAM_CONTENT_TYPE = "application/x-ndjson"

    def _payload(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        payload = super()._payload(_ollama_messages(messages), tools)
        options = {
            key: value
            for key, value in (
                ("temperature", payload.pop("temperature", None)),
                ("num_predict", payload.pop("max_tokens", None)),
            )
            if value is not None
        }
        if options:
            payload["options"] = options
        return payload | {"stream": False}  # Ollama diffuse par défaut

    @staticmethod
    def _checked(body: Any) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("fragment LLM illisible")
        if body.get("error"):
            raise ValueError(f"erreur LLM : {body['error']}")
        return body

    def _parse_body(self, body: dict[str, Any]) -> LLMTurn:
        body = self._checked(body)
        text, tool_calls = parse_chat_message(body["message"])
        return self._turn(
            text,
            tool_calls,
            {
                "prompt_tokens": body.get("prompt_eval_count"),
                "completion_tokens": body.get("eval_count"),
            },
        )

    async def _read_stream(
        self, lines: AsyncIterator[str], on_token: OnToken
    ) -> tuple[str, list[ToolCall], dict[str, Any]]:
        parts: list[str] = []
        raw_calls: list[Any] = []
        usage: dict[str, Any] = {}
        async for line in lines:
            if not line.strip():
                continue
            chunk = self._checked(json.loads(line))
            message = chunk.get("message") or {}
            piece = message.get("content")
            if isinstance(piece, str) and piece:
                parts.append(piece)
                await on_token(piece)
            raw_calls.extend(message.get("tool_calls") or [])
            if chunk.get("done"):
                usage = {
                    "prompt_tokens": chunk.get("prompt_eval_count"),
                    "completion_tokens": chunk.get("eval_count"),
                }
                break
        text, tool_calls = parse_chat_message({"content": "".join(parts), "tool_calls": raw_calls})
        return text, tool_calls, usage


# REV-542 : CORE_LLM_PROVIDER -> client. CORE_LLM_API_URL est facultative pour les API hébergées.
LLM_PROVIDERS: dict[str, type[OpenAICompatibleLLMProvider]] = {
    "openai": OpenAICompatibleLLMProvider,
    "mistral": MistralLLMProvider,
    "anthropic": AnthropicLLMProvider,
    "ollama": OllamaLLMProvider,
}
DEFAULT_API_URLS = {
    "anthropic": "https://api.anthropic.com/v1/messages",
    "mistral": "https://api.mistral.ai/v1/chat/completions",
}


def instance_api_url() -> str | None:
    """URL effective du fournisseur d'instance (CORE_LLM_API_URL, sinon celle de l'API hébergée)."""
    settings = get_settings()
    return settings.core_llm_api_url or DEFAULT_API_URLS.get(settings.core_llm_provider or "")


def get_llm_provider() -> LLMProvider:
    kind = get_settings().core_llm_provider
    if kind == "":
        raise LLMNotConfiguredError(
            "fournisseur LLM non configuré : un administrateur doit définir "
            "CORE_LLM_PROVIDER (openai, anthropic, mistral ou ollama) puis redémarrer le cœur"
        )
    if kind is None or kind == "fake":
        return FakeLLMProvider()
    if kind in LLM_PROVIDERS:
        return LLM_PROVIDERS[kind](
            api_url=instance_api_url() or get_settings().required("core_llm_api_url"),
            api_key=get_settings().core_llm_api_key or "",
            model=get_settings().core_llm_model,
            instance=True,
        )
    raise ValueError(f"unknown CORE_LLM_PROVIDER: {kind}")
