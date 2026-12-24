# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Form, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apikeys.service import revoke_all_for_user
from app.audit.writer import write_audit
from app.auth import backchannel
from app.auth.dependency import (
    _mock_mode,
    forbid_api_key,
    get_current_user,
    is_admin_tools_enabled,
    is_appexport_enabled,
    is_copilot_enabled,
    is_etl_enabled,
    is_export_enabled,
    is_external_basemaps_enabled,
    is_pipeline_experimental_ops_enabled,
    is_quotas_enabled,
    is_raster_enabled,
    is_read_only_mode,
    is_routing_enabled,
    is_terrain3d_enabled,
    is_tileset3d_enabled,
)
from app.clock import naive_utcnow
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.roles.guards import (
    RequirePrivilege,
    has_privilege,
    require_privileges_within_ceiling,
    require_sharing_privilege,
)
from app.roles.privileges import Privilege
from app.roles.repository import count_users_with_privileges, get_role, roles_for_ids
from app.tenants.models import Tenant
from app.users.models import User
from app.users.repository import list_users, search_directory, set_user_role

router = APIRouter()


class MeCapabilities(BaseModel):
    """Les capacités du déploiement, servies avec le profil.

    Même contenu que `GET /instance`, qui reste servi sans authentification
    (page de connexion, mode démo). Le doublon est délibéré : le shell dérive
    l'état de ses domaines d'un profil unique (spec §6.6) au lieu de croiser
    deux requêtes dans chaque écran. `tests/test_auth_me_capabilities.py`
    interdit aux deux routes de diverger.
    """

    readOnly: bool
    etlEnabled: bool
    exportEnabled: bool
    appExportEnabled: bool
    tileset3dEnabled: bool
    terrain3dEnabled: bool
    copilotEnabled: bool
    adminToolsEnabled: bool
    quotasEnabled: bool
    rasterEnabled: bool
    routingEnabled: bool
    externalBasemapsEnabled: bool
    experimentalOpsEnabled: bool


class RoleSummary(BaseModel):
    id: str
    name: str
    slug: str


class MeResponse(BaseModel):
    id: str
    tenantId: str
    tenantSlug: str
    username: str
    email: str | None
    firstName: str
    lastName: str
    role: RoleSummary
    privileges: list[str]
    version: str
    capabilities: MeCapabilities
    # SEC-22 : hôte du fournisseur LLM effectif (null = copilote sans fournisseur réel).
    # Au premier niveau : les capacités restent des booléens égaux à `GET /instance`.
    # REV-574 : masqué (null) sans `settings.instance.manage`, le privilège des routes
    # /admin/copilot — l'hôte (et donc le fournisseur retenu) n'est montré qu'à qui configure.
    copilotProviderHost: str | None = None


def get_provider_host_resolver() -> Callable[[Session, str], str | None]:
    """SEC-22 : câblé dans main.py (app.copilot.governance) — app.auth est sous app.copilot
    dans le contrat de couches : pas d'arête vers le haut (patron de get_export_job_starter)."""
    return lambda _session, _tenant_id: None


@router.get("/me", response_model=MeResponse)
def get_me(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    provider_host: Callable[[Session, str], str | None] = Depends(get_provider_host_resolver),
) -> MeResponse:
    tenant = session.get(Tenant, user.tenant_id)
    role = get_role(session, tenant_id=user.tenant_id, role_id=user.role_id)
    # role_id est NOT NULL, jamais orphelin (suppression bloquée si en usage).
    assert role is not None
    return MeResponse(
        id=user.id,
        tenantId=user.tenant_id,
        tenantSlug=tenant.slug if tenant is not None else user.tenant_id,
        username=user.username,
        email=user.email,
        firstName=user.first_name,
        lastName=user.last_name,
        role=RoleSummary(id=role.id, name=role.name, slug=role.slug),
        privileges=role.privileges,
        version=request.app.version,
        capabilities=MeCapabilities(
            readOnly=is_read_only_mode(),
            etlEnabled=is_etl_enabled(),
            exportEnabled=is_export_enabled(),
            appExportEnabled=is_appexport_enabled(),
            tileset3dEnabled=is_tileset3d_enabled(),
            terrain3dEnabled=is_terrain3d_enabled(),
            copilotEnabled=is_copilot_enabled(),
            adminToolsEnabled=is_admin_tools_enabled(),
            quotasEnabled=is_quotas_enabled(),
            rasterEnabled=is_raster_enabled(),
            routingEnabled=is_routing_enabled(),
            externalBasemapsEnabled=is_external_basemaps_enabled(),
            experimentalOpsEnabled=is_pipeline_experimental_ops_enabled(),
        ),
        copilotProviderHost=(
            provider_host(session, user.tenant_id)
            if has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value)
            else None
        ),
    )


class PreferencesBody(InputModel):
    locale: Literal["fr", "en"] | None = None
    timezone: str | None = None


@router.get("/me/preferences", response_model=PreferencesBody)
def get_preferences(user: User = Depends(get_current_user)) -> PreferencesBody:
    return PreferencesBody(locale=user.locale, timezone=user.timezone)  # type: ignore[arg-type]


@router.put(
    "/me/preferences", response_model=PreferencesBody, dependencies=[Depends(forbid_api_key)]
)
def put_preferences(
    body: PreferencesBody,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> PreferencesBody:
    """AUD-115 : langue et fuseau de l'utilisateur courant (null = défaut d'instance / UTC)."""
    if body.timezone is not None:
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:  # OSError : nom trop long
            raise ApiError(422, ErrorCode.UNKNOWN_TIMEZONE, "unknown timezone") from exc
    user.locale = body.locale
    user.timezone = body.timezone
    session.flush()
    return body


@router.post("/me/sign-out", status_code=204, dependencies=[Depends(forbid_api_key)])
def sign_out(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    """REV-423 : appelée par le shell à la déconnexion ; tout jeton OIDC émis avant cet instant
    est désormais refusé (REST et /mcp), même s'il n'a pas expiré."""
    user.tokens_valid_after = naive_utcnow()
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="user.sign_out",
        object_type="user",
        object_id=user.id,
    )
    session.flush()


@router.post("/auth/backchannel-logout")
def backchannel_logout(
    logout_token: str = Form(default=""),
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    """REV-423 : OIDC Back-Channel Logout 1.0. Appelée par Keycloak (jamais par le shell), sans
    jeton d'accès : seule la signature du `logout_token` fait foi. Inexistante en mode mock."""
    if _mock_mode():
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    if not logout_token:
        raise backchannel.refuse("missing")
    backchannel.revoke_subject(session, backchannel.validate_logout_token(logout_token))
    return Response(status_code=200, headers={"Cache-Control": "no-store"})


class UserRolePatch(InputModel):
    roleId: str


def _user_json(user: User, role_slug: str) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "roleSlug": role_slug,
        "email": user.email,
        "firstName": user.first_name,
        "lastName": user.last_name,
        "createdAt": user.created_at.isoformat(),
        "erasedAt": user.erased_at.isoformat() if user.erased_at else None,
        "disabledAt": user.disabled_at.isoformat() if user.disabled_at else None,
    }


@router.get("/users/directory")
def get_users_directory(
    q: str = Query(min_length=2, max_length=100),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> list[dict[str, Any]]:
    """j13-005 : annuaire restreint (id, nom, e-mail — ni rôle ni statut) pour
    ajouter un membre à un groupe ; réservé à qui peut partager un kind, donc à qui
    peut créer des groupes. Déclaré avant toute route `/users/{id}` GET."""
    require_sharing_privilege(session, user)
    return [
        {"id": u.id, "username": u.username, "email": u.email}
        for u in search_directory(session, tenant_id=user.tenant_id, q=q)
    ]


@router.get("/users", dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_USERS_MANAGE.value))])
def get_users(
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
    q: str | None = None,
    roleId: str | None = None,
    sort: Literal["username", "email", "createdAt"] = "username",
    desc: bool = False,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    users, total = list_users(
        session,
        tenant_id=user.tenant_id,
        page=page,
        page_size=pageSize,
        q=q,
        role_id=roleId,
        sort=sort,
        desc=desc,
    )
    # REV-085 : une seule requête pour l'ensemble des role_id de la page,
    # au lieu d'un get_role() par utilisateur (même patron que
    # roles_for_items/get_access_facts_by_ids).
    roles_by_id = roles_for_ids(
        session, tenant_id=user.tenant_id, role_ids=[u.role_id for u in users]
    )
    result = [
        _user_json(u, roles_by_id[u.role_id].slug if u.role_id in roles_by_id else "")
        for u in users
    ]
    return {"users": result, "total": total}


@router.patch(
    "/users/{user_id}",
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_USERS_MANAGE.value)),
    ],  # AUD-094 : session interactive seulement
)
def patch_user(
    user_id: str,
    body: UserRolePatch,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    target = session.scalar(
        select(User).where(User.tenant_id == user.tenant_id, User.id == user_id)
    )
    if target is None:
        raise ApiError(404, ErrorCode.USER_NOT_FOUND, "user not found")
    if target.erased_at is not None:
        raise ApiError(409, ErrorCode.USER_ALREADY_ERASED, "user already erased")
    new_role = get_role(session, tenant_id=user.tenant_id, role_id=body.roleId)
    if new_role is None:
        raise ApiError(400, ErrorCode.ROLE_NOT_FOUND, "role not found")
    require_privileges_within_ceiling(session, user, new_role.privileges)
    needed = [Privilege.ADMIN_USERS_MANAGE.value, Privilege.ADMIN_ROLES_MANAGE.value]
    current_role = get_role(session, tenant_id=user.tenant_id, role_id=target.role_id)
    # Évalué privilège par privilège (SP-42/F-securite-autorisation-07) : une
    # précondition en conjonction sur les DEUX privilèges à la fois devient
    # inerte dès qu'ils vivent sur deux rôles distincts (cas normal avec des
    # rôles sur mesure granulaires). Chaque privilège anti-lockout est donc
    # protégé indépendamment, quel que soit le rôle qui le porte.
    if current_role is not None and target.is_active:  # un inactif ne compte pas (revue T10 m1)
        for privilege in needed:
            if (
                privilege in current_role.privileges
                and privilege not in new_role.privileges
                and count_users_with_privileges(
                    session, tenant_id=user.tenant_id, privileges=[privilege]
                )
                == 1
            ):
                raise ApiError(
                    409,
                    ErrorCode.CANNOT_LEAVE_THE_TENANT_WITHOUT_AN_ADMIN,
                    "cannot leave the tenant without an admin",
                )
    # REV-366 : les clés d'API suivent le rôle courant de leur créateur ; si le nouveau rôle
    # perd des privilèges, elles sont révoquées (le créateur en recrée sous son nouveau rôle).
    if current_role is None or not set(current_role.privileges) <= set(new_role.privileges):
        revoke_all_for_user(session, tenant_id=user.tenant_id, user_id=user_id)
    set_user_role(
        session,
        tenant_id=user.tenant_id,
        user_id=user_id,
        role_id=body.roleId,
        role_slug=new_role.slug,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="user.role_change",
        object_type="user",
        object_id=user_id,
        payload={"roleId": body.roleId},
    )
    target = session.scalar(
        select(User).where(User.tenant_id == user.tenant_id, User.id == user_id)
    )
    if target is None:  # pragma: no cover - existence already proven above
        raise ApiError(404, ErrorCode.USER_NOT_FOUND, "user not found")
    return _user_json(target, new_role.slug)
