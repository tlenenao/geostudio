# SPDX-License-Identifier: Apache-2.0
from collections.abc import Sequence

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.kind_registry import sharing_privileges
from app.roles.repository import get_role
from app.users.models import User


def has_privilege(session: Session, user: User, privilege: str) -> bool:
    scopes = getattr(user, "api_key_scopes", None)  # AUD-091
    if scopes is not None and privilege not in scopes:
        return False
    role = get_role(session, tenant_id=user.tenant_id, role_id=user.role_id)
    return role is not None and privilege in role.privileges


def privilege_required_error(privilege: str) -> HTTPException:
    return ApiError(403, ErrorCode.PRIVILEGE_REQUIRED, f"privilege '{privilege}' required")


def require_privilege(session: Session, user: User, privilege: str) -> None:
    if not has_privilege(session, user, privilege):
        raise privilege_required_error(privilege)


def require_any_privilege(session: Session, user: User, privileges: Sequence[str]) -> None:
    """Autorise si l'utilisateur porte AU MOINS UN des privilèges donnés.
    Une liste vide ne satisfait jamais (`any([])` est `False` — cohérent,
    mais vérifié explicitement par un test dédié pour ne jamais laisser un
    appelant futur croire qu'une liste vide autorise tout le monde)."""
    if not any(has_privilege(session, user, p) for p in privileges):
        joined = " ou ".join(privileges) if privileges else "(aucun privilège listé)"
        raise ApiError(403, ErrorCode.PRIVILEGE_REQUIRED, f"privilege '{joined}' required")


class RequirePrivilege:
    """ADR 0044 § 3 bis : `Depends(RequirePrivilege(X))` applique `require_privilege` (même
    403) et expose X à l'export OpenAPI (`x-required-privilege`)."""

    def __init__(self, privilege: str) -> None:
        self.privilege = privilege
        self.x_required_privilege: str | dict[str, list[str]] = privilege

    def __call__(
        self,
        # Même clé de cache que les handlers (scope="function") : une seule session par requête.
        session: Session = Depends(get_session, scope="function"),
        user: User = Depends(get_current_user),
    ) -> None:
        require_privilege(session, user, self.privilege)


class RequireAnyPrivilege:
    """Pendant déclaratif de `require_any_privilege` (`{"anyOf": [...]}` à l'export)."""

    def __init__(self, *privileges: str) -> None:
        self.privileges = privileges
        self.x_required_privilege: str | dict[str, list[str]] = {"anyOf": list(privileges)}

    def __call__(
        self,
        # Même clé de cache que les handlers (scope="function") : une seule session par requête.
        session: Session = Depends(get_session, scope="function"),
        user: User = Depends(get_current_user),
    ) -> None:
        require_any_privilege(session, user, self.privileges)


class PrivilegeCheckedInHandler:
    """Marqueur : contrôle dynamique ou conditionnel resté dans le handler ou le service
    (partagé avec le MCP). N'applique rien ; publie `x-required-privilege: "dynamic"`."""

    x_required_privilege: str | dict[str, list[str]] = "dynamic"

    def __call__(self) -> None:
        return None


PRIVILEGE_DEPENDENCIES = (RequirePrivilege, RequireAnyPrivilege, PrivilegeCheckedInHandler)


def require_privileges_within_ceiling(
    session: Session, user: User, privileges: Sequence[str]
) -> None:
    """Plafond « ≤ mes privilèges » (c01-002/j08-007) : on ne peut accorder —
    par création/édition de rôle ou par attribution d'un rôle — que des
    privilèges qu'on détient soi-même ; sinon un détenteur de
    admin.users.manage/admin.roles.manage s'élèverait par rôle interposé."""
    role = get_role(session, tenant_id=user.tenant_id, role_id=user.role_id)
    held = set(role.privileges) if role is not None else set()
    beyond = sorted(set(privileges) - held)
    if beyond:
        raise ApiError(
            403,
            ErrorCode.CANNOT_GRANT_PRIVILEGES_YOU_DO_NOT_HOLD,
            f"cannot grant privileges you do not hold: {beyond}",
        )


def require_sharing_privilege(session: Session, user: User) -> None:
    """Garde des lectures d'appoint du partage (liste de groupes, annuaire) :
    qui détient le privilège d'au moins un kind peut ouvrir ShareForm."""
    require_any_privilege(session, user, sharing_privileges())
