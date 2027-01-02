# SPDX-License-Identifier: Apache-2.0
"""OGC API Records Part 1 (AUD-048, D11) sur le catalogue d'items + fiche ISO 19139 par
collection. Aucun accès SQL propre : liste/détail passent par les mêmes fonctions que
/items (authentifié, can()) et /public/items (anonyme : publié seulement)."""

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional
from app.bbox import parse_bbox_floats
from app.clock import iso_z
from app.collections.access import get_readable_collection
from app.collections.deps import get_introspector
from app.collections.introspection import TableNotFound, UnsupportedTable
from app.db import get_session
from app.dcat.routes import (
    _resolve_bbox_degrading,
    _resolve_tenant,
    _visible_collections,
    get_bbox_provider,
)
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.deps import get_rls_scope
from app.items import repository as items_repo
from app.items.service import get_item_service
from app.records import iso19139, serializers
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.tenants.repository import DEFAULT_TENANT_SLUG

# Un seul routeur nommé `router`, sans préfixe : l'index AST du bilan de fonctionnalités
# (scripts/feature_health/rest_surface.py) ne voit que les décorateurs `@router.*`.
router = APIRouter(tags=["records"])
GEOJSON = "application/geo+json"


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/") + "/v1"


def _check_catalog(catalog_id: str) -> None:
    if catalog_id not in (serializers.CATALOG_ID, serializers.DATASETS_ID):
        raise ApiError(404, ErrorCode.UNKNOWN_CATALOG, "unknown catalog")


def _catalog_doc(catalog_id: str, base: str) -> dict:
    if catalog_id == serializers.DATASETS_ID:
        return serializers.datasets_catalog(base=base)
    return serializers.catalog(base=base)


def _dataset_record(request: Request, col, bbox) -> dict:
    return serializers.dataset_record(
        base=_base(request),
        col=col,
        bbox=bbox,
        created=iso_z(col.created_at),
        updated=iso_z(col.updated_at),
    )


def _matches_q(col, q: str) -> bool:
    text = " ".join([col.title, col.description or "", *(col.keywords or [])]).casefold()
    return all(term in text for term in q.casefold().split())


def _intersects(a: list[float], box: tuple[float, float, float, float]) -> bool:
    minx, miny, maxx, maxy = box
    if a[1] > maxy or a[3] < miny:
        return False
    ranges = [(minx, maxx)] if minx <= maxx else [(minx, 180.0), (-180.0, maxx)]  # antiméridien
    return any(lo <= a[2] and a[0] <= hi for lo, hi in ranges)


def _dataset_page(request, session, user, *, q, box, type_, limit, page, extent):
    """Collections de données : même porte et même emprise que DCAT."""
    cols = _visible_collections(session, user, _resolve_tenant(session, user))
    cols = [c for c in cols if (not q or _matches_q(c, q)) and type_ in (None, "dataset")]
    if box:
        # ponytail: emprise de toutes les collections visibles puis filtre en Python ;
        # index spatial sur les collections si le catalogue grossit.
        pairs = [(c, e) for c in cols if (e := extent(c)) and _intersects(e, box)]
        chunk = pairs[(page - 1) * limit : page * limit]
        return len(pairs), [_dataset_record(request, c, e) for c, e in chunk]
    chunk_cols = cols[(page - 1) * limit : page * limit]
    return len(cols), [_dataset_record(request, c, extent(c)) for c in chunk_cols]


def _item_page(request, session, user, *, q, box, type_, limit, page):
    if user is None:
        result = items_repo.list_published_items(
            session,
            tenant_id=DEFAULT_TENANT_SLUG,
            resource_type=type_,
            q=q,
            bbox=box,
            page=page,
            page_size=limit,
        )
    else:
        # Revue L6 M2 : même périmètre de kinds que l'anonyme (pas de pipeline/alerte/rapport).
        kinds = items_repo.PUBLIC_KINDS
        result = items_repo.list_items(
            session,
            tenant_id=user.tenant_id,
            current_user_id=user.id,
            q=q,
            resource_type=((type_,) if type_ in kinds else ()) if type_ else kinds,
            scope="all",
            page=page,
            page_size=limit,
            bbox=box,
        )
    b = _base(request)
    return result.total, [serializers.record(base=b, item=i) for i in result.items]


@router.get("/records")
def landing(request: Request):
    b = _base(request)
    return {
        "title": "GeoStudio OGC API Records",
        "links": [
            {"rel": "self", "type": "application/json", "href": f"{b}/records"},
            {"rel": "conformance", "type": "application/json", "href": f"{b}/records/conformance"},
            {"rel": "data", "type": "application/json", "href": f"{b}/records/collections"},
        ],
    }


@router.get("/records/conformance")
def conformance():
    return {"conformsTo": serializers.CONFORMANCE}


@router.get("/records/collections")
def collections(request: Request):
    b = _base(request)
    return {
        "collections": [serializers.catalog(base=b), serializers.datasets_catalog(base=b)],
        "links": [{"rel": "self", "type": "application/json", "href": f"{b}/records/collections"}],
    }


@router.get("/records/collections/{catalog_id}")
def get_catalog(catalog_id: str, request: Request):
    _check_catalog(catalog_id)
    return JSONResponse(
        _catalog_doc(catalog_id, _base(request)), media_type="application/ogc-catalog+json"
    )


@router.get("/records/collections/{catalog_id}/items")
def list_records(
    catalog_id: str,
    request: Request,
    q: str | None = None,
    bbox: str | None = None,
    type: str | None = None,
    limit: int = Query(10, ge=1, le=100),
    page: int = Query(1, ge=1),
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    bbox_provider=Depends(get_bbox_provider),
    rls=Depends(get_rls_scope),
):
    _check_catalog(catalog_id)
    try:
        box = parse_bbox_floats(bbox)  # None si absent
    except ValueError as exc:
        raise ApiError(400, ErrorCode.INVALID_BBOX, f"invalid bbox: {exc}") from exc
    if catalog_id == serializers.DATASETS_ID:
        total, features = _dataset_page(
            request,
            session,
            user,
            q=q,
            box=box,
            type_=type,
            limit=limit,
            page=page,
            extent=lambda col: _resolve_bbox_degrading(
                session, col, introspect=introspect, bbox_provider=bbox_provider, rls=rls
            ),
        )
    else:
        total, features = _item_page(
            request, session, user, q=q, box=box, type_=type, limit=limit, page=page
        )
    links = [{"rel": "self", "type": GEOJSON, "href": str(request.url)}]
    if page * limit < total:
        links.append(
            {
                "rel": "next",
                "type": GEOJSON,
                "href": str(request.url.include_query_params(page=page + 1, limit=limit)),
            }
        )
    body = {
        "type": "FeatureCollection",
        "features": features,
        "numberMatched": total,
        "numberReturned": len(features),
        "links": links,
    }
    return JSONResponse(body, media_type=GEOJSON)


@router.get("/records/collections/{catalog_id}/items/{record_id}")
def get_record(
    catalog_id: str,
    record_id: str,
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    bbox_provider=Depends(get_bbox_provider),
    rls=Depends(get_rls_scope),
):
    _check_catalog(catalog_id)
    if catalog_id == serializers.DATASETS_ID:
        col = get_readable_collection(
            session,
            user,
            record_id,
            can_manage_collections=bool(
                user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
            ),
        )  # 404 non-fuyant, même porte que DCAT
        bbox = _resolve_bbox_degrading(
            session, col, introspect=introspect, bbox_provider=bbox_provider, rls=rls
        )
        return JSONResponse(_dataset_record(request, col, bbox), media_type=GEOJSON)
    item = _readable_item(session, user, record_id)
    return JSONResponse(serializers.record(base=_base(request), item=item), media_type=GEOJSON)


def _readable_item(session: Session, user, item_id: str):
    """Même porte que le record : anonyme = publié non déprécié, authentifié = can()."""
    if user is None:
        item = items_repo.get_published_item(
            session, item_id=item_id, tenant_id=DEFAULT_TENANT_SLUG
        )
        if item is None or item.contentStatus == "deprecated":
            raise ApiError(404, ErrorCode.RECORD_NOT_FOUND, "record not found")
    else:
        item = get_item_service(session, item_id=item_id, user=user)
        if item.resourceType not in items_repo.PUBLIC_KINDS:
            raise ApiError(404, ErrorCode.RECORD_NOT_FOUND, "record not found")
    return item


@router.get("/items/{item_id}/metadata")
def get_item_iso_metadata(
    item_id: str,
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    """I07 : fiche ISO 19115/19139 des métadonnées d'un item (validée XSD en CI)."""
    item = _readable_item(session, user, item_id)
    base = _base(request)
    xml = iso19139.item_metadata(
        item=item,
        base=base,
        record_url=f"{base}/records/collections/{serializers.CATALOG_ID}/items/{item.pk}",
        publisher=_resolve_tenant(session, user).name,
    )
    return Response(xml, media_type="application/xml; charset=utf-8")


@router.get("/collections/{collection_id}/metadata")
def get_iso_metadata(
    collection_id: str,
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    bbox_provider=Depends(get_bbox_provider),
    rls=Depends(get_rls_scope),
) -> Response:
    col = get_readable_collection(
        session,
        user,
        collection_id,
        can_manage_collections=bool(
            user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        ),
    )  # 404 non-fuyant, même porte que DCAT
    # Revue L6 M1 : avant l'introspection — une DBAPIError y avorte la transaction
    # Postgres et toute requête suivante échouerait (même ordre que DCAT get_dataset).
    publisher = _resolve_tenant(session, user).name
    try:
        srid = introspect(session, col.table_name).srid
    except (TableNotFound, UnsupportedTable, DBAPIError):
        srid = None
    bbox = _resolve_bbox_degrading(
        session, col, introspect=introspect, bbox_provider=bbox_provider, rls=rls
    )
    xml = iso19139.collection_metadata(
        col=col,
        bbox=bbox,
        srid=srid,
        items_url=f"{_base(request)}/collections/{col.id}/items",
        publisher=publisher,
    )
    return Response(xml, media_type="application/xml; charset=utf-8")
