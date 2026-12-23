# SPDX-License-Identifier: Apache-2.0
from typing import Literal
from urllib.parse import SplitResult, urlsplit, urlunsplit

from pydantic import Field, field_validator

from app.input_model import InputModel


def _with_lower_host(parts: SplitResult) -> SplitResult:
    # urlsplit abaisse déjà le schéma ; l'hôte est insensible à la casse
    # (RFC 3986 §3.2.2), le userinfo et le chemin ne le sont pas.
    userinfo, at, hostport = parts.netloc.rpartition("@")
    return parts._replace(netloc=f"{userinfo}{at}{hostport.lower()}")


def normalize_source_url(url: str) -> str:
    """Clé de comparaison des sources (REV-276c) : hôte en minuscules, slash
    final retiré. Jamais stockée : le slash final compte pour urljoin."""
    parts = _with_lower_host(urlsplit(url.strip()))
    return urlunsplit(parts._replace(path=parts.path.rstrip("/")))


def _check_http_url(value: str | None) -> str | None:
    # j07-004 : validation à l'écriture seulement (ces modèles ne relisent
    # jamais les sources déjà stockées, qui passent par _source_json).
    if value is None:
        return value
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("url must be an http(s) URL")
    return urlunsplit(_with_lower_host(parts))


class HarvestSourceCreate(InputModel):
    type: Literal["stac", "arcgis", "wms", "wfs", "wmts", "csw", "ogc-records", "ckan", "udata"]
    url: str = Field(min_length=1, max_length=2048)
    mode: Literal["reference", "copy"] = "reference"
    enabled: bool = True
    intervalMinutes: int | None = Field(default=None, ge=1)

    _url_http = field_validator("url")(_check_http_url)


class HarvestSourcePatch(InputModel):
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    mode: Literal["reference", "copy"] | None = None
    enabled: bool | None = None
    intervalMinutes: int | None = Field(default=None, ge=1)

    _url_http = field_validator("url")(_check_http_url)
