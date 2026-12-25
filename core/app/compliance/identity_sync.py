# SPDX-License-Identifier: Apache-2.0
"""Synchronisation de l'état des comptes depuis Keycloak (SEC-05).

Lecture seule de l'API d'administration avec le client de service `geostudio-identity-sync`
(rôle realm-management/view-users, créé par scripts/install.sh). Appel interne au réseau
Docker (même hôte que le JWKS, déjà sans garde d'egress)."""

import logging
from collections.abc import Iterator
from typing import Any

import httpx
from sqlalchemy import select, union
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from app.apikeys.models import ApiKey
from app.compliance.accounts import AccountLockoutError, disable_user, enable_user
from app.outbox.models import FileTrigger, OutboundWebhook
from app.pipelines.models import PipelineWebhookToken
from app.public_submit.models import SubmissionToken
from app.sharing.models import ShareLink
from app.users.models import User

logger = logging.getLogger(__name__)
CLIENT_ID = "geostudio-identity-sync"
PAGE = 500
# REV-459 : borne de pagination (200 000 comptes désactivés) ; au-delà le tick échoue
# plutôt que de boucler, ou de réactiver à tort sur une liste tronquée.
MAX_PAGES = 400
_CERTS = "/protocol/openid-connect/certs"
# Utilisateur technique d'un client à compte de service : jamais un compte GeoStudio.
_SERVICE_ACCOUNT_PREFIX = "service-account-"
_warned_last_admins: set[str] = set()


class IdentitySyncError(RuntimeError):
    pass


def realm_base_from_jwks(jwks_url: str) -> str | None:
    if not jwks_url.endswith(_CERTS) or "/realms/" not in jwks_url:
        return None
    return jwks_url[: -len(_CERTS)]


def _admin_base(realm_base: str) -> str:
    return realm_base.replace("/realms/", "/admin/realms/", 1)


def fetch_admin_token(client: httpx.Client, realm_base: str, secret: str) -> str:
    response = client.post(
        f"{realm_base}/protocol/openid-connect/token",
        data={"grant_type": "client_credentials", "client_id": CLIENT_ID, "client_secret": secret},
    )
    response.raise_for_status()
    return str(response.json()["access_token"])


def _pages(
    client: httpx.Client, realm_base: str, token: str, **filters: str
) -> Iterator[list[dict[str, Any]]]:
    for page_number in range(MAX_PAGES):
        response = client.get(
            f"{_admin_base(realm_base)}/users",
            params={
                **filters,
                "briefRepresentation": "true",
                "first": page_number * PAGE,
                "max": PAGE,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        response.raise_for_status()
        page = response.json()
        yield page
        if len(page) < PAGE:
            return
    raise IdentitySyncError(f"plus de {MAX_PAGES * PAGE} comptes à lire dans Keycloak")


def fetch_disabled_subs(client: httpx.Client, realm_base: str, token: str) -> set[str]:
    # Filtre aussi côté client (défense en profondeur sur le paramètre `enabled`).
    return {
        u["id"]
        for page in _pages(client, realm_base, token, enabled="false")
        for u in page
        if not u.get("enabled", True)
        and not str(u.get("username", "")).startswith(_SERVICE_ACCOUNT_PREFIX)
    }


def fetch_known_subs(client: httpx.Client, realm_base: str, token: str) -> set[str]:
    return {u["id"] for page in _pages(client, realm_base, token) for u in page}


def fetch_deleted_subs(
    client: httpx.Client, realm_base: str, token: str, subs: set[str]
) -> set[str]:
    headers = {"Authorization": f"Bearer {token}"}
    deleted = set()
    for sub in sorted(subs):
        response = client.get(f"{_admin_base(realm_base)}/users/{sub}", headers=headers)
        if response.status_code == 404:
            deleted.add(sub)
        else:
            response.raise_for_status()
    return deleted


def _live(*criteria: ColumnElement[bool]) -> tuple[ColumnElement[bool], ...]:
    # `mock-sub` (CORE_AUTH_MODE=mock) n'existe jamais dans Keycloak : ni désactivé ni réactivé ici.
    return (
        User.disabled_at.is_(None),
        User.erased_at.is_(None),
        User.oidc_sub != "mock-sub",
        *criteria,
    )


def credential_holder_subs(session: Session) -> set[str]:
    """Comptes actifs qui détiennent encore un accès agissant en leur nom (borne les appels) :
    mêmes accès que `revoke_user_credentials`."""
    holders = union(
        select(ApiKey.created_by).where(ApiKey.revoked_at.is_(None)),
        select(ShareLink.created_by).where(ShareLink.revoked_at.is_(None)),
        select(SubmissionToken.created_by).where(SubmissionToken.revoked_at.is_(None)),
        select(PipelineWebhookToken.created_by),
        select(OutboundWebhook.created_by).where(OutboundWebhook.enabled.is_(True)),
        select(FileTrigger.created_by).where(FileTrigger.enabled.is_(True)),
    )
    return set(session.scalars(select(User.oidc_sub).where(*_live(User.id.in_(holders)))))


def active_subs(session: Session) -> set[str]:
    return set(session.scalars(select(User.oidc_sub).where(*_live())))


def idp_disabled_subs(session: Session) -> set[str]:
    """Candidats à la réactivation : leur existence dans Keycloak est vérifiée avant."""
    return set(
        session.scalars(
            select(User.oidc_sub).where(User.disabled_source == "idp", User.erased_at.is_(None))
        )
    )


def sync_identity_states(
    session: Session, *, disabled_subs: set[str], deleted_subs: set[str]
) -> tuple[int, int]:
    gone = disabled_subs | deleted_subs
    disabled = enabled = 0
    for user in session.scalars(select(User).where(*_live(User.oidc_sub.in_(gone)))).all():
        source = "idp" if user.oidc_sub in disabled_subs else "idp_deleted"
        try:
            disable_user(
                session, tenant_id=user.tenant_id, user_id=user.id, actor_id=None, source=source
            )
            disabled += 1
        except AccountLockoutError:
            # Rejoué à chaque tick : averti une fois par process, ensuite en debug (revue T11 m5).
            log = logger.debug if user.id in _warned_last_admins else logger.warning
            _warned_last_admins.add(user.id)
            log("synchro identité : %s, dernier administrateur, non désactivé", user.id)
    # Seule une désactivation venue de Keycloak est levée par Keycloak (jamais `admin`).
    # FOR UPDATE : un admin qui reprend la main entre-temps (disable_user) n'est pas écrasé.
    for user in session.scalars(
        select(User)
        .where(User.disabled_source == "idp", User.erased_at.is_(None))
        .with_for_update()
    ).all():
        if user.oidc_sub not in gone:
            enable_user(
                session, tenant_id=user.tenant_id, user_id=user.id, actor_id=None, source="idp"
            )
            enabled += 1
    return disabled, enabled
