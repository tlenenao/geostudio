# SPDX-License-Identifier: Apache-2.0
"""Jeux d'exemple chargés par utilisateur (UX-05). Une ligne = un jeu chargé une fois par
utilisateur ; supprimer la collection supprime la ligne (CASCADE) et rend le jeu rechargeable."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.clock import naive_utcnow
from app.db import Base


class SampleDataset(Base):
    __tablename__ = "sample_datasets"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "sample_id", "loaded_by", name="uq_sample_datasets_tenant_sample_user"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    sample_id: Mapped[str] = mapped_column(String, nullable=False)
    collection_id: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), nullable=False
    )
    map_item_id: Mapped[str | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True
    )
    loaded_by: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow, nullable=False)
