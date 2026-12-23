# SPDX-License-Identifier: Apache-2.0
"""Export asynchrone d'une collection (REV-283e) : relit les entités par pages
keyset sous `rls_scope` (rôle masqué si `job.masked`, GAP-22), sérialise,
téléverse dans le bucket des exports, notifie (best-effort, bloc séparé du
commit de statut — SP-39). Toute erreur finit `failed`, jamais zombie."""

import logging
import tempfile
from contextlib import ExitStack
from pathlib import Path

from app.analytics.duckdb_conn import open_spatial_connection
from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    StreamingFeatureWriter,
    export_filename,
    export_job_max,
    features_to_format,
)
from app.auth.dependency import is_read_only_mode
from app.collections import repository as collections_repo
from app.collections.access import get_collection_for_read
from app.collections.introspection import hide_sensitive_columns
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import may_read_sensitive
from app.dataexport import repository as repo
from app.dataexport.models import CollectionExportJob
from app.db import request_scoped_session
from app.features import repository as features_repo
from app.features.repository import FilterError
from app.features.rls import rls_scope
from app.ingestion.storage import ensure_uploads_bucket, make_s3_client
from app.job_errors import public_error
from app.jobs import app
from app.jobs.common import notify_best_effort, session_factory
from app.jobs.enqueue import enqueue
from app.settings import get_settings
from app.sharing.geo_limits import resolve_geo_limits
from app.users.models import User

logger = logging.getLogger(__name__)

PAGE_SIZE = 1000


def exports_bucket() -> str:
    return get_settings().s3_exports_bucket


def s3_client_from_env():
    return make_s3_client(
        endpoint_url=get_settings().required("s3_endpoint_url"),
        access_key=get_settings().required("s3_access_key"),
        secret_key=get_settings().required("s3_secret_key"),
    )


def _build_file(factory, job, scratch: Path) -> tuple[Path | bytes, str, str]:
    """(fichier ou contenu, nom de fichier, titre de collection). Lève sur toute anomalie.

    REV-324 : CSV et GeoJSON sont écrits page par page dans `scratch` (mémoire
    O(page), téléversement multipart disque→S3). GPKG et XLSX restent en mémoire
    (non streamables sans bibliothèque supplémentaire) : leur plafond
    `CORE_EXPORT_JOB_MAX` est le garde-fou."""
    # ExitStack : `sink` est fermé même si la boucle de pages lève.
    with request_scoped_session(factory) as session, ExitStack() as stack:
        user = session.get(User, job.requested_by)
        if user is None or not user.is_active:  # SEC-05
            raise LookupError("requesting user not found")
        col = collections_repo.get_collection(
            session, tenant_id=job.tenant_id, collection_id=job.collection_id
        )
        if col is None:
            raise LookupError("collection not found")
        # can() revérifié à l'exécution : un droit retiré entre-temps = échec.
        get_collection_for_read(session, user, job.collection_id)
        info = introspect_table(session, col.table_name)
        # GAP-22 : verdict recalculé à l'exécution (comme alerts/pipelines) — le
        # privilège a pu être retiré depuis la création ; jamais moins strict.
        masked = job.masked or not may_read_sensitive(session, user, col)
        if masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        # GAP-27 : limites recalculées à l'exécution, comme le verdict de masquage.
        geo_limits = resolve_geo_limits(session, tenant_id=user.tenant_id, user_id=user.id)
        q = job.query or {}
        bbox = tuple(q["bbox"]) if q.get("bbox") else None
        job_max = export_job_max(job.format)
        features: list[dict] = []
        total = 0
        cursor = None
        sink = writer = None
        if job.format in ("csv", "geojson"):
            sink = stack.enter_context(scratch.open("w", encoding="utf-8", newline=""))
            writer = StreamingFeatureWriter(
                sink, format=job.format, with_geometry=info.geometry_column is not None
            )
        while True:
            with rls_scope(session, job.tenant_id, masked=masked, geo_limits=geo_limits):
                page = features_repo.select_features(
                    session,
                    info,
                    limit=PAGE_SIZE,
                    offset=0,
                    bbox=bbox,
                    geom_intersects=q.get("geomIntersects"),
                    filters=q.get("filters") or None,
                    after=cursor,
                    count_mode="none",
                )
            if writer is not None:
                writer.write(page.features)
            else:
                features.extend(page.features)
            total += len(page.features)
            if total > job_max:
                raise ValueError(f"too many entities matched (max {job_max}), refine your filters")
            cursor = page.next_cursor
            if cursor is None:
                break
        if writer is not None:
            writer.close()
        title = col.title
    if writer is not None:
        return scratch, export_filename(title, format=job.format), title
    # ponytail: gpkg/xlsx/parquet/fgb en mémoire, plafonnés par CORE_EXPORT_JOB_MAX ; passer en flux
    # si ces formats dépassent la RAM du worker.
    if job.format == "gpkg":
        conn = open_spatial_connection()
        try:
            content = features_to_format(features, format=job.format, conn=conn)
        finally:
            conn.close()
    else:
        content = features_to_format(features, format=job.format)
    return content, export_filename(title, format=job.format), title


def _notify(factory, job, *, title: str, status: str, error: str | None = None) -> None:
    if (job.query or {}).get("reportItemId"):
        # K04 : export d'un rapport XLSX, notifié en kind="report" par app.reports.jobs (jumelle
        # du page_id d'app.export.jobs) — jamais deux notifications pour le même événement.
        return
    notify_best_effort(
        factory,
        tenant_id=job.tenant_id,
        recipient_user_id=job.requested_by,
        kind="data_export",
        status=status,
        item_id=None,
        item_resource_type=None,
        item_title=title,
        error=error,
    )


@app.task(queue="dataexport")
def run_collection_export(job_id: str, tenant_id: str) -> None:
    factory = session_factory()
    with request_scoped_session(factory) as session:
        job = repo.get_job(session, job_id, tenant_id)
        if job is None:
            logger.error("collection export job %s introuvable (tenant %s)", job_id, tenant_id)
            return
        if not repo.mark_running(session, job_id):
            logger.warning("collection export job %s non prenable", job_id)
            return
        session.expunge(job)
    title = job.collection_id
    try:
        with tempfile.TemporaryDirectory(prefix="dataexport-") as tmp:
            content, filename, title = _build_file(factory, job, Path(tmp) / "out")
            key = f"{tenant_id}/data-exports/{job_id}.{job.format}"
            bucket = exports_bucket()
            s3 = s3_client_from_env()
            ensure_uploads_bucket(s3, bucket)
            if isinstance(content, Path):  # boto3 upload_file : multipart disque -> S3
                s3.upload_file(
                    Filename=str(content),
                    Bucket=bucket,
                    Key=key,
                    ExtraArgs={"ContentType": EXPORT_MEDIA_TYPES[job.format]},
                )
            else:
                s3.put_object(
                    Bucket=bucket, Key=key, Body=content, ContentType=EXPORT_MEDIA_TYPES[job.format]
                )
            with request_scoped_session(factory) as session:
                done = repo.mark_done(session, job_id, result_key=key, filename=filename)
            if not done:  # repris en `failed` pendant l'envoi : l'objet serait orphelin
                logger.warning(
                    "collection export job %s terminé tardivement, objet supprimé", job_id
                )
                s3.delete_object(Bucket=bucket, Key=key)
                return
    except Exception as exc:
        logger.exception("collection export job %s : échec", job_id)
        msg = public_error(exc, user_errors=(ValueError, LookupError, FilterError))  # AUD-100/172
        with request_scoped_session(factory) as session:
            failed = repo.mark_failed(session, job_id, msg)
        if failed:  # sinon annulé par le demandeur : pas de notification d'échec
            _notify(factory, job, title=title, status="failure", error=msg)
        return
    _notify(factory, job, title=title, status="success")


@app.periodic(cron="*/10 * * * *")
@app.task(queue="dataexport", queueing_lock="sweep_collection_exports_task")
def sweep_collection_exports_task(timestamp: int) -> None:
    """Reprise : `pending` dont le defer a échoué (commit puis defer, piège 14)
    redéférés ; `running` bloqués passés `failed`. mark_running rend un double
    defer inoffensif."""
    if is_read_only_mode():
        return
    factory = session_factory()
    with request_scoped_session(factory) as session:
        reclaimed = [
            job
            for job_id in repo.reclaim_stuck_running(session)
            if (job := session.get(CollectionExportJob, job_id)) is not None
        ]
        pending = repo.stale_pending_ids(session)
        session.commit()
        for job in reclaimed:
            session.expunge(job)
    for job in reclaimed:  # REV-323 B : l'abandon d'un export est notifié
        _notify(factory, job, title=job.collection_id, status="failure", error=job.error)
    for job_id, tenant_id in pending:
        if not enqueue(
            run_collection_export, best_effort=True, attempts=1, job_id=job_id, tenant_id=tenant_id
        ):
            break  # file indisponible : les lignes restantes attendent le tick suivant


@app.periodic(cron="17 * * * *")
@app.task(queue="dataexport", queueing_lock="purge_collection_exports_task")
def purge_expired_exports_task(timestamp: int) -> None:
    """TTL : supprime l'objet S3 puis la ligne des exports terminés expirés.
    Échec S3 = la ligne reste (nouvel essai au prochain passage)."""
    if is_read_only_mode():
        return
    factory = session_factory()
    with request_scoped_session(factory) as session:
        expired = repo.expired_terminal_jobs(session)
    s3 = s3_client_from_env() if any(k for _, k in expired) else None
    for job_id, key in expired:
        try:
            if key:
                s3.delete_object(Bucket=exports_bucket(), Key=key)  # type: ignore[union-attr]
        except Exception:
            logger.exception("collection export %s : suppression S3 impossible", job_id)
            continue
        with request_scoped_session(factory) as session:
            repo.delete_job(session, job_id)
