# SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analytics.aggregate import (
    AggregateMeasure,
    AggregateRequestBody,
    UnknownAggregateField,
    _measure_label,
    apply_dataset,
)
from app.analytics.duckdb_conn import open_spatial_connection
from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    NoGeometryToTileError,
    export_filename,
    features_to_format,
    rows_to_format,
)
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, read_post
from app.bbox import parse_bbox_floats
from app.configs import repository as configs_repo
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError, ValidationHTTPException
from app.features.analytics_routes import EXPORT_ITEMS_CAP as _EXPORT_ITEMS_CAP
from app.filter_values import fold_query_filters
from app.harvest import live_query
from app.harvest import repository as repo
from app.harvest.connectors import get_connector
from app.harvest.egress import EgressBlockedError, build_guarded_client
from app.harvest.jobs import run_harvest_task
from app.harvest.schemas import HarvestSourceCreate, HarvestSourcePatch
from app.items import repository as items_repo
from app.jobs.enqueue import check_backpressure, enqueue
from app.roles.guards import RequirePrivilege
from app.roles.privileges import Privilege
from app.sharing.authorization import can, decide
from app.sharing.repository import roles_for_items
from app.users.models import User

router = APIRouter()

_MAX_LIMIT = 1000


def get_arcgis_http_client():  # overridé en test
    return build_guarded_client()


def _parse_bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    try:
        return parse_bbox_floats(raw)
    except ValueError:
        raise ApiError(
            400, ErrorCode.BBOX_MUST_BE_MINX_MINY_MAXX_MAXY, "bbox must be minx,miny,maxx,maxy"
        ) from None


def _resolve_arcgis_dataset(session: Session, *, item_id: str, user: User) -> str:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.DATASET_NOT_FOUND, "dataset not found")
    config = configs_repo.get_config_by_item(session, item_id)
    if (
        config is None
        or config.kind != "dataset"
        or config.config.dataset is None
        or config.config.dataset.source != "arcgis"
    ):
        raise ApiError(404, ErrorCode.DATASET_NOT_FOUND, "dataset not found")
    arcgis_item_id = config.config.dataset.arcgisItemId
    assert arcgis_item_id is not None
    record = repo.get_feature_layer_record(
        session, tenant_id=user.tenant_id, item_id=arcgis_item_id
    )
    if record is None or record.external_url is None:
        raise ApiError(404, ErrorCode.ARCGIS_LAYER_NOT_FOUND, "arcgis layer not found")
    layer_facts = items_repo.get_access_facts(
        session, tenant_id=user.tenant_id, item_id=arcgis_item_id
    )
    if layer_facts is None or not can(session, user_id=user.id, action="read", item=layer_facts):
        raise ApiError(404, ErrorCode.ARCGIS_LAYER_NOT_FOUND, "arcgis layer not found")
    return record.external_url


def _resolve_body_metrics(
    session: Session, item_id: str, body: AggregateRequestBody
) -> AggregateRequestBody:
    """REV-119 : résout les mesures {metric} sur les métriques nommées du dataset
    (l'accès en lecture a déjà été vérifié par _resolve_arcgis_dataset)."""
    config = configs_repo.get_config_by_item(session, item_id)
    dataset = config.config.dataset if config else None
    try:
        return apply_dataset(body, dataset)  # dataset None : métriques {} (refus)
    except UnknownAggregateField as exc:
        raise ValidationHTTPException(
            errors=[{"field": exc.field, "code": "unknown_metric", "message": exc.message}],
            status_code=400,
        ) from exc


def _dataset_filters(session: Session, item_id: str) -> dict[str, str]:
    """DATA-13 : filtre de présentation du dataset (prioritaire sur la requête)."""
    config = configs_repo.get_config_by_item(session, item_id)
    dataset = config.config.dataset if config else None
    return dict(dataset.filters) if dataset else {}


def _groupby_fields(raw: str | list[str] | None) -> list[str]:
    if not raw:
        return []
    return raw if isinstance(raw, list) else [raw]


def _source_json(source, counts: tuple[int, int] | None = None) -> dict:
    total, stale = counts or (0, 0)
    return {
        "id": source.id,
        "type": source.type,
        "url": source.url,
        "mode": source.mode,
        "enabled": source.enabled,
        "intervalMinutes": source.interval_minutes,
        "lastRunAt": source.last_run_at.isoformat() if source.last_run_at else None,
        "lastStatus": source.last_status,
        "lastError": source.last_error,
        "recordCount": total,
        "staleCount": stale,
    }


def _counts_for(session: Session, user: User, source_ids: list[str]) -> dict:
    return repo.record_counts(session, tenant_id=user.tenant_id, source_ids=source_ids)


def _reject_duplicate(session: Session, user: User, type_: str, url: str, exclude=None) -> None:
    if repo.find_duplicate_source(
        session, tenant_id=user.tenant_id, type=type_, url=url, exclude_id=exclude
    ):
        raise ApiError(
            409, ErrorCode.HARVEST_SOURCE_ALREADY_EXISTS, "harvest source already exists"
        )


def _check_copy_support(type_: str, mode: str) -> None:
    if mode != "copy":
        return
    connector = get_connector(type_)
    if not connector.supports_copy:
        raise ApiError(
            400,
            ErrorCode.CONNECTOR_DOES_NOT_SUPPORT_COPY_MODE,
            f"connector {type_!r} does not support copy mode",
        )


def get_task_deferrer():  # overridé en test
    def deferrer(source_id: str, tenant_id: str) -> None:
        enqueue(run_harvest_task, source_id=source_id, tenant_id=tenant_id)

    return deferrer


@router.post(
    "/harvest/sources",
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def create_source(
    body: HarvestSourceCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    _check_copy_support(body.type, body.mode)
    _reject_duplicate(session, user, body.type, body.url)
    try:
        source = repo.create_source(
            session,
            tenant_id=user.tenant_id,
            owner_id=user.id,
            type=body.type,
            url=body.url,
            mode=body.mode,
            enabled=body.enabled,
            interval_minutes=body.intervalMinutes,
        )
    except IntegrityError as exc:  # course : l'index unique (0046) a tranché
        session.rollback()
        raise ApiError(
            409, ErrorCode.HARVEST_SOURCE_ALREADY_EXISTS, "harvest source already exists"
        ) from exc
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="harvest_source.create",
        object_type="harvest_source",
        object_id=source.id,
        payload={"type": source.type, "url": source.url},
    )
    return _source_json(source)


@router.get(
    "/harvest/sources",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def list_sources(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    sources = repo.list_sources(session, tenant_id=user.tenant_id)
    counts = _counts_for(session, user, [s.id for s in sources])
    return {"sources": [_source_json(s, counts.get(s.id)) for s in sources]}


@router.get("/harvest/layers")
def list_layers(
    q: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    rows = repo.list_layer_records(session, tenant_id=user.tenant_id, q=q)
    facts_by_id = items_repo.get_access_facts_by_ids(
        session, tenant_id=user.tenant_id, item_ids=[row[0] for row in rows]
    )
    remaining_ids = [
        item_id
        for item_id, facts in facts_by_id.items()
        if not (facts.owner_id == user.id or facts.is_public or facts.is_published)
    ]
    roles_by_id = roles_for_items(
        session, tenant_id=user.tenant_id, user_id=user.id, item_ids=remaining_ids
    )
    layers = []
    for item_id, title, tiles_url, _layer_kind in rows:
        facts = facts_by_id.get(item_id)
        if facts is None:
            continue
        allowed = decide(
            action="read",
            kind="item",
            is_owner=facts.owner_id == user.id,
            is_public=facts.is_public,
            is_published=facts.is_published,
            roles=roles_by_id.get(item_id, frozenset()),
            actor_is_admin=False,
        )
        if not allowed:
            continue
        layers.append({"id": item_id, "title": title, "kind": "raster", "tilesUrl": tiles_url})
    return {"layers": layers}


@router.get("/harvest/feature-layers")
def list_feature_layers(
    q: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    rows = repo.list_feature_layer_records(session, tenant_id=user.tenant_id, q=q)
    facts_by_id = items_repo.get_access_facts_by_ids(
        session, tenant_id=user.tenant_id, item_ids=[row[0] for row in rows]
    )
    remaining_ids = [
        item_id
        for item_id, facts in facts_by_id.items()
        if not (facts.owner_id == user.id or facts.is_public or facts.is_published)
    ]
    roles_by_id = roles_for_items(
        session, tenant_id=user.tenant_id, user_id=user.id, item_ids=remaining_ids
    )
    layers = []
    for item_id, title, _external_url in rows:
        facts = facts_by_id.get(item_id)
        if facts is None:
            continue
        allowed = decide(
            action="read",
            kind="item",
            is_owner=facts.owner_id == user.id,
            is_public=facts.is_public,
            is_published=facts.is_published,
            roles=roles_by_id.get(item_id, frozenset()),
            actor_is_admin=False,
        )
        if not allowed:
            continue
        layers.append({"id": item_id, "title": title})
    return {"layers": layers}


@router.get(
    "/harvest/sources/{source_id}",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def get_source(
    source_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    source = repo.get_source(session, tenant_id=user.tenant_id, source_id=source_id)
    if source is None:
        raise ApiError(404, ErrorCode.HARVEST_SOURCE_NOT_FOUND, "harvest source not found")
    return _source_json(source, _counts_for(session, user, [source.id]).get(source.id))


@router.get(
    "/harvest/sources/{source_id}/records",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def list_source_records(
    source_id: str,
    limit: int = Query(100, ge=1),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    source = repo.get_source(session, tenant_id=user.tenant_id, source_id=source_id)
    if source is None:
        raise ApiError(404, ErrorCode.HARVEST_SOURCE_NOT_FOUND, "harvest source not found")
    records = repo.list_source_records(
        session,
        tenant_id=user.tenant_id,
        source_id=source_id,
        limit=min(limit, _MAX_LIMIT),
        offset=offset,
    )
    total, stale = _counts_for(session, user, [source_id]).get(source_id, (0, 0))
    return {
        "total": total,
        "staleCount": stale,
        "records": [
            {
                "id": r.id,
                "externalId": r.external_id,
                "itemId": r.item_id,
                "collectionId": r.collection_id,
                "state": "stale" if r.is_stale else "ok",
                "harvestedAt": r.harvested_at.isoformat() if r.harvested_at else None,
                "externalUrl": r.external_url,
            }
            for r in records
        ],
    }


@router.patch(
    "/harvest/sources/{source_id}",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def patch_source(
    source_id: str,
    body: HarvestSourcePatch,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    source = repo.get_source(session, tenant_id=user.tenant_id, source_id=source_id)
    if source is None:
        raise ApiError(404, ErrorCode.HARVEST_SOURCE_NOT_FOUND, "harvest source not found")
    fields = body.model_dump(exclude_unset=True)
    # Revue T14 m3 : null explicite sur une colonne NOT NULL -> 422, pas 409 « already exists ».
    if nulls := [k for k in ("url", "mode", "enabled") if k in fields and fields[k] is None]:
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, f"null not allowed: {', '.join(nulls)}")
    if "intervalMinutes" in fields:
        fields["interval_minutes"] = fields.pop("intervalMinutes")
    if fields.get("mode") == "copy":
        _check_copy_support(source.type, "copy")
    if fields.get("url") is not None:
        _reject_duplicate(session, user, source.type, fields["url"], exclude=source.id)
    try:
        repo.update_source(session, source, **fields)
    except IntegrityError as exc:
        session.rollback()
        raise ApiError(
            409, ErrorCode.HARVEST_SOURCE_ALREADY_EXISTS, "harvest source already exists"
        ) from exc
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="harvest_source.update",
        object_type="harvest_source",
        object_id=source.id,
        payload={"fields": list(fields)},
    )
    return _source_json(source, _counts_for(session, user, [source.id]).get(source.id))


@router.delete(
    "/harvest/sources/{source_id}",
    status_code=204,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def delete_source(
    source_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    source = repo.get_source(session, tenant_id=user.tenant_id, source_id=source_id)
    if source is None:
        raise ApiError(404, ErrorCode.HARVEST_SOURCE_NOT_FOUND, "harvest source not found")
    removed = repo.delete_source(session, source)  # retire aussi les items `external` créés
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="harvest_source.delete",
        object_type="harvest_source",
        object_id=source_id,
        payload={"removedItems": removed},
    )


@router.post(
    "/harvest/sources/{source_id}/run",
    status_code=202,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_HARVEST_MANAGE.value))],
)
def run_source(
    source_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    defer_task=Depends(get_task_deferrer),
):
    source = repo.get_source(session, tenant_id=user.tenant_id, source_id=source_id)
    if source is None:
        raise ApiError(404, ErrorCode.HARVEST_SOURCE_NOT_FOUND, "harvest source not found")
    if repo.is_run_active(source):
        raise ApiError(
            409, ErrorCode.HARVEST_SOURCE_IS_ALREADY_RUNNING, "harvest source is already running"
        )
    check_backpressure(run_harvest_task)  # avant l'audit « run » : rien d'engagé sur 503
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="harvest_source.run",
        object_type="harvest_source",
        object_id=source.id,
        payload={},
    )
    session.commit()
    defer_task(source.id, user.tenant_id)
    return {"status": "queued"}


@router.get("/datasets/{item_id}/arcgis/items")
def get_dataset_arcgis_items(
    item_id: str,
    request: Request,
    limit: int = Query(100, ge=1),
    offset: int = Query(0, ge=0),
    bbox: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    client: httpx.Client = Depends(get_arcgis_http_client),
):
    limit = min(limit, _MAX_LIMIT)
    parsed_bbox = _parse_bbox(bbox)
    reserved = {"limit", "offset", "bbox"}
    filters = fold_query_filters(request.query_params.multi_items(), reserved)
    external_url = _resolve_arcgis_dataset(session, item_id=item_id, user=user)
    filters = {**filters, **_dataset_filters(session, item_id)}  # DATA-13
    try:
        params = live_query.translate_features_query(
            filters=filters,
            bbox=parsed_bbox,
            limit=limit,
            offset=offset,
        )
    except live_query.ArcgisQueryError as exc:
        raise ValidationHTTPException(
            errors=[{"field": exc.field, "code": "invalid_filter", "message": exc.message}],
            status_code=400,
        ) from exc
    try:
        raw = live_query.fetch_query(client, external_url, params)
    except EgressBlockedError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    finally:
        client.close()
    features = raw.get("features", []) if isinstance(raw, dict) else []
    body: dict = {
        "type": "FeatureCollection",
        "features": features,
        "numberReturned": len(features),
        "timeStamp": datetime.now(UTC).isoformat(),
        "links": [],
    }
    # REV-364 e : `offset + len` n'est le total que sur la dernière page ; si le
    # service signale `exceededTransferLimit`, le total est inconnu : on l'omet
    # (OGC Features l'autorise ; le shell lit alors `total: null`).
    if not (isinstance(raw, dict) and raw.get("exceededTransferLimit") is True):
        body["numberMatched"] = offset + len(features)
    return body


@router.post("/datasets/{item_id}/arcgis/aggregate")
@read_post
def get_dataset_arcgis_aggregate(
    item_id: str,
    body: AggregateRequestBody,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    client: httpx.Client = Depends(get_arcgis_http_client),
):
    if body.bucket is not None or body.split is not None or body.bins is not None:
        raise ApiError(
            400,
            ErrorCode.BUCKET_SPLIT_BINS_ARE_NOT_SUPPORTED_FOR_ARCGIS_SOURCED_DATASETS,
            "bucket/split/bins are not supported for arcgis-sourced datasets",
        )
    external_url = _resolve_arcgis_dataset(session, item_id=item_id, user=user)
    body = _resolve_body_metrics(session, item_id, body)
    group_by = _groupby_fields(body.groupBy)
    measures_in = body.measures or [AggregateMeasure(field=body.field, agg=body.agg, label="value")]
    measures = [(m.agg, m.field, _measure_label(m)) for m in measures_in]
    try:
        params = live_query.translate_aggregate_query(
            group_by=group_by,
            measures=measures,
            filters=body.filters,
            bbox=body.bbox,
        )
    except live_query.ArcgisQueryError as exc:
        raise ValidationHTTPException(
            errors=[{"field": exc.field, "code": "invalid_aggregate", "message": exc.message}],
            status_code=400,
        ) from exc
    try:
        raw = live_query.fetch_query(client, external_url, params)
    except EgressBlockedError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    finally:
        client.close()
    category_key, rows = live_query.aggregate_response(raw, group_by=group_by, measures=measures)
    return {"categoryKey": category_key, "rows": rows}


_EXPORT_FORMATS_AGGREGATE = {"csv", "xlsx"}


@router.post("/datasets/{item_id}/arcgis/export")
def export_dataset_arcgis_aggregate(
    item_id: str,
    body: AggregateRequestBody,
    format: str = Query(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    client: httpx.Client = Depends(get_arcgis_http_client),
):
    if format not in _EXPORT_FORMATS_AGGREGATE:
        raise ValidationHTTPException(
            errors=[
                {
                    "field": "format",
                    "code": "unsupported_format",
                    "message": f"unsupported format '{format}'",
                }
            ],
            status_code=400,
        )
    if body.bucket is not None or body.split is not None or body.bins is not None:
        raise ApiError(
            400,
            ErrorCode.BUCKET_SPLIT_BINS_ARE_NOT_SUPPORTED_FOR_ARCGIS_SOURCED_DATASETS,
            "bucket/split/bins are not supported for arcgis-sourced datasets",
        )
    external_url = _resolve_arcgis_dataset(session, item_id=item_id, user=user)
    body = _resolve_body_metrics(session, item_id, body)
    group_by = _groupby_fields(body.groupBy)
    measures_in = body.measures or [AggregateMeasure(field=body.field, agg=body.agg, label="value")]
    measures = [(m.agg, m.field, _measure_label(m)) for m in measures_in]
    try:
        params = live_query.translate_aggregate_query(
            group_by=group_by,
            measures=measures,
            filters=body.filters,
            bbox=body.bbox,
        )
    except live_query.ArcgisQueryError as exc:
        raise ValidationHTTPException(
            errors=[{"field": exc.field, "code": "invalid_aggregate", "message": exc.message}],
            status_code=400,
        ) from exc
    try:
        raw = live_query.fetch_query(client, external_url, params)
    except EgressBlockedError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    finally:
        client.close()
    _category_key, rows = live_query.aggregate_response(raw, group_by=group_by, measures=measures)
    content = rows_to_format(rows, format=format)
    item = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=item_id)
    filename = export_filename(item.title if item else item_id, format=format)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="export.run",
        object_type="item",
        object_id=item_id,
        payload={"format": format, "mode": "aggregate"},
    )
    return Response(
        content=content,
        media_type=EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


_EXPORT_FORMATS_ITEMS = {"csv", "xlsx", "geojson", "gpkg", "parquet", "fgb", "pmtiles"}
# E06 : aucun job côté ArcGIS, le tuilage PMTiles (~0,8 s / 1 000 entités) se fait dans
# la requête ; plafond synchrone bas (~4 s) au lieu des 100 000 du plafond général.
# ponytail: plafond fixe ; passer par un job (comme l'export de collection) si besoin.
_ARCGIS_PMTILES_SYNC_MAX = 5_000


@router.get("/datasets/{item_id}/arcgis/export/items")
def export_dataset_arcgis_items(
    item_id: str,
    request: Request,
    format: str = Query(...),
    bbox: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    client: httpx.Client = Depends(get_arcgis_http_client),
):
    if format not in _EXPORT_FORMATS_ITEMS:
        raise ValidationHTTPException(
            errors=[
                {
                    "field": "format",
                    "code": "unsupported_format",
                    "message": f"unsupported format '{format}'",
                }
            ],
            status_code=400,
        )
    parsed_bbox = _parse_bbox(bbox)
    reserved = {"limit", "offset", "bbox", "format"}
    filters = fold_query_filters(request.query_params.multi_items(), reserved)
    external_url = _resolve_arcgis_dataset(session, item_id=item_id, user=user)
    filters = {**filters, **_dataset_filters(session, item_id)}  # DATA-13

    cap = _ARCGIS_PMTILES_SYNC_MAX if format == "pmtiles" else _EXPORT_ITEMS_CAP
    features: list[dict] = []
    offset = 0
    limit = _MAX_LIMIT
    try:
        while True:
            params = live_query.translate_features_query(
                filters=filters, bbox=parsed_bbox, limit=limit, offset=offset
            )
            raw = live_query.fetch_query(client, external_url, params)
            page_features = raw.get("features", []) if isinstance(raw, dict) else []
            features.extend(page_features)
            if len(features) > cap:
                raise ApiError(
                    413,
                    ErrorCode.TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS,
                    "too many entities matched, refine your filters",
                )
            if not page_features:
                break
            # Real ArcGIS services clamp resultRecordCount to their own
            # maxRecordCount (e.g. maxRecordCount=500 for a 1000-row request),
            # so a page shorter than `limit` does not necessarily mean the
            # service is out of features — exceededTransferLimit is the
            # authoritative signal (same pattern as connectors/arcgis.py:139).
            # Fall back to the length heuristic only when the flag is absent.
            exceeded_transfer_limit = (
                isinstance(raw, dict) and raw.get("exceededTransferLimit") is True
            )
            if not exceeded_transfer_limit and len(page_features) < limit:
                break
            offset += len(page_features)
    except live_query.ArcgisQueryError as exc:
        raise ValidationHTTPException(
            errors=[{"field": exc.field, "code": "invalid_filter", "message": exc.message}],
            status_code=400,
        ) from exc
    except EgressBlockedError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.ARCGIS_SERVICE_UNAVAILABLE, "arcgis service unavailable"
        ) from exc
    finally:
        client.close()

    if format == "gpkg":
        conn = open_spatial_connection()
        try:
            content = features_to_format(features, format=format, conn=conn)
        finally:
            conn.close()
    else:
        try:
            content = features_to_format(features, format=format)
        except NoGeometryToTileError as exc:
            raise ValidationHTTPException(
                [{"field": "format", "code": "no_geometry", "message": str(exc)}], status_code=422
            ) from exc
    item = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=item_id)
    filename = export_filename(item.title if item else item_id, format=format)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="export.run",
        object_type="item",
        object_id=item_id,
        payload={"format": format, "mode": "items"},
    )
    return Response(
        content=content,
        media_type=EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
