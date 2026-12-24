# SPDX-License-Identifier: Apache-2.0
"""Routes REST pour ReportSchedule (SP-17b §3) — le CRUD en lui-même passe
entièrement par les routes génériques /configs (kind="report"), comme pour
AlertRule/Pipeline ; ce module ne porte que l'unique lecture sur mesure,
reproduisant GET /alerts/{id}/evaluations."""

from typing import Literal, cast

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.collections.routes import get_collection_for_read
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.export.repository import ExportStatus
from app.ingestion.routes import get_s3_client
from app.ingestion.storage import generate_presigned_get_url
from app.items import repository as items_repo
from app.reports import repository as reports_repo
from app.settings import get_settings
from app.sharing.authorization import can
from app.users.models import User

router = APIRouter()

_RUNS_MAX_LIMIT = 1000


class ReportRunStatus(BaseModel):
    id: str
    # statut de l'export_job derrière le run ; `unknown` si ce job a disparu.
    status: Literal[ExportStatus, "unknown"]
    resultUrl: str | None
    error: str | None
    notifiedAt: str | None
    createdAt: str


def get_exports_bucket() -> str:
    # Même corps qu'app.export.routes.get_exports_bucket, redéclaré ici plutôt
    # qu'importé pour ne pas dépendre d'un module optionnel (le routeur export
    # n'est monté que si CORE_EXPORT_ENABLED). Ce sont donc DEUX clés
    # d'override distinctes, et app.main n'override que celle d'app.export —
    # sans conséquence : la valeur est lue dans l'environnement à chaque
    # appel, exactement comme le fait l'override.
    return get_settings().s3_exports_bucket


def _require_report_read_access(session: Session, *, user: User, item_id: str) -> None:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.REPORT_SCHEDULE_NOT_FOUND, "report schedule not found")


def _may_download(session: Session, user: User, job: reports_repo.RunJob) -> bool:
    """K04 : le classeur XLSX contient les lignes brutes de la collection (droits du
    propriétaire) ; seul un lecteur de la collection reçoit le lien, pas tout lecteur du
    rapport. Le rendu PDF/PNG d'une vue partagée garde sa règle (lecture du rapport)."""
    if job.collection_id is None:
        return True
    try:
        get_collection_for_read(session, user, job.collection_id)
    except ApiError:
        return False
    return True


@router.get("/reports/{item_id}/runs", response_model=list[ReportRunStatus])
def get_report_runs_route(
    item_id: str,
    limit: int = Query(100, ge=1),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_exports_bucket),
) -> list[ReportRunStatus]:
    _require_report_read_access(session, user=user, item_id=item_id)
    limit = min(limit, _RUNS_MAX_LIMIT)
    runs = reports_repo.list_runs(
        session, tenant_id=user.tenant_id, report_item_id=item_id, limit=limit, offset=offset
    )
    result: list[ReportRunStatus] = []
    for run in runs:
        job = reports_repo.run_job(session, run)
        if job is None and run.export_job_id is None and run.data_export_job_id is None:
            # Déclenchement échoué (revue finale SP-17b, I2) : la ligne existe
            # uniquement pour que la cadence cron soit mesurable, il n'y a
            # jamais eu de travail derrière. Le détail de l'échec est dans
            # le journal d'audit (action report.run).
            result.append(
                ReportRunStatus(
                    id=run.id,
                    status="error",
                    resultUrl=None,
                    error="déclenchement échoué (voir le journal d'audit)",
                    notifiedAt=run.notified_at.isoformat() if run.notified_at else None,
                    createdAt=run.created_at.isoformat(),
                )
            )
            continue
        result_url = None
        if (
            job is not None
            and job.status == "done"
            and job.result_key
            and _may_download(session, user, job)
        ):
            result_url = generate_presigned_get_url(
                s3, bucket=bucket, key=job.result_key, filename=job.filename
            )
        result.append(
            ReportRunStatus(
                id=run.id,
                status=cast(ExportStatus, job.status) if job is not None else "unknown",
                resultUrl=result_url,
                error=job.error if job is not None else None,
                notifiedAt=run.notified_at.isoformat() if run.notified_at else None,
                createdAt=run.created_at.isoformat(),
            )
        )
    return result
