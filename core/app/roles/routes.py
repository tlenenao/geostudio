# SPDX-License-Identifier: Apache-2.0
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import forbid_api_key, get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import RequirePrivilege, require_privileges_within_ceiling
from app.roles.models import Role
from app.roles.privileges import ALL_PRIVILEGE_VALUES, Privilege
from app.roles.repository import (
    count_role_holders,
    create_role,
    delete_role,
    get_privilege_catalog,
    get_role,
    list_roles,
    update_role,
    would_orphan_privilege_holders,
)
from app.roles.schemas import PrivilegeCatalogEntry, RoleCreate, RolePatch, RoleRead
from app.users.models import User

router = APIRouter()

_ANTI_LOCKOUT_PRIVILEGES = [Privilege.ADMIN_USERS_MANAGE.value, Privilege.ADMIN_ROLES_MANAGE.value]


def _role_json(role: Role) -> RoleRead:
    return RoleRead(
        id=role.id,
        name=role.name,
        slug=role.slug,
        isBuiltIn=role.is_built_in,
        privileges=role.privileges,
    )


def _require_free_name(
    session: Session, tenant_id: str, name: str, *, except_role_id: str | None = None
) -> None:
    """j08-005 : unique (insensible à la casse) dans le tenant — les rôles
    prédéfinis y sont des lignes, « Administrateur » n'est donc pas usurpable."""
    wanted = name.casefold()
    for r in list_roles(session, tenant_id=tenant_id):
        if r.id != except_role_id and r.name.casefold() == wanted:
            raise ApiError(409, ErrorCode.UN_R_LE_PORTE_D_J_CE_NOM, "Un rôle porte déjà ce nom.")


@router.get(
    "/roles/catalog",
    response_model=list[PrivilegeCatalogEntry],
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_ROLES_MANAGE.value))],
)
def get_roles_catalog(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> list[PrivilegeCatalogEntry]:
    return [PrivilegeCatalogEntry(**entry) for entry in get_privilege_catalog()]


@router.get(
    "/roles",
    response_model=list[RoleRead],
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_ROLES_MANAGE.value))],
)
def get_roles(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> list[RoleRead]:
    return [_role_json(r) for r in list_roles(session, tenant_id=user.tenant_id)]


@router.post(
    "/roles",
    response_model=RoleRead,
    status_code=201,
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_ROLES_MANAGE.value)),
    ],  # AUD-094 : session interactive seulement
)
def post_role(
    body: RoleCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> RoleRead:
    unknown = set(body.privileges) - set(ALL_PRIVILEGE_VALUES)
    if unknown:
        raise ApiError(400, ErrorCode.UNKNOWN_PRIVILEGES, f"unknown privileges: {sorted(unknown)}")
    require_privileges_within_ceiling(session, user, body.privileges)
    _require_free_name(session, user.tenant_id, body.name)
    role = create_role(
        session, tenant_id=user.tenant_id, name=body.name, privileges=body.privileges
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="role.create",
        object_type="role",
        object_id=role.id,
        payload={"name": role.name, "privileges": role.privileges},
    )
    return _role_json(role)


@router.patch(
    "/roles/{role_id}",
    response_model=RoleRead,
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_ROLES_MANAGE.value)),
    ],  # AUD-094 : session interactive seulement
)
def patch_role(
    role_id: str,
    body: RolePatch,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> RoleRead:
    role = get_role(session, tenant_id=user.tenant_id, role_id=role_id)
    if role is None:
        raise ApiError(404, ErrorCode.ROLE_NOT_FOUND, "role not found")
    if role.is_built_in:
        raise ApiError(
            400, ErrorCode.A_BUILT_IN_ROLE_CANNOT_BE_EDITED, "a built-in role cannot be edited"
        )
    if body.name is not None:
        _require_free_name(session, user.tenant_id, body.name, except_role_id=role.id)
    if body.privileges is not None:
        unknown = set(body.privileges) - set(ALL_PRIVILEGE_VALUES)
        if unknown:
            raise ApiError(
                400, ErrorCode.UNKNOWN_PRIVILEGES, f"unknown privileges: {sorted(unknown)}"
            )
        require_privileges_within_ceiling(session, user, body.privileges)
        # Évalué privilège par privilège (SP-42/F-securite-autorisation-07) :
        # cf. le même correctif sur PATCH /users/{id} (app/auth/routes.py) —
        # une précondition en conjonction sur les DEUX privilèges anti-lockout
        # à la fois devient inerte dès qu'ils vivent sur deux rôles distincts.
        for privilege in _ANTI_LOCKOUT_PRIVILEGES:
            if privilege in role.privileges and would_orphan_privilege_holders(
                session,
                tenant_id=user.tenant_id,
                privileges=[privilege],
                role_id=role.id,
                new_privileges=body.privileges,
            ):
                raise ApiError(
                    409,
                    ErrorCode.MODIFICATION_IMPOSSIBLE_PLUS_PERSONNE_NE_POURRAIT_G_RER_LES_UTIL,
                    "Modification impossible : plus personne ne pourrait gérer "
                    "les utilisateurs et les rôles.",
                )
    updated = update_role(
        session,
        tenant_id=user.tenant_id,
        role_id=role_id,
        name=body.name,
        privileges=body.privileges,
    )
    if updated is None:  # pragma: no cover - existence already proven above
        raise ApiError(404, ErrorCode.ROLE_NOT_FOUND, "role not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="role.update",
        object_type="role",
        object_id=role_id,
        payload={"name": body.name, "privileges": body.privileges},
    )
    return _role_json(updated)


@router.delete(
    "/roles/{role_id}",
    status_code=204,
    dependencies=[
        Depends(forbid_api_key),
        Depends(RequirePrivilege(Privilege.ADMIN_ROLES_MANAGE.value)),
    ],  # AUD-094 : session interactive seulement
)
def delete_role_route(
    role_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    role = get_role(session, tenant_id=user.tenant_id, role_id=role_id)
    if role is None:
        raise ApiError(404, ErrorCode.ROLE_NOT_FOUND, "role not found")
    if role.is_built_in:
        raise ApiError(
            400, ErrorCode.A_BUILT_IN_ROLE_CANNOT_BE_DELETED, "a built-in role cannot be deleted"
        )
    holders = count_role_holders(session, tenant_id=user.tenant_id, role_id=role_id)
    if holders > 0:
        raise ApiError(
            409,
            ErrorCode.UTILISATEUR_S_ONT_ENCORE_CE_R_LE_R_AFFECTEZ_LES_AVANT_DE_LE_SUPP,
            f"{holders} utilisateur(s) ont encore ce rôle. Réaffectez-les avant de le supprimer.",
        )
    delete_role(session, tenant_id=user.tenant_id, role_id=role_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="role.delete",
        object_type="role",
        object_id=role_id,
        payload={},
    )
