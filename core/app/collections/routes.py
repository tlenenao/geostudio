# SPDX-License-Identifier: Apache-2.0
import dataclasses
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics import lake_purge
from app.attachments import repository as attachments_repo
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import registration_routes, sharing_routes
from app.collections import repository as repo
from app.collections.access import (
    _collection_json,
    _extent_and_crs,
    _may_see_sensitive,
    _ogc_links,
    _page_extents,
    _serves_tiles,
    get_readable_collection,
)

# Q03 : noms réexportés (alias explicites) pour les modules et tests qui les importent
# depuis app.collections.routes ; leur source est le module cité.
from app.collections.access import get_collection_for_read as get_collection_for_read
from app.collections.ddl import drop_managed_table
from app.collections.deps import (
    get_attachments_bucket,
    get_extent_provider,
    get_introspector,
    get_s3_client,
)
from app.collections.deps import get_ddl_applier as get_ddl_applier
from app.collections.deps import get_feature_counter as get_feature_counter
from app.collections.deps import get_table_lister as get_table_lister
from app.collections.domains import strip_hidden, strip_hidden_rules, with_attribute_rules
from app.collections.introspection import (
    Introspector,
    TableNotFound,
    UnsupportedTable,
    hide_sensitive_columns,
)
from app.collections.patching import _relations_touching, apply_collection_patch
from app.collections.publication import remove_table_from_publication
from app.collections.schema_json import table_info_to_schema
from app.collections.schemas import CollectionPatch
from app.collections.sensitive import is_owner
from app.collections.system_tables import POSTGIS_SYSTEM_TABLES as POSTGIS_SYSTEM_TABLES
from app.collections.system_tables import _is_system_table as _is_system_table
from app.configs import repository as configs_repo
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ogc_crs import collection_crs_fields
from app.roles.guards import has_privilege, privilege_required_error
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.sharing.geo_limits import GeoLimits, resolve_geo_limits
from app.users.models import User

router = APIRouter()

MAX_LIMIT = 1000
DEFAULT_LIMIT = 100


# Inclus en tête : l'ordre d'enregistrement (donc des chemins de l'OpenAPI) reste celui
# d'avant le découpage (Q03) ; /collections/candidates précède /collections/{collection_id}.
router.include_router(registration_routes.router)


@router.get("/collections", response_model=None)
def list_collections(
    request: Request,
    q: str | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1),
    offset: int = Query(0, ge=0),
    user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
    extent_provider: Any = Depends(get_extent_provider),
) -> dict[str, Any]:
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.models import User

    tenant_id = user.tenant_id if user else get_or_create_default_tenant(session).id
    can_manage_collections = bool(
        user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    )
    limit = min(limit, MAX_LIMIT)
    cols_page, total = repo.page_visible_collections(
        session,
        tenant_id=tenant_id,
        user_id=user.id if user else None,
        can_see_all=can_manage_collections,
        q=q,
        limit=limit,
        offset=offset,
    )
    owner_ids = {c.owner_id for c in cols_page}
    owners: dict[str, str] = (
        {
            uid: name
            for uid, name in session.execute(
                select(User.id, User.username).where(User.id.in_(owner_ids))
            ).all()
        }
        if owner_ids
        else {}
    )
    permissions_by_id = repo.collection_permissions_by_id(
        session,
        tenant_id=tenant_id,
        current_user_id=user.id if user else None,
        actor_is_admin=bool(user and user.acts_as_admin()),
        can_manage_collections=can_manage_collections,
        collections=cols_page,
    )
    base = str(request.base_url).rstrip("/") + "/v1"
    links = [{"rel": "self", "type": "application/json", "href": str(request.url)}]
    if offset + len(cols_page) < total:
        links.append(
            {
                "rel": "next",
                "type": "application/json",
                "href": str(request.url.include_query_params(limit=limit, offset=offset + limit)),
            }
        )
    if offset > 0:
        links.append(
            {
                "rel": "prev",
                "type": "application/json",
                "href": str(
                    request.url.include_query_params(limit=limit, offset=max(offset - limit, 0))
                ),
            }
        )
    reveal_sensitive = _may_see_sensitive(session, user)
    extents = _page_extents(session, cols_page, tenant_id, extent_provider)
    collections = []
    for c in cols_page:
        body = _collection_json(
            c,
            permissions_by_id[c.id],
            owner=owners.get(c.owner_id),
            reveal_sensitive=reveal_sensitive or is_owner(user, c),
            geo_limited=c.table_name in geo_limits,
        )
        body["itemType"] = "feature"
        body["links"] = _ogc_links(base, c.id, _serves_tiles(c))
        # Mêmes extent/crs que GET /collections/{id} (OGC /req/core/sfc-md-items, ETS).
        if c.geometry_column:
            body.update(collection_crs_fields(c.srid))
        bbox = extents.get(c.table_name)
        body["extent"] = {"spatial": {"bbox": [bbox]}} if bbox else None
        collections.append(body)
    return {
        "collections": collections,
        "links": links,
        "numberMatched": total,
        "numberReturned": len(cols_page),
    }


@router.get("/collections/{collection_id}", response_model=None)
def get_collection(
    collection_id: str,
    request: Request,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
    extent_provider: Any = Depends(get_extent_provider),
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> dict[str, Any]:
    can_manage_collections = bool(
        user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    )
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections, guest=guest
    )
    permissions = repo.collection_permissions_by_id(
        session,
        tenant_id=col.tenant_id,
        current_user_id=user.id if user else None,
        actor_is_admin=bool(user and user.acts_as_admin()),
        can_manage_collections=can_manage_collections,
        collections=[col],
    )[col.id]
    body = _collection_json(
        col,
        permissions,
        reveal_sensitive=_may_see_sensitive(session, user, col),
        geo_limited=col.table_name in geo_limits,
    )
    body["itemType"] = "feature"
    # request.base_url ne porte jamais /v1 (juste scheme://host/) — ce
    # routeur est nesté sous /v1 (SP-57b), l'ajouter explicitement ici.
    base = str(request.base_url).rstrip("/") + "/v1"
    body["links"] = _ogc_links(base, col.id, _serves_tiles(col))
    body.update(_extent_and_crs(session, col, introspect, extent_provider))
    return body


@router.get("/collections/{collection_id}/schema", response_model=None)
def get_collection_schema(
    collection_id: str,
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
) -> dict[str, Any]:
    can_manage_collections = bool(
        user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    )
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections, guest=guest
    )
    try:
        info = introspect(session, col.table_name)
    except TableNotFound as exc:
        raise ApiError(404, ErrorCode.BACKING_TABLE_NOT_FOUND, "backing table not found") from exc
    except UnsupportedTable as exc:
        raise ApiError(409, ErrorCode.UNSUPPORTED_TABLE, exc.reason) from exc
    info = with_attribute_rules(info, col)
    if not _may_see_sensitive(session, user, col):
        info = hide_sensitive_columns(info, col.sensitive_fields)
        domains, subtypes = strip_hidden(info.domains, info.subtypes, col.sensitive_fields)
        info = dataclasses.replace(
            info,
            domains=domains,
            subtypes=subtypes,
            rules=strip_hidden_rules(info.rules, col.sensitive_fields),
        )
    return table_info_to_schema(info, attachment_fields=col.attachment_fields)


@router.patch("/collections/{collection_id}", response_model=None)
def patch_collection(
    collection_id: str,
    body: CollectionPatch,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Introspector = Depends(get_introspector),
) -> dict[str, Any]:
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections
    )
    # can_manage_collections lève seulement le voile de visibilité ci-dessus, pas
    # ce garde d'écriture : un porteur non-propriétaire d'admin.collections.manage
    # qui arrive ici sans accès write réel (propriétaire/partage éditeur/rôle
    # admin) reçoit 403 (contre 404 avant get_readable_collection).
    if not can(
        session,
        user_id=user.id,
        action="write",
        item=repo.get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(403, ErrorCode.WRITE_ACCESS_REQUIRED, "write access required")
    apply_collection_patch(session, user, col, body, introspect)
    permissions = repo.collection_permissions_by_id(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        actor_is_admin=user.acts_as_admin(),
        can_manage_collections=can_manage_collections,
        collections=[col],
    )[col.id]
    return _collection_json(
        col,
        permissions,
        reveal_sensitive=_may_see_sensitive(session, user, col),
        geo_limited=col.table_name
        in resolve_geo_limits(session, tenant_id=user.tenant_id, user_id=user.id),
    )


@router.delete("/collections/{collection_id}", status_code=204)
def unregister_collection(
    collection_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    s3: Any = Depends(get_s3_client),
) -> None:
    can_manage_collections = has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    col = get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections
    )
    # après le 404 : un non-admin qui la voit reçoit 403. can_manage_collections
    # est déjà le résultat de ce même privilège (calculé ci-dessus) : pas besoin
    # de le requêter une seconde fois via require_privilege().
    if not can_manage_collections:
        raise privilege_required_error(Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    # SP-42/F-coeur-contenu-04 : sans cette garde, supprimer une collection
    # encore référencée par un Dataset (via dataset.collectionId) laissait ce
    # Dataset orphelin silencieusement (204, aucun signal). Avant toute
    # opération destructive (dépublication, purge des pièces jointes,
    # suppression) : aucun effet de bord tant qu'une référence existe.
    referencing = configs_repo.find_referencing_config_kinds(
        session, tenant_id=col.tenant_id, collection_id=col.id
    )
    if referencing:
        raise ApiError(
            409,
            ErrorCode.REFERENCED_BY_OTHER_ITEMS,
            configs_repo.referencing_message(referencing),
        )
    # AUD-167 : la FK `collection_relations` est ON DELETE CASCADE — sans cette garde, supprimer
    # une collection effaçait ses relations sans contrôle ni audit. 409 : on supprime d'abord la
    # relation (route dédiée, auditée `relation.delete`).
    if relations := _relations_touching(session, col):
        names = ", ".join(sorted({r["name"] for r in relations}))
        raise ApiError(
            409,
            ErrorCode.COLLECTION_IS_USED_BY_RELATION_S_REMOVE_THEM_FIRST,
            f"collection is used by relation(s): {names}; remove them first",
        )
    remove_table_from_publication(session, col.table_name)
    # SP-42/F-securite-tenant-rls-03 : sans cette purge explicite (lignes +
    # objets S3), repo.delete_collection plantait en 500 (IntegrityError) dès
    # qu'une pièce jointe existait sur une entité de la collection — la FK
    # attachments.collection_id n'avait ondelete="CASCADE" que depuis la
    # migration 0034, qui n'aurait supprimé que la ligne, jamais l'objet S3.
    attachments_repo.delete_all_for_collection(
        session,
        s3,
        get_attachments_bucket(),
        tenant_id=col.tenant_id,
        collection_id=col.id,
    )
    # REV-322 : le lac (partitions + snapshots) de la collection est purgé, sinon
    # une collection ré-enregistrée sous le même id (id = table_name) hériterait
    # d'anciennes partitions. Après la suppression des pièces jointes, avant la
    # ligne catalogue : un échec S3 annule la requête sans rien avoir supprimé.
    lake_purge.purge_prefix(
        s3,
        bucket=get_settings().s3_cdc_bucket,
        prefix=lake_purge.lake_prefix(col.tenant_id, col.id),
    )
    repo.delete_collection(session, col)
    drop_managed_table(session, col.table_name)  # AUD-011
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.delete",
        object_type="collection",
        object_id=collection_id,
        payload={},
    )


router.include_router(sharing_routes.router)
