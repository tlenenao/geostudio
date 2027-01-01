# SPDX-License-Identifier: Apache-2.0
"""One HTTP exchange with a provider. Never logs or raises with the API key."""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .protocols import ADAPTERS


class ProviderError(RuntimeError):
    def __init__(self, kind: str, message: str, retry_after: float | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.retry_after = kind, retry_after


@dataclass(frozen=True)
class Completion:
    text: str
    usage: dict
    quota: dict


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would replay the Authorization header on another host."""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _scrub(text: str, secrets: list) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "[clé masquée]")
    text = re.sub(r"account '[^']*'", "account …", text)  # NVIDIA names ours; the log is public
    return re.sub(r"\s+", " ", text)[:300]


def _base_url(provider, env) -> str:
    url = provider.base_url
    for name in provider.extra_env:
        url = url.replace("{" + name + "}", env.get(name, ""))
    return url.rstrip("/")


def _is_timeout(e: BaseException) -> bool:
    return isinstance(e, TimeoutError) or (isinstance(e, urllib.error.URLError) and isinstance(e.reason, TimeoutError))


USER_AGENT = "gsllm/1.0"  # urllib's default one is refused by Groq's front (403, code 1010) whatever the key
MAX_CATALOG_BYTES = 5 * 1024 * 1024
MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # a chat answer: bounded read, never the whole stream in memory
MAX_ERROR_BYTES = 4096  # error detail is scrubbed and cut to 300 chars anyway


def list_models(provider, env, *, timeout: float = 30, anonymous: bool = False):
    """GET {base_url}/models (provider catalog), parsed JSON. Read-only; errors are scrubbed. ``anonymous``: no key sent."""
    key = "" if anonymous else env.get(provider.key_env, "")
    if not anonymous and (not key or any(not env.get(n) for n in provider.extra_env)):
        raise ProviderError("auth", f"{provider.id}: credentials not configured")
    secrets = [key] + [env.get(n, "") for n in provider.extra_env]
    req = urllib.request.Request(_base_url(provider, env) + "/models", method="GET",
                                 headers={"User-Agent": USER_AGENT, **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_CATALOG_BYTES + 1)
    except urllib.error.HTTPError as e:
        e.close()
        raise ProviderError("server", f"http {e.code}") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise ProviderError("timeout" if _is_timeout(e) else "server", _scrub(str(e), secrets)) from None
    if len(raw) > MAX_CATALOG_BYTES:
        raise ProviderError("bad_response", "catalog too large")
    try:
        return json.loads(raw)
    except ValueError as e:
        raise ProviderError("bad_response", _scrub(str(e), secrets)) from None


def chat(provider, model, env, messages, *, max_tokens: int, json_mode: bool = False, timeout: float = 110) -> Completion:
    key = env.get(provider.key_env, "")
    if not key or any(not env.get(n) for n in provider.extra_env):
        raise ProviderError("auth", f"{provider.id}: credentials not configured")
    adapter = ADAPTERS[provider.protocol]
    path, body = adapter.build(model, messages, max_tokens, json_mode)
    req = urllib.request.Request(_base_url(provider, env) + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"User-Agent": USER_AGENT, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    secrets = [key] + [env.get(n, "") for n in provider.extra_env]
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw, headers = resp.read(MAX_RESPONSE_BYTES + 1), dict(resp.headers)
    except urllib.error.HTTPError as e:
        try:
            detail = _scrub(e.read(MAX_ERROR_BYTES).decode("utf-8", "replace"), secrets)
        except (OSError, http.client.HTTPException):
            detail = ""
        finally:
            e.close()
        retry = adapter.quota_headers(dict(e.headers or {})).get("retry_after")
        kind = {429: "rate_limit", 404: "gone", 410: "gone", 401: "auth", 402: "auth", 403: "auth"}.get(e.code, "server")
        raise ProviderError(kind, f"http {e.code} {detail}", retry) from None
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        if _is_timeout(e):
            raise ProviderError("timeout", "request timed out") from None
        raise ProviderError("server", _scrub(str(e), secrets)) from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("bad_response", "response too large")
    try:
        payload = json.loads(raw)
        text, usage = adapter.parse(payload)
    except ValueError as e:  # includes JSONDecodeError and UnicodeDecodeError
        raise ProviderError("bad_response", _scrub(str(e), secrets)) from None
    return Completion(text, usage, adapter.quota_headers(headers))
