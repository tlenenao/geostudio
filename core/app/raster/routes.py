# SPDX-License-Identifier: Apache-2.0
"""Rasters COG (ARC-33, ADR 0024) — montées uniquement quand CORE_RASTER_ENABLED est actif.

Une seule porte d'accès aux pixels : le cœur. TiTiler reste sur le réseau interne ; le
client ne reçoit jamais d'URL S3 pour les tuiles ; seul le téléchargement d'un COG entier
(`/cog`, ADR 0032 § 5) redirige vers une URL présignée de 900 s, après autorisation. Il ne
fournit jamais l'URL transmise à TiTiler. Autorisation = celle de l'item (`can()`), plus les limites
géographiques de la collection de référence du raster (fail-closed : une tuile ne peut
pas être découpée, un lecteur limité reçoit 403)."""

import functools
import logging
import re
import uuid
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.bbox import parse_bbox_floats
from app.collections.access import get_collection_for_read
from app.collections.deps import get_introspector
from app.collections.introspection import hide_sensitive_columns
from app.collections.sensitive import unmask_for_owner
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.guest_access import GuestActor, can_read_item, get_share_link_actor, read_tenant_id
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.deps import get_features_repo, get_masked_for_user, get_rls_scope
from app.ingestion.routes import get_s3_client
from app.ingestion.storage import (
    ensure_uploads_bucket,
    generate_presigned_get_url,
    generate_presigned_put_url,
)
from app.items import repository as items_repo
from app.jobs.enqueue import enqueue
from app.quotas.service import enforce_storage_quota
from app.raster import ingest, zonal
from app.raster import repository as repo
from app.raster.models import RasterAsset
from app.raster.schemas import (
    RasterInfo,
    RasterJobStatus,
    RasterPointValue,
    RasterPresignRequest,
    RasterPresignResponse,
    RasterReferenceCreate,
    RasterReferenceCreated,
    RasterUploadCreate,
    RasterUploadCreated,
    ZonalStatsItem,
    ZonalStatsRequest,
    ZonalStatsResponse,
)
from app.raster.service import (
    RasterReferenceError,
    check_reference_url,
    open_asset,
    polygons_from_geojson,
    reference_url,
    refuse_if_raster_geo_limited,
)
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.tile_proxy import TileProxyBusyError, fetch_tile
from app.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_ZOOM = 24
# Seuls paramètres de rendu relayés à TiTiler (liste blanche, valeurs validées).
_RENDER_PARAMS = {
    "rescale": re.compile(r"^-?\d+(\.\d+)?,-?\d+(\.\d+)?$"),
    "colormap_name": re.compile(r"^[a-z0-9_]{1,40}$"),
    "bidx": re.compile(r"^\d+(,\d+){0,2}$"),
}


def get_raster_bucket() -> str:
    return get_settings().s3_raster_bucket


def get_titiler_url() -> str:
    return get_settings().titiler_url


def get_task_deferrer() -> Callable[[str, str], None]:  # overridden in tests
    def deferrer(job_id: str, tenant_id: str) -> None:
        from app.raster.jobs import ingest_raster_task

        enqueue(ingest_raster_task, job_id=job_id, tenant_id=tenant_id)

    return deferrer


RasterOpener = Callable[[RasterAsset], Any]  # asset -> context manager rasterio dataset


def get_raster_opener(bucket: str = Depends(get_raster_bucket)) -> RasterOpener:
    """Ouvre le COG via /vsis3/ (GDAL), jamais via une URL fournie par l'appelant."""
    return functools.partial(open_asset, bucket=bucket)


def _render_params(status: int, **values: str | None) -> dict[str, str]:
    """Paramètres de rendu relayés à TiTiler : liste blanche, valeurs validées."""
    out: dict[str, str] = {}
    for name, value in values.items():
        if value is not None:
            if not _RENDER_PARAMS[name].match(value):
                raise ApiError(status, ErrorCode.INVALID, f"invalid {name}")
            out[name] = value
    return out


def _titiler_get(url: str, params: dict[str, str], timeout: float = 10.0) -> tuple[int, bytes]:
    """Appel TiTiler borné (AUD-056) ; saturation -> 503, panne réseau -> 502."""
    try:
        return fetch_tile(url, params, timeout=timeout)
    except TileProxyBusyError as exc:
        raise ApiError(
            503,
            ErrorCode.RASTER_TILE_SERVICE_BUSY,
            "raster tile service busy",
            headers={"Retry-After": "2"},
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.RASTER_TILE_SERVICE_UNAVAILABLE, "raster tile service unavailable"
        ) from exc


def get_reference_reader() -> Callable[[str], ingest.RasterMetadata]:  # overridden in tests
    """Garde d'egress puis lecture des métadonnées du COG distant."""

    def read(url: str) -> ingest.RasterMetadata:
        check_reference_url(url)
        return ingest.read_reference_metadata(url)

    return read


def _titiler_source(asset: RasterAsset, bucket: str) -> str:
    """URL source passée à TiTiler : l'objet S3 du cœur, ou l'URL d'un COG référencé
    revalidée à chaque appel (jamais une URL fournie par l'appelant de la lecture)."""
    url = reference_url(asset)
    if url is None:
        return f"s3://{bucket}/{asset.source_key}"
    try:
        check_reference_url(url)
    except RasterReferenceError as exc:
        raise ApiError(502, ErrorCode.INVALID_RASTER_REFERENCE, "raster reference refused") from exc
    return url


# --- ingestion ----------------------------------------------------------------


def _check_limit_collection(session: Session, user: User, collection_id: str | None) -> None:
    if collection_id is None:
        return
    # 404 avant 403 : la collection doit être lisible par l'auteur de l'upload.
    get_collection_for_read(session, user, collection_id)


@router.post(
    "/raster/uploads/presign",
    response_model=RasterPresignResponse,
    dependencies=[Depends(RequirePrivilege(Privilege.CATALOG_MANAGE.value))],
)
def presign_raster_upload(
    body: RasterPresignRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_raster_bucket),
) -> RasterPresignResponse:
    ensure_uploads_bucket(s3, bucket)
    from app.raster.jobs import _max_upload_bytes  # import paresseux, comme la tâche

    if body.size > _max_upload_bytes():
        raise ApiError(413, ErrorCode.FILE_TOO_LARGE, "file too large")
    key = f"{user.tenant_id}/{uuid.uuid4().hex}/{body.filename}"
    url = generate_presigned_put_url(
        s3, bucket=bucket, key=key, content_type=body.contentType, content_length=body.size
    )
    return RasterPresignResponse(uploadUrl=url, key=key)


@router.post(
    "/raster/uploads",
    response_model=RasterUploadCreated,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.CATALOG_MANAGE.value))],
)
def create_raster_upload(
    body: RasterUploadCreate,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_raster_bucket),
) -> RasterUploadCreated:
    # Forme imposée `{tenant}/{uuid hex}/{nom}` (celle du presign) ; `cog.tif` est le nom des COG
    # convertis et une clé déjà portée par un job/raster n'est jamais ré-acceptée : sinon un
    # appelant ferait écraser puis supprimer l'objet servi par un raster existant.
    key_ok = re.fullmatch(rf"{re.escape(user.tenant_id)}/[0-9a-f]{{32}}/([^/]+)", body.key)
    if key_ok is None or key_ok.group(1) in ("cog.tif", "..") or ".." in key_ok.group(1):
        raise ApiError(400, ErrorCode.INVALID_UPLOAD_KEY, "invalid upload key")
    if repo.key_in_use(session, tenant_id=user.tenant_id, key=body.key):
        raise ApiError(409, ErrorCode.UPLOAD_KEY_ALREADY_USED, "upload key already used")
    _check_limit_collection(session, user, body.limitCollectionId)
    # Quota de stockage (SP-58) : mesuré sur l'objet déjà téléversé, avant la ligne de job.
    enforce_storage_quota(session, s3, tenant_id=user.tenant_id, bucket=bucket, key=body.key)
    job = repo.create_job(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        source_key=body.key,
        filename=body.filename,
        title=body.title,
        limit_collection_id=body.limitCollectionId,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="raster.job_create",
        object_type="raster_job",
        object_id=job.id,
        payload={"filename": body.filename, "title": body.title},
    )
    # Commit avant de déférer ; un defer perdu est repris par sweep_raster_jobs_task.
    session.commit()
    try:
        defer_task(job.id, user.tenant_id)
    except HTTPException:  # 503 : file indisponible, le job n'est pas laissé orphelin
        repo.mark_enqueue_failed(session, job_id=job.id)
        session.commit()
        raise
    return RasterUploadCreated(jobId=job.id)


@router.post(
    "/raster/references",
    response_model=RasterReferenceCreated,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.CATALOG_MANAGE.value))],
)
def create_raster_reference(
    body: RasterReferenceCreate,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    read_reference: Callable[[str], ingest.RasterMetadata] = Depends(get_reference_reader),
) -> RasterReferenceCreated:
    """E08 : enregistre un COG distant par référence, sans copie ni quota de stockage. Synchrone :
    seuls l'en-tête et le plus petit aperçu sont lus (Range), sous délai GDAL borné."""
    _check_limit_collection(session, user, body.limitCollectionId)
    session.commit()  # AUD-056 : pas de connexion tenue pendant l'appel sortant
    try:
        meta = read_reference(body.url)
    except (RasterReferenceError, ingest.RasterIngestError) as exc:
        raise ApiError(422, ErrorCode.INVALID_RASTER_REFERENCE, str(exc)) from exc
    item = items_repo.create_item(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        resource_type="raster",
        title=body.title,
    )
    session.add(
        RasterAsset(
            item_id=item.id,
            tenant_id=user.tenant_id,
            source_key=body.url,
            srid=meta.srid,
            bounds=meta.bounds,
            width=meta.width,
            height=meta.height,
            dtype=meta.dtype,
            nodata=meta.nodata,
            bands=meta.bands,
            size_bytes=0,  # rien n'est stocké par le cœur
            limit_collection_id=body.limitCollectionId,
        )
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="item.create",
        object_type="item",
        object_id=item.id,
        payload={"title": body.title, "reference": body.url},
    )
    session.commit()
    return RasterReferenceCreated(itemId=item.id)


@router.get("/raster/uploads/{job_id}", response_model=RasterJobStatus)
def get_raster_upload_job(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> RasterJobStatus:
    job = repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    if job is None or (
        job.created_by != user.id and not has_privilege(session, user, Privilege.DATA_MANAGE.value)
    ):
        raise ApiError(404, ErrorCode.JOB_NOT_FOUND, "job not found")
    return RasterJobStatus(status=job.status, errorMessage=job.error_message, itemId=job.item_id)


# --- lecture ------------------------------------------------------------------


def _readable_asset(
    session: Session, user: User | None, guest: GuestActor | None, item_id: str
) -> RasterAsset:
    """404 si l'item est illisible OU n'est pas un raster (indistinguable d'absent)."""
    if not can_read_item(session, user, guest, item_id):
        raise ApiError(404, ErrorCode.RASTER_NOT_FOUND, "raster not found")
    asset = repo.get_asset(session, tenant_id=read_tenant_id(session, user, guest), item_id=item_id)
    if asset is None:
        raise ApiError(404, ErrorCode.RASTER_NOT_FOUND, "raster not found")
    return asset


@router.get("/raster/{item_id}", response_model=RasterInfo)
def get_raster_info(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
) -> RasterInfo:
    a = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, a, limits, "raster metadata")
    return RasterInfo(
        itemId=a.item_id,
        srid=a.srid,
        bounds=a.bounds,
        width=a.width,
        height=a.height,
        dtype=a.dtype,
        nodata=a.nodata,
        bands=a.bands,
        sizeBytes=a.size_bytes,
        limitCollectionId=a.limit_collection_id,
    )


@router.get("/raster/{item_id}/cog", status_code=307, response_class=RedirectResponse)
def download_raster_cog(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_raster_bucket),
) -> RedirectResponse:
    """GEO-10 : téléchargement du COG (asset STAC `cog`). 307 vers une URL présignée courte, émise
    APRÈS can() et les limites géographiques ; les clients GDAL y font leurs requêtes Range."""
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster download")
    ref = reference_url(asset)
    if ref is not None:  # E08 : la source publique elle-même, après autorisation
        return RedirectResponse(
            ref, status_code=307, headers={"Cache-Control": "private, no-store"}
        )
    url = generate_presigned_get_url(
        s3, bucket=bucket, key=asset.source_key, expires_in=900, filename=f"{item_id}.tif"
    )
    return RedirectResponse(url, status_code=307, headers={"Cache-Control": "private, no-store"})


@router.get("/raster/{item_id}/tiles/{z}/{x}/{y}")
def read_raster_tile(
    item_id: str,
    z: int,
    x: int,
    y: int,
    rescale: str | None = Query(default=None),
    colormap_name: str | None = Query(default=None),
    bidx: str | None = Query(default=None),
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    bucket: str = Depends(get_raster_bucket),
    titiler_url: str = Depends(get_titiler_url),
) -> Response:
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster tiles")
    if not (0 <= z <= _MAX_ZOOM and 0 <= x < 2**z and 0 <= y < 2**z):
        raise ApiError(404, ErrorCode.TILE_NOT_FOUND, "tile not found")
    params: dict[str, str] = {"url": _titiler_source(asset, bucket)}
    params |= _render_params(422, rescale=rescale, colormap_name=colormap_name, bidx=bidx)
    # AUD-056 : autorisation faite, on rend la connexion avant l'appel sortant
    # (une rafale vers un TiTiler lent épuisait le pool).
    session.commit()
    status, content = _titiler_get(f"{titiler_url.rstrip('/')}/cog/tiles/{z}/{x}/{y}.png", params)
    if status == 404:  # hors emprise : cas nominal d'une source raster MapLibre
        raise ApiError(404, ErrorCode.TILE_NOT_FOUND, "tile not found")
    if status != 200:
        raise ApiError(502, ErrorCode.RASTER_TILE_SERVICE_ERROR, "raster tile service error")
    return Response(
        content=content,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


# --- OGC API Maps / Coverages (I02, sous-ensemble) ------------------------------------------
# Ressource = le raster lui-même (`/raster/{id}`), pas `/collections/{id}` (les collections OGC
# sont les tables vecteur) : aucune classe annoncée dans /conformance (ADR 0032, amendement I02).

_MAX_IMAGE_SIDE = 4096
_DEFAULT_MAP_SIDE = 1024
_CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
_MAP_FORMATS = {"png": "image/png", "jpeg": "image/jpeg"}
_GEOTIFF = "image/tiff; application=geotiff"


def _bad(detail: str) -> ApiError:
    return ApiError(400, ErrorCode.INVALID_RASTER_REQUEST, detail)


def _ogc_bbox(raw: str | None, bbox_crs: str | None, asset: RasterAsset) -> list[float]:
    """bbox CRS84 (défaut : emprise du raster). Antiméridien et emprise vide refusés."""
    if bbox_crs not in (None, _CRS84):
        raise _bad("bbox-crs must be CRS84")
    if raw is None:
        return [float(v) for v in asset.bounds]
    try:
        bbox = parse_bbox_floats(raw)
    except ValueError as exc:
        raise _bad("invalid bbox") from exc
    assert bbox is not None
    if bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
        raise _bad("invalid bbox")
    return list(bbox)


def _side(value: int | None, name: str) -> int | None:
    if value is not None and not 1 <= value <= _MAX_IMAGE_SIDE:
        raise _bad(f"{name} must be between 1 and {_MAX_IMAGE_SIDE}")
    return value


def _raster_image(
    titiler_url: str, bbox: list[float], size: str, fmt: str, params: dict[str, str]
) -> bytes:
    path = ",".join(repr(v) for v in bbox)
    status, content = _titiler_get(
        f"{titiler_url.rstrip('/')}/cog/bbox/{path}{size}.{fmt}", params, timeout=30.0
    )
    if status != 200:
        raise ApiError(502, ErrorCode.RASTER_SERVICE_ERROR, "raster service error")
    return content


@router.get("/raster/{item_id}/map")
def read_raster_map(
    item_id: str,
    bbox: str | None = Query(default=None),
    bbox_crs: str | None = Query(default=None, alias="bbox-crs"),
    width: int | None = Query(default=None),
    height: int | None = Query(default=None),
    f: str = Query(default="png"),
    rescale: str | None = Query(default=None),
    colormap_name: str | None = Query(default=None),
    bidx: str | None = Query(default=None),
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    bucket: str = Depends(get_raster_bucket),
    titiler_url: str = Depends(get_titiler_url),
) -> Response:
    """OGC API Maps Part 1 (core) : image du raster sur une emprise CRS84, rendue en CRS84."""
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster map")
    if f not in _MAP_FORMATS:
        raise _bad("f must be png or jpeg")
    box = _ogc_bbox(bbox, bbox_crs, asset)
    width, height = _side(width, "width"), _side(height, "height")
    aspect = (box[3] - box[1]) / (box[2] - box[0])  # hauteur / largeur
    if width is None and height is None:  # côté le plus long = 1024 px
        width = _DEFAULT_MAP_SIDE if aspect <= 1 else round(_DEFAULT_MAP_SIDE / aspect)
    w = width if width is not None else round(height / aspect)  # type: ignore[operator]
    h = height if height is not None else round(w * aspect)
    w, h = (min(max(v, 1), _MAX_IMAGE_SIDE) for v in (w, h))
    params = {"url": _titiler_source(asset, bucket), "dst_crs": "epsg:4326"}
    params |= _render_params(400, rescale=rescale, colormap_name=colormap_name, bidx=bidx)
    session.commit()  # AUD-056 : on rend la connexion avant l'appel sortant
    content = _raster_image(titiler_url, box, f"/{w}x{h}", f, params)
    return Response(
        content=content,
        media_type=_MAP_FORMATS[f],
        headers={
            "Content-Crs": f"<{_CRS84}>",
            "Content-Bbox": ",".join(repr(v) for v in box),
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/raster/{item_id}/coverage")
def read_raster_coverage(
    item_id: str,
    bbox: str | None = Query(default=None),
    bbox_crs: str | None = Query(default=None, alias="bbox-crs"),
    width: int | None = Query(default=None),
    height: int | None = Query(default=None),
    f: str = Query(default="geotiff"),
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    bucket: str = Depends(get_raster_bucket),
    titiler_url: str = Depends(get_titiler_url),
) -> Response:
    """OGC API Coverages (core, bbox, scaling) : valeurs brutes en GeoTIFF, CRS natif du
    raster. Sans width/height, lecture native plafonnée à 4096 px de côté (max_size)."""
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster coverage")
    if f not in ("geotiff", "tif"):
        raise _bad("f must be geotiff")
    box = _ogc_bbox(bbox, bbox_crs, asset)
    width, height = _side(width, "width"), _side(height, "height")
    if (width is None) != (height is None):
        raise _bad("width and height go together")
    # rio-tiler (Reader.part) : sans dst_crs, la sortie suit coord_crs (WGS84 par défaut,
    # qui reste celui de la bbox) ; on exige le CRS natif pour que Content-Crs dise vrai.
    params = {"url": _titiler_source(asset, bucket), "dst_crs": f"epsg:{asset.srid}"}
    if width is None:
        params["max_size"] = str(_MAX_IMAGE_SIDE)
    session.commit()  # AUD-056
    size = "" if width is None else f"/{width}x{height}"
    content = _raster_image(titiler_url, box, size, "tif", params)
    return Response(
        content=content,
        media_type=_GEOTIFF,
        headers={
            "Content-Crs": f"<http://www.opengis.net/def/crs/EPSG/0/{asset.srid}>",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/raster/{item_id}/point", response_model=RasterPointValue)
def read_raster_point(
    item_id: str,
    lon: float = Query(ge=-180, le=180),
    lat: float = Query(ge=-90, le=90),
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    bucket: str = Depends(get_raster_bucket),
    titiler_url: str = Depends(get_titiler_url),
) -> RasterPointValue:
    """AUD-142 : identify — valeur des bandes au point (lon, lat) en WGS84. Mêmes gardes que
    les tuiles (lecture de l'item, limites géographiques) ; l'URL source reste celle du serveur."""
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster point")
    source = _titiler_source(asset, bucket)
    session.commit()  # AUD-056 : on rend la connexion avant l'appel sortant
    try:
        resp = httpx.get(
            f"{titiler_url.rstrip('/')}/cog/point/{lon!r},{lat!r}",
            params={"url": source},
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            502, ErrorCode.RASTER_SERVICE_UNAVAILABLE, "raster service unavailable"
        ) from exc
    if resp.status_code == 404:  # hors emprise
        raise ApiError(404, ErrorCode.POINT_OUTSIDE_THE_RASTER, "point outside the raster")
    if resp.status_code != 200:
        raise ApiError(502, ErrorCode.RASTER_SERVICE_ERROR, "raster service error")
    try:
        data = resp.json()
        values = [None if v is None else float(v) for v in data["values"]]
        names = [str(n) for n in data.get("band_names") or []]
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(502, ErrorCode.RASTER_SERVICE_ERROR, "raster service error") from exc
    return RasterPointValue(lon=lon, lat=lat, values=values, bandNames=names)


@router.post("/raster/{item_id}/zonal-stats", response_model=ZonalStatsResponse)
def raster_zonal_stats(
    item_id: str,
    body: ZonalStatsRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    limits=Depends(get_request_geo_limits),
    opener: RasterOpener = Depends(get_raster_opener),
    introspect=Depends(get_introspector),
    repo_features=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked=Depends(get_masked_for_user),
) -> ZonalStatsResponse:
    asset = _readable_asset(session, user, None, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster zonal statistics")
    if body.geojson is not None:
        try:
            polys = polygons_from_geojson(body.geojson)
        except ValueError as exc:
            raise ApiError(422, ErrorCode.INVALID_RASTER_REQUEST, str(exc)) from exc
    else:
        # Polygones d'une collection : même porte de lecture, RLS, limites et masquage
        # que GET /collections/{id}/items.
        assert body.collectionId is not None  # exactement un de geojson/collectionId (schéma)
        col = get_collection_for_read(session, user, body.collectionId)
        masked = unmask_for_owner(masked, user, col)
        info = introspect(session, col.table_name)
        if masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        with rls(session, col.tenant_id, masked=masked):
            page = repo_features.select_features(
                session, info, limit=zonal.MAX_POLYGONS + 1, out_srid=4326
            )
        polys = [
            (f.get("id"), f["geometry"])
            for f in page.features
            if (f.get("geometry") or {}).get("type") in ("Polygon", "MultiPolygon")
        ]
    if len(polys) > zonal.MAX_POLYGONS:
        raise ApiError(
            422, ErrorCode.TOO_MANY_POLYGONS_MAX, f"too many polygons (max {zonal.MAX_POLYGONS})"
        )
    try:
        with opener(asset) as ds:
            stats = zonal.zonal_stats(ds, [g for _, g in polys], band=body.band, stats=body.stats)
    except zonal.ZonalBusy as exc:  # AUD-157
        raise ApiError(503, ErrorCode.ZONAL_STATS_BUSY, str(exc)) from exc
    except zonal.ZonalError as exc:
        raise ApiError(422, ErrorCode.ZONAL_STATS_FAILED, str(exc)) from exc
    except RasterReferenceError as exc:  # E08 : URL référencée devenue interdite
        raise ApiError(502, ErrorCode.INVALID_RASTER_REFERENCE, "raster reference refused") from exc
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="raster.zonal_stats",
        object_type="item",
        object_id=item_id,
        payload={"polygons": len(polys), "band": body.band},
    )
    return ZonalStatsResponse(
        count=len(polys),
        results=[ZonalStatsItem(id=fid, stats=s) for (fid, _), s in zip(polys, stats, strict=True)],
    )
