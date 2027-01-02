# SPDX-License-Identifier: Apache-2.0
"""Administration des limites géographiques de lecture (GAP-27, REV-121).

Une limite = polygone WGS84 attaché à (collection × rôle|groupe). Écriture
réservée à `admin.collections.manage` ; l'application de la limite se fait en
lecture (RLS restrictive `geo_limit`, cf. app.collections.ddl) — jamais ici."""

from datetime import UTC
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.clock import iso_z
from app.collections import repository as repo
from app.collections.ddl import ensure_geo_limit_policy
from app.collections.models import Collection
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.roles.guards import require_privilege
from app.roles.models import Role
from app.roles.privileges import Privilege
from app.sharing import geo_limits as geo
from app.sharing.models import CollectionGeoLimit, Group
from app.users.models import User

router = APIRouter(tags=["geo-limits"])

TargetType = Literal["role", "group"]


class GeoLimitPut(InputModel):
    geometry: dict[str, Any]


class GeoLimitRead(BaseModel):
    targetType: TargetType
    targetId: str
    geometry: dict[str, Any]
    updatedAt: str


class GeoLimitList(BaseModel):
    limits: list[GeoLimitRead]


def _read(row: CollectionGeoLimit) -> GeoLimitRead:
    ts = row.updated_at if row.updated_at.tzinfo else row.updated_at.replace(tzinfo=UTC)
    return GeoLimitRead(
        targetType=cast(TargetType, row.target_type),
        targetId=row.target_id,
        geometry=row.geometry,
        updatedAt=iso_z(ts),
    )


def admin_collection(session: Session, user: User, collection_id: str) -> Collection:
    require_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = repo.get_collection(session, tenant_id=user.tenant_id, collection_id=collection_id)
    if col is None:
        raise ApiError(404, ErrorCode.COLLECTION_NOT_FOUND, "collection not found")
    return col


def _require_target(session: Session, tenant_id: str, target_type: str, target_id: str) -> None:
    model = Role if target_type == "role" else Group
    found = session.execute(
        select(model.id).where(model.id == target_id, model.tenant_id == tenant_id)
    ).first()
    if found is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"{target_type} not found")


@router.get("/collections/{collection_id}/geo-limits", response_model=GeoLimitList)
def list_geo_limits(
    collection_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> GeoLimitList:
    col = admin_collection(session, user, collection_id)
    rows = geo.list_limits(session, tenant_id=user.tenant_id, collection_id=col.id)
    return GeoLimitList(limits=[_read(r) for r in rows])


@router.put(
    "/collections/{collection_id}/geo-limits/{target_type}/{target_id}",
    response_model=GeoLimitRead,
)
def put_geo_limit(
    collection_id: str,
    target_type: TargetType,
    target_id: str,
    body: GeoLimitPut,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> GeoLimitRead:
    col = admin_collection(session, user, collection_id)
    _require_target(session, user.tenant_id, target_type, target_id)
    if target_type == "role":
        role = session.get(Role, target_id)
        if role is not None and Privilege.ADMIN_COLLECTIONS_MANAGE.value in role.privileges:
            raise ApiError(
                422,
                ErrorCode.A_ROLE_HOLDING_ADMIN_COLLECTIONS_MANAGE_IS_NEVER_GEO_LIMITED_ADM,
                "a role holding admin.collections.manage is never geo-limited "
                "(administrator exemption)",
            )
    try:
        geometry = geo.validate_limit_geometry(body.geometry)
    except geo.InvalidGeoLimit as exc:
        raise ApiError(422, ErrorCode.INVALID_GEO_LIMIT, str(exc)) from exc
    # La policy RLS est posée à l'enregistrement de la collection ; une collection
    # antérieure à cette fonctionnalité la reçoit ici (idempotent). Sans elle (pas
    # de géométrie, hors PostGIS) la limite ne serait jamais appliquée : refus.
    if not ensure_geo_limit_policy(session, col.table_name):
        raise ApiError(
            422,
            ErrorCode.GEO_LIMITS_REQUIRE_A_GEOMETRY_COLUMN_ON_POSTGIS,
            "geo limits require a geometry column on PostGIS",
        )
    row = geo.upsert_limit(
        session,
        tenant_id=user.tenant_id,
        collection_id=col.id,
        target_type=target_type,
        target_id=target_id,
        geometry=geometry,
        actor_id=user.id,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="geo_limit.set",
        object_type="collection",
        object_id=col.id,
        payload={"targetType": target_type, "targetId": target_id},
    )
    return _read(row)


@router.delete("/collections/{collection_id}/geo-limits/{target_type}/{target_id}", status_code=204)
def delete_geo_limit(
    collection_id: str,
    target_type: TargetType,
    target_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    col = admin_collection(session, user, collection_id)
    ok = geo.delete_limit(
        session,
        tenant_id=user.tenant_id,
        collection_id=col.id,
        target_type=target_type,
        target_id=target_id,
    )
    if not ok:
        raise ApiError(404, ErrorCode.GEO_LIMIT_NOT_FOUND, "geo limit not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="geo_limit.delete",
        object_type="collection",
        object_id=col.id,
        payload={"targetType": target_type, "targetId": target_id},
    )
