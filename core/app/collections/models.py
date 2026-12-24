# SPDX-License-Identifier: Apache-2.0
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.clock import utcnow
from app.db import Base


class Collection(Base):
    __tablename__ = "collections"
    __table_args__ = (
        UniqueConstraint("tenant_id", "table_name", name="uq_collections_tenant_table"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)  # slug, défaut = table_name
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    table_name: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(String, default="", server_default="")
    pk_column: Mapped[str] = mapped_column(String, nullable=False)
    geometry_column: Mapped[str | None] = mapped_column(String, nullable=True)
    geometry_type: Mapped[str | None] = mapped_column(String, nullable=True)
    srid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feature_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa.false()
    )
    # ADR 0038 option 5 : faux = collection sensible, aucune saisie mise en file hors ligne
    # (schéma et kits portent `offline: false`).
    offline_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=sa.true()
    )
    # ARC-11 / ADR 0018 : exposition WFS 2.0 + OGC API Tiles, désactivée par défaut
    # (comme Esri : « à activer explicitement ») ; sans effet si CORE_OWS_ENABLED=false.
    ows_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa.false()
    )
    editable: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=sa.true()
    )
    # L8 (AUD-070) : une écriture sans géométrie est refusée (validate_feature).
    geometry_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa.false()
    )
    # [{"key": str, "label": str}] — champs `attachment` déclarés (chantier
    # 4.12) ; pas de colonne SQL réelle par champ, cf.
    # docs/archive/v0/superpowers/specs/2026-09-04-sp40-pieces-jointes-design.md §3.1.
    # server_default="[]" en chaîne nue (comme la migration 0032). Le
    # contournement du piège de comparaison décrit dans
    # test_model_alembic_parity.py vit uniquement côté test (comparateur JSON
    # dédié), pas ici — cf. _compare_server_default dans
    # tests/test_model_alembic_parity.py.
    attachment_fields: Mapped[list[Any]] = mapped_column(
        JSON, default=list, nullable=False, server_default="[]"
    )
    # Noms de colonnes réelles marquées sensibles (GAP-22, masquage par
    # colonne) — jamais pk_column/geometry_column/tenant_id, validé côté
    # route (app/collections/routes.py::_reject_invalid_sensitive_fields).
    sensitive_fields: Mapped[list[Any]] = mapped_column(
        JSON, default=list, nullable=False, server_default="[]"
    )
    # ARC-13 : {champ: {"type": "list", "values": [...]} | {"type": "range", "min", "max"}} et
    # {"field": str, "items": [{"value", "label", "defaults", "domains"}]} (ou {} = aucun) ;
    # appliqués à l'écriture seulement (app/features/validation.py), jamais rétro-appliqués.
    field_domains: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False, server_default="{}"
    )
    subtypes: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False, server_default="{}"
    )
    # ARC-14 : règles d'attributs CEL [{id, kind: calculation|constraint|batch, field?, expression,
    # message, mode}] ; calculation/constraint appliquées à l'écriture, batch en job de qualité.
    attribute_rules: Mapped[list[Any]] = mapped_column(
        JSON, default=list, nullable=False, server_default="[]"
    )
    # Métadonnées ouvertes (chantier 4.9,
    # docs/archive/v0/superpowers/specs/2026-09-04-sp41-metadonnees-licence-design.md §1.1).
    # Convention
    # str/default="" (pas None) : un PATCH ne peut jamais distinguer un champ
    # omis d'un champ explicitement remis à None, donc "" porte le sens
    # "non déclaré" partout ici, cohérent avec description ci-dessus.
    license: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    license_uri: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    producer: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    contact: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    update_frequency: Mapped[str] = mapped_column(
        String, default="", server_default="", nullable=False
    )
    lineage: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    language: Mapped[str] = mapped_column(String, default="fr", server_default="fr", nullable=False)
    version: Mapped[str] = mapped_column(String, default="", server_default="", nullable=False)
    temporal_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    temporal_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    # AUD-047 : mots-clés libres + thème INSPIRE (code, cf. app.catalog.metadata.INSPIRE_THEMES).
    keywords: Mapped[list[Any]] = mapped_column(
        JSON, default=list, nullable=False, server_default="[]"
    )
    inspire_theme: Mapped[str] = mapped_column(
        String, default="", server_default="", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class CollectionTileVersion(Base):
    """GEO-06 : journal append-only des écritures d'une table physique de collection (trigger
    statement-level `gs_tile_version`, migration 0280). Version = somme de `n` des lignes visibles
    (app.collections.ddl) ; clé de cache des tuiles."""

    __tablename__ = "collection_tile_versions"
    __table_args__ = (Index("ix_collection_tile_versions_table_id", "table_name", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    table_name: Mapped[str] = mapped_column(String, nullable=False)
    # Tenant de l'écrivain (GUC app.tenant_id), sinon celui de la dernière ligne de la table.
    tenant_id: Mapped[str] = mapped_column(String, nullable=False)
    n: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class TileCacheEntry(Base):
    """O06 / REV-494 : niveau partagé (entre processus et réplicas) du cache de tuiles MVT
    (app.features.tile_cache, migration 0327). UNLOGGED : un cache, perdu sans dommage au crash.
    Clé = SHA-256 de tout ce qui détermine les octets visibles (tenant, version, masquage, limites
    géographiques...) ; pas d'audit_log (écriture à chaque tuile manquée, comme
    rate_limit_counters)."""

    __tablename__ = "tile_cache_entries"
    __table_args__ = (
        Index("ix_tile_cache_entries_created_at", "created_at"),
        {"prefixes": ["UNLOGGED"]},
    )

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[bytes] = mapped_column(sa.LargeBinary, nullable=False)  # b"" = 204
    aggregated: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    truncated: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class CollectionIndex(Base):
    """Spec 0181 / GEO-08 : index d'attribut déclaré par un administrateur de collections,
    construit hors transaction (`CREATE INDEX CONCURRENTLY`) par app.collections.jobs."""

    __tablename__ = "collection_indexes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "collection_id", "field", "kind", name="uq_collection_indexes_field_kind"
        ),
        Index("ix_collection_indexes_tenant_collection", "tenant_id", "collection_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    collection_id: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), nullable=False
    )
    field: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # btree | trgm
    index_name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="pending", server_default="pending"
    )  # pending | building | ready | failed | dropping
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
