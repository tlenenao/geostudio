# SPDX-License-Identifier: Apache-2.0
import contextlib
import dataclasses
import logging
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.analytics import lake_purge
from app.attachments import repository as attachments_repo
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import repository as repo
from app.collections.ddl import (
    TenantColumnMismatch,
    drop_managed_table,
    is_managed_table,
    sync_masked_role_grants,
)
from app.collections.domains import (
    check_domain_config,
    check_rules_config,
    strip_hidden,
    strip_hidden_rules,
    with_attribute_rules,
)
from app.collections.introspection import (
    Introspector,
    TableInfo,
    TableNotFound,
    UnsupportedTable,
    hide_sensitive_columns,
)
from app.collections.models import Collection
from app.collections.provisioning import create_empty_collection
from app.collections.publication import remove_table_from_publication
from app.collections.schema_json import table_info_to_schema
from app.collections.schemas import (
    AttachmentFieldSpec,
    CollectionCreate,
    CollectionPatch,
    CollectionPermissions,
    EmptyCollectionCreate,
)
from app.collections.sensitive import has_sensitive_privilege, is_owner, may_read_sensitive
from app.collections.sharing import require_collection_share, set_collection_sharing_service
from app.configs import repository as configs_repo
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import core_table_names, get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ogc_crs import collection_crs_fields
from app.roles.guards import (
    RequirePrivilege,
    has_privilege,
    privilege_required_error,
    require_privilege,
)
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can
from app.sharing.geo_limits import GeoLimits, resolve_geo_limits, set_geo_limits_guc
from app.sharing.schemas import Sharing
from app.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_LIMIT = 1000
DEFAULT_LIMIT = 100

# Tables système PostGIS : de simples tables Postgres ordinaires (PK simple,
# pas de tenant_id) qui passeraient toutes les autres gardes. Les enregistrer
# comme collection ALTERerait une table système partagée par toute l'instance
# PostGIS (tenant_id, RLS, grants) — à exclure explicitement, la denylist
# core_table_names() ne les connaît pas (ce ne sont pas des modèles du cœur).
POSTGIS_SYSTEM_TABLES = frozenset(
    {
        "spatial_ref_sys",
        "geometry_columns",
        "geography_columns",
    }
)


# Tables de la file de jobs et de Keycloak (même schéma/base que le cœur) :
# jamais registrables (t02-005).
_KEYCLOAK_TABLES = frozenset(
    [
        "admin_event_entity",
        "associated_policy",
        "authentication_execution",
        "authentication_flow",
        "authenticator_config",
        "broker_link",
        "client",
        "client_attributes",
        "client_auth_flow_bindings",
        "client_initial_access",
        "client_node_registrations",
        "client_scope",
        "client_scope_attributes",
        "client_scope_client",
        "client_scope_role_mapping",
        "client_session",
        "client_session_auth_status",
        "client_session_note",
        "client_session_prot_mapper",
        "client_session_role",
        "client_user_session_note",
        "component",
        "component_config",
        "composite_role",
        "credential",
        "databasechangelog",
        "databasechangeloglock",
        "default_client_scope",
        "event_entity",
        "fed_user_attribute",
        "fed_user_consent",
        "fed_user_consent_cl_scope",
        "fed_user_credential",
        "fed_user_group_membership",
        "fed_user_required_action",
        "fed_user_role_mapping",
        "federated_identity",
        "federated_user",
        "group_attribute",
        "group_role_mapping",
        "identity_provider",
        "identity_provider_config",
        "identity_provider_mapper",
        "idp_mapper_config",
        "jgroups_ping",
        "keycloak_group",
        "keycloak_role",
        "migration_model",
        "offline_client_session",
        "offline_user_session",
        "org",
        "org_domain",
        "policy_config",
        "protocol_mapper",
        "protocol_mapper_config",
        "realm",
        "realm_attribute",
        "realm_default_groups",
        "realm_enabled_event_types",
        "realm_events_listeners",
        "realm_localizations",
        "realm_required_credential",
        "realm_smtp_config",
        "realm_supported_locales",
        "redirect_uris",
        "required_action_config",
        "required_action_provider",
        "resource_attribute",
        "resource_policy",
        "resource_scope",
        "resource_server",
        "resource_server_perm_ticket",
        "resource_server_policy",
        "resource_server_resource",
        "resource_server_scope",
        "resource_uris",
        "revoked_token",
        "role_attribute",
        "scope_mapping",
        "scope_policy",
        "user_attribute",
        "user_consent",
        "user_consent_client_scope",
        "user_entity",
        "user_federation_config",
        "user_federation_mapper",
        "user_federation_mapper_config",
        "user_federation_provider",
        "user_group_membership",
        "user_required_action",
        "user_role_mapping",
        "user_session",
        "user_session_note",
        "username_login_failure",
        "web_origins",
    ]
)


def _is_system_table(name: str) -> bool:
    n = name.lower()
    return n in _KEYCLOAK_TABLES or n.startswith("procrastinate_")


def _core_tables() -> frozenset[str]:
    # Calculé à la requête, jamais à l'import : au moment où main.py importe ce
    # module, app.items/app.configs ne sont pas encore importés et
    # Base.metadata serait incomplet (denylist trouée).
    return core_table_names() | {"alembic_version"} | POSTGIS_SYSTEM_TABLES


def get_introspector() -> Introspector:  # overridé en test ; task 7 branche le vrai
    from app.collections.introspection_pg import introspect_table

    return introspect_table


def get_ddl_applier() -> Callable[[Session, str], None]:  # task 8 branche le vrai
    from app.collections.ddl import apply_collection_ddl

    return apply_collection_ddl


def get_table_lister() -> Callable[[Session], list[str]]:  # overridé en test
    from app.collections.introspection_pg import list_public_tables

    return list_public_tables


def get_s3_client() -> Any:  # overridé dans main.py quand S3_* est configuré
    # Redéfini localement (comme app.attachments.routes.get_s3_client, cf.
    # commentaire pyproject.toml sur "app.attachments.routes ->
    # app.ingestion.storage") plutôt qu'importé depuis app.attachments —
    # app.attachments est AU-DESSUS d'app.collections dans le contrat de
    # couches, l'importer créerait une exemption de plus. Clé d'override
    # DISTINCTE de attachments_routes.get_s3_client (SP-42/
    # F-securite-tenant-rls-03) : unregister_collection en a besoin pour
    # purger les pièces jointes d'une collection avant sa suppression.
    raise RuntimeError("S3 client dependency not configured")


def get_attachments_bucket() -> str:
    # Duplique app.attachments.routes.get_attachments_bucket (même raison
    # que get_s3_client ci-dessus : éviter une exemption de couches pour un
    # simple accès à une variable d'environnement).
    return get_settings().s3_attachments_bucket


def get_extent_provider(geo_limits: GeoLimits = Depends(get_request_geo_limits)) -> Any:
    """Défaut : emprise réelle sous rls_scope. app.collections ne peut pas
    importer app.features (couche supérieure) — le scope RLS vit donc en
    double minimal ici : les deux SET sont inline (3 lignes), pas d'import.
    `provider.many` : emprises d'une page de collections en une requête."""
    from sqlalchemy import text as _text

    from app.collections.extent import bounded_table_extent, table_extents

    @contextlib.contextmanager
    def scope(session: Session, tenant_id: str) -> Iterator[None]:
        session.execute(_text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": tenant_id})
        set_geo_limits_guc(session, geo_limits)  # GAP-27 : l'emprise est celle du visible
        session.execute(_text("SET LOCAL ROLE gis_rls"))
        try:
            yield
        finally:
            session.info.pop("geo_limits", None)  # cf. app.features.rls.rls_scope
            try:
                session.execute(_text("RESET ROLE"))
            except DBAPIError as exc:
                # Transaction avortée par l'échec de l'emprise (25P02) : le
                # RESET échouerait et masquerait l'erreur d'origine ; le
                # rollback rend le rôle. Tout autre échec remonte (même
                # discipline que app/features/rls.py).
                if getattr(exc.orig, "sqlstate", None) != "25P02":
                    raise

    def provider(session: Session, info: TableInfo, tenant_id: str) -> list[float] | None:
        with scope(session, tenant_id):
            return bounded_table_extent(session, info)

    def many(
        session: Session, cols: Sequence[Collection], tenant_id: str
    ) -> dict[str, list[float]]:
        with scope(session, tenant_id):
            return table_extents(session, cols)

    provider.many = many  # type: ignore[attr-defined]  # attribut lu par _page_extents
    return provider


def get_feature_counter() -> Callable[[Session, str], int]:
    """Défaut : COUNT(*) réel sur la table backing. Pas de scope RLS ici (contrairement à
    get_extent_provider) : à l'enregistrement, on veut le compte physique
    total de la table, pas une vue filtrée par tenant — RLS ne s'applique
    de toute façon qu'après apply_ddl, déjà passé à ce stade."""
    from sqlalchemy import text as _text

    from app.sql_ident import quote_ident

    def counter(session: Session, table_name: str) -> int:
        t = quote_ident(session, table_name)
        return int(session.execute(_text(f"SELECT count(*) FROM public.{t}")).scalar_one())

    return counter


def _may_see_sensitive(session: Session, user: User | None, col: Collection | None = None) -> bool:
    """GAP-22 : qui voit la liste des champs sensibles (fiche, schéma) et peut
    la modifier — data.view_sensitive, admin.collections.manage ou (avec `col`)
    le propriétaire de la collection (REV-276)."""
    return (
        may_read_sensitive(session, user, col)
        if col is not None
        else has_sensitive_privilege(session, user)
    )


def _collection_json(
    col: Collection,
    permissions: CollectionPermissions,
    owner: str | None = None,
    *,
    reveal_sensitive: bool = False,
    geo_limited: bool = False,
) -> dict[str, Any]:
    hidden = [] if reveal_sensitive else col.sensitive_fields
    field_domains, subtypes = strip_hidden(col.field_domains, col.subtypes, hidden)
    return {
        "id": col.id,
        "title": col.title,
        "description": col.description,
        "tableName": col.table_name,
        "isPublic": col.is_public,
        "editable": col.editable,
        "geometryRequired": col.geometry_required,
        "owsEnabled": col.ows_enabled,
        "offlineEnabled": col.offline_enabled,
        "geometryType": col.geometry_type,
        "srid": col.srid,
        "pkColumn": col.pk_column,
        "permissions": permissions.model_dump(),
        # GAP-27 : le total physique fuiterait la taille de ce qui est hors limite.
        "featureCount": None if geo_limited else col.feature_count,
        "owner": owner,
        "attachmentFields": col.attachment_fields,
        "sensitiveFields": col.sensitive_fields if reveal_sensitive else [],
        "fieldDomains": field_domains,
        "subtypes": subtypes or None,
        "attributeRules": strip_hidden_rules(col.attribute_rules, hidden),
        "license": col.license,
        "licenseUri": col.license_uri,
        "producer": col.producer,
        "contact": col.contact,
        "updateFrequency": col.update_frequency,
        "lineage": col.lineage,
        "language": col.language,
        "version": col.version,
        "temporalStart": col.temporal_start.isoformat() if col.temporal_start else None,
        "temporalEnd": col.temporal_end.isoformat() if col.temporal_end else None,
        "keywords": list(col.keywords or []),
        "inspireTheme": col.inspire_theme,
    }


def get_readable_collection(
    session: Session,
    user: User | None,
    collection_id: str,
    *,
    can_manage_collections: bool = False,
    guest: GuestActor | None = None,  # GuestActor | None (app.configs.guest_access) — import
    # local dans la fonction pour ne pas créer d'import de niveau module
    # (app.collections est déjà AU-DESSUS d'app.configs dans le contrat de
    # couches, donc l'import direct serait légal, mais rester cohérent avec
    # le style déjà utilisé plus haut dans cette même fonction pour
    # get_or_create_default_tenant, importé localement lui aussi).
) -> Collection:
    """404 avant 403 : une collection illisible est indistinguable d'une absente.

    `can_manage_collections` (privilège `admin.collections.manage`, SP-35) élargit
    la visibilité exactement comme `can_see_all` le fait déjà pour
    `list_visible_collections` : un rôle sur mesure porteur de ce privilège doit
    voir individuellement (GET/PATCH/DELETE) toute collection qu'il voit déjà en
    liste, pas seulement les siennes/partagées/publiques — sinon un même
    utilisateur verrait une collection dans `GET /collections` puis un 404 en
    cliquant dessus ou en la supprimant (piège n°5, chemin de lecture oublié,
    appliqué ici à la visibilité individuelle plutôt qu'au verdict `delete`).

    `guest` (GAP-19) : un GuestActor dont `allowed_collection_ids` contient
    `collection_id` (portée déclarée par la config de l'App partagée) NE
    contourne PAS can() à lui seul — trouvaille de la revue finale de
    branche GAP-19, démontrée par PoC : l'auteur d'une config choisit
    librement ses `dataSources`, rien ne garantissait jusqu'ici que
    `guest.created_by` (le créateur du lien de partage) ait lui-même le
    droit de lire la collection référencée. La portée invité est donc
    recoupée avec can(..., user_id=guest.created_by, ..., actor_is_admin=
    False) — délibérément `False` en dur, jamais le privilège réel du
    créateur : la délégation est donc STRICTEMENT PLUS ÉTROITE que « ce que
    son délégant peut lui-même lire » pour un administrateur/porteur
    d'`admin.collections.manage`, pas équivalente à ce privilège. Un tel
    utilisateur qui partage une App construite sur une collection qu'il ne
    voit que via ce privilège produira un lien invité qui 404 sur cette
    collection (échec fermé, jamais une fuite — comportement voulu : le
    superpouvoir d'un admin ne se délègue jamais à un visiteur anonyme,
    revue finale de branche, non testé explicitement, suivi REV à ouvrir).
    S'applique UNIQUEMENT quand `user is None` (jamais en plus d'un
    utilisateur authentifié réel, dont la résolution de tenant/droits
    ci-dessus n'a rien à voir avec un jeton invité éventuellement présent en
    même temps)."""
    from app.configs.guest_access import authorize_guest_collection_read

    col = None
    if user is not None:
        col = repo.get_collection(session, tenant_id=user.tenant_id, collection_id=collection_id)
    elif guest is not None:
        col = repo.get_collection(session, tenant_id=guest.tenant_id, collection_id=collection_id)
    else:
        from app.tenants.repository import get_or_create_default_tenant

        tenant = get_or_create_default_tenant(session)
        col = repo.get_collection(session, tenant_id=tenant.id, collection_id=collection_id)
    if col is None:
        raise ApiError(404, ErrorCode.COLLECTION_NOT_FOUND, "collection not found")

    if user is None and guest is not None and authorize_guest_collection_read(guest, collection_id):
        delegated = can(
            session,
            user_id=guest.created_by,
            action="read",
            item=repo.get_access_facts(col),
            kind="collection",
            actor_is_admin=False,
        )
        if not delegated:
            raise ApiError(404, ErrorCode.COLLECTION_NOT_FOUND, "collection not found")
        return col

    readable = can_manage_collections or can(
        session,
        user_id=user.id if user else "",
        action="read",
        item=repo.get_access_facts(col),
        kind="collection",
        actor_is_admin=bool(user and user.acts_as_admin()),
    )
    if not readable:
        raise ApiError(404, ErrorCode.COLLECTION_NOT_FOUND, "collection not found")
    return col


def get_collection_for_read(
    session: Session, user: User | None, collection_id: str, *, guest: GuestActor | None = None
) -> Collection:
    """Porte de LECTURE d'une collection (REV-185) : `get_readable_collection`
    avec `can_manage_collections` dérivé du rôle de `user` — un porteur de
    `admin.collections.manage` doit lire individuellement (items, agrégats,
    exports, tuiles, pièces jointes) toute collection qu'il voit déjà en
    liste, sinon 404 après un lien valide (pièges n°5/n°14). Anonyme/invité :
    `False` (la portée d'un jeton invité ne se délègue jamais, cf. docstring
    de `get_readable_collection`). NE PAS utiliser pour une écriture :
    `_get_writable` (features) et `_get_writable_collection` (attachments)
    restent volontairement sur `get_readable_collection` nu."""
    can_manage_collections = bool(
        user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
    )
    return get_readable_collection(
        session, user, collection_id, can_manage_collections=can_manage_collections, guest=guest
    )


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


def _serves_tiles(col: Collection) -> bool:
    return get_settings().core_ows_enabled and bool(col.ows_enabled)


def _ogc_links(base: str, cid: str, tiles: bool = False) -> list[dict[str, Any]]:
    """Liens OGC d'une collection (AUD-044), partagés liste/détail."""
    links = [
        {"rel": "self", "type": "application/json", "href": f"{base}/collections/{cid}"},
        {"rel": "items", "type": "application/geo+json", "href": f"{base}/collections/{cid}/items"},
        {
            "rel": "http://www.opengis.net/def/rel/ogc/1.0/queryables",
            "type": "application/schema+json",
            "href": f"{base}/collections/{cid}/queryables",
        },
        {
            "rel": "describedby",
            "type": "application/xml",
            "href": f"{base}/collections/{cid}/metadata",
        },
    ]
    if tiles:  # OGC API Tiles req. 13 : lien vers la liste des tilesets (GEO-01)
        links.append(
            {
                "rel": "http://www.opengis.net/def/rel/ogc/1.0/tilesets-vector",
                "type": "application/json",
                "href": f"{base}/collections/{cid}/tiles",
            }
        )
    return links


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


def _page_extents(
    session: Session, cols: Sequence[Collection], tenant_id: str, extent_provider: Any
) -> dict[str, Any]:
    """Emprises de la page en une requête (pas de N+1) ; un provider de test sans `many`
    est appelé collection par collection. Échec SQL : page servie sans emprise (journal)."""
    many = getattr(extent_provider, "many", None)
    try:
        with session.begin_nested():  # un échec n'avorte pas la transaction de la requête
            if many is not None:
                extents: dict[str, Any] = many(session, cols, tenant_id)
                return extents
            return {
                c.table_name: extent_provider(session, c, tenant_id)
                for c in cols
                if c.geometry_column
            }
    except DBAPIError as exc:
        logger.warning("extent lookup failed for collections page: %s", exc)
        return {}


def _extent_and_crs(
    session: Session, col: Collection, introspect: Introspector, extent_provider: Any
) -> dict[str, Any]:
    """`extent` + `crs`/`storageCrs` d'une collection : mêmes valeurs dans /collections et
    /collections/{id} (OGC /req/core/sfc-md-items, vérifié par l'ETS Features)."""
    out: dict[str, Any] = {}
    try:
        # Emprise et crs du même SRID (`Collection.srid`, comme la liste) : la bbox CRS84 et le
        # storageCrs annoncé ne peuvent pas diverger.
        info = dataclasses.replace(introspect(session, col.table_name), srid=col.srid)
        bbox = extent_provider(session, info, col.tenant_id)
        # REV-367 a : OGC Features Part 2, `crs` + `storageCrs` de la collection.
        # Même source que la liste (`Collection.srid`) : les deux descriptions concordent.
        if col.geometry_column:
            out.update(collection_crs_fields(col.srid))
    except (TableNotFound, UnsupportedTable, DBAPIError) as exc:
        # Table disparue/mutée ou erreur SQL : la description reste servie
        # sans extent ; un bug de code, lui, doit remonter (pas d'except large).
        logger.warning("extent lookup failed for collection %s: %s", col.id, exc)
        bbox = None
    out["extent"] = {"spatial": {"bbox": [bbox]}} if bbox else None
    return out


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


def _reject_attachment_field_collisions(
    session: Session,
    col: Collection,
    attachment_fields: list[AttachmentFieldSpec],
    introspect: Introspector,
) -> None:
    # SP-42/F-coeur-contenu-03 : AttachmentFieldSpec.key n'était validé ni
    # contre les colonnes SQL réelles ni (ici, côté DB) contre pk_column/
    # tenant_id/geometry_column — table_info_to_schema (schema_json.py)
    # concatène colonnes introspectées et attachmentFields sans
    # dédoublonnage, donc GET /collections/{id}/schema pouvait exposer deux
    # champs du même nom (l'un "string", l'autre "attachment"). Le
    # dédoublonnage ENTRE attachmentFields eux-mêmes est déjà couvert par
    # CollectionPatch._reject_duplicate_attachment_field_keys (schemas.py,
    # sans DB) ; ceci couvre la collision avec une colonne réelle, qui a
    # besoin de l'introspecteur.
    if not attachment_fields:
        return
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        # Table backing disparue/mutée : rien à valider contre — même
        # discipline que get_extent_provider/get_collection_schema, qui ne
        # font pas planter la requête pour cette raison ailleurs dans ce
        # module. patch_collection continue normalement (l'écriture des
        # autres champs ne doit pas dépendre de la table backing).
        return
    reserved = {info.pk_column, "tenant_id", info.geometry_column} | {c.name for c in info.columns}
    collisions = sorted({spec.key for spec in attachment_fields if spec.key in reserved})
    if collisions:
        joined = ", ".join(collisions)
        raise ApiError(
            422,
            ErrorCode.ATTACHMENTFIELDS_KEY_S_COLLIDE_WITH_AN_EXISTING_COLUMN,
            f"attachmentFields key(s) collide with an existing column: {joined}",
        )


def _reject_invalid_sensitive_fields(
    session: Session,
    col: Collection,
    sensitive_fields: list[str],
    introspect: Introspector,
) -> None:
    if not sensitive_fields:
        return
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    valid = {c.name for c in info.columns} - {info.pk_column, "tenant_id", info.geometry_column}
    unknown = sorted(set(sensitive_fields) - valid)
    if unknown:
        raise ApiError(
            422,
            ErrorCode.SENSITIVEFIELDS_MUST_BE_REAL_NON_RESERVED_COLUMN_S,
            f"sensitiveFields must be real, non-reserved column(s): {', '.join(unknown)}",
        )


def _relations_touching(session: Session, col: Collection) -> list[Any]:
    """Relations (ARC-21) où `col` est parent, enfant ou association — SQL direct : app.relations
    est au-dessus de app.collections (contrat de couches)."""
    return list(
        session.execute(
            text(
                "SELECT name, parent_collection_id, child_collection_id, link_collection_id, "
                "parent_key, child_key, link_parent_key, link_child_key "
                "FROM collection_relations WHERE tenant_id = :t AND "
                "(parent_collection_id = :c OR child_collection_id = :c OR link_collection_id = :c)"
            ),
            {"t": col.tenant_id, "c": col.id},
        ).mappings()
    )


def _reject_sensitive_relation_keys(
    session: Session, col: Collection, sensitive_fields: list[str]
) -> None:
    """AUD-164 : `create_relation` refuse une clé sensible ; le PATCH des `sensitiveFields` ne
    doit pas la rendre sensible après coup (la relation lirait alors une colonne masquée)."""
    used: dict[str, str] = {}
    for r in _relations_touching(session, col):
        if r["parent_collection_id"] == col.id:
            used[r["parent_key"]] = r["name"]
        if r["child_collection_id"] == col.id:
            used[r["child_key"]] = r["name"]
        if r["link_collection_id"] == col.id:
            used[r["link_parent_key"]] = r["name"]
            used[r["link_child_key"]] = r["name"]
    clash = sorted((f, used[f]) for f in set(sensitive_fields) if f in used)
    if clash:
        joined = ", ".join(f"'{f}' (relation '{n}')" for f, n in clash)
        raise ApiError(
            409,
            ErrorCode.SENSITIVEFIELDS_WOULD_HIDE_RELATION_KEY_S_REMOVE_IT_FIRST,
            f"sensitiveFields would hide relation key(s): {joined}; remove it first",
        )


def _dump_domain(dom: BaseModel) -> dict[str, Any]:
    return {k: v for k, v in dom.model_dump().items() if v is not None}


def _reject_invalid_domains(
    session: Session,
    col: Collection,
    field_domains: dict[str, Any],
    subtypes: dict[str, Any],
    introspect: Introspector,
) -> None:
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    if problems := check_domain_config(info, field_domains, subtypes):
        raise ApiError(422, ErrorCode.INVALID_FIELD_DOMAINS, "; ".join(problems))


def _reject_invalid_rules(
    session: Session, col: Collection, rules: list[Any], introspect: Introspector
) -> None:
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    if problems := check_rules_config(info, rules):
        raise ApiError(422, ErrorCode.INVALID_ATTRIBUTE_RULES, "; ".join(problems))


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
    if body.isPublic is not None and body.isPublic != col.is_public:
        require_collection_share(session, user, col)  # même garde que PUT /sharing
        require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # ARC-07
    if body.attachmentFields is not None:
        _reject_attachment_field_collisions(session, col, body.attachmentFields, introspect)
    if (
        body.sensitiveFields is not None
        and body.sensitiveFields != col.sensitive_fields
        and not _may_see_sensitive(session, user, col)
    ):
        raise ApiError(
            403,
            ErrorCode.DATA_VIEW_SENSITIVE_OR_ADMIN_COLLECTIONS_MANAGE_REQUIRED_FOR_SEN,
            "data.view_sensitive or admin.collections.manage required for sensitiveFields",
        )
    if body.sensitiveFields is not None:
        _reject_invalid_sensitive_fields(session, col, body.sensitiveFields, introspect)
        _reject_sensitive_relation_keys(session, col, body.sensitiveFields)  # AUD-164
    new_domains = (
        {k: _dump_domain(v) for k, v in body.fieldDomains.items()}
        if body.fieldDomains is not None
        else None
    )
    new_subtypes = None
    if "subtypes" in body.model_fields_set:  # null explicite = effacer
        new_subtypes = (
            {
                "field": body.subtypes.field,
                "items": [
                    {
                        "value": i.value,
                        "label": i.label,
                        "defaults": i.defaults,
                        "domains": {k: _dump_domain(v) for k, v in i.domains.items()},
                    }
                    for i in body.subtypes.items
                ],
            }
            if body.subtypes
            else {}
        )
    if new_domains is not None or new_subtypes is not None:
        _reject_invalid_domains(
            session,
            col,
            col.field_domains if new_domains is None else new_domains,
            col.subtypes if new_subtypes is None else new_subtypes,
            introspect,
        )
    new_rules = None
    if body.attributeRules is not None:
        new_rules = [r.model_dump(exclude_none=True) for r in body.attributeRules]
        _reject_invalid_rules(session, col, new_rules, introspect)
    eff_start = (
        body.temporalStart if "temporalStart" in body.model_fields_set else col.temporal_start
    )
    eff_end = body.temporalEnd if "temporalEnd" in body.model_fields_set else col.temporal_end
    if eff_start and eff_end and eff_end < eff_start:
        raise ApiError(
            422,
            ErrorCode.TEMPORALEND_MUST_NOT_PRECEDE_TEMPORALSTART,
            "temporalEnd must not precede temporalStart",
        )
    text_changed = (body.title is not None and body.title != col.title) or (
        body.description is not None and body.description != col.description
    )
    for attr, value in (
        ("title", body.title),
        ("description", body.description),
        ("is_public", body.isPublic),
        ("editable", body.editable),
        ("geometry_required", body.geometryRequired),
        ("ows_enabled", body.owsEnabled),
        ("offline_enabled", body.offlineEnabled),
        ("license", body.license),
        ("license_uri", body.licenseUri),
        ("producer", body.producer),
        ("contact", body.contact),
        ("update_frequency", body.updateFrequency),
        ("lineage", body.lineage),
        ("language", body.language),
        ("version", body.version),
        ("inspire_theme", body.inspireTheme),
    ):
        if value is not None:
            setattr(col, attr, value)
    # temporalStart/temporalEnd sont typés date | None sans représentation
    # "vide" non-None distincte : la boucle générique ci-dessus ne peut pas
    # distinguer "champ omis" de "champ explicitement mis à null" (les deux
    # valent None côté Python). model_fields_set permet de savoir si la clé
    # était présente dans le JSON de la requête, même avec une valeur null,
    # ce qui permet d'effacer une emprise temporelle déjà déclarée (SP-41,
    # correctif de revue finale).
    if "temporalStart" in body.model_fields_set:
        col.temporal_start = body.temporalStart
    if "temporalEnd" in body.model_fields_set:
        col.temporal_end = body.temporalEnd
    if body.keywords is not None:
        col.keywords = body.keywords
    if body.attachmentFields is not None:
        col.attachment_fields = [f.model_dump(exclude_none=True) for f in body.attachmentFields]
    if new_domains is not None:
        col.field_domains = new_domains
    if new_subtypes is not None:
        col.subtypes = new_subtypes
    if new_rules is not None:
        col.attribute_rules = new_rules
    if body.sensitiveFields is not None:
        sync_masked_role_grants(session, col.table_name, body.sensitiveFields)
        col.sensitive_fields = body.sensitiveFields
    session.flush()
    if text_changed:
        repo.enqueue_embedding(session, col.id, user.tenant_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.update",
        object_type="collection",
        object_id=col.id,
        payload=body.model_dump(exclude_none=True, mode="json"),
    )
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
