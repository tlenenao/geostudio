# SPDX-License-Identifier: Apache-2.0
"""Routes de conformité RGPD (SP-58) : anonymisation d'utilisateur (Tâche 7)
et purge de tenant (Tâches 9-10) — regroupées dans le même module pour
garder les deux opérations de conformité au même endroit (décision de la
Tâche 7, documentée dans le message de commit)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import chain as audit_chain
from app.audit.models import AuditLog
from app.audit.retention import row_to_dict
from app.audit.writer import write_audit
from app.auth.dependency import forbid_api_key, get_current_user
from app.compliance.accounts import (
    AccountErasedError,
    AccountLockoutError,
    disable_user,
    enable_user,
)
from app.compliance.export import export_user_data
from app.compliance.models import PurgeReceipt
from app.compliance.service import (
    AnonymizationLockoutError,
    UserAlreadyErasedError,
    anonymize_user,
)
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.jobs.enqueue import check_backpressure, enqueue
from app.roles.guards import RequirePrivilege, require_privilege
from app.roles.privileges import Privilege
from app.tenants.models import Tenant
from app.users.models import User

router = APIRouter(prefix="/compliance")

_PURGE_STALE = timedelta(hours=24)


class EraseRequest(InputModel):
    # AUD-094 : confirmation explicite, nom d'utilisateur de la cible.
    confirmUsername: str = Field(min_length=1)


@router.post("/users/{user_id}/erase", status_code=204, dependencies=[Depends(forbid_api_key)])
def erase_user(
    user_id: str,
    body: EraseRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    target_id = user.id if user_id == "me" else user_id
    if target_id != user.id:
        # Un autre utilisateur du même tenant : requiert admin.users.manage
        # (déjà utilisé par UsersAdminPage, cf. CLAUDE.md SP-38) — pas de
        # nouveau privilège nécessaire pour ce cas (spec §3.2).
        require_privilege(session, user, Privilege.ADMIN_USERS_MANAGE.value)
    target = session.get(User, target_id)
    if target is None or target.tenant_id != user.tenant_id:
        raise ApiError(
            404, ErrorCode.USER_NOT_FOUND_IN_THIS_TENANT, "user not found in this tenant"
        )
    if body.confirmUsername != target.username:
        raise ApiError(
            409,
            ErrorCode.CONFIRMATION_USERNAME_DOES_NOT_MATCH,
            "confirmation username does not match",
        )
    try:
        anonymize_user(session, tenant_id=user.tenant_id, user_id=target_id, actor_id=user.id)
        session.commit()
    except LookupError as exc:
        # Jamais d'anonymisation cross-tenant, même avec le privilège —
        # anonymize_user vérifie déjà tenant_id == user.tenant_id, mais un
        # id qui n'existe pas du tout dans CE tenant lève la même erreur :
        # les deux cas sont indistinguables de l'extérieur (pas de fuite
        # d'information sur l'existence d'un compte dans un autre tenant).
        raise ApiError(
            404, ErrorCode.USER_NOT_FOUND_IN_THIS_TENANT, "user not found in this tenant"
        ) from exc
    except UserAlreadyErasedError as exc:
        raise ApiError(409, ErrorCode.USER_ALREADY_ERASED, "user already erased") from exc
    except AnonymizationLockoutError as exc:
        raise ApiError(409, ErrorCode.ANONYMIZATION_LOCKOUT, str(exc)) from exc


def _account_state(target: User) -> dict[str, str | None]:
    return {
        "id": target.id,
        "disabledAt": target.disabled_at.isoformat() if target.disabled_at else None,
    }


@router.post(
    "/users/{user_id}/disable",
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_USERS_MANAGE.value)),
    ],
)
def disable_account(
    user_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, str | None]:
    """SEC-05 : désactive un compte et révoque clés d'API, liens, jetons et webhooks."""
    if user_id == user.id:
        raise ApiError(
            409, ErrorCode.CANNOT_DISABLE_YOUR_OWN_ACCOUNT, "cannot disable your own account"
        )
    try:
        target = disable_user(
            session, tenant_id=user.tenant_id, user_id=user_id, actor_id=user.id, source="admin"
        )
    except LookupError as exc:
        raise ApiError(
            404, ErrorCode.USER_NOT_FOUND_IN_THIS_TENANT, "user not found in this tenant"
        ) from exc
    except AccountLockoutError as exc:
        raise ApiError(409, ErrorCode.CANNOT_LEAVE_THE_TENANT_WITHOUT_AN_ADMIN, str(exc)) from exc
    except AccountErasedError as exc:
        raise ApiError(409, ErrorCode.USER_ALREADY_ERASED, "user already erased") from exc
    session.commit()
    return _account_state(target)


@router.post(
    "/users/{user_id}/enable",
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_USERS_MANAGE.value)),
    ],
)
def enable_account(
    user_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, str | None]:
    """SEC-05 : lève la désactivation ; aucun identifiant révoqué n'est restauré."""
    try:
        target = enable_user(
            session, tenant_id=user.tenant_id, user_id=user_id, actor_id=user.id, source="admin"
        )
    except LookupError as exc:
        raise ApiError(
            404, ErrorCode.USER_NOT_FOUND_IN_THIS_TENANT, "user not found in this tenant"
        ) from exc
    except AccountErasedError as exc:
        raise ApiError(409, ErrorCode.USER_ALREADY_ERASED, "user already erased") from exc
    session.commit()
    return _account_state(target)


class PurgeConfirmRequest(InputModel):
    confirmSlug: str


class PurgeTriggeredResponse(BaseModel):
    jobId: str


class PurgeReceiptResponse(BaseModel):
    id: str
    tenantSlug: str
    requestedByUserId: str
    requestedAt: str
    completedAt: str | None = None  # None tant que la purge n'est pas terminée
    counts: dict[str, int]
    # REV-344 : pending (verrou de la route) → running (job) → done/failed.
    status: Literal["pending", "running", "done", "failed"] = "done"
    error: str | None = None


def get_purge_task_deferrer() -> Callable[[str, str, str], None]:  # overridden in tests
    def deferrer(purge_id: str, tenant_id: str, requested_by_user_id: str) -> None:
        from app.compliance.jobs import purge_tenant_task

        enqueue(
            purge_tenant_task,
            purge_id=purge_id,
            tenant_id=tenant_id,
            requested_by_user_id=requested_by_user_id,
        )

    return deferrer


@router.post(
    "/tenants/{tenant_id}/purge", status_code=202, dependencies=[Depends(forbid_api_key)]
)  # revue SP-L2 I2 : irréversible, session interactive seulement
def request_tenant_purge(
    tenant_id: str,
    body: PurgeConfirmRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    defer_task: Callable[[str, str, str], None] = Depends(get_purge_task_deferrer),
) -> PurgeTriggeredResponse:
    # Jamais d'acteur cross-tenant (spec §1.2/§3.3, aucun rôle
    # "super-admin" n'existe dans ce dépôt) : la purge ne peut cibler que
    # le tenant de l'appelant lui-même, quel que soit son privilège.
    if tenant_id != user.tenant_id:
        raise ApiError(
            403, ErrorCode.CROSS_TENANT_PURGE_NOT_SUPPORTED, "cross-tenant purge not supported"
        )
    require_privilege(session, user, Privilege.COMPLIANCE_MANAGE.value)
    # Verrou de ligne : deux demandes concurrentes se sérialisent (la 2e voit le reçu `pending`).
    tenant = session.get(Tenant, tenant_id, with_for_update=True)
    if tenant is None or body.confirmSlug != tenant.slug:
        raise ApiError(400, ErrorCode.CONFIRMATION_SLUG_MISMATCH, "confirmation slug mismatch")
    # REV-344 a : une seule purge à la fois par tenant. Un reçu bloqué depuis plus de
    # `_PURGE_STALE` (worker mort) ne verrouille plus.
    in_progress = session.scalar(
        select(PurgeReceipt.id).where(
            PurgeReceipt.tenant_slug == tenant.slug,
            PurgeReceipt.status.in_(("pending", "running")),
            PurgeReceipt.requested_at > datetime.now(UTC).replace(tzinfo=None) - _PURGE_STALE,
        )
    )
    if in_progress is not None:
        raise ApiError(
            409, ErrorCode.A_PURGE_IS_ALREADY_IN_PROGRESS, "a purge is already in progress"
        )
    from app.compliance.jobs import purge_tenant_task

    check_backpressure(purge_tenant_task)  # 503 job_queue_full avant tout reçu `pending`
    purge_id = str(uuid.uuid4())
    session.add(
        PurgeReceipt(
            id=purge_id,
            tenant_slug=tenant.slug,
            requested_by_user_id=user.id,
            requested_at=datetime.now(UTC),
            counts={},
            status="pending",
            purged_tenant_id=tenant.id,
        )
    )
    write_audit(
        session,
        tenant_id=tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tenant.purge_requested",
        object_type="tenant",
        object_id=tenant_id,
        payload={},
    )
    session.commit()
    # Défère APRÈS le commit de l'audit (même patron que create_upload_job/
    # create_terrain3d_upload) : le job ne doit jamais démarrer avant que
    # la ligne d'audit qui le justifie soit visible.
    try:
        defer_task(purge_id, tenant_id, user.id)
    except Exception as exc:
        # Reçu `pending` sans job : on le clôt en échec pour ne pas verrouiller la purge.
        receipt = session.get(PurgeReceipt, purge_id)
        if receipt is not None:
            receipt.status = "failed"
            receipt.error = "mise en file impossible"
            session.commit()
        raise ApiError(
            503, ErrorCode.PURGE_COULD_NOT_BE_QUEUED, "purge could not be queued"
        ) from exc
    return PurgeTriggeredResponse(jobId=purge_id)


@router.get(
    "/purges/{purge_id}",
    response_model=PurgeReceiptResponse,
    dependencies=[Depends(RequirePrivilege(Privilege.COMPLIANCE_MANAGE.value))],
)
def get_purge_status(
    purge_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> Any:
    receipt = session.get(PurgeReceipt, purge_id)
    caller_tenant = session.get(Tenant, user.tenant_id)
    # AUD-121/M1 : le reçu d'un autre tenant est indistinguable d'un id inconnu.
    if receipt is not None and (caller_tenant is None or receipt.tenant_slug != caller_tenant.slug):
        receipt = None
    if receipt is None:
        # Distinction impossible entre "encore en cours" et "jamais
        # déclenché" (purge_receipts n'a pas de FK vers tenants, donc pas
        # de moyen de vérifier que purge_id a été légitimement émis pour LE
        # tenant de l'appelant avant que le job ne se termine) — 202 tant
        # qu'aucune ligne n'existe est le signal attendu par le client
        # (patron GET /uploads/{job_id}, ici sans ligne de statut
        # intermédiaire propre à la purge).
        raise ApiError(
            202, ErrorCode.PURGE_STILL_IN_PROGRESS_OR_UNKNOWN, "purge still in progress or unknown"
        )
    body = PurgeReceiptResponse(
        id=receipt.id,
        tenantSlug=receipt.tenant_slug,
        requestedByUserId=receipt.requested_by_user_id,
        requestedAt=receipt.requested_at.isoformat(),
        completedAt=receipt.completed_at.isoformat() if receipt.completed_at else None,
        counts=receipt.counts,
        status=cast(Literal["pending", "running", "done", "failed"], receipt.status),
        error=receipt.error,
    )
    if receipt.status in ("pending", "running"):
        # REV-364 f : un reçu existant mais non terminé = 202 avec son vrai corps
        # (statut lisible), pas un problem+json ; completedAt reste null.
        return JSONResponse(status_code=202, content=body.model_dump(mode="json"))
    return body


@router.get("/users/{user_id}/export", dependencies=[Depends(forbid_api_key)])
def export_user(
    user_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    """Droit d'accès/portabilité (RGPD Art. 15/20, AUD-120) : « me » pour soi-même, sinon
    `compliance.manage` (DPO). L'export est lui-même audité."""
    target_id = user.id if user_id == "me" else user_id
    if target_id != user.id:
        require_privilege(session, user, Privilege.COMPLIANCE_MANAGE.value)
    try:
        dossier = export_user_data(session, tenant_id=user.tenant_id, user_id=target_id)
    except LookupError as exc:
        raise ApiError(
            404, ErrorCode.USER_NOT_FOUND_IN_THIS_TENANT, "user not found in this tenant"
        ) from exc
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="user.export",
        object_type="user",
        object_id=target_id,
        payload={},
    )
    session.commit()
    return dossier


class AuditPage(BaseModel):
    items: list[dict[str, Any]]
    nextAfterId: int | None = None


@router.get(
    "/audit",
    response_model=AuditPage,
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.COMPLIANCE_MANAGE.value)),
    ],
)
def export_audit(
    afterId: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=5000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> AuditPage:
    """Export du journal d'audit du tenant, paginé par curseur d'id (DPO/SIEM, AUD-092)."""
    audit_chain.seal_all(session, user.tenant_id)
    rows = session.scalars(
        select(AuditLog)
        .where(AuditLog.tenant_id == user.tenant_id, AuditLog.id > afterId)
        .order_by(AuditLog.id)
        .limit(limit + 1)
    ).all()
    page, more = rows[:limit], len(rows) > limit
    session.commit()
    return AuditPage(
        items=[row_to_dict(r) for r in page], nextAfterId=page[-1].id if more and page else None
    )


class AuditVerification(BaseModel):
    ok: bool
    checked: int
    lastSeq: int | None = None
    headHash: str | None = None
    brokenAtSeq: int | None = None
    unsealed: int


@router.get(
    "/audit/verify",
    response_model=AuditVerification,
    dependencies=[Depends(RequirePrivilege(Privilege.COMPLIANCE_MANAGE.value))],
)
def verify_audit(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    """Recalcule la chaîne de hachage de l'audit du tenant (AUD-092)."""
    audit_chain.seal_all(session, user.tenant_id)
    result = audit_chain.verify(session, user.tenant_id)
    session.commit()
    return result
