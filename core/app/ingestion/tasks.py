# SPDX-License-Identifier: Apache-2.0
"""Tâche procrastinate (SP-6a) : orchestre téléchargement S3 → pipeline
d'import (app.ingestion.importer.run_import) → mise à jour du statut du job.
Toute erreur (parsing ou inattendue) marque le job "error", jamais de job
bloqué en pending/running ("zombie", critère d'acceptation SP-6a).
L'instance procrastinate.App vit dans app.jobs (SP-7 Task 1) — partagée avec
les tâches d'embedding d'app.items/app.collections."""

import logging
import tempfile
from pathlib import Path

from app.antivirus import AntivirusUnavailable, InfectedFile, scan_file
from app.auth.dependency import is_read_only_mode
from app.db import request_scoped_session
from app.ingestion import repository as ingestion_repo
from app.ingestion.importer import run_append, run_import
from app.ingestion.models import IngestionJob
from app.ingestion.parsers import IngestionParseError
from app.ingestion.storage import (
    ObjectTooLarge,
    download_object_to_file,
    make_s3_client,
    max_upload_bytes,
)
from app.job_errors import INTERNAL_ERROR_MESSAGE, public_error
from app.jobs import app
from app.jobs.common import notify_best_effort, session_factory
from app.quotas.service import QuotaExceededError
from app.settings import get_settings
from app.users.models import User

logger = logging.getLogger(__name__)


def _notify(
    session_factory_fn,
    *,
    tenant_id: str,
    created_by: str,
    status: str,
    item_id: str | None,
    item_resource_type: str | None = None,
    collection_title: str,
    error: str | None = None,
) -> None:
    """Écrit la notification in-app de fin de job — best-effort, jamais
    bloquant (cf. app.jobs.common.notify_best_effort). SP-43 Tâche 6 :
    `created_by` est déjà résolu par l'appelant (lu sur le job, pas de
    résolution owner à faire ici) — délégation directe, sans wrapper
    try/except local (l'isolation est entièrement portée par
    notify_best_effort)."""
    notify_best_effort(
        session_factory_fn,
        tenant_id=tenant_id,
        recipient_user_id=created_by,
        kind="ingestion",
        status=status,
        item_id=item_id,
        item_resource_type=item_resource_type,
        item_title=collection_title,
        error=error,
    )


def _make_s3_client_from_env():
    return make_s3_client(
        endpoint_url=get_settings().required("s3_endpoint_url"),
        access_key=get_settings().required("s3_access_key"),
        secret_key=get_settings().required("s3_secret_key"),
    )


def _uploads_bucket() -> str:
    return get_settings().s3_uploads_bucket


_USER_ERRORS = (
    IngestionParseError,
    ObjectTooLarge,
    QuotaExceededError,
    InfectedFile,
    AntivirusUnavailable,
)


def _delete_source(s3, key: str) -> None:
    try:
        s3.delete_object(Bucket=_uploads_bucket(), Key=key)
    except Exception:  # best-effort : l'import a réussi, le filet est l'expiration S3
        logger.warning("ingestion : source %s non supprimée", key, exc_info=True)


@app.task(queue="ingestion")
def run_ingestion_task(job_id: str, tenant_id: str) -> None:
    factory = session_factory()

    # Toujours liés avant le premier bloc protégé : si get_job/mark_running
    # lève avant leur affectation réelle (ligne ~78), le handler générique
    # `except Exception` plus bas doit pouvoir les lire sans UnboundLocalError
    # (ce que la valeur None encode alors : « destinataire inconnu »).
    created_by: str | None = None
    collection_title: str | None = None
    # DATA-17 : source copiée en flux sur le disque du worker, jamais en mémoire ; dossier
    # supprimé dans le `finally` quoi qu'il arrive (succès, annulation, erreur).
    workdir: tempfile.TemporaryDirectory[str] | None = None

    try:
        with request_scoped_session(factory) as session:
            job = ingestion_repo.get_job(session, tenant_id=tenant_id, job_id=job_id)
            if job is None:
                logger.error("ingestion job %s introuvable (tenant %s)", job_id, tenant_id)
                return
            if not ingestion_repo.mark_running(session, job_id=job_id):
                logger.warning("ingestion job %s non prenable (déjà pris ou terminé)", job_id)
                return
            (
                filename,
                source_key,
                collection_title,
                lat_field,
                lon_field,
                layer_name,
                wkt_field,
                geometry_mode,
                created_by,
                target_collection_id,
            ) = (
                job.filename,
                job.source_key,
                job.collection_title,
                job.lat_field,
                job.lon_field,
                job.layer_name,
                job.wkt_field,
                job.geometry_mode,
                job.created_by,
                job.target_collection_id,
            )

        s3 = _make_s3_client_from_env()
        workdir = tempfile.TemporaryDirectory(prefix="ingest-")
        content = download_object_to_file(
            s3,
            bucket=_uploads_bucket(),
            key=source_key,
            dest=Path(workdir.name) / "source",  # nom fixe : le format vient de `filename`
            max_bytes=max_upload_bytes(),
        )
        try:  # REV-451 : analyse avant tout parseur ; positif = source supprimée
            scan_file(content)
        except InfectedFile:
            _delete_source(s3, source_key)
            raise
        with request_scoped_session(factory) as session:
            # D6 : annulation demandée pendant le téléchargement — dernier point
            # d'arrêt avant l'import (transaction non interruptible, collection créée).
            if ingestion_repo.is_cancel_requested(session, job_id=job_id):
                ingestion_repo.mark_cancelled(session, job_id=job_id)
                cancelled = True
            else:
                cancelled = False
        if cancelled:
            logger.info("ingestion job %s annulé avant l'import", job_id)
            _delete_source(s3, source_key)
            return
        if target_collection_id is not None:  # ARC-13 : ajout + rapport de rejet
            with request_scoped_session(factory) as session:
                author = session.get(User, created_by)
                if author is None or not author.is_active:  # SEC-05
                    raise IngestionParseError("auteur de l'import introuvable")
                report = run_append(
                    session,
                    tenant_id=tenant_id,
                    user=author,
                    collection_id=target_collection_id,
                    filename=filename,
                    content=content,
                    lat_field=lat_field,
                    lon_field=lon_field,
                    layer_name=layer_name,
                    wkt_field=wkt_field,
                    geometry_mode=geometry_mode,
                )
            _delete_source(s3, source_key)
            with request_scoped_session(factory) as session:
                ingestion_repo.mark_done(
                    session,
                    job_id=job_id,
                    collection_id=target_collection_id,
                    item_id=None,
                    report=report,
                )
            _notify(
                factory,
                tenant_id=tenant_id,
                created_by=created_by,
                status="success",
                item_id=None,
                collection_title=collection_title,
            )
            return
        with request_scoped_session(factory) as session:
            result = run_import(
                session,
                tenant_id=tenant_id,
                created_by=created_by,
                filename=filename,
                content=content,
                collection_title=collection_title,
                lat_field=lat_field,
                lon_field=lon_field,
                layer_name=layer_name,
                wkt_field=wkt_field,
                geometry_mode=geometry_mode,
            )
        _delete_source(s3, source_key)  # P26.06 : la source ne reste pas comptée à vie
        with request_scoped_session(factory) as session:
            ingestion_repo.mark_done(
                session,
                job_id=job_id,
                collection_id=result.collection_id,
                item_id=result.item_id,
            )
        _notify(
            factory,
            tenant_id=tenant_id,
            created_by=created_by,
            status="success",
            item_id=result.item_id,
            item_resource_type=result.item_resource_type,
            collection_title=collection_title,
        )
    except _USER_ERRORS as exc:
        # le message utilisateur est volontairement expurgé (P28.03) : le
        # détail GDAL (cause chaînée) reste dans les logs serveur.
        logger.warning("ingestion job %s refusé : %s", job_id, exc, exc_info=True)
        user_msg = public_error(exc, user_errors=_USER_ERRORS)
        with request_scoped_session(factory) as session:
            ingestion_repo.mark_error(session, job_id=job_id, error_message=user_msg)
        _notify(
            factory,
            tenant_id=tenant_id,
            created_by=created_by,
            status="failure",
            item_id=None,
            collection_title=collection_title,
            error=user_msg,
        )
    except Exception:  # toute erreur inattendue finit "error", jamais zombie
        logger.exception("ingestion job %s : erreur inattendue", job_id)
        with request_scoped_session(factory) as session:
            ingestion_repo.mark_error(session, job_id=job_id, error_message=INTERNAL_ERROR_MESSAGE)
        # created_by/collection_title restent None si l'échec a eu lieu avant
        # get_job/mark_running (cf. init en tête de fonction) : pas de
        # destinataire connu, donc pas de notification à écrire — le statut
        # du job est déjà marqué "error" ci-dessus, best-effort préservé.
        if created_by is not None:
            _notify(
                factory,
                tenant_id=tenant_id,
                created_by=created_by,
                status="failure",
                item_id=None,
                collection_title=collection_title or "",
                error=INTERNAL_ERROR_MESSAGE,
            )
        else:
            logger.info("ingestion job %s : notification ignorée (destinataire inconnu)", job_id)
    finally:
        if workdir is not None:
            workdir.cleanup()


@app.periodic(cron="*/15 * * * *")
@app.task(queue="ingestion", queueing_lock="sweep_ingestion_jobs_task")
def sweep_ingestion_jobs_task(timestamp: int) -> None:
    """Réclame les ingestion_jobs restés "running" (worker tué en cours
    d'import, aucun autre mécanisme ne les détectait avant — GAP-56.3,
    SP-49). Cron aligné sur le balayage harvest existant (*/15) : l'ingestion
    n'a pas de contrainte de fraîcheur aussi serrée que les balayages */5
    (pipelines/alertes/rapports)."""
    if is_read_only_mode():
        logger.info("mode lecture seule : réclamation des jobs ingestion ignorée")
        return
    factory = session_factory()
    with request_scoped_session(factory) as session:
        reclaimed_ids = ingestion_repo.reclaim_stuck_jobs(session)
        # tenant_id/created_by/collection_title lus AVANT de sortir du bloc
        # de session (même discipline que run_ingestion_task) : les objets
        # ORM ne sont plus utilisables une fois la session fermée.
        jobs_for_notify = [
            (job.tenant_id, job.created_by, job.collection_title)
            for job_id in reclaimed_ids
            if (job := session.get(IngestionJob, job_id)) is not None
        ]
        session.commit()
    for tenant_id, created_by, collection_title in jobs_for_notify:
        _notify(
            factory,
            tenant_id=tenant_id,
            created_by=created_by,
            status="failure",
            item_id=None,
            collection_title=collection_title,
            error="ingestion timed out (worker crashed or hung)",
        )
