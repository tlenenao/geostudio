# SPDX-License-Identifier: Apache-2.0
"""Routeur STAC (lecture seule) monté sous /stac. Réutilise le chemin de
requête OGC Features (select_features/get_feature, rls_scope) et les portes de
permission existantes (list_visible_collections, get_readable_collection,
404 non-fuyant). Aucune écriture, aucune surface shell/MCP."""

import base64
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from pydantic import ConfigDict
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional, read_post
from app.bbox import parse_bbox_floats
from app.collections.access import get_readable_collection
from app.collections.deps import get_introspector
from app.collections.introspection import TableNotFound, UnsupportedTable, hide_sensitive_columns
from app.collections.repository import list_visible_collections
from app.collections.sensitive import unmask_for_owner
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.deps import get_features_repo, get_masked_for_user, get_rls_scope
from app.features.params import _parse_geom_intersects
from app.features.routes import GeoJSONResponse
from app.input_model import InputModel
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.stac import serializers
from app.stac.extent import rls_scoped_bbox_4326
from app.stac.serializers import RASTER_COLLECTION_ID

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stac", tags=["stac"])


class RasterCatalog(Protocol):
    """Fourni par app.raster.stac (couche supérieure) via override de dépendance (app.main)."""

    def collection(self, *, base: str) -> dict: ...

    def items(
        self,
        session,
        user,
        guest,
        limits,
        *,
        base: str,
        bbox,
        ids,
        limit: int,
        offset: int,
        window=None,
    ) -> tuple[list[dict], int]: ...

    def item(self, session, user, guest, limits, *, base: str, item_id: str) -> dict | None: ...


def get_raster_catalog() -> RasterCatalog | None:  # overridé par app.main si CORE_RASTER_ENABLED
    return None


MAX_LIMIT = 1000
DEFAULT_LIMIT = 100


def get_bbox_provider():  # overridable en test
    return rls_scoped_bbox_4326


def _base(request: Request) -> str:
    # request.base_url ne porte jamais /v1 (juste scheme://host/) — ce
    # routeur est nesté sous /v1 (SP-57b), l'ajouter explicitement.
    return str(request.base_url).rstrip("/") + "/v1"


def _rfc3339(dt) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _visible_collections(session: Session, user):
    if user is not None:
        tenant_id = user.tenant_id
    else:
        from app.tenants.repository import get_or_create_default_tenant

        tenant_id = get_or_create_default_tenant(session).id
    cols = list_visible_collections(
        session,
        tenant_id=tenant_id,
        user_id=user.id if user else None,
        can_see_all=bool(
            user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        ),
    )
    return sorted(cols, key=lambda c: c.id)


def _collection_doc(request: Request, col, bbox) -> dict:
    return serializers.collection(
        base=_base(request),
        collection_id=col.id,
        title=col.title,
        description=col.description or "",
        bbox=bbox,
        temporal_start=(
            f"{col.temporal_start.isoformat()}T00:00:00Z"
            if col.temporal_start
            else _rfc3339(col.created_at)
        ),
        temporal_end=(f"{col.temporal_end.isoformat()}T23:59:59Z" if col.temporal_end else None),
        license=col.license,
        license_uri=col.license_uri,
        providers=[{"name": col.producer, "roles": ["producer"]}] if col.producer else None,
    )


def _item_datetimes(col) -> tuple[str, str | None]:
    """(datetime, end_datetime) d'un item : emprise temporelle déclarée de la
    collection si renseignée, sinon sa date de mise à jour (j07-011)."""
    if col.temporal_start:
        end = f"{col.temporal_end.isoformat()}T23:59:59Z" if col.temporal_end else None
        return f"{col.temporal_start.isoformat()}T00:00:00Z", end
    return _rfc3339(col.updated_at), None


@router.get("")
def landing(
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    raster=Depends(get_raster_catalog),
):
    cols = _visible_collections(session, user)
    root = str(request.base_url).rstrip("/")
    ids = [c.id for c in cols] + ([RASTER_COLLECTION_ID] if raster else [])
    return serializers.catalog(base=_base(request), root=root, collection_ids=ids)


@router.get("/conformance")
def conformance():
    return serializers.conformance()


@router.get("/collections")
def list_collections(
    request: Request,
    limit: str | None = None,
    offset: int | str = 0,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    bbox_provider=Depends(get_bbox_provider),
    rls=Depends(get_rls_scope),
    raster=Depends(get_raster_catalog),
):
    lim = _parse_limit(limit)
    off = _parse_offset(offset)
    entries = [c for c in _visible_collections(session, user)]
    if raster:
        entries.append(None)  # None = la collection raster, toujours la dernière
    total = len(entries)
    cols_page = entries[off : off + lim]
    docs = []
    for col in cols_page:
        if col is None:
            docs.append(raster.collection(base=_base(request)))
            continue
        try:
            info = introspect(session, col.table_name)
            with rls(session, col.tenant_id):
                bbox = bbox_provider(session, info)
        except (TableNotFound, UnsupportedTable, DBAPIError) as exc:
            logger.warning("stac catalog: extent lookup failed for collection %s: %s", col.id, exc)
            bbox = None
        docs.append(_collection_doc(request, col, bbox))
    links = [
        {
            "rel": "self",
            "type": "application/json",
            "href": f"{_base(request)}/stac/collections",
        },
        {"rel": "root", "type": "application/json", "href": f"{_base(request)}/stac"},
    ]
    if off + len(cols_page) < total:
        links.append(
            {
                "rel": "next",
                "type": "application/json",
                "href": str(request.url.include_query_params(limit=lim, offset=off + lim)),
            }
        )
    return {
        "collections": docs,
        "links": links,
    }


@router.get("/collections/{collection_id}")
def get_collection(
    collection_id: str,
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    bbox_provider=Depends(get_bbox_provider),
    rls=Depends(get_rls_scope),
    raster=Depends(get_raster_catalog),
):
    if raster is not None and collection_id == RASTER_COLLECTION_ID:
        return raster.collection(base=_base(request))
    col = get_readable_collection(
        session,
        user,
        collection_id,
        can_manage_collections=bool(
            user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        ),
    )  # 404 non-fuyant
    try:
        info = introspect(session, col.table_name)
        with rls(session, col.tenant_id):
            bbox = bbox_provider(session, info)
    except (TableNotFound, UnsupportedTable, DBAPIError) as exc:
        logger.warning("stac collection %s: extent lookup failed: %s", col.id, exc)
        bbox = None  # j07-009 : dégradation gracieuse, comme /stac/collections
    return _collection_doc(request, col, bbox)


def _bbox_2d(parts: list[str]) -> str:
    """bbox 3D (6 valeurs) ramenée à son emprise 2D : minx,miny,maxx,maxy."""
    return ",".join(parts if len(parts) != 6 else [parts[0], parts[1], parts[3], parts[4]])


def _parse_bbox(raw: str | None):
    if raw is None:
        return None
    try:
        return parse_bbox_floats(_bbox_2d(raw.split(",")))
    except ValueError:
        raise ApiError(
            400, ErrorCode.BBOX_MUST_BE_MINX_MINY_MAXX_MAXY, "bbox must be minx,miny,maxx,maxy"
        ) from None


def _parse_offset(raw: int | str) -> int:
    """STAC API : offset invalide (non entier, négatif) = 400, comme `limit`.

    Déclaré `int | str` pour que le contrat OpenAPI reste un sur-ensemble de `integer`
    (un client qui envoie un entier ne voit aucun changement) tout en laissant la valeur
    mal formée atteindre ce contrôle plutôt que la validation 422 de FastAPI.
    """
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if value < 0:
        raise ApiError(400, ErrorCode.BAD_REQUEST, "offset must be a non-negative integer")
    return value


def _parse_limit(raw: str | int | None) -> int:
    """STAC API : limit invalide = 400 (jamais le 422 de Pydantic) ; au-delà du plafond, borné."""
    if raw is None:
        return DEFAULT_LIMIT
    try:
        value = raw if isinstance(raw, int) else int(str(raw), 10)
    except ValueError:
        value = 0
    if value < 1:
        raise ApiError(400, ErrorCode.BAD_REQUEST, "limit must be a positive integer")
    return min(value, MAX_LIMIT)


@router.get("/collections/{collection_id}/items", response_class=GeoJSONResponse)
def list_items(
    collection_id: str,
    request: Request,
    limit: str | None = None,
    offset: int | str = 0,
    bbox: str | None = None,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked=Depends(get_masked_for_user),
    raster=Depends(get_raster_catalog),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
):
    off = _parse_offset(offset)
    if raster is not None and collection_id == RASTER_COLLECTION_ID:
        lim = _parse_limit(limit)
        r_items, matched = raster.items(
            session,
            user,
            guest,
            limits,
            base=_base(request),
            bbox=_parse_bbox(bbox),
            ids=None,
            limit=lim,
            offset=off,
        )
        r_links = [
            {"rel": "self", "type": "application/geo+json", "href": str(request.url)},
            {"rel": "root", "type": "application/json", "href": f"{_base(request)}/stac"},
        ]
        if off + len(r_items) < matched:
            r_links.append(
                {
                    "rel": "next",
                    "type": "application/geo+json",
                    "href": str(request.url.include_query_params(limit=lim, offset=off + lim)),
                }
            )
        return serializers.item_collection(items=r_items, links=r_links, number_matched=matched)
    col = get_readable_collection(
        session,
        user,
        collection_id,
        can_manage_collections=bool(
            user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        ),
    )
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    lim = _parse_limit(limit)
    parsed_bbox = _parse_bbox(bbox)
    with rls(session, col.tenant_id, masked=masked):
        page = repo.select_features(
            session, info, limit=lim, offset=off, bbox=parsed_bbox, filters=None
        )
    dtv, dte = _item_datetimes(col)
    base = _base(request)
    items = [
        serializers.item(
            base=base, collection_id=col.id, feature=f, datetime_value=dtv, end_datetime=dte
        )
        for f in page.features
    ]
    links = [
        {"rel": "self", "type": "application/geo+json", "href": str(request.url)},
        {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
    ]
    if off + page.number_returned < page.number_matched:
        links.append(
            {
                "rel": "next",
                "type": "application/geo+json",
                "href": str(request.url.include_query_params(limit=lim, offset=off + lim)),
            }
        )
    return serializers.item_collection(items=items, links=links, number_matched=page.number_matched)


@router.get("/collections/{collection_id}/items/{feature_id}", response_class=GeoJSONResponse)
def get_item(
    collection_id: str,
    feature_id: str,
    request: Request,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked=Depends(get_masked_for_user),
    raster=Depends(get_raster_catalog),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
):
    if raster is not None and collection_id == RASTER_COLLECTION_ID:
        doc = raster.item(session, user, guest, limits, base=_base(request), item_id=feature_id)
        if doc is None:
            raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
        return doc
    col = get_readable_collection(
        session,
        user,
        collection_id,
        can_manage_collections=bool(
            user and has_privilege(session, user, Privilege.ADMIN_COLLECTIONS_MANAGE.value)
        ),
    )
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    if masked:
        info = hide_sensitive_columns(info, col.sensitive_fields)
    with rls(session, col.tenant_id, masked=masked):
        feature = repo.get_feature(session, info, fid=feature_id)
    if feature is None:
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    return serializers.item(
        base=_base(request),
        collection_id=col.id,
        feature=feature,
        datetime_value=_item_datetimes(col)[0],
        end_datetime=_item_datetimes(col)[1],
    )


class SearchBody(InputModel):
    model_config = ConfigDict(extra="forbid")  # AUD-140 : champ inconnu = 422, pas ignoré

    bbox: list[Any] | None = None  # validé par _parse_bbox (400, pas le 422 Pydantic)
    intersects: dict | None = None
    datetime: str | None = None
    collections: list[str] | None = None
    ids: list[str] | None = None
    limit: Any = None  # validé par _parse_limit (400)
    token: str | None = None


_SEARCH_PARAMS = {"bbox", "intersects", "datetime", "collections", "ids", "limit", "token"}


def _check_search(bbox, intersects, ids) -> None:
    if bbox is not None and intersects is not None:
        raise ApiError(
            400,
            ErrorCode.BBOX_AND_INTERSECTS_ARE_MUTUALLY_EXCLUSIVE,
            "bbox and intersects are mutually exclusive",
        )
    if ids is not None and len(ids) > MAX_LIMIT:
        raise ApiError(400, ErrorCode.AT_MOST_IDS, f"at most {MAX_LIMIT} ids")


def _encode_token(collection_id: str, offset: int) -> str:
    raw = json.dumps({"c": collection_id, "o": offset}).encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_token(token: str | None):
    if not token:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(token.encode()))
        return str(d["c"]), int(d["o"])
    except Exception:
        raise ApiError(
            400, ErrorCode.INVALID_PAGINATION_TOKEN, "invalid pagination token"
        ) from None


# RFC 3339 §5.6 (date-time) : fuseau obligatoire, `T`/`Z` insensibles à la casse.
_RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def _bad_datetime() -> ApiError:
    return ApiError(
        400,
        ErrorCode.DATETIME_MUST_BE_AN_RFC_3339_INSTANT_OR_INTERVAL,
        "datetime must be an RFC 3339 instant or interval",
    )


def _parse_dt(value: str):
    if not _RFC3339.match(value):
        raise _bad_datetime()
    try:
        return datetime.fromisoformat(value.upper().replace("Z", "+00:00"))
    except ValueError:
        raise _bad_datetime() from None


def _parse_datetime_param(datetime_param: str | None):
    """-> (start, end) ; None = borne ouverte. 400 si invalide, si les deux bornes sont
    ouvertes, ou si début > fin."""
    if not datetime_param:
        return None
    if "/" not in datetime_param:
        instant = _parse_dt(datetime_param)
        return instant, instant
    start_s, end_s = datetime_param.split("/", 1)
    start = None if start_s in ("", "..") else _parse_dt(start_s)
    end = None if end_s in ("", "..") else _parse_dt(end_s)
    if (start is None and end is None) or (start and end and start > end):
        raise _bad_datetime()
    return start, end


def _collection_in_datetime(col, window) -> bool:
    """Recouvrement entre la fenêtre demandée et l'emprise temporelle de la
    collection (temporal_start/end si déclarée, sinon l'instant updated_at)."""
    if window is None:
        return True
    if col.temporal_start:
        cs = datetime.combine(col.temporal_start, datetime.min.time(), UTC)
        ce = (
            datetime.combine(col.temporal_end, datetime.max.time(), UTC)
            if col.temporal_end
            else None
        )
    else:
        cs = ce = col.updated_at if col.updated_at.tzinfo else col.updated_at.replace(tzinfo=UTC)
    qs, qe = window
    return (qe is None or cs <= qe) and (qs is None or ce is None or ce >= qs)


def _run_search(
    request,
    session,
    user,
    *,
    bbox,
    intersects=None,
    datetime_param,
    collections,
    ids,
    limit,
    token,
    introspect,
    repo,
    rls,
    masked,
    raster=None,
    guest=None,
    limits=None,
):
    cols = _visible_collections(session, user)
    if collections:
        wanted = set(collections)
        cols = [c for c in cols if c.id in wanted]
    window = _parse_datetime_param(datetime_param)
    cols = [c for c in cols if _collection_in_datetime(c, window)]

    decoded = _decode_token(token)
    start_c, start_o = decoded if decoded else (None, 0)
    started = start_c is None
    base = _base(request)
    results, next_token = [], None

    sources = list(cols)
    # intersects : rasters exclus (ADR 0032) ; la collection raster est la dernière source.
    if (
        raster is not None
        and intersects is None
        and (not collections or RASTER_COLLECTION_ID in collections)
    ):
        sources.append(None)
    for col in sources:
        cid = RASTER_COLLECTION_ID if col is None else col.id
        if not started:
            if cid != start_c:
                continue
            started = True
            offset = start_o
        else:
            offset = 0
        if col is None:
            page_items, matched = raster.items(
                session,
                user,
                guest,
                limits,
                base=base,
                bbox=bbox,
                ids=ids,
                limit=limit - len(results),
                offset=offset,
                window=window,
            )
            results.extend(page_items)
            consumed = offset + len(page_items)
            if len(results) >= limit and consumed < matched:
                next_token = _encode_token(cid, consumed)
                break
            continue
        try:
            info = introspect(session, col.table_name)
        except (TableNotFound, UnsupportedTable) as exc:
            # j07-008 : une collection cassée ne fait pas échouer toute la recherche.
            logger.warning("stac search: collection %s ignorée: %s", col.id, exc)
            continue
        if info.geometry_column is None and (bbox is not None or intersects is not None):
            # Revue L6 I1 : une collection sans géométrie ne peut pas répondre à une
            # recherche spatiale ; select_features lèverait FilterError (500 sinon).
            continue
        col_masked = unmask_for_owner(masked, user, col)
        if col_masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        remaining = limit - len(results)
        extra: dict = {}
        if ids:
            extra["ids"] = ids
        if intersects is not None:
            extra["geom_intersects"] = intersects
        with rls(session, col.tenant_id, masked=col_masked):
            page = repo.select_features(
                session, info, limit=remaining, offset=offset, bbox=bbox, filters=None, **extra
            )
        dtv, dte = _item_datetimes(col)
        for f in page.features:
            results.append(
                serializers.item(
                    base=base, collection_id=col.id, feature=f, datetime_value=dtv, end_datetime=dte
                )
            )
        consumed = offset + page.number_returned
        if len(results) >= limit and consumed < page.number_matched:
            next_token = _encode_token(col.id, consumed)
            break

    links = [
        {"rel": "self", "type": "application/geo+json", "href": str(request.url)},
        {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
    ]
    if next_token:
        params = {"token": next_token, "limit": limit}
        if collections:
            params["collections"] = ",".join(collections)
        if bbox:
            params["bbox"] = ",".join(str(x) for x in bbox)
        if datetime_param:
            params["datetime"] = datetime_param
        if ids:
            params["ids"] = ",".join(ids)
        if intersects is not None:
            params["intersects"] = json.dumps(intersects)
        href = f"{base}/stac/search?{urlencode(params)}"
        links.append({"rel": "next", "type": "application/geo+json", "href": href})
    return serializers.item_collection(items=results, links=links)


@router.get("/search", response_class=GeoJSONResponse)
def search_get(
    request: Request,
    bbox: str | None = None,
    datetime: str | None = None,
    collections: str | None = None,
    ids: str | None = None,
    intersects: str | None = None,
    limit: str | None = None,
    token: str | None = None,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked=Depends(get_masked_for_user),
    raster=Depends(get_raster_catalog),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
):
    unknown = set(request.query_params) - _SEARCH_PARAMS
    if unknown:
        raise ApiError(
            400,
            ErrorCode.UNSUPPORTED_PARAMETER_S,
            f"unsupported parameter(s): {', '.join(sorted(unknown))}",
        )
    parsed_intersects = _parse_geom_intersects(intersects)
    id_list = ids.split(",") if ids else None
    _check_search(bbox, parsed_intersects, id_list)
    return _run_search(
        request,
        session,
        user,
        bbox=_parse_bbox(bbox),
        intersects=parsed_intersects,
        datetime_param=datetime,
        collections=collections.split(",") if collections else None,
        ids=id_list,
        limit=_parse_limit(limit),
        token=token,
        introspect=introspect,
        repo=repo,
        rls=rls,
        masked=masked,
        raster=raster,
        guest=guest,
        limits=limits,
    )


@router.post("/search", response_class=GeoJSONResponse)
@read_post
def search_post(
    request: Request,
    body: SearchBody,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked=Depends(get_masked_for_user),
    raster=Depends(get_raster_catalog),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
):
    if body.bbox is not None and len(body.bbox) not in (4, 6):
        raise ApiError(
            400, ErrorCode.BBOX_MUST_BE_MINX_MINY_MAXX_MAXY, "bbox must be minx,miny,maxx,maxy"
        )
    # même validation GeoJSON que la forme GET (évite une erreur PostGIS en 500)
    parsed_intersects = (
        _parse_geom_intersects(json.dumps(body.intersects)) if body.intersects is not None else None
    )
    _check_search(body.bbox, parsed_intersects, body.ids)
    return _run_search(
        request,
        session,
        user,
        bbox=_parse_bbox(",".join(str(v) for v in body.bbox)) if body.bbox else None,
        intersects=parsed_intersects,
        datetime_param=body.datetime,
        collections=body.collections,
        ids=body.ids,
        limit=_parse_limit(body.limit),
        token=body.token,
        introspect=introspect,
        repo=repo,
        rls=rls,
        masked=masked,
        raster=raster,
        guest=guest,
        limits=limits,
    )
