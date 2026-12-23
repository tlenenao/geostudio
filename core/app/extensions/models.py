# SPDX-License-Identifier: Apache-2.0
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.clock import utcnow
from app.db import Base


class Extension(Base):
    __tablename__ = "extensions"
    __table_args__ = (
        sa.CheckConstraint("isolation IN ('sandbox', 'trusted')", name="ck_extensions_isolation"),
    )

    # Clé primaire composite (id, tenant_id) : id = type du widget côté shell
    # (ex. "acme.gauge"), PAS unique seul — deux tenants peuvent enregistrer
    # le même type. Pas de surrogate séparé (contrairement à
    # Collection.id/table_name) : il n'y a ici aucune ressource physique
    # sous-jacente à découpler du nom d'enregistrement.
    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    tag: Mapped[str] = mapped_column(String, nullable=False)
    label: Mapped[str] = mapped_column(String, nullable=False)
    module_url: Mapped[str] = mapped_column(String, nullable=False)
    props: Mapped[list] = mapped_column(JSON, nullable=False)
    events: Mapped[list | None] = mapped_column(JSON, nullable=True)
    actions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    default_size: Mapped[dict] = mapped_column(JSON, nullable=False)
    permissions: Mapped[dict] = mapped_column(JSON, nullable=False)
    sdk_version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False, server_default=sa.text("1")
    )
    integrity: Mapped[str | None] = mapped_column(String, nullable=True)
    connect_hosts: Mapped[list] = mapped_column(
        JSON, default=list, nullable=False, server_default=sa.text("'[]'")
    )
    img_hosts: Mapped[list] = mapped_column(
        JSON, default=list, nullable=False, server_default=sa.text("'[]'")
    )
    # D6 : sandbox (iframe opaque) par défaut ; trusted = in-DOM, réservé aux origines de
    # l'opérateur.
    isolation: Mapped[str] = mapped_column(
        String, default="sandbox", nullable=False, server_default=sa.text("'sandbox'")
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=sa.true()
    )
    # ADR 0043 § 2 : liste blanche `compose_ui` du tenant (vide par défaut) ; activée ne suffit pas.
    composable: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa.false()
    )
    # P08 : capacités du contrat DOM v2 (`ExtensionCapabilities`) ; NULL pour toute ligne v1.
    capabilities: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
