# SPDX-License-Identifier: Apache-2.0
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.clock import utcnow
from app.db import Base


class AuditLog(Base):
    __tablename__ = "audit_log"
    # cf. 0045_p24_indexes.py (P24.01) : fenêtre temporelle par tenant
    # (usage.summarize, list_tasks) et filtre par acteur.
    __table_args__ = (
        Index("ix_audit_log_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_log_tenant_actor_created", "tenant_id", "actor_id", "created_at"),
        # AUD-092 : scellement (lignes sans hash) et vérification (ordre de la chaîne).
        Index("ix_audit_log_tenant_chain", "tenant_id", "chain_seq"),
        Index("ix_audit_log_unsealed", "tenant_id", "id", postgresql_where=text("hash IS NULL")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String, nullable=True)
    actor_kind: Mapped[str] = mapped_column(String, nullable=False)  # "user" | "agent" | "system"
    action: Mapped[str] = mapped_column(String, nullable=False)
    object_type: Mapped[str] = mapped_column(String, nullable=False)
    object_id: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # REV-430 : contexte de la requête d'origine (NULL hors requête : jobs, CLI). Hors du hachage,
    # comme le payload : l'IP est une donnée personnelle effacée avec le compte.
    request_id: Mapped[str | None] = mapped_column(String, nullable=True)
    ip: Mapped[str | None] = mapped_column(String, nullable=True)
    # AUD-092 : chaîne de hachage par tenant, posée par app.audit.chain.seal (jamais à
    # l'écriture). Le hachage couvre qui/quoi/quand, PAS le payload (texte libre effaçable
    # au titre du RGPD, cf. compliance.service.anonymize_user).
    chain_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prev_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    hash: Mapped[str | None] = mapped_column(String, nullable=True)
