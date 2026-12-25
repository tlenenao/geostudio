# SPDX-License-Identifier: Apache-2.0
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app import idempotency
from app.antivirus import scan_or_reject
from app.audit.writer import write_audit
from app.auth.dependency import forbid_api_key, get_current_user
from app.bbox import parse_bbox_floats
from app.clock import naive_utcnow
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as repo
from app.items.schemas import ContentStatus, ItemFacets, ItemPage, ItemRead, ItemUpdatePatch
from app.items.service import (
    get_item_service,
    get_sharing_service,
    link_creator_can_still_share,
    parse_if_match,
    require_kind_privilege,
    set_sharing_service,
    update_item_service,
)
from app.items.storage import InMemoryThumbnailStore, ThumbnailStore
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing import repository as sharing_repo
from app.sharing.authorization import can
from app.sharing.models import ShareLink
from app.sharing.schemas import (
    CreateShareLinkRequest,
    ResolvedShareLink,
    ShareLinkCreated,
    ShareLinkListItem,
    Sharing,
)
from app.sharing.share_links import (
    ShareLinkTokenError,
    decode_share_link_token,
    mint_share_link_token,
    share_link_secret_configured,
)
from app.upload_sniff import HEAD_BYTES, allowed_for_kind, sniff_content_type
from app.users.models import User

router = APIRouter()

_default_thumbnail_store: ThumbnailStore = InMemoryThumbnailStore()


def get_thumbnail_store() -> ThumbnailStore:
    return _default_thumbnail_store


_MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024


def _parse_bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    # Même convention textuelle que le paramètre bbox d'OGC API Features
    # (app.features.routes::_parse_bbox) — "minX,minY,maxX,maxY" — mais pas
    # la même fonction : celle-là lève une ValidationHTTPException RFC 7807
    # propre à ce module, tandis que app.items.routes utilise déjà
    # HTTPException brute partout ailleurs (voir list_items/update_item/
    # upload_thumbnail ci-dessous) ; réutiliser sa forme de retour, pas son
    # canal d'erreur.
    try:
        return parse_bbox_floats(raw)
    except ValueError:
        raise ApiError(
            422, ErrorCode.BBOX_MUST_BE_MINX_MINY_MAXX_MAXY, "bbox must be minX,minY,maxX,maxY"
        ) from None


def parse_type_filter(raw: str | None) -> str | tuple[str, ...] | None:
    # UX-09 : « App » visible = app + dashboard + site ; le repository accepte déjà un tuple.
    return tuple(t for t in raw.split(",") if t) if raw and "," in raw else raw


@router.get("/items", response_model=ItemPage)
def list_items(
    q: str | None = None,
    type: str | None = None,
    scope: Literal["all", "mine", "shared", "public"] = "all",
    page: int = Query(1, ge=1),
    # Pas de borne haute : shell/src/api/itemClient.ts appelle déjà cette
    # route avec pageSize=200 (sélecteurs de sources tileset3d/terrain3d) —
    # vérifié avant d'écrire ce correctif (piège n°3 : le fix suggéré par la
    # falsification citait `Query(100, ge=1)` de features/routes.py comme
    # précédent mais lui ajoutait un `le=100` que ce précédent n'a pas).
    pageSize: int = Query(12, ge=1),
    sort: str | None = None,
    owner: str | None = None,
    keyword: list[str] | None = Query(default=None),
    bbox: str | None = None,
    status: ContentStatus | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ItemPage:
    return repo.list_items(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        q=q,
        resource_type=parse_type_filter(type),
        scope=scope,
        page=page,
        page_size=pageSize,
        sort=sort,
        owner=owner,
        keywords=keyword,
        bbox=_parse_bbox(bbox),
        status=status,
    )


@router.get("/items/facets", response_model=ItemFacets)
def get_item_facets(
    q: str | None = None,
    type: str | None = None,
    scope: Literal["all", "mine", "shared", "public"] = "all",
    owner: str | None = None,
    status: ContentStatus | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ItemFacets:
    # Déclaré AVANT /items/{item_id} : sinon FastAPI matcherait "facets"
    # comme un item_id littéral (les routes sont testées dans l'ordre de
    # déclaration).
    return repo.get_facets(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        q=q,
        resource_type=parse_type_filter(type),
        scope=scope,
        owner=owner,
        status=status,
    )


@router.get("/items/{item_id}", response_model=ItemRead)
def get_item(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ItemRead:
    return get_item_service(session, item_id=item_id, user=user)


@router.patch("/items/{item_id}", response_model=ItemRead)
def update_item(
    item_id: str,
    patch: ItemUpdatePatch,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    if_match: str | None = Header(default=None),
) -> ItemRead:
    return update_item_service(
        session,
        item_id=item_id,
        user=user,
        patch=patch,
        expected_updated_at=parse_if_match(if_match),
    )


@router.post("/items/{item_id}/thumbnail", status_code=status.HTTP_204_NO_CONTENT)
def upload_thumbnail(
    item_id: str,
    file: UploadFile = File(...),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    store: ThumbnailStore = Depends(get_thumbnail_store),
) -> Response:
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    if not can(session, user_id=user.id, action="write", item=facts):
        raise ApiError(
            403, ErrorCode.NOT_ALLOWED_TO_MODIFY_THIS_ITEM, "not allowed to modify this item"
        )
    require_kind_privilege(session, user, facts)

    # Borné à limite + 1 octet : jamais un upload non borné en RAM.
    content = file.file.read(_MAX_THUMBNAIL_BYTES + 1)
    if len(content) > _MAX_THUMBNAIL_BYTES:
        raise ApiError(413, ErrorCode.THUMBNAIL_TOO_LARGE, "thumbnail too large")
    scan_or_reject((content,))  # REV-451
    # REV-443 : le type vient des octets (JPEG/PNG/GIF/WebP), jamais de l'en-tête déclaré ;
    # un SVG (scriptable) est refusé.
    content_type = sniff_content_type(content[:HEAD_BYTES])
    if content_type is None or not allowed_for_kind(content_type, "image"):
        raise ApiError(400, ErrorCode.FILE_MUST_BE_AN_IMAGE, "file must be an image")

    key = f"{item_id}.bin"
    store.upload(key, content, content_type)
    repo.set_thumbnail_key(session, tenant_id=user.tenant_id, item_id=item_id, thumbnail_key=key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/items/{item_id}/thumbnail")
def read_thumbnail(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    store: ThumbnailStore = Depends(get_thumbnail_store),
) -> Response:
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    key = repo.get_thumbnail_key(session, tenant_id=user.tenant_id, item_id=item_id)
    if key is None:
        raise ApiError(404, ErrorCode.NO_THUMBNAIL, "no thumbnail")
    content, content_type = store.read(key)
    # Mêmes en-têtes que la jumelle publique (app/public/routes.py) : une vignette ancienne
    # (SVG accepté avant REV-443) ouverte dans l'origine du cœur n'exécute rien.
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/items/{item_id}/sharing", response_model=Sharing)
def get_sharing(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Sharing:
    return get_sharing_service(session, item_id=item_id, user=user)


@router.put("/items/{item_id}/sharing", status_code=status.HTTP_204_NO_CONTENT)
def set_sharing(
    item_id: str,
    body: Sharing,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    set_sharing_service(session, item_id=item_id, user=user, sharing=body)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _require_share_access(session: Session, *, item_id: str, user: User) -> None:
    """Même garde que set_sharing_service (get_sharing_service.py) : lisible
    (404 sinon) ET partageable (403 sinon) — un lien de partage est une
    forme de partage, il suit exactement la même autorisation que le
    partage groupe/rôle plat."""
    facts = repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    if not can(session, user_id=user.id, action="share", item=facts):
        raise ApiError(
            403, ErrorCode.NOT_ALLOWED_TO_SHARE_THIS_ITEM, "not allowed to share this item"
        )
    require_kind_privilege(session, user, facts)


@router.post(
    "/items/{item_id}/share-links",
    response_model=ShareLinkCreated,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(forbid_api_key)],  # AUD-094 : session interactive seulement
)
def create_share_link_route(
    item_id: str,
    body: CreateShareLinkRequest,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias=idempotency.HEADER, max_length=128),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> ShareLinkCreated:
    _require_share_access(session, item_id=item_id, user=user)
    require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # lien anonyme = publication
    if not share_link_secret_configured():
        raise ApiError(
            503,
            ErrorCode.SHARE_LINKS_UNAVAILABLE_CORE_SHARE_LINK_TOKEN_SECRET_IS_NOT_CONF,
            "share links unavailable: CORE_SHARE_LINK_TOKEN_SECRET is not configured",
        )
    # Z04 : le jeton (capacité) n'est jamais stocké ; un rejeu re-signe un jeton pour le même
    # lien, à la même échéance. Lien révoqué ou expiré depuis : 404, jamais ressuscité.
    claimed, replay = idempotency.begin(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        scope=f"share_link:{item_id}",
        raw_key=idempotency_key,
        request=body.model_dump(mode="json"),
    )
    if replay is not None:
        link = sharing_repo.get_active_share_link(
            session, tenant_id=user.tenant_id, link_id=replay["linkId"]
        )
        if link is None:
            raise ApiError(404, ErrorCode.SHARE_LINK_NOT_FOUND, "share link not found")
        idempotency.mark_replay(response)
        remaining = link.expires_at - naive_utcnow()
        return _share_link_created(link, item_id, max(1, int(remaining.total_seconds())))
    ttl_seconds = body.ttlDays * 86400
    link = sharing_repo.create_share_link(
        session,
        tenant_id=user.tenant_id,
        item_id=item_id,
        created_by=user.id,
        ttl_seconds=ttl_seconds,
        allowed_origins=body.allowedOrigins,
    )
    idempotency.record(session, claimed, {"linkId": link.id})
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="share_link.create",
        object_type="share_link",
        object_id=link.id,
        payload={
            "itemId": item_id,
            "ttlDays": body.ttlDays,
            "allowedOrigins": body.allowedOrigins,
        },
    )
    return _share_link_created(link, item_id, ttl_seconds)


def _share_link_created(link: ShareLink, item_id: str, ttl_seconds: int) -> ShareLinkCreated:
    token = mint_share_link_token(
        share_link_id=link.id, tenant_id=link.tenant_id, item_id=item_id, ttl_seconds=ttl_seconds
    )
    # j13-011 : le lien partageable est une PAGE du shell (route publique
    # /embed/:token, domaine public PUBLIC_BASE_URL), pas l'URL JSON de l'API
    # (GET /v1/share-links/{token}, que le shell appelle lui-même).
    base_url = (get_settings().public_base_url or "http://localhost:8300").rstrip("/")
    return ShareLinkCreated(
        url=f"{base_url}/embed/{token}",
        expiresAt=link.expires_at.isoformat(),
        token=token,
    )


@router.get("/items/{item_id}/share-links", response_model=list[ShareLinkListItem])
def list_share_links_route(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[ShareLinkListItem]:
    _require_share_access(session, item_id=item_id, user=user)
    links = sharing_repo.list_share_links(session, tenant_id=user.tenant_id, item_id=item_id)
    names = sharing_repo.usernames_by_id(session, user_ids=list({ln.created_by for ln in links}))
    return [
        ShareLinkListItem(
            id=link.id,
            expiresAt=link.expires_at.isoformat(),
            revoked=link.revoked_at is not None,
            createdAt=link.created_at.isoformat(),
            createdBy=names.get(link.created_by, ""),
            allowedOrigins=list(link.allowed_origins or []),
        )
        for link in links
    ]


@router.delete("/items/{item_id}/share-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share_link_route(
    item_id: str,
    link_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Response:
    _require_share_access(session, item_id=item_id, user=user)
    ok = sharing_repo.revoke_share_link(
        session, tenant_id=user.tenant_id, item_id=item_id, link_id=link_id
    )
    if not ok:
        raise ApiError(404, ErrorCode.SHARE_LINK_NOT_FOUND, "share link not found")
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="share_link.revoke",
        object_type="share_link",
        object_id=link_id,
        payload={"itemId": item_id},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/share-links/{token}", response_model=ResolvedShareLink)
def resolve_share_link_route(
    token: str,
    session: Session = Depends(get_session, scope="function"),
) -> ResolvedShareLink:
    """Résolution PUBLIQUE (aucune dépendance get_current_user) : le jeton
    porte à lui seul le droit d'accès à cet item précis, en lecture seule.
    401 (jamais 500) sur un jeton invalide, expiré, ou dont la ligne
    share_link a été révoquée entre-temps — même discipline que
    decode_export_token vis-à-vis d'une instance sans secret configuré."""
    try:
        claims = decode_share_link_token(token)
    except ShareLinkTokenError:
        raise ApiError(
            401, ErrorCode.INVALID_OR_EXPIRED_SHARE_LINK, "invalid or expired share link"
        ) from None
    link = sharing_repo.get_active_share_link(
        session, tenant_id=claims.tenant_id, link_id=claims.share_link_id
    )
    if link is None:
        raise ApiError(
            401, ErrorCode.INVALID_OR_EXPIRED_SHARE_LINK, "invalid or expired share link"
        )
    facts = repo.get_access_facts(session, tenant_id=claims.tenant_id, item_id=claims.item_id)
    # c01-005 : même recoupement que configs.guest_access.resolve_guest_scope.
    if facts is None or not link_creator_can_still_share(
        session, created_by=link.created_by, facts=facts
    ):
        raise ApiError(
            401, ErrorCode.INVALID_OR_EXPIRED_SHARE_LINK, "invalid or expired share link"
        )
    item = repo.get_item(
        session, tenant_id=claims.tenant_id, item_id=claims.item_id, current_user_id=None
    )
    if item is None:
        raise ApiError(
            401, ErrorCode.INVALID_OR_EXPIRED_SHARE_LINK, "invalid or expired share link"
        )
    write_audit(
        session,
        tenant_id=claims.tenant_id,
        actor_id=None,
        actor_kind="anonymous",
        action="share_link.access",
        object_type="share_link",
        object_id=link.id,
        payload={"itemId": claims.item_id},
    )
    return ResolvedShareLink(
        itemId=item.pk,
        tenantId=claims.tenant_id,
        title=item.title,
        resourceType=item.resourceType,
        expiresAt=link.expires_at.isoformat(),
    )
