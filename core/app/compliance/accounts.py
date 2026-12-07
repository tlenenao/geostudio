# SPDX-License-Identifier: Apache-2.0
"""Cycle de vie d'un compte (SEC-05) : désactivation, réactivation, et révocation commune
avec l'effacement RGPD. Placé dans app.compliance : seule couche qui peut importer à la fois
clés d'API, partage, webhooks, pipelines et soumissions publiques (contrat de couches)."""

from datetime import UTC, datetime

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.apikeys.service import revoke_all_for_user
from app.audit.writer import write_audit
from app.outbox.models import FileTrigger, OutboundWebhook
from app.pipelines.models import PipelineWebhookToken
from app.public_submit.models import SubmissionToken
from app.roles.repository import count_users_with_privileges, get_role
from app.sharing.models import ShareLink
from app.users.models import User

# Même liste que app/auth/routes.py::patch_user (PATCH /users/{id}).
ANTI_LOCKOUT_PRIVILEGES = ("admin.users.manage", "admin.roles.manage")


class AccountLockoutError(Exception):
    """La cible est le dernier titulaire d'un privilège anti-lockout du tenant."""


class AccountErasedError(Exception):
    """Un compte effacé (RGPD) n'a plus d'état à changer."""


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def last_anti_lockout_privilege(session: Session, *, tenant_id: str, user: User) -> str | None:
    if not user.is_active:  # un compte déjà inactif ne compte pas : le retirer ne retire rien
        return None
    role = get_role(session, tenant_id=tenant_id, role_id=user.role_id)
    if role is None:
        return None
    for privilege in ANTI_LOCKOUT_PRIVILEGES:
        if privilege in role.privileges and (
            count_users_with_privileges(session, tenant_id=tenant_id, privileges=[privilege]) == 1
        ):
            return privilege
    return None


def revoke_user_credentials(session: Session, *, tenant_id: str, user_id: str, reason: str) -> None:
    """Plus rien n'agit au nom du compte : clés d'API, jetons de webhook entrant, liens de
    partage, jetons de soumission publique, webhooks sortants, déclencheurs fichier."""
    now = _now()
    revoke_all_for_user(session, tenant_id=tenant_id, user_id=user_id)
    session.execute(
        delete(PipelineWebhookToken).where(
            PipelineWebhookToken.tenant_id == tenant_id, PipelineWebhookToken.created_by == user_id
        )
    )
    session.execute(
        update(ShareLink)
        .where(
            ShareLink.tenant_id == tenant_id,
            ShareLink.created_by == user_id,
            ShareLink.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.execute(
        update(SubmissionToken)
        .where(
            SubmissionToken.tenant_id == tenant_id,
            SubmissionToken.created_by == user_id,
            SubmissionToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.execute(
        update(OutboundWebhook)
        .where(OutboundWebhook.tenant_id == tenant_id, OutboundWebhook.created_by == user_id)
        .values(enabled=False, disabled_reason=reason)
    )
    session.execute(
        update(FileTrigger)
        .where(FileTrigger.tenant_id == tenant_id, FileTrigger.created_by == user_id)
        .values(enabled=False, last_error=reason)
    )


def _target(session: Session, tenant_id: str, user_id: str) -> User:
    user = session.get(User, user_id)
    if user is None or user.tenant_id != tenant_id:
        raise LookupError(f"user '{user_id}' not found in tenant '{tenant_id}'")
    if user.erased_at is not None:
        raise AccountErasedError(user_id)
    return user


def _audit(session: Session, *, tenant_id: str, actor_id: str | None, action: str, user_id: str,
           source: str) -> None:  # fmt: skip
    write_audit(
        session,
        tenant_id=tenant_id,
        actor_id=actor_id,
        actor_kind="user" if actor_id else "system",
        action=action,
        object_type="user",
        object_id=user_id,
        payload={"source": source},
    )


def disable_user(
    session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str
) -> User:
    user = _target(session, tenant_id, user_id)
    if user.disabled_at is not None:
        # Une décision admin sur un compte déjà désactivé par l'IdP prend la main : une
        # réactivation dans Keycloak ne doit plus la lever (revue T11 I1).
        if source == "admin" and user.disabled_source != "admin":
            user.disabled_source = "admin"
            session.flush()
            _audit(session, tenant_id=tenant_id, actor_id=actor_id, action="user.disable",
                   user_id=user_id, source=source)  # fmt: skip
        return user
    privilege = last_anti_lockout_privilege(session, tenant_id=tenant_id, user=user)
    if privilege is not None:
        raise AccountLockoutError(f"cannot disable the last holder of '{privilege}' in this tenant")
    user.disabled_at = _now()
    user.disabled_source = source
    revoke_user_credentials(
        session, tenant_id=tenant_id, user_id=user_id, reason="compte désactivé"
    )
    session.flush()
    _audit(session, tenant_id=tenant_id, actor_id=actor_id, action="user.disable",
           user_id=user_id, source=source)  # fmt: skip
    return user


def enable_user(
    session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str
) -> User:
    user = _target(session, tenant_id, user_id)
    if user.disabled_at is None:
        return user
    user.disabled_at = None
    user.disabled_source = None
    session.flush()
    _audit(session, tenant_id=tenant_id, actor_id=actor_id, action="user.enable",
           user_id=user_id, source=source)  # fmt: skip
    return user
