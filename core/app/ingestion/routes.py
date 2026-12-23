# SPDX-License-Identifier: Apache-2.0
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app import idempotency
from app.antivirus import file_chunks, scan_or_reject
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collections.repository import get_access_facts
from app.collections.routes import get_readable_collection
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ingestion import repository as repo
from app.ingestion.parsers import (
    IngestionParseError,
    _is_geoparquet_from_bytes,
    list_layers,
    list_xlsx_sheets,
    read_jsonlines_header_fields,
    read_parquet_header_fields,
    read_xlsx_header_fields,
    read_xml_header_fields,
)
from app.ingestion.schemas import (
    IngestionJobCreate,
    IngestionJobCreated,
    IngestionJobStatus,
    InspectRequest,
    InspectResponse,
    LayerInfoOut,
    PresignRequest,
    PresignResponse,
)
from app.ingestion.storage import (
    ObjectTooLarge,
    download_object_head,
    download_object_to_file,
    ensure_uploads_bucket,
    generate_presigned_put_url,
    max_upload_bytes,
)
from app.ingestion.tasks import run_ingestion_task
from app.items.models import Item
from app.jobs.enqueue import enqueue
from app.quotas.service import check_quota_or_raise, enforce_storage_quota
from app.roles.guards import RequirePrivilege, has_privilege, require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.users.models import User

router = APIRouter()


def get_s3_client():  # overridé dans main.py quand S3_* est configuré
    raise RuntimeError("S3 client dependency not configured")


def get_uploads_bucket() -> str:
    return get_settings().s3_uploads_bucket


# L'App procrastinate est ouverte dans le lifespan de l'API (`open_sync_defer`, app.main) :
# plus d'`AppNotOpen` en fonctionnement normal. `enqueue()` réessaie puis lève un 503 ;
# un job `pending` au defer perdu est repris par `sweep_ingestion_jobs_task` (piège n°14).
def get_task_deferrer() -> Callable[[str, str], None]:
    def deferrer(job_id: str, tenant_id: str) -> None:
        enqueue(run_ingestion_task, job_id=job_id, tenant_id=tenant_id)

    return deferrer


def _check_upload_key(user: User, key: str) -> None:
    """Jumelle de la validation de clé terrain3d (AUD-151, REV-403) : sous le préfixe du tenant
    de l'appelant, sans segment vide ni `..`."""
    parts = key.split("/")
    if parts[0] != user.tenant_id or len(parts) < 2 or any(p in ("", "..") for p in parts):
        raise ApiError(400, ErrorCode.INVALID_UPLOAD_KEY, "invalid upload key")


@router.post(
    "/uploads/presign",
    response_model=PresignResponse,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
)
def presign_upload(
    body: PresignRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_uploads_bucket),
) -> PresignResponse:
    ensure_uploads_bucket(s3, bucket, expire_days=7)
    if body.size > max_upload_bytes():
        raise ApiError(413, ErrorCode.FILE_TOO_LARGE, "file too large")
    key = f"{user.tenant_id}/{uuid.uuid4().hex}-{body.filename}"
    url = generate_presigned_put_url(
        s3, bucket=bucket, key=key, content_type=body.contentType, content_length=body.size
    )
    return PresignResponse(uploadUrl=url, key=key)


@router.post(
    "/uploads/inspect",
    response_model=InspectResponse,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
)
def inspect_upload(
    body: InspectRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_uploads_bucket),
) -> InspectResponse:
    _check_upload_key(user, body.key)
    # Suivi revue t3 : copie sur disque comme l'import (jamais 512 Mo en mémoire) ; le
    # répertoire disparaît à la sortie du bloc, erreur comprise.
    with tempfile.TemporaryDirectory(prefix="inspect-") as workdir:
        try:
            if body.filename.lower().endswith(".jsonl"):
                # REV-268 : JSON Lines n'est inspecté que sur ses premières lignes.
                head = download_object_head(
                    s3, bucket=bucket, key=body.key, max_bytes=max_upload_bytes()
                )
            else:
                path = download_object_to_file(
                    s3,
                    bucket=bucket,
                    key=body.key,
                    dest=Path(workdir) / "source",  # nom fixe : le format vient de `filename`
                    max_bytes=max_upload_bytes(),
                )
        except ObjectTooLarge as exc:
            raise ApiError(413, ErrorCode.UPLOAD_TOO_LARGE, str(exc)) from exc
        except ClientError as exc:
            raise ApiError(404, ErrorCode.OBJET_INTROUVABLE, "objet introuvable") from exc
        if body.filename.lower().endswith(".jsonl"):
            # REV-451 : seule une tête est lue ici ; le fichier entier est analysé par le worker.
            try:
                fields = read_jsonlines_header_fields(head)
            except IngestionParseError as exc:
                raise ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc)) from exc
            return InspectResponse(layers=[], fields=fields)
        # REV-451 : analysé avant tout parseur ; positif = source supprimée.
        scan_or_reject(
            file_chunks(path),
            discard=lambda: s3.delete_object(Bucket=bucket, Key=body.key),
        )
        return _inspect(body, path)


def _inspect(body: InspectRequest, content: Path) -> InspectResponse:
    if body.filename.lower().endswith(".xlsx"):
        try:
            if body.layerName is not None:
                fields = read_xlsx_header_fields(content, sheet_name=body.layerName)
                return InspectResponse(layers=[], fields=fields)
            sheets = list_xlsx_sheets(content)
            if len(sheets) > 1:
                return InspectResponse(
                    layers=[
                        LayerInfoOut(
                            name=s.name, featureCount=s.feature_count, geometryType=s.geometry_type
                        )
                        for s in sheets
                    ]
                )
            fields = read_xlsx_header_fields(content)
        except IngestionParseError as exc:
            raise ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc)) from exc
        return InspectResponse(layers=[], fields=fields)
    if body.filename.lower().endswith(".parquet"):
        try:
            if _is_geoparquet_from_bytes(content):
                return InspectResponse(layers=[], fields=None)
            fields = read_parquet_header_fields(content)
        except IngestionParseError as exc:
            raise ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc)) from exc
        return InspectResponse(layers=[], fields=fields)
    if body.filename.lower().endswith(".xml"):
        try:
            fields = read_xml_header_fields(content)
        except IngestionParseError as exc:
            raise ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc)) from exc
        return InspectResponse(layers=[], fields=fields)
    try:
        layers = list_layers(content, body.filename)
    except ValueError as exc:
        raise ApiError(400, ErrorCode.INGESTION_INVALID_REQUEST, str(exc)) from exc
    except IngestionParseError as exc:
        raise ApiError(422, ErrorCode.INGESTION_PARSE_ERROR, str(exc)) from exc
    return InspectResponse(
        layers=[
            LayerInfoOut(
                name=layer.name, featureCount=layer.feature_count, geometryType=layer.geometry_type
            )
            for layer in layers
        ]
    )


@router.post(
    "/uploads",
    response_model=IngestionJobCreated,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
)
def create_upload_job(
    body: IngestionJobCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias=idempotency.HEADER, max_length=128),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_uploads_bucket),
) -> IngestionJobCreated:
    # SP-42, correctif 1 (F-securite-autorisation-01) : ce job exécute du DDL
    # (création de table PostGIS) au worker — réservé à data.manage, comme
    # POST /collections/empty (Créateur l'a, Lecteur non).
    # SP-42, revue de la dernière passe de correctifs (point 5, Important) :
    # app.ingestion.importer::import_job crée AUSSI un
    # Item(resource_type="map") + Config(kind="map") pour afficher le
    # résultat (app.roles.kind_registry::privilege_for_kind mappe "map" sur
    # maps.manage) — la garde ci-dessus ne couvrait que la moitié de ce que
    # cette route crée réellement.
    if body.collectionId is None:
        require_privilege(session, user, Privilege.MAPS_MANAGE.value)
    else:
        # ARC-13 : un ajout n'écrit que des entités — droit d'écriture sur la collection
        # (404 si elle n'est pas lisible, 403 sinon), revérifié par le worker à l'exécution.
        col = get_readable_collection(session, user, body.collectionId)
        if not col.editable or not can(
            session,
            user_id=user.id,
            action="write",
            item=get_access_facts(col),
            kind="collection",
            actor_is_admin=user.acts_as_admin(),
        ):
            raise ApiError(403, ErrorCode.WRITE_ACCESS_REQUIRED, "write access required")
    # La clé est censée venir du présigné (/uploads/presign), qui la préfixe
    # toujours par le tenant de l'appelant — un client qui en soumet une
    # sous le préfixe d'un AUTRE tenant (deviné, réutilisé depuis une fuite,
    # etc.) ferait sinon lire par le worker un objet S3 hors de son tenant
    # (confused deputy) sous son propre job/collection/tenant courant.
    _check_upload_key(user, body.key)
    # Z04 : un rejeu avec la même clé retrouve le job d'origine au lieu du 409 ci-dessous.
    claimed, replay = idempotency.begin(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        scope="upload",
        raw_key=idempotency_key,
        request=body.model_dump(mode="json"),
    )
    if replay is not None:
        idempotency.mark_replay(response)
        return IngestionJobCreated(**replay)
    if repo.key_in_use(session, tenant_id=user.tenant_id, key=body.key):
        # Jumelle terrain3d (AUD-151) : un job supprime sa source ; rejouer la clé d'un autre
        # job ferait lire/supprimer son objet.
        raise ApiError(409, ErrorCode.UPLOAD_KEY_ALREADY_USED, "upload key already used")
    if body.collectionId is None:
        # REV-282d : échec rapide à la création du job (le worker les recontrôle). Après la
        # réservation Z04 : un rejeu n'est pas refusé par le quota que son propre job a consommé.
        check_quota_or_raise(session, tenant_id=user.tenant_id, kind="collections")
        check_quota_or_raise(session, tenant_id=user.tenant_id, kind="items")
    # SP-58 Tâche 5 (GAP-73/GAP-11) : cette route ne connaissait jusqu'ici
    # pas la taille de l'objet déjà téléversé (upload direct présigné) —
    # head_object est le seul moyen de l'apprendre, même patron que
    # confirm_attachment/create_terrain3d_upload. Avant la création du job
    # (fail fast, pas de ligne orpheline).
    enforce_storage_quota(session, s3, tenant_id=user.tenant_id, bucket=bucket, key=body.key)
    job = repo.create_job(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        source_key=body.key,
        filename=body.filename,
        collection_title=body.collectionTitle,
        lat_field=body.latField,
        lon_field=body.lonField,
        layer_name=body.layerName,
        wkt_field=body.wktField,
        geometry_mode=body.geometryMode,
        target_collection_id=body.collectionId,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="ingestion.job_create",
        object_type="ingestion_job",
        object_id=job.id,
        payload={"filename": body.filename, "collectionTitle": body.collectionTitle},
    )
    idempotency.record(session, claimed, {"jobId": job.id})
    # Commit avant de déférer : procrastinate insère la tâche via sa propre
    # connexion, hors de cette transaction SQLAlchemy — un worker pourrait la
    # ramasser avant le commit implicite de fin de requête et ne pas trouver
    # la ligne ingestion_jobs (job "zombie", l'inverse du critère
    # d'acceptation SP-6a). Commit explicite ici pour que la ligne soit
    # visible avant que la tâche n'existe.
    session.commit()
    try:
        defer_task(job.id, user.tenant_id)
    except HTTPException:  # 503 : file indisponible, le job n'est pas laissé orphelin
        repo.mark_enqueue_failed(session, job_id=job.id)
        idempotency.release(session, claimed)
        session.commit()
        raise
    return IngestionJobCreated(jobId=job.id)


def _visible_job(session: Session, user: User, job_id: str):
    job = repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    # REV-010 : le tenant seul ne suffit pas à autoriser la lecture — le
    # statut/message d'erreur d'un job d'import est visible par son auteur,
    # ou par tout porteur de data.manage (même patron d'exception que les
    # autres surfaces de cette route, réservées à data.manage/maps.manage).
    if job is None or (
        job.created_by != user.id and not has_privilege(session, user, Privilege.DATA_MANAGE.value)
    ):
        raise ApiError(404, ErrorCode.JOB_NOT_FOUND, "job not found")
    return job


def _job_status(session: Session, job) -> IngestionJobStatus:
    item = session.get(Item, job.item_id) if job.item_id else None
    return IngestionJobStatus(
        status=job.status,
        errorMessage=job.error_message,
        collectionId=job.collection_id,
        itemId=job.item_id,
        itemResourceType=item.resource_type if item is not None else None,
        report=job.report,
    )


@router.post("/uploads/{job_id}/cancel", response_model=IngestionJobStatus)
def cancel_upload_job(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_uploads_bucket),
) -> IngestionJobStatus:
    """D6 : annule un import. `pending` -> `cancelled` (source supprimée) ; `running`
    -> `cancel_requested` (le worker s'arrête avant l'import, sinon l'import
    s'achève). Même autorisation que la lecture ; idempotent ; 409 si terminé."""
    job = _visible_job(session, user, job_id)
    if job.status in ("cancelled", "cancel_requested"):
        return _job_status(session, job)
    if job.status in ("done", "error"):
        raise ApiError(
            409, ErrorCode.JOB_IS_CANNOT_BE_CANCELLED, f"job is {job.status}, cannot be cancelled"
        )
    new_status = repo.request_cancel(session, job_id=job_id)
    if new_status is None:  # terminé entre la lecture et l'UPDATE : rien annulé, pas d'audit
        session.rollback()
        raise ApiError(
            409,
            ErrorCode.JOB_ALREADY_FINISHED_CANNOT_BE_CANCELLED,
            "job already finished, cannot be cancelled",
        )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="ingestion.cancel",
        object_type="ingestion_job",
        object_id=job_id,
        payload={"status": new_status},
    )
    session.commit()
    if new_status == "cancelled":
        try:  # best-effort : la source n'a plus d'utilité, le filet est l'expiration S3
            s3.delete_object(Bucket=bucket, Key=job.source_key)
        except Exception:
            pass
    session.refresh(job)
    return _job_status(session, job)


@router.get("/uploads/{job_id}", response_model=IngestionJobStatus)
def get_upload_job(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> IngestionJobStatus:
    job = _visible_job(session, user, job_id)
    return _job_status(session, job)
