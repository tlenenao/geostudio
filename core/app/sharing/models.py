# SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    or_,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.elements import ColumnElement

from app.clock import utcnow
from app.db import Base


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class GroupMember(Base):
    __tablename__ = "group_members"
    # PK = (group_id, user_id) : sans cet index, `WHERE user_id = ?` (can(),
    # catalogue) fait un Seq Scan (REV-279 c, trouvé au rejeu sur Postgres réel).
    __table_args__ = (Index("ix_group_members_user_id", "user_id"),)

    group_id: Mapped[str] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    # ARC-24 (ADR 0022) : "manual" (ajout humain, jamais retiré par la synchro) ou
    # "claim" (alimentée par le mapping claims→groupes, retirée au login suivant
    # quand le claim disparaît).
    origin: Mapped[str] = mapped_column(
        String, nullable=False, default="manual", server_default="manual"
    )


class GroupClaimMapping(Base):
    """Mapping administré `valeur de claim IdP → groupe du cœur` (ARC-24, ADR 0022).
    Sa seule existence vaut opt-in du groupe : un groupe sans mapping n'est jamais
    alimenté par l'IdP."""

    __tablename__ = "group_claim_mappings"
    __table_args__ = (UniqueConstraint("tenant_id", "claim_value", "group_id", name="uq_gcm"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    group_id: Mapped[str] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), nullable=False
    )
    claim_value: Mapped[str] = mapped_column(String, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


ShareRole = Literal["viewer", "editor", "manager"]
_ROLE_CHECK = "role IN ('viewer', 'editor', 'manager')"


def share_active(model: "type[ItemShare] | type[CollectionShare]") -> ColumnElement[bool]:
    """AUD-097 : filtre SQL « partage non expiré » (expires_at NULL = sans échéance). Colonne
    DateTime naïve en UTC, comparée à `datetime.now(UTC)` rendu naïf ci-dessous.
    Seul point de définition : TOUT lecteur de item_shares/collection_shares l'applique."""
    return or_(
        model.expires_at.is_(None), model.expires_at > datetime.now(UTC).replace(tzinfo=None)
    )


class ItemShare(Base):
    __tablename__ = "item_shares"
    __table_args__ = (CheckConstraint(_ROLE_CHECK, name="ck_item_shares_role"),)

    item_id: Mapped[str] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[str] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    role: Mapped[ShareRole] = mapped_column(String, nullable=False)
    # AUD-097 : échéance facultative du partage (NULL = sans échéance), lue via share_active().
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ShareLink(Base):
    """Lien de partage à échéance (GAP-12, chantier 4.23) — jeton révocable
    présenté à un tiers externe, distinct du partage groupe/rôle plat
    (ItemShare) : cf. app/sharing/share_links.py pour le jeton lui-même."""

    __tablename__ = "share_link"
    __table_args__ = (Index("ix_share_link_tenant_item", "tenant_id", "item_id"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    item_id: Mapped[str] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    # SEC-17 : origines (scheme://hôte[:port]) autorisées à encadrer /embed/:token ; [] = partout.
    allowed_origins: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False, server_default=text("'[]'")
    )


class CollectionGeoLimit(Base):
    """Limite géographique de lecture/écriture (GAP-27, REV-121) : géométrie
    GeoJSON (Polygon/MultiPolygon, 4326) attachée à (collection × rôle|groupe).
    Cf. docs/archive/v0/superpowers/specs/2026-10-10-sp-geo-limits-design.md."""

    __tablename__ = "collection_geo_limits"
    __table_args__ = (
        UniqueConstraint("collection_id", "target_type", "target_id", name="uq_geo_limit_target"),
        Index("ix_geo_limits_tenant_collection", "tenant_id", "collection_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    collection_id: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), nullable=False
    )
    target_type: Mapped[str] = mapped_column(String, nullable=False)  # "role" | "group"
    target_id: Mapped[str] = mapped_column(String, nullable=False)
    geometry: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class CollectionShare(Base):
    __tablename__ = "collection_shares"
    __table_args__ = (CheckConstraint(_ROLE_CHECK, name="ck_collection_shares_role"),)

    collection_id: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[str] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    role: Mapped[ShareRole] = mapped_column(String, nullable=False)
    # AUD-097 : échéance facultative du partage (NULL = sans échéance), lue via share_active().
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
