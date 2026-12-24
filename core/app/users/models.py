# SPDX-License-Identifier: Apache-2.0
from datetime import datetime
from typing import cast

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.clock import utcnow
from app.db import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "oidc_sub", name="uq_users_tenant_oidc_sub"),
        sa.CheckConstraint(
            "(disabled_at IS NULL) = (disabled_source IS NULL)", name="ck_users_disabled_consistent"
        ),
        sa.CheckConstraint(
            "disabled_source IN ('admin', 'idp', 'idp_deleted')",
            name="ck_users_disabled_source_values",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    oidc_sub: Mapped[str] = mapped_column(String, nullable=False)
    username: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str | None] = mapped_column(String, nullable=True)
    first_name: Mapped[str] = mapped_column(String, default="", server_default="")
    last_name: Mapped[str] = mapped_column(String, default="", server_default="")
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), nullable=False)
    # Colonne synchronisée, PAS une source de vérité indépendante : réglée
    # uniquement par get_or_create_user()/set_user_role() (app.users.repository),
    # toujours en même temps que role_id. ~20 lecteurs existants (decide(),
    # list_visible_collections(), app.mcp.tools, app.pipelines, app.dcat,
    # app.stac…) la consomment comme signal — préservée à l'identique pour ne
    # pas les toucher (design, résolution documentée en tête de ce plan).
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa.false()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    # Additive, nullable (SP-58 Tâche 6, migration 0039) : horodatage de
    # l'anonymisation (app.compliance.service::anonymize_user, Tâche 7).
    # None = compte jamais anonymisé. Sert à l'idempotence (un second appel
    # sur ce user_id est un échec explicite, pas une double écriture
    # silencieuse) et à l'affichage admin ("compte effacé le …").
    erased_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # SEC-05 (migration 0230) : compte désactivé (route admin ou synchro Keycloak). Un compte
    # désactivé n'agit plus par aucun canal ; `disabled_source` : admin | idp | idp_deleted.
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    disabled_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # AUD-115 (migration 0180) : langue (`fr`|`en`) et fuseau IANA ; NULL = défaut d'instance / UTC.
    locale: Mapped[str | None] = mapped_column(String(8), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # REV-423 (migration 0329) : posée par POST /me/sign-out ; un jeton OIDC émis avant est refusé.
    tokens_valid_after: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # AUD-091 : plafond posé par une clé d'API pour la requête en cours ; non
    # persisté (attributs de classe non annotés, ignorés par le mapping), porté
    # par l'instance de la session de la requête et lu par has_privilege.
    api_key_scopes = cast("frozenset[str] | None", None)
    api_key_read_only = False
    # Z06 : id de la clé d'API de la requête (budget de débit propre à la clé).
    api_key_id = cast("str | None", None)

    @property
    def is_active(self) -> bool:
        """Faux pour un compte effacé (RGPD) ou désactivé (SEC-05) : seule source pour décider
        si un compte peut encore agir."""
        return self.erased_at is None and self.disabled_at is None

    def acts_as_admin(self) -> bool:
        """`is_admin` plafonné par la portée d'une clé d'API (revue SP-L2, I1) :
        le court-circuit admin de can() sur les collections vaut le privilège
        admin.collections.manage. Seule source pour `actor_is_admin=` ;
        `is_admin` lui-même n'est jamais modifié."""
        scopes = self.api_key_scopes
        return self.is_admin and (scopes is None or "admin.collections.manage" in scopes)
