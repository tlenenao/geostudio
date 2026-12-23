# SPDX-License-Identifier: Apache-2.0
"""Tâche procrastinate : valide le zip complété (S3RangeFile, jamais un
téléchargement complet) et, si valide, crée l'item + le BuilderConfig
résultants. Toute erreur (validation ou inattendue) marque le job "error",
jamais de job bloqué en pending/finalizing ("zombie") — même critère que
app.ingestion.tasks/app.export.jobs."""

import logging

from app.analytics.export import export_job_max
from app.audit.writer import write_audit
from app.collections import repository as collections_repo
from app.collections.introspection import hide_sensitive_columns
from app.collections.introspection_pg import introspect_table
from app.collections.routes import get_collection_for_read
from app.collections.sensitive import may_read_sensitive
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig, Tileset3DPayload
from app.db import request_scoped_session
from app.features import repository as features_repo
from app.features.rls import rls_scope
from app.ingestion.storage import ensure_uploads_bucket, make_s3_client
from app.items import repository as items_repo
from app.job_errors import INTERNAL_ERROR_MESSAGE, public_error
from app.jobs import app
from app.jobs.common import notify_best_effort
from app.jobs.engine import session_factory as common_session_factory
from app.quotas.service import QuotaExceededError, enforce_storage_quota
from app.settings import get_settings
from app.sharing.geo_limits import resolve_geo_limits
from app.tileset3d import repository as tileset3d_repo
from app.tileset3d.buildings import BuildingsTilingError, build_buildings_tileset_zip
from app.tileset3d.storage import S3RangeFile, Tileset3DValidationError, validate_tileset_zip
from app.users.models import User

logger = logging.getLogger(__name__)


def s3_client_from_env():
    return make_s3_client(
        endpoint_url=get_settings().required("s3_endpoint_url"),
        access_key=get_settings().required("s3_access_key"),
        secret_key=get_settings().required("s3_secret_key"),
    )


def _session_factory():
    return common_session_factory()


def _tileset3d_bucket() -> str:
    return get_settings().s3_tileset3d_bucket


def _max_entries() -> int:
    return get_settings().core_tileset3d_max_entries


def _max_total_bytes() -> int:
    return get_settings().core_tileset3d_max_total_bytes


def _max_entry_bytes() -> int:
    return get_settings().core_tileset3d_max_entry_bytes


@app.task(queue="tileset3d")
def finalize_tileset3d_task(job_id: str, tenant_id: str) -> None:
    session_factory = _session_factory()

    with request_scoped_session(session_factory) as session:
        job = tileset3d_repo.get_job(session, tenant_id=tenant_id, job_id=job_id)
        if job is None:
            logger.error("tileset3d job %s introuvable (tenant %s)", job_id, tenant_id)
            return
        source_key, filename, title, created_by = (
            job.source_key,
            job.filename,
            job.title,
            job.created_by,
        )
        if not tileset3d_repo.mark_finalizing(session, job_id=job_id):
            logger.info("tileset3d job %s non démarré : plus en file (REV-295)", job_id)
            return
        session.commit()
    _finalize_claimed(
        session_factory,
        job_id=job_id,
        tenant_id=tenant_id,
        source_key=source_key,
        filename=filename,
        title=title,
        created_by=created_by,
    )


def _finalize_claimed(
    session_factory,
    *,
    job_id: str,
    tenant_id: str,
    source_key: str,
    filename: str,
    title: str,
    created_by: str,
) -> None:
    """Validation + item + config d'un job déjà passé `finalizing` par l'appelant."""

    def _notify_outcome(status: str, item_id: str | None, error: str | None = None) -> None:
        # P20.12 : fin de job notifiée in-app au créateur (best-effort).
        notify_best_effort(
            session_factory,
            tenant_id=tenant_id,
            recipient_user_id=created_by,
            kind="tileset3d",
            status=status,
            item_id=item_id,
            item_resource_type="tileset3d" if item_id else None,
            item_title=title,
            error=error,
        )

    try:
        s3 = s3_client_from_env()
        range_file = S3RangeFile(s3, bucket=_tileset3d_bucket(), key=source_key)
        result = validate_tileset_zip(
            range_file,
            max_entries=_max_entries(),
            max_total_bytes=_max_total_bytes(),
            max_entry_bytes=_max_entry_bytes(),
        )
        with request_scoped_session(session_factory) as session:
            item = items_repo.create_item(
                session,
                tenant_id=tenant_id,
                owner_id=created_by,
                resource_type="tileset3d",
                title=title,
            )
            write_audit(
                session,
                tenant_id=tenant_id,
                actor_id=created_by,
                actor_kind="user",
                action="item.create",
                object_type="item",
                object_id=item.id,
                payload={"title": title, "filename": filename},
            )
            config = BuilderConfig(
                kind="tileset3d",
                tileset3d=Tileset3DPayload(
                    sourceKey=source_key,
                    tilesetJsonPath=result.tileset_json_path,
                    totalBytes=result.total_bytes,
                    entryCount=result.entry_count,
                ),
            )
            configs_repo.create_config(session, config, item_id=item.id, tenant_id=tenant_id)
            tileset3d_repo.mark_done(session, job_id=job_id, item_id=item.id)
            new_item_id = item.id
        _notify_outcome("success", new_item_id)
    except Tileset3DValidationError as exc:
        # Le zip rejeté n'est référencé par rien (aucun item, aucun config) :
        # le purger tout de suite, sinon plusieurs Go restent dans le bucket
        # pour toujours. Un échec de purge ne doit jamais masquer l'erreur de
        # validation destinée à l'utilisateur — d'où le try/except large. La
        # purge est une écriture destructive : audit_log obligatoire quand
        # elle réussit (précédent SP-14o, purge du mode "replace"), jamais
        # quand elle échoue (pas de faux enregistrement d'un événement qui
        # n'a pas eu lieu).
        user_msg = public_error(exc, user_errors=(Tileset3DValidationError,))  # REV-399
        purged = False
        try:
            s3_client_from_env().delete_object(Bucket=_tileset3d_bucket(), Key=source_key)
            purged = True
        except Exception:
            logger.exception(
                "tileset3d job %s : échec de la purge du zip rejeté (%s)", job_id, source_key
            )
        with request_scoped_session(session_factory) as session:
            if purged:
                write_audit(
                    session,
                    tenant_id=tenant_id,
                    actor_id=None,
                    actor_kind="agent",
                    action="tileset3d.purge",
                    object_type="tileset3d_job",
                    object_id=job_id,
                    payload={"sourceKey": source_key, "reason": user_msg},
                )
            tileset3d_repo.mark_error(session, job_id=job_id, error_message=user_msg)
        _notify_outcome("failure", None, user_msg)
    except Exception:  # toute erreur inattendue finit "error", jamais zombie
        logger.exception("tileset3d job %s : erreur inattendue", job_id)
        with request_scoped_session(session_factory) as session:
            tileset3d_repo.mark_error(session, job_id=job_id, error_message=INTERNAL_ERROR_MESSAGE)
        _notify_outcome("failure", None, INTERNAL_ERROR_MESSAGE)


@app.periodic(cron="*/5 * * * *")
@app.task(queue="tileset3d", queueing_lock="sweep_tileset3d_jobs_task")
def sweep_tileset3d_jobs_task(timestamp: int) -> None:
    """REV-345 : réclame les jobs tileset3d zombies (worker tué pendant la finalisation, defer
    perdu) — même patron que sweep_appexport_jobs_task. Chaque job repris est notifié."""
    factory = _session_factory()
    with request_scoped_session(factory) as session:
        reclaimed = [
            (j.tenant_id, j.created_by, j.title, j.error_message)
            for j in tileset3d_repo.reclaim_stuck_jobs(session)
        ]
        session.commit()
    for tenant_id, user_id, title, error in reclaimed:
        notify_best_effort(
            factory,
            tenant_id=tenant_id,
            recipient_user_id=user_id,
            kind="tileset3d",
            status="failure",
            item_id=None,
            item_resource_type=None,
            item_title=title,
            error=error,
        )


_PAGE_SIZE = 1000


def _read_buildings(factory, job, collection_id: str) -> list[dict]:
    """I06 : entités de la collection lues sous les droits du demandeur, revérifiés à
    l'exécution (lecture, masquage GAP-22, limites géographiques GAP-27) — même porte
    que l'export asynchrone de collection (app.dataexport.jobs)."""
    with request_scoped_session(factory) as session:
        user = session.get(User, job.created_by)
        if user is None or not user.is_active:
            raise LookupError("requesting user not found")
        col = collections_repo.get_collection(
            session, tenant_id=job.tenant_id, collection_id=collection_id
        )
        if col is None:
            raise LookupError("collection not found")
        get_collection_for_read(session, user, collection_id)
        info = introspect_table(session, col.table_name)
        masked = not may_read_sensitive(session, user, col)
        if masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        geo_limits = resolve_geo_limits(session, tenant_id=user.tenant_id, user_id=user.id)
        # ponytail: emprises en mémoire (géométries GeoJSON), plafonnées comme un export
        # en mémoire (CORE_EXPORT_JOB_MAX, 200 000 par défaut) ; passer en flux par tuile
        # si un jeu national dépasse la RAM du worker.
        job_max = export_job_max("gpkg")
        features: list[dict] = []
        cursor = None
        while True:
            with rls_scope(session, job.tenant_id, masked=masked, geo_limits=geo_limits):
                page = features_repo.select_features(
                    session, info, limit=_PAGE_SIZE, offset=0, after=cursor, count_mode="none"
                )
            features.extend(page.features)
            if len(features) > job_max:
                raise BuildingsTilingError(f"trop d'entités dans la collection (max {job_max})")
            cursor = page.next_cursor
            if cursor is None:
                return features


@app.task(queue="tileset3d")
def build_tileset3d_from_collection_task(
    job_id: str,
    tenant_id: str,
    collection_id: str,
    height_field: str | None,
    default_height: float,
) -> None:
    """I06 : extrude une collection de bâtiments en tileset 3D Tiles, le dépose à la clé
    source du job puis enchaîne la finalisation d'un tileset téléversé (validation, item,
    config, notification) — un seul chemin de création d'item tileset3d."""
    factory = _session_factory()
    with request_scoped_session(factory) as session:
        job = tileset3d_repo.get_job(session, tenant_id=tenant_id, job_id=job_id)
        if job is None:
            logger.error("tileset3d job %s introuvable (tenant %s)", job_id, tenant_id)
            return
        session.expunge(job)
        # Revue I06 : prise conditionnelle `pending -> finalizing` AVANT de tuiler. Un job
        # réclamé par le balayage (attente en file > RECLAIM_MINUTES) est abandonné ici,
        # sans zip orphelin dans le bucket ni compté dans le quota (piège n°14).
        if not tileset3d_repo.mark_finalizing(session, job_id=job_id):
            logger.info("tileset3d job %s non démarré : plus en file", job_id)
            return
        session.commit()
    try:
        features = _read_buildings(factory, job, collection_id)
        content = build_buildings_tileset_zip(
            features, height_field=height_field, default_height=default_height
        )
        s3 = s3_client_from_env()
        bucket = _tileset3d_bucket()
        ensure_uploads_bucket(s3, bucket)
        s3.put_object(
            Bucket=bucket, Key=job.source_key, Body=content, ContentType="application/zip"
        )
        with request_scoped_session(factory) as session:
            # Jumelle de complete_tileset3d_upload : le quota s'applique aussi au généré.
            enforce_storage_quota(
                session, s3, tenant_id=tenant_id, bucket=bucket, key=job.source_key
            )
    except Exception as exc:
        logger.exception("tileset3d job %s : échec du tuilage de %s", job_id, collection_id)
        msg = public_error(exc, user_errors=(BuildingsTilingError, LookupError, QuotaExceededError))
        with request_scoped_session(factory) as session:
            tileset3d_repo.mark_error(session, job_id=job_id, error_message=msg)
        notify_best_effort(
            factory,
            tenant_id=tenant_id,
            recipient_user_id=job.created_by,
            kind="tileset3d",
            status="failure",
            item_id=None,
            item_resource_type=None,
            item_title=job.title,
            error=msg,
        )
        return
    # ponytail: un tuilage de plus de RECLAIM_MINUTES (60 min) après la prise serait encore
    # réclamé en cours de route ; borné par CORE_EXPORT_JOB_MAX (~40 s mesurés à 200 000).
    _finalize_claimed(
        factory,
        job_id=job_id,
        tenant_id=tenant_id,
        source_key=job.source_key,
        filename=job.filename,
        title=job.title,
        created_by=job.created_by,
    )
