# SPDX-License-Identifier: Apache-2.0
"""Enregistrement d'une collection : table PostGIS existante, table vide à schéma
explicite, liste des tables candidates (gardées par privilège)."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collections import repository as repo
from app.collections.access import _collection_json
from app.collections.ddl import TenantColumnMismatch, is_managed_table
from app.collections.deps import (
    get_ddl_applier,
    get_feature_counter,
    get_introspector,
    get_table_lister,
)
from app.collections.introspection import Introspector, TableNotFound, UnsupportedTable
from app.collections.provisioning import create_empty_collection
from app.collections.schemas import CollectionCreate, EmptyCollectionCreate
from app.collections.system_tables import _core_tables, _is_system_table
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import RequirePrivilege, has_privilege, require_privilege
from app.roles.privileges import Privilege
from app.users.models import User

router = APIRouter()


@router.post(
    "/collections",
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_COLLECTIONS_MANAGE.value))],
    response_model=None,
)
def register_collection(
    body: CollectionCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    apply_ddl: Callable[..., Any] = Depends(get_ddl_applier),
    count_features: Callable[[Session, str], int] = Depends(get_feature_counter),
) -> dict[str, Any]:
    if body.isPublic:
        require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # ARC-07
    if body.tableName in _core_tables() or _is_system_table(body.tableName):
        raise ApiError(
            400, ErrorCode.CORE_TABLE_CANNOT_BE_REGISTERED, "core table cannot be registered"
        )
    if repo.get_collection(session, tenant_id=user.tenant_id, collection_id=body.tableName):
        raise ApiError(409, ErrorCode.TABLE_ALREADY_REGISTERED, "table already registered")
    # REV-011 : la vérification ci-dessus est tenant-scopée, donc aveugle à un
    # id (== nom de table) déjà pris par un AUTRE tenant — `Collection.id` est
    # une PK globale, distincte de la contrainte unique (tenant_id,
    # table_name). Sans cette seconde garde, l'INSERT plus bas percuterait
    # cette PK et lèverait une IntegrityError non rattrapée (500) au lieu d'un
    # 409 explicite.
    if repo.get_collection_by_id_any_tenant(session, collection_id=body.tableName) is not None:
        raise ApiError(
            409,
            ErrorCode.TABLE_ID_ALREADY_REGISTERED_BY_ANOTHER_TENANT,
            "table id already registered by another tenant",
        )
    try:
        info = introspect(session, body.tableName)
    except TableNotFound as exc:
        raise ApiError(
            400, ErrorCode.TABLE_NOT_FOUND_IN_SCHEMA_PUBLIC, "table not found in schema public"
        ) from exc
    except UnsupportedTable as exc:
        raise ApiError(400, ErrorCode.UNSUPPORTED_TABLE, exc.reason) from exc
    try:
        apply_ddl(session, info.table_name, tenant_id=user.tenant_id)
    except TenantColumnMismatch as exc:
        raise ApiError(400, ErrorCode.TENANT_COLUMN_MISMATCH, str(exc)) from exc
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != "42501":  # insufficient_privilege
            raise
        # Table créée par un autre rôle (ogr2ogr, psql) : db-init la rend au runtime.
        raise ApiError(
            400,
            ErrorCode.UNSUPPORTED_TABLE,
            "table is not owned by the application role (run db-init, or ALTER TABLE ... OWNER TO)",
        ) from exc
    col = repo.create_collection(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        table_name=info.table_name,
        title=body.title or info.table_name,
        description=body.description,
        is_public=body.isPublic,
        pk_column=info.pk_column,
        geometry_column=info.geometry_column,
        geometry_type=info.geometry_type,
        srid=info.srid,
        feature_count=count_features(session, info.table_name),
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.create",
        object_type="collection",
        object_id=col.id,
        payload={"tableName": col.table_name},
    )
    # require_privilege() plus haut n'a pas levé : le privilège est donc déjà
    # prouvé pour cette requête, inutile de le requêter une seconde fois.
    can_manage_collections = True
    permissions = repo.collection_permissions_by_id(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        actor_is_admin=user.acts_as_admin(),
        can_manage_collections=can_manage_collections,
        collections=[col],
    )[col.id]
    return _collection_json(col, permissions, reveal_sensitive=True)


@router.post(
    "/collections/empty",
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
    response_model=None,
)
def create_empty_collection_route(
    body: EmptyCollectionCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    apply_ddl: Callable[..., Any] = Depends(get_ddl_applier),
) -> dict[str, Any]:
    # SP-42, correctif 1 (F-securite-autorisation-01) : cette route exécute du
    # DDL (création de table PostGIS) — réservée à data.manage (Créateur
    # l'a, Lecteur non), même privilège que POST /uploads.
    # ADMIN_COLLECTIONS_MANAGE a été explicitement écarté ici : l'assistant de
    # requête visuelle dépend de cette route pour tout utilisateur non-admin.
    # Quota de collections : contrôlé dans repo.create_collection (P26.01).
    col = create_empty_collection(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        title=body.title,
        columns=body.columns,
        geometry_type=body.geometryType,
        srid=body.srid,
        introspect=introspect,
        apply_ddl=apply_ddl,
    )
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    permissions = repo.collection_permissions_by_id(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        actor_is_admin=user.acts_as_admin(),
        can_manage_collections=can_manage_collections,
        collections=[col],
    )[col.id]
    return _collection_json(col, permissions, reveal_sensitive=True)


@router.get(
    "/collections/candidates",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_COLLECTIONS_MANAGE.value))],
    response_model=None,
)
def list_candidate_tables(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    list_tables: Callable[[Session], list[str]] = Depends(get_table_lister),
    introspect: Introspector = Depends(get_introspector),
) -> dict[str, Any]:
    core = _core_tables()
    candidates = []
    for table_name in list_tables(session):
        # AUD-011 : une table ingest_*/query_* est créée par GeoStudio, jamais un
        # candidat préexistant (orpheline éventuelle d'une collection supprimée).
        if table_name in core or _is_system_table(table_name) or is_managed_table(table_name):
            continue
        # REV-011 : exclusion cross-tenant (pas seulement tenant-scopée) —
        # une table déjà enregistrée par N'IMPORTE QUEL tenant percuterait la
        # même PK globale (`Collection.id`) qu'une table déjà enregistrée par
        # ce tenant-ci ; l'ancienne vérification tenant-scopée la laissait
        # apparaître comme "candidate" alors que l'enregistrer échouerait.
        if repo.get_collection_by_id_any_tenant(session, collection_id=table_name) is not None:
            continue
        try:
            info = introspect(session, table_name)
        except UnsupportedTable as exc:
            candidates.append({"tableName": table_name, "registrable": False, "reason": exc.reason})
            continue
        except TableNotFound:
            continue  # can't happen by construction: table_name came from list_tables itself
        candidates.append(
            {
                "tableName": table_name,
                "registrable": True,
                "geometryType": info.geometry_type,
                "srid": info.srid,
                "columnCount": len(info.columns),
            }
        )
    return {"candidates": candidates}
