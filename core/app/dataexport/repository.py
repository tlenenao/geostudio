# SPDX-License-Identifier: Apache-2.0
import uuid
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.dataexport.models import CollectionExportJob
from app.job_timeouts import running_reclaim_minutes

_TERMINAL = ("done", "failed", "cancelled")  # cancelled : D6, annulation par le demandeur


def create_job(
    session: Session,
    *,
    tenant_id: str,
    collection_id: str,
    requested_by: str,
    fmt: str,
    masked: bool,
    query: dict | None = None,
) -> CollectionExportJob:
    job = CollectionExportJob(
        id=uuid.uuid4().hex,
        tenant_id=tenant_id,
        collection_id=collection_id,
        requested_by=requested_by,
        format=fmt,
        status="pending",
        masked=masked,
        query=query,
    )
    session.add(job)
    session.flush()
    session.refresh(job)
    return job


def get_job(session: Session, job_id: str, tenant_id: str) -> CollectionExportJob | None:
    return session.execute(
        select(CollectionExportJob).where(
            CollectionExportJob.id == job_id, CollectionExportJob.tenant_id == tenant_id
        )
    ).scalar_one_or_none()


def mark_running(session: Session, job_id: str) -> bool:
    """REV-295 : transition conditionnelle `pending -> running` ; False si le job
    n'est plus prenable (déjà pris, terminé, inconnu)."""
    result = session.execute(
        update(CollectionExportJob)
        .where(CollectionExportJob.id == job_id, CollectionExportJob.status == "pending")
        .values(status="running", started_at=utcnow())
    )
    session.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def mark_done(session: Session, job_id: str, *, result_key: str, filename: str) -> bool:
    """False si le job est deja terminal (ex. repris en `failed` pendant l'envoi)."""
    result = session.execute(
        update(CollectionExportJob)
        .where(CollectionExportJob.id == job_id, CollectionExportJob.status.notin_(_TERMINAL))
        .values(status="done", result_key=result_key, filename=filename, finished_at=utcnow())
    )
    session.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def mark_failed(session: Session, job_id: str, error: str) -> bool:
    """False si le job est déjà terminal (ex. annulé pendant le calcul)."""
    result = session.execute(
        update(CollectionExportJob)
        .where(CollectionExportJob.id == job_id, CollectionExportJob.status.notin_(_TERMINAL))
        .values(status="failed", error=error, finished_at=utcnow())
    )
    session.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


def request_cancel(session: Session, job_id: str) -> bool:
    """D6 : `pending|running -> cancelled` (UPDATE conditionnel). Un export
    `running` n'est pas interrompu (calcul en mémoire) : son résultat tardif est
    refusé par `mark_done` (statut terminal) et l'objet téléversé supprimé."""
    result = session.execute(
        update(CollectionExportJob)
        .where(
            CollectionExportJob.id == job_id,
            CollectionExportJob.status.in_(("pending", "running")),
        )
        .values(status="cancelled", finished_at=utcnow())
    )
    session.flush()
    return bool(result.rowcount)  # type: ignore[attr-defined]


BATCH = 100
PENDING_RETRY_MINUTES = 5


def stale_pending_ids(session: Session, *, older_than_minutes: int = PENDING_RETRY_MINUTES):
    """Jobs `pending` dont le defer a échoué ou s'est perdu (commit puis defer)."""
    threshold = utcnow() - timedelta(minutes=older_than_minutes)
    rows = session.execute(
        select(CollectionExportJob.id, CollectionExportJob.tenant_id)
        .where(CollectionExportJob.status == "pending", CollectionExportJob.created_at < threshold)
        .limit(BATCH)
    ).all()
    return [(r.id, r.tenant_id) for r in rows]


def reclaim_stuck_running(session: Session, *, older_than_minutes: int | None = None) -> list[str]:
    """`running` sans fin depuis trop longtemps (worker tué) -> `failed`.
    Compare-and-swap sur started_at : un job terminé ou repris entre-temps
    n'est pas écrasé."""
    threshold = utcnow() - timedelta(minutes=older_than_minutes or running_reclaim_minutes())
    rows = session.execute(
        select(CollectionExportJob.id, CollectionExportJob.started_at)
        .where(CollectionExportJob.status == "running", CollectionExportJob.started_at < threshold)
        .limit(BATCH)
    ).all()
    reclaimed: list[str] = []
    for job_id, started_at in rows:
        claimed = session.execute(
            update(CollectionExportJob)
            .where(
                CollectionExportJob.id == job_id,
                CollectionExportJob.status == "running",
                CollectionExportJob.started_at == started_at,
            )
            .values(
                status="failed",
                error="export timed out (worker crashed or hung)",
                finished_at=utcnow(),
            )
        )
        if claimed.rowcount:  # type: ignore[attr-defined]
            reclaimed.append(job_id)
    session.flush()
    return reclaimed


def expired_terminal_jobs(session: Session) -> list[tuple[str, str | None]]:
    """(id, result_key) des jobs terminés dont le TTL est dépassé ; jamais un
    `pending`/`running` (un job récent encore actif ne doit pas être purgé)."""
    rows = session.execute(
        select(CollectionExportJob.id, CollectionExportJob.result_key)
        .where(CollectionExportJob.status.in_(_TERMINAL), CollectionExportJob.expires_at < utcnow())
        .limit(BATCH)
    ).all()
    return [(r.id, r.result_key) for r in rows]


def delete_job(session: Session, job_id: str) -> None:
    session.execute(
        delete(CollectionExportJob).where(
            CollectionExportJob.id == job_id, CollectionExportJob.status.in_(_TERMINAL)
        )
    )
    session.flush()
