# SPDX-License-Identifier: Apache-2.0
"""Écriture du partage d'une collection, extraite de PUT /collections/{id}/sharing pour être
réutilisée telle quelle par les correctifs de dépendances (DEPS, piège n°14 : une seule garde)."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as repo
from app.collections.models import Collection
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can
from app.sharing.schemas import Sharing
from app.users.models import User


def require_collection_share(session: Session, user: User, col: Collection) -> None:
    """Garde unique `share` d'une collection (GET/PUT /sharing, PATCH, correctifs DEPS)."""
    if not can(
        session,
        user_id=user.id,
        action="share",
        item=repo.get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(403, ErrorCode.SHARE_ACCESS_REQUIRED, "share access required")


def set_collection_sharing_service(
    session: Session,
    *,
    user: User,
    col: Collection,
    sharing: Sharing,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> None:
    """`col` a déjà été lue sous les droits de `user` (404 sinon, côté appelant)."""
    require_collection_share(session, user, col)
    if sharing.public != col.is_public:
        require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # ARC-07
    ok = repo.set_collection_sharing(
        session,
        tenant_id=user.tenant_id,
        collection_id=col.id,
        groups=[
            (g.groupId, g.role, sharing_repo.to_naive_utc(g.expiresAt)) for g in sharing.groups
        ],
    )
    if not ok:
        # Même statut/détail que le chemin items : ne jamais révéler l'existence d'un groupe d'un
        # autre tenant. is_public n'est muté qu'après validation.
        raise ApiError(404, ErrorCode.GROUP_NOT_FOUND, "group not found")
    col.is_public = sharing.public
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind=actor_kind,
        action="collection.share",
        object_type="collection",
        object_id=col.id,
        payload={
            "public": sharing.public,
            "groups": [g.model_dump(mode="json", exclude={"name"}) for g in sharing.groups],
            **(extra_payload or {}),
        },
    )
