# SPDX-License-Identifier: Apache-2.0
"""Routes REST de l'hébergement de tilesets 3D Tiles — montées uniquement
quand CORE_TILESET3D_ENABLED est actif (app.main, à la construction de
l'app, même patron que app.pipelines/app.export). Le proxy de lecture
(GET /tileset3d/{item_id}/{path}) est ajouté dans ce même module en Task 6."""

import logging
import threading
import time
import uuid
import zipfile
from collections import OrderedDict
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections.introspection_pg import introspect_table
from app.collections.routes import get_collection_for_read
from app.configs import repository as configs_repo
from app.configs.guest_access import GuestActor, can_read_item, get_share_link_actor
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ingestion.routes import get_s3_client
from app.ingestion.storage import ensure_uploads_bucket, generate_presigned_part_url
from app.jobs.enqueue import enqueue
from app.quotas.service import enforce_storage_quota
from app.roles.guards import RequirePrivilege, has_privilege, require_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.tileset3d import repository as repo
from app.tileset3d.schemas import (
    Tileset3DCompleteRequest,
    Tileset3DFromCollectionCreate,
    Tileset3DJobStatus,
    Tileset3DPartPresignResponse,
    Tileset3DUploadCreate,
    Tileset3DUploadCreated,
)
from app.tileset3d.storage import S3RangeFile
from app.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter()

_CONTENT_TYPES = {
    ".json": "application/json",
    ".gltf": "application/json",
    ".b3dm": "application/octet-stream",
    ".i3dm": "application/octet-stream",
    ".pnts": "application/octet-stream",
    ".cmpt": "application/octet-stream",
    ".glb": "application/octet-stream",
}


# AUD-054 : le proxy servait chaque tuile en rouvrant le zip (HEAD + lecture de l'EOCD et
# du répertoire central, jusqu'à 20 000 ZipInfo) et en rechargeant la config. Deux caches
# bornés : (bucket, sourceKey) -> ZipFile ouvert (le zip source est immuable : la clé est
# unique par téléversement ; ZipFile.open supporte les lecteurs concurrents) et
# item_id -> sourceKey avec TTL court (config relue au plus toutes les 30 s ; l'accès
# `can_read_item` reste vérifié à CHAQUE requête).
# ponytail: LRU de 16 zips, TTL 30 s ; à régler si la mémoire des répertoires centraux gêne.
_ZIP_CACHE_MAX = 16
_SOURCE_KEY_TTL_SECONDS = 30.0
_proxy_lock = threading.Lock()
_zip_cache: OrderedDict[tuple[str, str], zipfile.ZipFile] = OrderedDict()
_source_key_cache: dict[str, tuple[str, str, float]] = {}


def reset_proxy_caches() -> None:
    with _proxy_lock:
        _zip_cache.clear()
        _source_key_cache.clear()


def _cached_zip(s3, bucket: str, key: str) -> zipfile.ZipFile:
    with _proxy_lock:
        zf = _zip_cache.get((bucket, key))
        if zf is not None:
            _zip_cache.move_to_end((bucket, key))
            return zf
    zf = zipfile.ZipFile(S3RangeFile(s3, bucket=bucket, key=key))
    with _proxy_lock:
        _zip_cache[(bucket, key)] = zf
        while len(_zip_cache) > _ZIP_CACHE_MAX:
            # Pas de close() : aucun descripteur OS (S3RangeFile), et fermer un zip
            # évincé casserait un lecteur concurrent ; le GC le libère.
            _zip_cache.popitem(last=False)
    return zf


def _content_type_for(path: str) -> str:
    for ext, content_type in _CONTENT_TYPES.items():
        if path.endswith(ext):
            return content_type
    return "application/octet-stream"


def get_tileset3d_bucket() -> str:
    return get_settings().s3_tileset3d_bucket


def _max_proxy_read_bytes() -> int:
    # Plafond DÉCOUPLÉ de CORE_TILESET3D_MAX_ENTRY_BYTES (validation, 2 Gio
    # par défaut, app.tileset3d.jobs) : un zip peut déclarer honnêtement une
    # entrée aussi grosse que le plafond de validation (zipfile borne sa
    # décompression sur file_size, donc pas besoin de mentir) — servir cette
    # taille intégralement en mémoire à chaque requête proxy resterait un
    # déni de service même sans aucune métadonnée mensongère (revue finale,
    # C2, round 2). Une entrée 3D Tiles réelle (.b3dm/.i3dm/.pnts/.cmpt/.glb)
    # fait typiquement quelques Mio ; ce plafond n'a donc pas besoin
    # d'approcher le plafond de validation pour rester généreux en usage
    # légitime.
    return get_settings().core_tileset3d_max_proxy_read_bytes


_READ_CHUNK_BYTES = 1024 * 1024  # 1 Mio


def get_task_deferrer() -> Callable[[str, str], None]:  # overridden in tests
    def deferrer(job_id: str, tenant_id: str) -> None:
        from app.tileset3d.jobs import finalize_tileset3d_task

        enqueue(finalize_tileset3d_task, job_id=job_id, tenant_id=tenant_id)

    return deferrer


@router.post(
    "/tileset3d/uploads",
    response_model=Tileset3DUploadCreated,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(privilege_for_kind("tileset3d")))],
)
def create_tileset3d_upload(
    body: Tileset3DUploadCreate,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_tileset3d_bucket),
) -> Tileset3DUploadCreated:
    # SP-42, revue des lots de correctifs 2/3bis (point 1, Critical) : cette
    # route (et complete_tileset3d_upload plus bas) ne consultait jusqu'ici
    # que get_current_user — aucun privilège — alors que le job qu'elle
    # amorce aboutit (via complete_tileset3d_upload -> convert_tileset3d_task,
    # app.tileset3d.jobs) à configs_repo.create_config(kind="tileset3d"),
    # mappé sur catalog.manage (app.roles.kind_registry::privilege_for_kind).
    # Un rôle « Lecteur » (0 privilège) obtenait donc 201 ici puis devenait
    # propriétaire d'une config, exactement le trou fermé sur POST /configs
    # par eafb02cc. Gardé dès la création (pas seulement à la complétion)
    # pour ne pas amorcer un upload multipart S3 pour un appelant qui n'ira
    # de toute façon jamais au bout. Réutilise le mapping existant (single
    # source of truth), pas une règle parallèle.
    ensure_uploads_bucket(s3, bucket)
    key = f"{user.tenant_id}/{uuid.uuid4().hex}/{body.filename}"
    mp = s3.create_multipart_upload(Bucket=bucket, Key=key)
    job = repo.create_job(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        source_key=key,
        upload_id=mp["UploadId"],
        filename=body.filename,
        title=body.title,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tileset3d.job_create",
        object_type="tileset3d_job",
        object_id=job.id,
        payload={"filename": body.filename, "title": body.title},
    )
    session.commit()
    return Tileset3DUploadCreated(jobId=job.id)


def get_collection_task_deferrer() -> Callable[..., None]:  # overridden in tests
    def deferrer(**kwargs) -> None:
        from app.tileset3d.jobs import build_tileset3d_from_collection_task

        enqueue(build_tileset3d_from_collection_task, **kwargs)

    return deferrer


@router.post(
    "/tileset3d/from-collection",
    response_model=Tileset3DUploadCreated,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(privilege_for_kind("tileset3d")))],
)
def create_tileset3d_from_collection(
    body: Tileset3DFromCollectionCreate,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[..., None] = Depends(get_collection_task_deferrer),
) -> Tileset3DUploadCreated:
    """I06 : tuilage serveur d'une collection de bâtiments en 3D Tiles. Même privilège
    que le téléversement (l'item créé est un tileset3d), lecture de la collection exigée ;
    le job se suit par GET /tileset3d/uploads/{jobId}."""
    col = get_collection_for_read(session, user, body.collectionId)
    info = introspect_table(session, col.table_name)
    if info.geometry_column is None:
        raise ApiError(
            422, ErrorCode.COLLECTION_HAS_NO_GEOMETRY_COLUMN, "collection has no geometry column"
        )
    if body.heightField is not None and not any(
        c.name == body.heightField and c.type in ("integer", "number") for c in info.columns
    ):
        raise ApiError(
            422,
            ErrorCode.HEIGHT_FIELD_MUST_BE_NUMERIC,
            "heightField must be a numeric field of the collection",
        )
    job = repo.create_job(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        source_key=f"{user.tenant_id}/{uuid.uuid4().hex}/buildings.zip",
        upload_id="",  # généré par le worker, pas de téléversement multipart
        filename=f"{body.collectionId}.zip",
        title=body.title,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tileset3d.job_create",
        object_type="tileset3d_job",
        object_id=job.id,
        payload={
            "collectionId": body.collectionId,
            "heightField": body.heightField,
            "title": body.title,
        },
    )
    session.commit()
    try:
        defer_task(
            job_id=job.id,
            tenant_id=user.tenant_id,
            collection_id=body.collectionId,
            height_field=body.heightField,
            default_height=body.defaultHeight,
        )
    except HTTPException:  # 503 : file indisponible, le job n'est pas laissé orphelin
        repo.mark_enqueue_failed(session, job_id=job.id)
        session.commit()
        raise
    return Tileset3DUploadCreated(jobId=job.id)


@router.post(
    "/tileset3d/uploads/{job_id}/parts/{part_number}/presign",
    response_model=Tileset3DPartPresignResponse,
)
def presign_tileset3d_part(
    job_id: str,
    part_number: int,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_tileset3d_bucket),
) -> Tileset3DPartPresignResponse:
    if not 1 <= part_number <= 10_000:  # plafond S3 du multipart (revue SP-L2)
        raise ApiError(
            422,
            ErrorCode.PARTNUMBER_MUST_BE_BETWEEN_1_AND_10000,
            "partNumber must be between 1 and 10000",
        )
    # REV-002 : cette route ne consultait jusqu'ici que get_current_user +
    # tenant — aucun privilège, aucune vérification que l'appelant est le
    # créateur du job — alors que create_tileset3d_upload/
    # complete_tileset3d_upload exigent déjà toutes deux ce privilège. Un
    # Lecteur (ou n'importe quel autre utilisateur du tenant) pouvait donc
    # obtenir une URL presignée réelle pour pousser des octets (upload_part)
    # dans le job multipart de quelqu'un d'autre.
    require_privilege(session, user, privilege_for_kind("tileset3d"))
    job = repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    if job is None or job.created_by != user.id:
        raise ApiError(404, ErrorCode.JOB_NOT_FOUND, "job not found")
    url = generate_presigned_part_url(
        s3, bucket=bucket, key=job.source_key, upload_id=job.upload_id, part_number=part_number
    )
    return Tileset3DPartPresignResponse(uploadUrl=url)


@router.post(
    "/tileset3d/uploads/{job_id}/complete",
    status_code=204,
    dependencies=[Depends(RequirePrivilege(privilege_for_kind("tileset3d")))],
)
def complete_tileset3d_upload(
    job_id: str,
    body: Tileset3DCompleteRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_tileset3d_bucket),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> None:
    # SP-42, revue des lots de correctifs 2/3bis (point 1, Critical) : même
    # garde qu'en création ci-dessus — défense en profondeur, au cas où le
    # rôle de l'appelant aurait changé entre la création du job et sa
    # complétion (c'est cet appel qui défère effectivement
    # convert_tileset3d_task, celui qui crée la config).
    job = repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    # Même contrôle d'initiateur que presign_tileset3d_part : sinon un autre
    # utilisateur du tenant finaliserait (et déférerait) le job d'autrui.
    if job is None or job.created_by != user.id:
        raise ApiError(404, ErrorCode.JOB_NOT_FOUND, "job not found")
    s3.complete_multipart_upload(
        Bucket=bucket,
        Key=job.source_key,
        UploadId=job.upload_id,
        MultipartUpload={
            "Parts": [{"PartNumber": p.partNumber, "ETag": p.etag} for p in body.parts]
        },
    )
    # SP-58 Tâche 5 (GAP-73/GAP-11) : la taille finale n'est connue qu'après
    # complete_multipart_upload (l'objet n'existe pas avant) — head_object
    # est le seul moyen de l'apprendre, même patron que confirm_attachment
    # (app/attachments/routes.py). Nettoyage best-effort si le quota est
    # dépassé : un tileset qui n'ira jamais plus loin (le job reste
    # "pending", jamais "finalizing") ne doit pas laisser d'objet orphelin.
    enforce_storage_quota(session, s3, tenant_id=user.tenant_id, bucket=bucket, key=job.source_key)
    # Le job reste "pending" : seul le worker fait `pending -> finalizing`
    # (REV-295, transition conditionnelle) — la faire ici bloquerait la tâche.
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tileset3d.upload_complete",
        object_type="tileset3d_job",
        object_id=job.id,
        payload={},
    )
    # Commit avant de déférer : même raison que app.ingestion.routes.create_upload_job.
    session.commit()
    try:
        defer_task(job.id, user.tenant_id)
    except HTTPException:  # 503 : file indisponible, le job n'est pas laissé orphelin
        repo.mark_enqueue_failed(session, job_id=job.id)
        session.commit()
        raise


@router.get("/tileset3d/uploads/{job_id}", response_model=Tileset3DJobStatus)
def get_tileset3d_upload_job(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> Tileset3DJobStatus:
    job = repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    # Lisible par son initiateur ou un porteur de data.manage (patron d'ingestion, c01-012).
    if job is None or (
        job.created_by != user.id and not has_privilege(session, user, Privilege.DATA_MANAGE.value)
    ):
        raise ApiError(404, ErrorCode.JOB_NOT_FOUND, "job not found")
    return Tileset3DJobStatus(status=job.status, errorMessage=job.error_message, itemId=job.item_id)


@router.get("/tileset3d/{item_id}/{path:path}")
def read_tileset3d_entry(
    item_id: str,
    path: str,
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_tileset3d_bucket),
) -> Response:
    if not can_read_item(session, user, guest, item_id):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")
    now = time.monotonic()
    with _proxy_lock:
        hit = _source_key_cache.get(item_id)
    if hit is not None and hit[2] > now:
        source_key, tileset_json_path = hit[0], hit[1]
    else:
        config = configs_repo.get_config_by_item(session, item_id)
        if config is None or config.config.tileset3d is None:
            raise ApiError(404, ErrorCode.TILESET_NOT_FOUND, "tileset not found")
        source_key = config.config.tileset3d.sourceKey
        tileset_json_path = config.config.tileset3d.tilesetJsonPath
        with _proxy_lock:
            _source_key_cache[item_id] = (
                source_key,
                tileset_json_path,
                now + _SOURCE_KEY_TTL_SECONDS,
            )
    # AUD-054 : zip à dossier racine — les chemins demandés (relatifs au tileset.json)
    # sont résolus sous ce dossier ; les URI relatives des tuiles restent valides.
    base = tileset_json_path.rpartition("/")[0]
    entry_name = f"{base}/{path}" if base else path
    # Autorisation faite, aucune lecture DB ne suit : on rend la connexion avant le flux S3.
    session.commit()

    # L'entrée est servie en flux : les tranches partent vers la réponse ASGI
    # au fur et à mesure, l'entrée décompressée n'est jamais matérialisée
    # entièrement dans le processus (au plus une tranche de _READ_CHUNK_BYTES
    # à la fois). Tout ce qui peut encore devenir un statut HTTP propre est
    # fait AVANT de construire la StreamingResponse : une fois le flux
    # commencé, les en-têtes sont partis et plus aucun code de statut n'est
    # négociable.
    max_bytes = _max_proxy_read_bytes()
    try:
        zf = _cached_zip(s3, bucket, source_key)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        # Archive stockée corrompue/tronquée (BadZipFile), entrée chiffrée
        # (RuntimeError « File is encrypted ») ou méthode de compression non
        # supportée (NotImplementedError) : réponse propre plutôt qu'un 500
        # non typé du gestionnaire par défaut de FastAPI.
        raise ApiError(422, ErrorCode.CANNOT_READ_ENTRY, "cannot read entry") from exc

    try:
        # `file_size` du répertoire central est le plafond que zipfile
        # applique lui-même à la décompression : une entrée qui le SUR-déclare
        # rend moins d'octets, une entrée qui le SOUS-déclare est tronquée
        # puis échoue le contrôle CRC (BadZipFile). Le comparer au plafond de
        # service permet donc de rendre un 413 propre avant d'avoir décompressé
        # le moindre octet, plutôt qu'en cours de flux.
        info = zf.getinfo(entry_name)
        entry = zf.open(entry_name)
    except KeyError as exc:
        raise ApiError(404, ErrorCode.ENTRY_NOT_FOUND, "entry not found") from exc
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ApiError(422, ErrorCode.CANNOT_READ_ENTRY, "cannot read entry") from exc

    if info.file_size > max_bytes:
        entry.close()
        raise ApiError(413, ErrorCode.ENTRY_TOO_LARGE, "entry too large")

    try:
        # Première tranche lue synchronement : c'est elle qui déclenche la
        # décompression réelle, donc les erreurs d'archive détectables tôt
        # (CRC d'une entrée courte, méthode non supportée) redeviennent un 422
        # propre au lieu d'un flux coupé en plein vol.
        first_chunk = entry.read(_READ_CHUNK_BYTES)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        entry.close()
        raise ApiError(422, ErrorCode.CANNOT_READ_ENTRY, "cannot read entry") from exc
    except BaseException:
        entry.close()
        raise

    def _iter_entry():
        total = len(first_chunk)
        try:
            yield first_chunk
            while True:
                chunk = entry.read(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    # Inatteignable tant que zipfile borne sa décompression sur
                    # `file_size` (déjà comparé au plafond ci-dessus) : filet de
                    # sécurité. Les en-têtes sont déjà partis, il n'y a plus de
                    # 413 possible — on coupe la connexion et on trace.
                    logger.error(
                        "tileset3d : entrée %s (item %s) dépasse %d octets en cours de flux",
                        path,
                        item_id,
                        max_bytes,
                    )
                    raise RuntimeError("tileset3d entry exceeded the proxy read cap mid-stream")
                yield chunk
        finally:
            entry.close()

    return StreamingResponse(
        _iter_entry(),
        media_type=_content_type_for(path),
        headers={
            "Cache-Control": "private, max-age=3600",
            # Taille déclarée et déjà validée (<= max_bytes ci-dessus) : une
            # corruption CRC détectée en cours de flux (cf. commentaire de
            # _iter_entry) coupe la connexion avant d'avoir tout émis. Avec ce
            # Content-Length, tout client/proxy HTTP peut détecter ce
            # short-read sans ambiguïté au lieu d'accepter silencieusement un
            # corps tronqué (revue finale, round 3, Important).
            "Content-Length": str(info.file_size),
        },
    )
