# SPDX-License-Identifier: Apache-2.0
"""Index d'attribut déclaratifs d'une collection (spec 0181, GEO-08).

Déclaration réservée à `admin.collections.manage` ; construction et suppression physiques en
tâche procrastinate (`CREATE/DROP INDEX CONCURRENTLY`, hors transaction : app.collections.jobs).
Patron « commit puis defer » + balayage de reprise (piège n°14)."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC
from typing import Literal, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.clock import iso_z
from app.collections.deps import get_introspector
from app.collections.geo_limits_routes import admin_collection
from app.collections.introspection import Introspector
from app.collections.models import CollectionIndex
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.jobs.enqueue import check_backpressure, enqueue
from app.users.models import User

router = APIRouter(tags=["collection-indexes"])

MAX_INDEXES_PER_COLLECTION = 8
IndexKind = Literal["btree", "trgm"]
IndexStatus = Literal["pending", "building", "ready", "failed", "dropping"]


class IndexCreate(InputModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1, max_length=128)
    kind: IndexKind = "btree"


class IndexRead(BaseModel):
    id: str
    field: str
    kind: IndexKind
    status: IndexStatus
    error: str | None
    createdAt: str


class IndexList(BaseModel):
    indexes: list[IndexRead]


def index_name(table_name: str, field: str, kind: str) -> str:
    """Nom stable, ≤ 63 octets, jamais dérivé d'une entrée brute interpolée."""
    return "gsx_" + hashlib.sha1(f"{table_name}\0{field}\0{kind}".encode()).hexdigest()[:20]  # noqa: S324


def get_index_task_deferrer() -> Callable[[str, str, str], None]:  # overridé en test
    from app.collections.jobs import (
        build_collection_index_task,
        drop_collection_index_task,
    )

    def defer(action: str, index_id: str, tenant_id: str) -> None:
        task = build_collection_index_task if action == "build" else drop_collection_index_task
        enqueue(task, index_id=index_id, tenant_id=tenant_id)

    return defer


def _read(row: CollectionIndex) -> IndexRead:
    ts = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
    return IndexRead(
        id=row.id,
        field=row.field,
        kind=cast(IndexKind, row.kind),  # colonne String ; valeurs bornées par l'écriture
        status=cast(IndexStatus, row.status),
        error=row.error,
        createdAt=iso_z(ts),
    )


@router.get("/collections/{collection_id}/indexes", response_model=IndexList)
def list_collection_indexes(
    collection_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> IndexList:
    col = admin_collection(session, user, collection_id)
    rows = session.scalars(
        select(CollectionIndex)
        .where(CollectionIndex.tenant_id == user.tenant_id, CollectionIndex.collection_id == col.id)
        .order_by(CollectionIndex.created_at)
    ).all()
    return IndexList(indexes=[_read(r) for r in rows])


@router.post("/collections/{collection_id}/indexes", response_model=IndexRead, status_code=202)
def create_collection_index(
    collection_id: str,
    body: IndexCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    defer: Callable[[str, str, str], None] = Depends(get_index_task_deferrer),
) -> IndexRead:
    col = admin_collection(session, user, collection_id)
    info = introspect(session, col.table_name)
    column = next((c for c in info.columns if c.name == body.field), None)
    if (
        column is None
        or column.name in (info.pk_column, "tenant_id")
        or column.name in col.sensitive_fields
    ):
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "unknown field")
    if body.kind == "trgm" and column.type != "string":
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "trgm index requires a text field")
    scope = (CollectionIndex.tenant_id == user.tenant_id, CollectionIndex.collection_id == col.id)
    if (
        session.scalar(select(func.count()).select_from(CollectionIndex).where(*scope)) or 0
    ) >= MAX_INDEXES_PER_COLLECTION:
        raise ApiError(
            409, ErrorCode.CONFLICT, f"at most {MAX_INDEXES_PER_COLLECTION} indexes per collection"
        )
    if session.scalar(
        select(CollectionIndex.id).where(
            *scope, CollectionIndex.field == body.field, CollectionIndex.kind == body.kind
        )
    ):
        raise ApiError(409, ErrorCode.CONFLICT, "index already declared")
    from app.collections.jobs import build_collection_index_task

    check_backpressure(build_collection_index_task)  # avant la ligne `pending` (balayage)
    row = CollectionIndex(
        id=uuid.uuid4().hex,
        tenant_id=user.tenant_id,
        collection_id=col.id,
        field=body.field,
        kind=body.kind,
        index_name=index_name(col.table_name, body.field, body.kind),
        status="pending",
        created_by=user.id,
    )
    session.add(row)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.index_create",
        object_type="collection",
        object_id=col.id,
        payload={"field": body.field, "kind": body.kind},
    )
    session.commit()
    defer("build", row.id, user.tenant_id)
    return _read(row)


@router.delete(
    "/collections/{collection_id}/indexes/{index_id}", response_model=IndexRead, status_code=202
)
def delete_collection_index(
    collection_id: str,
    index_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    defer: Callable[[str, str, str], None] = Depends(get_index_task_deferrer),
) -> IndexRead:
    col = admin_collection(session, user, collection_id)
    row = session.scalar(
        select(CollectionIndex).where(
            CollectionIndex.id == index_id,
            CollectionIndex.tenant_id == user.tenant_id,
            CollectionIndex.collection_id == col.id,
        )
    )
    if row is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "index not found")
    from app.collections.jobs import drop_collection_index_task

    check_backpressure(drop_collection_index_task)  # sinon `dropping` relancé par le balayage
    row.status = "dropping"
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.index_delete",
        object_type="collection",
        object_id=col.id,
        payload={"field": row.field, "kind": row.kind},
    )
    session.commit()
    defer("drop", row.id, user.tenant_id)
    return _read(row)
