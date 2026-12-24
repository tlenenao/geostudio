# SPDX-License-Identifier: Apache-2.0
"""Portes de lecture d'une collection et sa représentation JSON (fiche, liens OGC,
emprise) : partagées par les routes de collections et les couches au-dessus."""

import dataclasses
import logging
from collections.abc import Sequence
from typing import Any

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.collections import repository as repo
from app.collections.domains import strip_hidden, strip_hidden_rules
from app.collections.introspection import Introspector, TableNotFound, UnsupportedTable
from app.collections.models import Collection
from app.collections.schemas import CollectionPermissions
from app.collections.sensitive import has_sensitive_privilege, may_read_sensitive
from app.configs.guest_access import GuestActor
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ogc_crs import collection_crs_fields
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.users.models import User

logger = logging.getLogger(__name__)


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
