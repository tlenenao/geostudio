# SPDX-License-Identifier: Apache-2.0
"""Provider manifests: a provider is data, never code."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

PROTOCOLS = {"openai-chat"}
DIMENSIONS = {"rpm", "rpd", "tpm", "tpd"}
DATA_USE = {"none", "may_train"}
LIMIT_SOURCES = {"published", "guardrail"}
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


def _require(cond: bool, where: str, message: str) -> None:
    if not cond:
        raise ManifestError(f"{where}: {message}")


def _model(raw: dict, where: str) -> Model:
    for key in ("id", "family", "context", "max_output"):
        _require(key in raw, where, f"model missing '{key}' (family is mandatory: it drives panel diversity)")
    limits = dict(raw.get("limits", {}))
    for dim, value in limits.items():
        _require(dim in DIMENSIONS, where, f"unknown limit dimension '{dim}'")
        _require(isinstance(value, int) and not isinstance(value, bool) and value > 0, where, f"limit {dim} must be a positive int")
    source = raw.get("limit_source", "guardrail")
    _require(source in LIMIT_SOURCES, where, "limit_source must be published or guardrail")
    return Model(raw["id"], raw["family"], int(raw["context"]), int(raw["max_output"]),
                 bool(raw.get("json_mode", False)), limits, source)


def _provider(path: Path) -> Provider:
    raw = tomllib.loads(path.read_text())
    where = path.name
    for key in ("id", "protocol", "base_url", "key_env", "data_use"):
        _require(key in raw, where, f"missing '{key}'")
    _require(path.stem == raw["id"], where, "file name must equal the provider id")
    _require(raw["protocol"] in PROTOCOLS, where, f"unknown protocol '{raw['protocol']}'")
    _require(raw["data_use"] in DATA_USE, where, "data_use must be none or may_train")
    reserve = float(raw.get("reserve", 0.1))
    _require(0.0 <= reserve <= 0.5, where, "reserve must be within [0, 0.5]")
    hour = int(raw.get("reset_hour_utc", 0))
    _require(0 <= hour <= 23, where, "reset_hour_utc must be within [0, 23]")
    extra = tuple(raw.get("extra_env", ()))
    for name in PLACEHOLDER.findall(raw["base_url"]):
        _require(name in extra, where, f"base_url placeholder {{{name}}} must be listed in extra_env")
    models = tuple(_model(m, f"{where}:models") for m in raw.get("models", ()))
    ids = [m.id for m in models]
    _require(len(ids) == len(set(ids)), where, "duplicate model id")
    return Provider(raw["id"], bool(raw.get("enabled", False)), raw["protocol"], raw["base_url"],
                    raw["key_env"], extra, raw["data_use"], hour, reserve, models)


def load_providers(directory: Path) -> dict[str, Provider]:
    """Load every *.toml of a directory. Adding/removing a provider = adding/removing a file."""
    return {p.id: p for p in (_provider(f) for f in sorted(Path(directory).glob("*.toml")))}
