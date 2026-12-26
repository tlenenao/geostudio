# SPDX-License-Identifier: Apache-2.0
"""Provider manifests: a provider is data, never code."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PROTOCOLS = {"openai-chat"}
DIMENSIONS = {"rpm", "rpd", "tpm", "tpd"}
DATA_USE = {"none", "may_train"}
LIMIT_SOURCES = {"published", "guardrail"}
GATE_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
BODY_KEYS = {"reasoning_effort", "chat_template_kwargs"}
PLACEHOLDER = re.compile(r"\{([A-Z0-9_]+)\}")


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class Model:
    id: str
    family: str
    context: int
    max_output: int
    json_mode: bool
    limits: dict[str, int]
    limit_source: str
    body: dict = field(default_factory=dict)  # extra request fields (reasoning switches); never overrides ours


@dataclass(frozen=True)
class Provider:
    id: str
    enabled: bool
    protocol: str
    base_url: str
    key_env: str
    extra_env: tuple[str, ...]
    data_use: str
    reset_hour_utc: int
    reserve: float
    models: tuple[Model, ...]
    requires_env_true: tuple[str, ...] = ()


def _require(cond: bool, where: str, message: str) -> None:
    if not cond:
        raise ManifestError(f"{where}: {message}")


def _str(raw: dict, key: str, where: str) -> str:
    _require(isinstance(raw.get(key), str) and raw[key] != "", where, f"'{key}' must be a non-empty string")
    return raw[key]


def _int(raw: dict, key: str, where: str, lo: int, hi: int | None = None, default: int | None = None) -> int:
    v = raw.get(key, default)
    ok = isinstance(v, int) and not isinstance(v, bool) and v >= lo and (hi is None or v <= hi)
    _require(ok, where, f"'{key}' must be an integer >= {lo}" + (f" and <= {hi}" if hi is not None else ""))
    return v


def _bool(raw: dict, key: str, where: str, default: bool) -> bool:
    v = raw.get(key, default)
    _require(isinstance(v, bool), where, f"'{key}' must be a boolean")
    return v


def _float(raw: dict, key: str, where: str, lo: float, hi: float, default: float) -> float:
    v = raw.get(key, default)
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
    _require(ok, where, f"'{key}' must be a number within [{lo}, {hi}]")
    return float(v)


def _model(raw: object, where: str) -> Model:
    _require(isinstance(raw, dict), where, "model must be a table")
    where = f"{where}[{raw['id'] if isinstance(raw.get('id'), str) else '?'}]"
    for key in ("id", "family"):
        _require(key in raw, where, f"model missing '{key}' (family is mandatory: it drives panel diversity)")
    mid, family = _str(raw, "id", where), _str(raw, "family", where)
    limits = raw.get("limits", {})
    _require(isinstance(limits, dict), where, "limits must be a table")
    for dim, value in limits.items():
        _require(dim in DIMENSIONS, where, f"unknown limit dimension '{dim}'")
        _require(isinstance(value, int) and not isinstance(value, bool) and value > 0, where, f"limit {dim} must be a positive int")
    source = raw.get("limit_source", "guardrail")
    _require(source in LIMIT_SOURCES, where, "limit_source must be published or guardrail")
    body = raw.get("body", {})
    _require(isinstance(body, dict) and set(body) <= BODY_KEYS, where, f"body: only {sorted(BODY_KEYS)}")
    return Model(mid, family, _int(raw, "context", where, 1), _int(raw, "max_output", where, 1),
                 _bool(raw, "json_mode", where, False), dict(limits), source, dict(body))


def _provider(path: Path) -> Provider:
    where = path.name
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ManifestError(f"{where}: invalid TOML ({e})") from e
    pid = _str(raw, "id", where)
    protocol, base_url = _str(raw, "protocol", where), _str(raw, "base_url", where)
    key_env, data_use = _str(raw, "key_env", where), _str(raw, "data_use", where)
    _require(path.stem == pid, where, "file name must equal the provider id")
    _require(protocol in PROTOCOLS, where, f"unknown protocol '{protocol}'")
    _require(data_use in DATA_USE, where, "data_use must be none or may_train")
    reserve = _float(raw, "reserve", where, 0.0, 0.5, 0.1)
    hour = _int(raw, "reset_hour_utc", where, 0, 23, 0)
    extra_raw = raw.get("extra_env", [])
    _require(isinstance(extra_raw, list) and all(isinstance(x, str) for x in extra_raw), where, "extra_env must be a list of strings")
    extra = tuple(extra_raw)
    for name in PLACEHOLDER.findall(base_url):
        _require(name in extra, where, f"base_url placeholder {{{name}}} must be listed in extra_env")
    gate_raw = raw.get("requires_env_true", [])
    _require(isinstance(gate_raw, list) and all(isinstance(x, str) and GATE_NAME.match(x) for x in gate_raw),
             where, "requires_env_true must be a list of env var names (^[A-Z][A-Z0-9_]*$)")
    models_raw = raw.get("models", [])
    _require(isinstance(models_raw, list), where, "models must be an array of tables")
    models = tuple(_model(m, f"{where}:models") for m in models_raw)
    ids = [m.id for m in models]
    _require(len(ids) == len(set(ids)), where, "duplicate model id")
    return Provider(pid, _bool(raw, "enabled", where, False), protocol, base_url,
                    key_env, extra, data_use, hour, reserve, models, tuple(gate_raw))


def load_providers(directory: Path) -> dict[str, Provider]:
    """Load every *.toml of a directory. Adding/removing a provider = adding/removing a file."""
    return {p.id: p for p in (_provider(f) for f in sorted(Path(directory).glob("*.toml")))}
