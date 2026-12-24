# SPDX-License-Identifier: Apache-2.0
"""Partage d'une collection avec des groupes (GET/PUT /collections/{id}/sharing)."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.collections import repository as repo
from app.collections.access import get_readable_collection
from app.collections.sharing import require_collection_share, set_collection_sharing_service
from app.db import get_session
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.schemas import Sharing
from app.users.models import User

router = APIRouter()


@router.get("/collections/{collection_id}/sharing", response_model=Sharing)
def get_sharing(
    collection_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections
    )
    require_collection_share(session, user, col)
    shares = repo.get_collection_sharing(session, tenant_id=user.tenant_id, collection_id=col.id)
    names = sharing_repo.group_names(
        session, tenant_id=user.tenant_id, group_ids=[s.group_id for s in shares]
    )
    return {
        "public": col.is_public,
        "groups": [
            {
                "groupId": s.group_id,
                "role": s.role,
                "name": names.get(s.group_id),
                "expiresAt": s.expires_at,
            }
            for s in shares
        ],
    }


@router.put("/collections/{collection_id}/sharing", response_model=Sharing)
def put_sharing(
    collection_id: str,
    body: Sharing,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections
    )
    set_collection_sharing_service(session, user=user, col=col, sharing=body)
    return {
        "public": col.is_public,
        "groups": [{"groupId": g.groupId, "role": g.role} for g in body.groups],
    }
