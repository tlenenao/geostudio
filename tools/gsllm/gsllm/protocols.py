# SPDX-License-Identifier: Apache-2.0
"""Wire protocols. A new protocol = a new adapter registered here; routing never changes."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Mapping


def _num(value) -> float | None:
    """A finite, non-negative number or None: a bad header is ignored, never raised."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def _retry_after(value) -> float | None:
    v = _num(value)
    if v is not None:
        return v
    try:  # HTTP-date form
        when = parsedate_to_datetime(str(value))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def _text(content) -> str | None:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # content parts: keep the text ones
        return "".join(p["text"] for p in content
                       if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str))
    return None


class OpenAIChat:
    def build(self, model, messages: list, max_tokens: int, json_mode: bool):
        body = {**model.body, "model": model.id, "messages": messages, "max_tokens": min(max_tokens, model.max_output), "temperature": 0.2}
        if json_mode and model.json_mode:
            body["response_format"] = {"type": "json_object"}
        return "/chat/completions", body

    def parse(self, payload):
        try:
            message = payload["choices"][0]["message"]
            content = _text(message["content"] if "content" in message else None)
        except (KeyError, IndexError, TypeError):
            raise ValueError("no choices[0].message") from None
        if content is None or not content.strip():   # reasoning-only output is not an answer
            raise ValueError("empty content")
        usage = payload.get("usage")
        usage = {} if usage is None else usage
        if not isinstance(usage, dict):
            raise ValueError("invalid usage")
        try:
            return content, {"input": int(usage.get("prompt_tokens") or 0), "output": int(usage.get("completion_tokens") or 0)}
        except (TypeError, ValueError):
            raise ValueError("invalid usage") from None

    def quota_headers(self, headers: Mapping) -> dict:
        h = {str(k).lower(): v for k, v in headers.items()}
        out: dict = {}
        for dim, name in (("rpd", "requests"), ("tpm", "tokens")):
            remaining = _num(h.get(f"x-ratelimit-remaining-{name}"))
            if remaining is not None:
                reset = _num(h.get(f"x-ratelimit-reset-{name}"))
                out[dim] = {"remaining": int(remaining), "reset_in": 60.0 if reset is None else reset}
        retry = _retry_after(h["retry-after"]) if "retry-after" in h else None
        if retry is not None:
            out["retry_after"] = retry
        return out


ADAPTERS = {"openai-chat": OpenAIChat()}
