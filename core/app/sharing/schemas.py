# SPDX-License-Identifier: Apache-2.0
import re
from datetime import datetime

from pydantic import BaseModel, field_validator

from app.input_model import InputModel
from app.sharing.models import ShareRole

# GAP-12 (chantier 4.23) : liens de partage à échéance, distincts du
# partage groupe/rôle plat ci-dessus.
_MAX_SHARE_LINK_TTL_DAYS = 30

# SEC-17 : origine exacte (ni chemin, ni joker, ni directive CSP) — recopiée telle quelle dans
# `frame-ancestors`, d'où l'alphabet fermé.
# Hôte : étiquettes ASCII non vides, sans tiret en tête (suivi revue t15) ; port en chiffres ASCII.
_LABEL = r"[a-z0-9][a-z0-9-]*"
_ORIGIN = re.compile(rf"(https?)://({_LABEL}(?:\.{_LABEL})*)(?::([0-9]{{1,5}}))?")
_DEFAULT_PORTS = {"https": 443, "http": 80}
MAX_ALLOWED_ORIGINS = 10


def _normalize_origin(raw: str) -> str:
    m = _ORIGIN.fullmatch(raw.strip().lower().rstrip("/"))
    if m is None:
        raise ValueError(f"invalid origin: {raw!r}")
    scheme, host, port = m.group(1), m.group(2), m.group(3)
    if port is not None and not 0 < int(port) < 65536:
        raise ValueError(f"invalid port: {raw!r}")
    if port is None or int(port) == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{int(port)}"


class CreateShareLinkRequest(InputModel):
    ttlDays: int
    allowedOrigins: list[str] = []

    @field_validator("ttlDays")
    @classmethod
    def ttl_within_server_cap(cls, ttl_days: int) -> int:
        if ttl_days < 1 or ttl_days > _MAX_SHARE_LINK_TTL_DAYS:
            raise ValueError(f"ttlDays must be between 1 and {_MAX_SHARE_LINK_TTL_DAYS}")
        return ttl_days

    @field_validator("allowedOrigins")
    @classmethod
    def origins_are_plain_origins(cls, origins: list[str]) -> list[str]:
        """SEC-17 : origines exactes seulement (ni chemin, ni joker, ni directive)."""
        if len(origins) > MAX_ALLOWED_ORIGINS:
            raise ValueError(f"at most {MAX_ALLOWED_ORIGINS} allowed origins")
        return list(dict.fromkeys(_normalize_origin(o) for o in origins))


class ShareLinkCreated(BaseModel):
    url: str
    expiresAt: str
    token: str


class ShareLinkListItem(BaseModel):
    id: str
    expiresAt: str
    revoked: bool
    createdAt: str
    createdBy: str  # nom d'utilisateur du créateur du lien
    # SEC-17 : visible de l'auteur seulement — jamais dans ResolvedShareLink (anonyme, P10).
    allowedOrigins: list[str] = []


class ResolvedShareLink(BaseModel):
    itemId: str
    # Feuille de la marque (GET /looks/tenant-<id>.css) ; déjà lisible dans le jeton du lien.
    tenantId: str
    title: str
    resourceType: str
    expiresAt: str


class GroupShare(InputModel):
    groupId: str
    role: ShareRole
    # AUD-097 : échéance facultative (ISO 8601) ; passée = partage inerte.
    expiresAt: datetime | None = None
    # Lecture seule (REV-277) : nom d'un groupe déjà partagé, ignoré à l'écriture.
    name: str | None = None


class Sharing(InputModel):
    public: bool
    groups: list[GroupShare]

    @field_validator("groups")
    @classmethod
    def no_duplicate_groups(cls, groups: list[GroupShare]) -> list[GroupShare]:
        seen = [g.groupId for g in groups]
        if len(seen) != len(set(seen)):
            raise ValueError("duplicate groupId in sharing payload")
        return groups
