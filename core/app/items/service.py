# SPDX-License-Identifier: Apache-2.0
"""Couche de service pour les items — extraite de app/items/routes.py
(get_item/get_sharing/set_sharing) pour être appelée à la fois par la
route REST et par le tool MCP équivalent (app/mcp/tools/catalog.py,
app/mcp/tools/sharing.py), pour la première fois partagée entre les deux
surfaces (SP-43 Étape 8). Les fonctions ci-dessous lèvent HTTPException
(comme le faisaient les routes) ; app/mcp/tools/* les attrape et les
retraduit en ValueError, même patron que les validateurs partagés déjà
existants (dataset_validation, bookmark_validation, ...)."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as repo
from app.items.schemas import ItemRead, ItemUpdatePatch
from app.items.slug import InvalidSlugError, SlugCollisionError
from app.roles.guards import has_privilege, require_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.sharing import repository as sharing_repo
from app.sharing.authorization import ItemAccessFacts, can
from app.sharing.schemas import GroupShare, Sharing
from app.users.models import User


def require_kind_privilege(session: Session, user: User, facts: ItemAccessFacts) -> None:
    """P14.01 (j13-002) : publier, renommer, partager ou créer un lien exige,
    en plus du rôle de partage (decide()), le privilège du kind — comme
    l'écriture de config (configs.routes._require_privilege_for_kind). Un
    Lecteur membre d'un groupe « editor » n'obtient plus ces droits."""
    require_privilege(session, user, privilege_for_kind(facts.resource_type or ""))


def require_publish_rights(session: Session, user: User, facts: ItemAccessFacts) -> None:
    """ARC-07 / REV-335 : rendre un item public ou le (dé)publier exige le droit
    de partage (rôle « manager », comme PUT /sharing et PATCH /collections) ET
    le privilège `items.publish`. Appelée par PATCH /items (isPublished) et par
    set_sharing_service (public) — donc aussi par le tool MCP `set_sharing`."""
    if not can(session, user_id=user.id, action="share", item=facts):
        raise ApiError(
            403, ErrorCode.SHARE_ACCESS_REQUIRED_TO_PUBLISH, "share access required to publish"
        )
    require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)


def link_creator_can_still_share(
    session: Session, *, created_by: str, facts: ItemAccessFacts
) -> bool:
    """c01-005 : un lien de partage ne vaut que tant que son créateur peut
    encore partager l'item racine (même recoupement que
    configs.guest_access.resolve_guest_scope)."""
    creator = session.get(User, created_by)  # SEC-05 : le lien meurt avec le compte qui l'a créé
    if creator is None or not creator.is_active:
        return False
    return can(session, user_id=created_by, action="share", item=facts)


def get_item_service(session: Session, *, item_id: str, user: User) -> ItemRead:
    """Extrait de GET /items/{id} (app/items/routes.py::get_item)."""
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    result = repo.get_item(
        session, tenant_id=user.tenant_id, item_id=item_id, current_user_id=user.id
    )
    if result is None:
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    return result


def get_sharing_service(session: Session, *, item_id: str, user: User) -> Sharing:
    """Extrait de GET /items/{id}/sharing (app/items/routes.py::get_sharing)."""
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    if not can(session, user_id=user.id, action="share", item=facts):
        raise ApiError(
            403, ErrorCode.NOT_ALLOWED_TO_SHARE_THIS_ITEM, "not allowed to share this item"
        )
    require_kind_privilege(session, user, facts)
    shares = sharing_repo.list_shares(session, item_id=item_id)
    names = sharing_repo.group_names(
        session, tenant_id=user.tenant_id, group_ids=[s.group_id for s in shares]
    )
    return Sharing(
        public=facts.is_public,
        groups=[
            GroupShare(
                groupId=s.group_id,
                role=s.role,
                name=names.get(s.group_id),
                expiresAt=s.expires_at,
            )
            for s in shares
        ],
    )


IF_MATCH_REQUIRED_DETAIL = (
    "If-Match header required: send the version you last read (or * to overwrite explicitly)"
)


def parse_if_match(value: str | None) -> str | None:
    """`If-Match: "<updatedAt>"` (ou `W/"…"`). REV-383 : obligatoire (428 sinon,
    REST comme MCP `expectedUpdatedAt`) ; `*` = écrasement explicite."""
    if value is None:
        raise ApiError(428, ErrorCode.IF_MATCH_REQUIRED, IF_MATCH_REQUIRED_DETAIL)
    if value.strip() == "*":
        return None
    return value.strip().removeprefix("W/").strip('"')


def update_item_service(
    session: Session,
    *,
    item_id: str,
    user: User,
    patch: ItemUpdatePatch,
    expected_updated_at: str | None = None,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> ItemRead:
    """Extrait de PATCH /items/{id} : métadonnées, publication, statut de contenu
    et catégories, avec garde de version optionnelle (`If-Match` REST /
    `expectedUpdatedAt` MCP, REV-367 h) ; audite l'écriture."""
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    # REV-410 (S17) : modération — dépublier un item publié, et rien d'autre, sans en être
    # propriétaire ni éditeur. Un item privé d'autrui reste invisible (404 ci-dessus).
    can_write = can(session, user_id=user.id, action="write", item=facts)
    moderation = (
        not can_write
        and facts.is_published
        and patch.model_dump(exclude_none=True) == {"isPublished": False}
        and has_privilege(session, user, Privilege.ADMIN_ITEMS_MODERATE.value)
    )
    if moderation:
        extra_payload = {**(extra_payload or {}), "moderation": True}
    elif not can_write:
        raise ApiError(
            403, ErrorCode.NOT_ALLOWED_TO_MODIFY_THIS_ITEM, "not allowed to modify this item"
        )
    else:
        require_kind_privilege(session, user, facts)
        if patch.isPublished is not None and patch.isPublished != facts.is_published:
            require_publish_rights(session, user, facts)
    # ARC-05 : statut de contenu et catégories = gouvernance du catalogue.
    if patch.contentStatus is not None or patch.categories is not None:
        require_privilege(session, user, Privilege.CATALOG_MANAGE.value)

    try:
        result = repo.update_item(
            session,
            tenant_id=user.tenant_id,
            item_id=item_id,
            title=patch.title,
            abstract=patch.abstract,
            keywords=patch.keywords,
            is_published=patch.isPublished,
            slug=patch.slug,
            license=patch.license,
            language=patch.language,
            content_status=patch.contentStatus,
            categories=patch.categories,
            current_user_id=user.id,
            expected_updated_at=expected_updated_at,
        )
    except repo.StaleItemVersion as err:
        raise ApiError(
            412,
            ErrorCode.STALE_VERSION_THE_ITEM_IS_NOW_AT,
            f"stale version: the item is now at {err.current}",
        ) from None
    except SlugCollisionError as err:
        raise ApiError(409, ErrorCode.SLUG_ALREADY_TAKEN, str(err)) from err
    except InvalidSlugError as err:
        raise ApiError(422, ErrorCode.INVALID_SLUG, str(err)) from err
    if result is None:
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")

    if patch.isPublished is True:
        action = "item.publish"
    elif patch.isPublished is False:
        action = "item.unpublish"
    else:
        action = "item.update"
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind=actor_kind,
        action=action,
        object_type="item",
        object_id=item_id,
        payload={**(extra_payload or {})},
    )
    return result


def set_sharing_service(
    session: Session,
    *,
    item_id: str,
    user: User,
    sharing: Sharing,
    actor_kind: str = "user",
    extra_payload: dict[str, object] | None = None,
) -> None:
    """Extrait de PUT /items/{id}/sharing (app/items/routes.py::set_sharing).
    `actor_kind` distingue seulement l'auteur de la ligne d'audit ("user"
    pour la route REST, "agent" pour le tool MCP set_sharing) — même patron
    que pipelines/service.py::run_pipeline_service."""
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    if not can(session, user_id=user.id, action="share", item=facts):
        raise ApiError(
            403, ErrorCode.NOT_ALLOWED_TO_SHARE_THIS_ITEM, "not allowed to share this item"
        )
    require_kind_privilege(session, user, facts)
    if sharing.public != facts.is_public:
        require_publish_rights(session, user, facts)

    ok = sharing_repo.replace_shares(
        session,
        tenant_id=user.tenant_id,
        item_id=item_id,
        shares=[
            (g.groupId, g.role, sharing_repo.to_naive_utc(g.expiresAt)) for g in sharing.groups
        ],
    )
    if not ok:
        raise ApiError(404, ErrorCode.GROUP_NOT_FOUND, "group not found")
    repo.set_is_public(session, tenant_id=user.tenant_id, item_id=item_id, is_public=sharing.public)

    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind=actor_kind,
        action="item.share",
        object_type="item",
        object_id=item_id,
        payload={
            **(extra_payload or {}),
            "public": sharing.public,
            "groups": [g.model_dump(mode="json", exclude={"name"}) for g in sharing.groups],
        },
    )
