# SPDX-License-Identifier: Apache-2.0
import uuid
from collections import Counter
from collections.abc import Callable
from typing import Any
from typing import cast as type_cast

from opentelemetry import metrics
from sqlalchemy import and_, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, defer
from sqlalchemy.sql import ColumnElement, Select

from app.clock import iso_z
from app.items.models import Item
from app.items.schemas import (
    ItemFacets,
    ItemPage,
    ItemPermissions,
    ItemRead,
    KeywordFacet,
    OwnerFacet,
    ResourceType,
    StatusFacet,
)
from app.items.slug import InvalidSlugError, SlugCollisionError, is_valid_slug, slugify
from app.jobs.enqueue import enqueue_after_commit
from app.outbox.emit import emit
from app.outbox.models import OutboundWebhook
from app.quotas.service import check_quota_or_raise
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.roles.repository import get_role
from app.search.providers import get_embedding_provider
from app.search.ranking import hybrid_search_ids
from app.sharing.authorization import Action, ItemAccessFacts, decide
from app.sharing.emit_filter import creator_can_read
from app.sharing.models import GroupMember, ItemShare, share_active
from app.sharing.repository import roles_for_items
from app.tenants.repository import DEFAULT_TENANT_SLUG
from app.users.models import User

_RRF_CANDIDATE_LIMIT = 200

_meter = metrics.get_meter(__name__)
_items_created_counter = _meter.create_counter(
    "geostudio.items.created",
    unit="1",
    description="Items created via REST or MCP",
)
_items_published_counter = _meter.create_counter(
    "geostudio.configs.published",
    unit="1",
    description="Items patched with isPublished=True",
)


def _enqueue_embedding(session: Session, item_id: str, tenant_id: str) -> None:
    # Déféré APRÈS le commit de `session` (REV-346).
    # Best-effort : le calcul d'embedding est déjà fail-open (app.items.jobs.
    # embed_item_task ne bloque jamais l'écriture sur un fournisseur lent ou
    # indisponible, spec §Pipeline d'embedding). L'ENQUEUE elle-même doit
    # suivre le même principe — sans quoi une file procrastinate
    # injoignable transformerait un simple "l'item restera cherchable par
    # trigram seul" en 500 sur toute création/modification d'item. Import
    # local (pas en tête de fichier) : évite un cycle d'import — app.items.
    # jobs importe app.items.models, importé transitivement très tôt par
    # app.db.core_table_names().
    from app.items.jobs import embed_item_task

    # Best effort après commit : un échec est repris par sweep_missing_embeddings_task.
    enqueue_after_commit(session, embed_item_task, item_id=item_id, tenant_id=tenant_id)


# Repli conservateur, servi partout où l'appelant ne fournit pas d'utilisateur :
# les routes publiques anonymes, et la vingtaine d'appelants internes de
# `get_item()` (MCP, validateurs de configs, jobs) qui ne lisent jamais ce
# champ. `read=True` parce que ces chemins n'exposent que du publié ; tout le
# reste est refusé par défaut.
PUBLIC_READ_ONLY = ItemPermissions(read=True, write=False, delete=False, share=False)


def _permissions(
    item: Item, *, current_user_id: str, roles: frozenset[str], held: frozenset[str]
) -> ItemPermissions:
    # j13-010 : write/delete/share exigent aussi le privilège du kind (comme les
    # gardes de routes, P14.01) — sinon le shell propose une commande vouée au 403.
    kind_ok = privilege_for_kind(item.resource_type) in held
    is_owner = item.owner_id == current_user_id

    def verdict(action: Action) -> bool:
        # actor_is_admin=False : le rôle admin ne court-circuite QUE les
        # collections (spec SP-3 §2), jamais les items — cf. decide().
        return decide(
            action=action,
            kind="item",
            is_owner=is_owner,
            is_public=item.is_public,
            is_published=item.is_published,
            roles=roles,
            actor_is_admin=False,
        )

    can_share = kind_ok and verdict("share")
    return ItemPermissions(
        read=verdict("read"),
        write=kind_ok and verdict("write"),
        delete=kind_ok and verdict("delete"),
        share=can_share,
        # require_publish_rights : share + items.publish (PATCH exige aussi write).
        publish=can_share and verdict("write") and Privilege.ITEMS_PUBLISH.value in held,
    )


def _permissions_by_id(
    session: Session, *, tenant_id: str, current_user_id: str, items: list[Item]
) -> dict[str, ItemPermissions]:
    """Les permissions de toute une page, avec **une** requête de rôles.

    C'est la raison d'être de `roles_for_items` : appeler `can()` item par item
    ferait jusqu'à deux requêtes par ligne — le N+1 qu'interdit
    `tests/test_items_no_nplus1.py`.
    """
    roles_by_id = roles_for_items(
        session,
        tenant_id=tenant_id,
        user_id=current_user_id,
        item_ids=[item.id for item in items],
    )
    role_id = session.scalar(
        select(User.role_id).where(User.id == current_user_id, User.tenant_id == tenant_id)
    )
    role = get_role(session, tenant_id=tenant_id, role_id=role_id) if role_id else None
    held = frozenset(role.privileges) if role is not None else frozenset()
    return {
        item.id: _permissions(
            item,
            current_user_id=current_user_id,
            roles=roles_by_id.get(item.id, frozenset()),
            held=held,
        )
        for item in items
    }


def _to_read(
    item: Item, owner_username: str, permissions: ItemPermissions = PUBLIC_READ_ONLY
) -> ItemRead:
    # configId is always None: app.items must never import app.configs (see
    # plan Architecture — items sits below configs in the layering), and the
    # shell's own Item.configId is already hardcoded to null everywhere today
    # (itemClient.ts's toItem()), so this isn't a behavior regression for any
    # current consumer. Real wiring, if ever needed, belongs in app.configs.
    return ItemRead(
        pk=item.id,
        resourceType=type_cast(ResourceType, item.resource_type),  # validé par pydantic
        slug=item.slug,
        title=item.title,
        abstract=item.abstract,
        owner=owner_username,
        thumbnailUrl=f"/items/{item.id}/thumbnail" if item.thumbnail_key else None,
        date=iso_z(item.created_at),
        updatedAt=iso_z(item.updated_at),
        configId=None,
        isPublished=item.is_published,
        keywords=item.keywords or [],
        license=item.license,
        language=item.language,
        contentStatus=item.content_status,  # type: ignore[arg-type]
        categories=item.categories or [],
        bbox=(
            (item.bbox_min_x, item.bbox_min_y, item.bbox_max_x, item.bbox_max_y)
            # Les 4 colonnes sont écrites ensemble (app.configs.bbox) : toutes ou aucune.
            if item.bbox_min_x is not None
            and item.bbox_min_y is not None
            and item.bbox_max_x is not None
            and item.bbox_max_y is not None
            else None
        ),
        permissions=permissions,
    )


def slug_exists(
    session: Session, *, tenant_id: str, slug: str, exclude_item_id: str | None = None
) -> bool:
    stmt = select(Item.id).where(Item.tenant_id == tenant_id, Item.slug == slug)
    if exclude_item_id is not None:
        stmt = stmt.where(Item.id != exclude_item_id)
    return session.execute(stmt).first() is not None


def ensure_unique_slug(session: Session, *, tenant_id: str, base: str) -> str:
    if not slug_exists(session, tenant_id=tenant_id, slug=base):
        return base
    n = 2
    while slug_exists(session, tenant_id=tenant_id, slug=f"{base}-{n}"):
        n += 1
    return f"{base}-{n}"


def _resolve_site_slug(session: Session, *, tenant_id: str, title: str, slug: str | None) -> str:
    if slug is None:
        return ensure_unique_slug(session, tenant_id=tenant_id, base=slugify(title))
    if not is_valid_slug(slug):
        raise InvalidSlugError(f"slug invalide: {slug!r}")
    if slug_exists(session, tenant_id=tenant_id, slug=slug):
        raise SlugCollisionError(f"slug déjà utilisé: {slug!r}")
    return slug


def create_item(
    session: Session,
    *,
    tenant_id: str,
    owner_id: str,
    resource_type: str,
    title: str,
    slug: str | None = None,
) -> Item:
    # Point unique de création d'item (REST, MCP, import, pipelines, moissonnage,
    # tileset3d/terrain3d, wizards) : quota d'items (P26.03, RC-12).
    check_quota_or_raise(session, tenant_id=tenant_id, kind="items")
    resolved_slug = None
    if resource_type == "site":
        resolved_slug = _resolve_site_slug(session, tenant_id=tenant_id, title=title, slug=slug)
    item = Item(
        id=uuid.uuid4().hex,
        tenant_id=tenant_id,
        owner_id=owner_id,
        resource_type=resource_type,
        title=title,
        slug=resolved_slug,
    )
    session.add(item)
    session.flush()
    session.refresh(item)
    emit(  # F6 : même transaction que l'écriture (ADR 0027)
        session,
        tenant_id=tenant_id,
        event_type="item.created",
        payload={"itemId": item.id, "resourceType": resource_type},
        only_if=_readers_of(session, tenant_id, item.id),
    )
    _enqueue_embedding(session, item.id, tenant_id)
    _items_created_counter.add(1)
    return item


def get_item(
    session: Session, *, tenant_id: str, item_id: str, current_user_id: str | None = None
) -> ItemRead | None:
    row = session.execute(
        select(Item, User.username)
        .join(User, User.id == Item.owner_id)
        .where(Item.id == item_id, Item.tenant_id == tenant_id)
    ).first()
    if row is None:
        return None
    item, owner_username = row
    if current_user_id is None:
        # Appelants internes (MCP, validateurs, jobs) : ils ne lisent pas
        # `permissions`, on ne paie pas la requête de rôles pour eux.
        return _to_read(item, owner_username)
    permissions = _permissions_by_id(
        session, tenant_id=tenant_id, current_user_id=current_user_id, items=[item]
    )[item.id]
    return _to_read(item, owner_username, permissions)


def _readers_of(
    session: Session, tenant_id: str, item_id: str
) -> Callable[[OutboundWebhook], bool]:
    """P5 : webhooks dont le créateur peut lire l'item. Paresseux : aucune requête sans
    webhook abonné."""

    def check(hook: OutboundWebhook) -> bool:
        facts = get_access_facts(session, tenant_id=tenant_id, item_id=item_id)
        return creator_can_read(session, facts)(hook)

    return check


def get_access_facts(session: Session, *, tenant_id: str, item_id: str) -> ItemAccessFacts | None:
    row = session.execute(
        select(
            Item.id,
            Item.tenant_id,
            Item.owner_id,
            Item.is_public,
            Item.is_published,
            Item.resource_type,
        ).where(Item.id == item_id, Item.tenant_id == tenant_id)
    ).first()
    if row is None:
        return None
    return ItemAccessFacts(
        id=row.id,
        tenant_id=row.tenant_id,
        owner_id=row.owner_id,
        is_public=row.is_public,
        is_published=row.is_published,
        resource_type=row.resource_type,
    )


def get_access_facts_by_ids(
    session: Session, *, tenant_id: str, item_ids: list[str]
) -> dict[str, ItemAccessFacts]:
    """Batch de get_access_facts pour une liste d'item_id — remplace l'appel
    par ligne dans GET /harvest/layers|feature-layers (GAP-64, SP-49), même
    discipline que _permissions_by_id pour roles_for_items : une seule
    requête ici, puis decide() (pure, sans I/O) par ligne chez l'appelant."""
    if not item_ids:
        return {}
    rows = session.execute(
        select(
            Item.id,
            Item.tenant_id,
            Item.owner_id,
            Item.is_public,
            Item.is_published,
            Item.resource_type,
        ).where(Item.tenant_id == tenant_id, Item.id.in_(item_ids))
    ).all()
    return {
        row.id: ItemAccessFacts(
            id=row.id,
            tenant_id=row.tenant_id,
            owner_id=row.owner_id,
            is_public=row.is_public,
            is_published=row.is_published,
            resource_type=row.resource_type,
        )
        for row in rows
    }


_SORT_CLAUSES: dict[str, ColumnElement[Any]] = {
    "date_desc": Item.created_at.desc(),
    "date_asc": Item.created_at.asc(),
    "updated_desc": Item.updated_at.desc(),
    "title_asc": Item.title.asc(),
    "title_desc": Item.title.desc(),
}

_SORT_KEY_FNS = {
    "date_desc": (lambda row: row[0].created_at, True),
    "date_asc": (lambda row: row[0].created_at, False),
    "updated_desc": (lambda row: row[0].updated_at, True),
    "updated_asc": (lambda row: row[0].updated_at, False),
    "title_asc": (lambda row: row[0].title, False),
    "title_desc": (lambda row: row[0].title, True),
}


def _keyword_match(item: Item, keywords: list[str]) -> bool:
    item_keywords = item.keywords or []
    return all(k in item_keywords for k in keywords)


def _boost_authoritative(rows: list[tuple[Item, str]]) -> list[tuple[Item, str]]:
    """ARC-05 : les items « Référence » passent devant, ordre relatif conservé (tri stable)."""
    return sorted(rows, key=lambda row: row[0].content_status != "authoritative")


def _sort_rows(rows: list[tuple[Item, str]], sort: str) -> list[tuple[Item, str]]:
    key_fn, reverse = _SORT_KEY_FNS.get(sort, _SORT_KEY_FNS["date_desc"])
    return _boost_authoritative(sorted(rows, key=key_fn, reverse=reverse))


def _visible_items_base_query(
    *,
    tenant_id: str,
    current_user_id: str,
    scope: str,
    resource_type: str | tuple[str, ...] | None,
) -> Select[tuple[Item, str]]:
    """Requête de base (Item, owner_username) filtrée tenant+type+scope/can() —
    partagée par `list_items` et `get_facets` (spec §1.1 : mêmes filtres
    d'entrée sauf pagination). N'inclut PAS `q`/`owner`/`keywords`/tri :
    chaque appelant les applique ensuite selon ses propres besoins
    (pagination SQL vs agrégation Python)."""
    query = (
        select(Item, User.username)
        .join(User, User.id == Item.owner_id)
        .where(Item.tenant_id == tenant_id)
        .options(defer(Item.embedding))  # jamais lu par _to_read (P24.05)
    )
    if isinstance(resource_type, tuple):
        # Plusieurs kinds (Records, revue L6 M2) ; tuple vide = aucun item.
        query = query.where(Item.resource_type.in_(resource_type))
    elif resource_type:
        query = query.where(Item.resource_type == resource_type)

    shared_exists = (
        select(ItemShare.item_id)
        .join(GroupMember, GroupMember.group_id == ItemShare.group_id)
        .where(
            ItemShare.item_id == Item.id,
            ItemShare.tenant_id == tenant_id,
            share_active(ItemShare),
            GroupMember.user_id == current_user_id,
            GroupMember.tenant_id == tenant_id,
        )
        .exists()
    )
    if scope == "mine":
        query = query.where(Item.owner_id == current_user_id)
    elif scope == "public":
        query = query.where(Item.is_published.is_(True))
    elif scope == "shared":
        query = query.where(Item.owner_id != current_user_id, shared_exists)
    elif scope == "all":
        query = query.where(
            or_(
                Item.owner_id == current_user_id,
                Item.is_public.is_(True),
                Item.is_published.is_(True),
                shared_exists,
            )
        )
    else:
        raise ValueError(f"scope inconnu: {scope!r}")
    return query


def _apply_status(
    query: Select[tuple[Item, str]], *, scope: str, status: str | None
) -> Select[tuple[Item, str]]:
    """ARC-05 : filtre `status` ; le catalogue public (scope=public) exclut les
    items dépréciés sauf demande explicite `status=deprecated`."""
    if status:
        return query.where(Item.content_status == status)
    if scope == "public":
        return query.where(Item.content_status != "deprecated")
    return query


# REV-323 B : plafond au point unique (REST /items + outils MCP list_items/
# search_catalog) ; 200 = plus grand pageSize demandé par le shell.
MAX_PAGE_SIZE = 200


def _bbox_clause(bbox: tuple[float, float, float, float]) -> ColumnElement[bool]:
    """Intersection de rectangles sur les 4 colonnes persistées (spec §2.4, REV-364 a :
    ouest > est = rectangle à cheval sur l'antiméridien). Un item sans bbox est exclu."""
    minx, miny, maxx, maxy = bbox
    in_x = (
        or_(Item.bbox_max_x >= minx, Item.bbox_min_x <= maxx)
        if minx > maxx
        else and_(Item.bbox_max_x >= minx, Item.bbox_min_x <= maxx)
    )
    return and_(Item.bbox_min_x.isnot(None), in_x, Item.bbox_max_y >= miny, Item.bbox_min_y <= maxy)


def list_items(
    session: Session,
    *,
    tenant_id: str,
    current_user_id: str,
    q: str | None,
    resource_type: str | tuple[str, ...] | None,
    scope: str,
    page: int,
    page_size: int,
    sort: str | None = None,
    owner: str | None = None,
    keywords: list[str] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    status: str | None = None,
) -> ItemPage:
    page_size = min(page_size, MAX_PAGE_SIZE)
    query = _visible_items_base_query(
        tenant_id=tenant_id,
        current_user_id=current_user_id,
        scope=scope,
        resource_type=resource_type,
    )
    # `owner` s'ajoute APRÈS le filtre scope/can() ci-dessus, jamais à la
    # place : un nom d'utilisateur arbitraire ne doit jamais réintroduire un
    # item invisible dans la portée déjà appliquée (ex. scope="mine" avec
    # owner="bob" doit rester vide, pas retomber sur tous les items de bob).
    if owner:
        query = query.where(User.username == owner)
    query = _apply_status(query, scope=scope, status=status)

    if bbox is not None:
        query = query.where(_bbox_clause(bbox))

    # À ce stade, `query` ne contient que des lignes visibles par
    # current_user_id — c'est la base sur laquelle la recherche (hybride ou
    # ILIKE) s'exécute ensuite (spec §Recherche hybride + permissions : le
    # filtre can()/scope passe TOUJOURS avant le scoring).

    if q:
        provider = get_embedding_provider()
        candidate_ids = hybrid_search_ids(
            session,
            base_stmt=query,
            id_column=Item.id,
            text_columns=[Item.title, Item.abstract],
            embedding_column=Item.embedding,
            query_text=q,
            query_vector=provider.embed(q),
            limit=_RRF_CANDIDATE_LIMIT,
        )
        rows = session.execute(
            select(Item, User.username)
            .join(User, User.id == Item.owner_id)
            .where(Item.id.in_(candidate_ids))
        ).all()
        by_id = {item.id: (item, owner_username) for item, owner_username in rows}
        ordered_rows = [by_id[i] for i in candidate_ids if i in by_id]
        if keywords:
            ordered_rows = [r for r in ordered_rows if _keyword_match(r[0], keywords)]
        if sort and sort != "relevance":
            # "relevance" = pas de tri explicite : l'ordre RRF est conservé.
            # Un tri explicite (date/titre) avec q posé écrase l'ordre RRF
            # (spec §1.1) : le chemin hybride trie les lignes récupérées au
            # lieu de suivre l'ordre de candidate_ids (pertinence).
            ordered_rows = _sort_rows(ordered_rows, sort)
        else:
            ordered_rows = _boost_authoritative(ordered_rows)
        total = len(ordered_rows)
        page_rows = ordered_rows[(page - 1) * page_size : (page - 1) * page_size + page_size]
        page_items = [item for item, _owner_username in page_rows]
        perms = _permissions_by_id(
            session, tenant_id=tenant_id, current_user_id=current_user_id, items=page_items
        )
        items = [
            _to_read(item, owner_username, perms[item.id]) for item, owner_username in page_rows
        ]
        return ItemPage(items=items, total=total, page=page, pageSize=page_size)

    if keywords:
        # Item.keywords est une colonne JSON générique (pas JSONB) — filtre
        # en Python après avoir chargé toutes les lignes visibles, même
        # patron que list_published_items (petite échelle, recompute du
        # total après filtre acceptable — ne pas réinventer une deuxième
        # heuristique).
        rows = session.execute(query).all()
        filtered_rows = [
            (item, owner_username)
            for item, owner_username in rows
            if _keyword_match(item, keywords)
        ]
        filtered_rows = _sort_rows(filtered_rows, sort or "date_desc")
        total = len(filtered_rows)
        page_rows = filtered_rows[(page - 1) * page_size : (page - 1) * page_size + page_size]
        page_items = [item for item, _owner_username in page_rows]
        perms = _permissions_by_id(
            session, tenant_id=tenant_id, current_user_id=current_user_id, items=page_items
        )
        items = [
            _to_read(item, owner_username, perms[item.id]) for item, owner_username in page_rows
        ]
        return ItemPage(items=items, total=total, page=page, pageSize=page_size)

    order_clause = _SORT_CLAUSES.get(sort or "date_desc", _SORT_CLAUSES["date_desc"])
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(case((Item.content_status == "authoritative", 0), else_=1), order_clause)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    page_items = [item for item, _owner_username in rows]
    perms = _permissions_by_id(
        session, tenant_id=tenant_id, current_user_id=current_user_id, items=page_items
    )
    items = [_to_read(item, owner_username, perms[item.id]) for item, owner_username in rows]
    return ItemPage(items=items, total=total, page=page, pageSize=page_size)


_MAX_FACET_KEYWORDS = 50
_MAX_FACET_OWNERS = 50


def get_facets(
    session: Session,
    *,
    tenant_id: str,
    current_user_id: str,
    q: str | None,
    resource_type: str | tuple[str, ...] | None,
    scope: str,
    owner: str | None = None,
    status: str | None = None,
) -> ItemFacets:
    """Compteurs propriétaire/mot-clé sur l'ensemble visible filtré (mêmes
    filtres d'entrée que list_items sauf pagination/tri, spec §1.1).
    Agrégation en Python (même raison d'échelle que list_published_items —
    pas de GROUP BY SQL sur Item.keywords, colonne JSON générique).

    `q` est traduit en ILIKE ici (pas RRF) : les facettes ne portent que sur
    l'appartenance à l'ensemble filtré, pas sur un ordre de pertinence — la
    distinction RRF/ILIKE de list_items n'a pas de sens pour un comptage.
    """
    query = _visible_items_base_query(
        tenant_id=tenant_id,
        current_user_id=current_user_id,
        scope=scope,
        resource_type=resource_type,
    )
    if owner:
        query = query.where(User.username == owner)
    query = _apply_status(query, scope=scope, status=status)
    if q:
        like = f"%{q}%"
        query = query.where(or_(Item.title.ilike(like), Item.abstract.ilike(like)))

    # Colonnes owner/keywords/statut seules (P24.07) : ni embedding ni documents.
    rows = session.execute(
        query.with_only_columns(User.username, Item.keywords, Item.content_status)
    ).all()
    owner_counts = Counter(owner_username for owner_username, _kw, _st in rows)
    status_counts = Counter(st for _o, _kw, st in rows)
    keyword_counts: Counter[str] = Counter()
    for _owner_username, kws, _st in rows:
        keyword_counts.update(kws or [])

    owners = [
        OwnerFacet(username=username, count=count)
        for username, count in owner_counts.most_common(_MAX_FACET_OWNERS)
    ]
    keywords = [
        KeywordFacet(keyword=keyword, count=count)
        for keyword, count in keyword_counts.most_common(_MAX_FACET_KEYWORDS)
    ]
    statuses = [StatusFacet(status=st, count=n) for st, n in status_counts.most_common()]
    return ItemFacets(owners=owners, keywords=keywords, statuses=statuses)


# Kinds destinés au public : jamais alert/pipeline/report/etc. (config sensible).
PUBLIC_KINDS = ("site", "app", "dashboard", "map", "dataset")


def _to_public_read(item: Item, owner_username: str) -> ItemRead:
    # La vignette d'un item publié se lit par une route anonyme dédiée
    # (GET /public/items/{id}/thumbnail), pas par /items/{id}/thumbnail
    # (authentifiée) : chemin relatif à la racine du cœur, le client le préfixe.
    read = _to_read(item, owner_username)
    if read.thumbnailUrl:
        read = read.model_copy(update={"thumbnailUrl": f"/public/items/{item.id}/thumbnail"})
    return read


def get_published_thumbnail_key(
    session: Session, *, item_id: str, tenant_id: str = DEFAULT_TENANT_SLUG
) -> str | None:
    return session.scalar(
        select(Item.thumbnail_key).where(
            Item.id == item_id,
            Item.tenant_id == tenant_id,
            Item.is_published.is_(True),
            Item.resource_type.in_(PUBLIC_KINDS),
        )
    )


def list_published_items(
    session: Session,
    *,
    tenant_id: str = DEFAULT_TENANT_SLUG,
    resource_type: str | tuple[str, ...] | None = None,
    tag: str | None = None,
    page: int = 1,
    page_size: int = 12,
    q: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
) -> ItemPage:
    # Published-only, tenant-scoped, anonymous-safe: deliberately NOT a
    # variant of list_items() (which is gated by current_user_id/scope) —
    # this is the sole entry point for GET /public/items, so it must never
    # accidentally regain access to unpublished or cross-tenant rows.
    query = (
        select(Item, User.username)
        .join(User, User.id == Item.owner_id)
        .where(
            Item.tenant_id == tenant_id,
            Item.is_published.is_(True),
            Item.content_status != "deprecated",  # ARC-05
            Item.resource_type.in_(PUBLIC_KINDS),
        )
    )
    if isinstance(resource_type, tuple):
        query = query.where(Item.resource_type.in_(resource_type))
    elif resource_type:
        query = query.where(Item.resource_type == resource_type)
    if q:
        # Records (AUD-048) : plein texte simple, sans recherche vectorielle (route anonyme,
        # pas d'appel au fournisseur d'embeddings sur une entrée non authentifiée).
        like = f"%{q}%"
        query = query.where(or_(Item.title.ilike(like), Item.abstract.ilike(like)))
    if bbox is not None:
        query = query.where(_bbox_clause(bbox))

    # id en départage : OFFSET SQL instable sinon sur created_at égaux (P24.05).
    order = (Item.created_at.desc(), Item.id)
    if tag:
        # REV-279e : filtre en SQL (jsonb @>), pagination et total en SQL.
        query = query.where(cast(Item.keywords, JSONB).contains([tag]))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page_rows = session.execute(
        query.order_by(*order)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .options(defer(Item.embedding))
    ).all()
    items = [_to_public_read(item, owner_username) for item, owner_username in page_rows]
    return ItemPage(items=items, total=total, page=page, pageSize=page_size)


def set_thumbnail_key(
    session: Session, *, tenant_id: str, item_id: str, thumbnail_key: str
) -> None:
    item = session.execute(
        select(Item).where(Item.id == item_id, Item.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if item is None:
        return
    item.thumbnail_key = thumbnail_key
    session.flush()


def get_thumbnail_key(session: Session, *, tenant_id: str, item_id: str) -> str | None:
    return session.scalar(
        select(Item.thumbnail_key).where(Item.id == item_id, Item.tenant_id == tenant_id)
    )


class StaleItemVersion(Exception):
    """L'écrivain a lu un `updatedAt` qui n'est plus le courant (REV-317)."""

    def __init__(self, current: str) -> None:
        super().__init__(f"stale version: current is {current}")
        self.current = current


def update_item(
    session: Session,
    *,
    tenant_id: str,
    item_id: str,
    title: str | None,
    abstract: str | None,
    keywords: list[str] | None,
    is_published: bool | None,
    slug: str | None = None,
    license: str | None = None,
    language: str | None = None,
    current_user_id: str | None = None,
    expected_updated_at: str | None = None,
    content_status: str | None = None,
    categories: list[str] | None = None,
) -> ItemRead | None:
    # FOR UPDATE (REV-364 c) : la comparaison If-Match et l'écriture doivent voir la
    # même ligne ; sans verrou, deux PATCH concurrents passent tous deux la garde.
    item = session.execute(
        select(Item).where(Item.id == item_id, Item.tenant_id == tenant_id).with_for_update()
    ).scalar_one_or_none()
    if item is None:
        return None
    # Pas de colonne `version` sur items : `updatedAt` (déjà exposé) sert d'ETag.
    if expected_updated_at is not None and expected_updated_at != iso_z(item.updated_at):
        raise StaleItemVersion(iso_z(item.updated_at))
    if title is not None:
        item.title = title
    if abstract is not None:
        item.abstract = abstract
    if keywords is not None:
        item.keywords = keywords
    was_published = item.is_published
    if is_published is not None:
        item.is_published = is_published
    if is_published is True:
        _items_published_counter.add(1)
    if slug is not None:
        if not is_valid_slug(slug):
            raise InvalidSlugError(f"slug invalide: {slug!r}")
        if slug_exists(session, tenant_id=tenant_id, slug=slug, exclude_item_id=item_id):
            raise SlugCollisionError(f"slug déjà utilisé: {slug!r}")
        item.slug = slug
    if license is not None:
        item.license = license
    if language is not None:
        item.language = language
    if content_status is not None:
        item.content_status = content_status
    if categories is not None:
        item.categories = categories
    session.flush()
    session.refresh(item)
    readers = _readers_of(session, tenant_id, item.id)
    emit(
        session,
        tenant_id=tenant_id,
        event_type="item.updated",
        payload={"itemId": item.id, "resourceType": item.resource_type},
        only_if=readers,
    )
    if is_published is True and not was_published:
        emit(
            session,
            tenant_id=tenant_id,
            event_type="item.published",
            payload={"itemId": item.id, "resourceType": item.resource_type},
            only_if=readers,
        )
    owner_username = session.scalar(select(User.username).where(User.id == item.owner_id)) or ""
    _enqueue_embedding(session, item.id, tenant_id)
    if current_user_id is None:
        return _to_read(item, owner_username)
    permissions = _permissions_by_id(
        session, tenant_id=tenant_id, current_user_id=current_user_id, items=[item]
    )[item.id]
    return _to_read(item, owner_username, permissions)


def get_published_item(
    session: Session, *, item_id: str, tenant_id: str = DEFAULT_TENANT_SLUG
) -> ItemRead | None:
    # tenant_id filtré explicitement (comme get_published_site_by_slug) : sans
    # ce filtre, un item publié d'un AUTRE tenant serait servi tel quel par
    # cette route publique anonyme — cf. SP-42/F-coeur-contenu-01.
    row = session.execute(
        select(Item, User.username)
        .join(User, User.id == Item.owner_id)
        .where(
            Item.id == item_id,
            Item.tenant_id == tenant_id,
            Item.is_published.is_(True),
            Item.resource_type.in_(PUBLIC_KINDS),
        )
    ).first()
    if row is None:
        return None
    item, owner_username = row
    return _to_public_read(item, owner_username)


def get_published_site_by_slug(
    session: Session, *, slug: str, tenant_id: str = "default"
) -> ItemRead | None:
    # tenant_id filtré explicitement (même garde que get_published_item) : le
    # slug n'est unique que PAR tenant (cf. slug_exists), donc sans ce filtre
    # deux tenants pourraient se voler mutuellement leurs slugs via cette
    # route publique.
    row = session.execute(
        select(Item, User.username)
        .join(User, User.id == Item.owner_id)
        .where(
            Item.resource_type == "site",
            Item.slug == slug,
            Item.tenant_id == tenant_id,
            Item.is_published.is_(True),
        )
    ).first()
    if row is None:
        return None
    item, owner_username = row
    return _to_public_read(item, owner_username)


def set_is_public(session: Session, *, tenant_id: str, item_id: str, is_public: bool) -> None:
    item = session.execute(
        select(Item).where(Item.id == item_id, Item.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if item is None:
        return
    item.is_public = is_public
    session.flush()
