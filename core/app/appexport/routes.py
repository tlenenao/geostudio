# SPDX-License-Identifier: Apache-2.0
"""Routes REST de l'export d'app (SP-18a) — montées uniquement quand
CORE_APPEXPORT_ENABLED est actif, même patron que app.export.routes."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.appexport import repository as appexport_repo
from app.appexport.guard import EXPORTABLE_KINDS
from app.appexport.jobs import build_app_export_task
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ingestion.routes import get_s3_client
from app.ingestion.storage import generate_presigned_get_url
from app.input_model import InputModel
from app.items import repository as items_repo
from app.jobs.enqueue import enqueue
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.users.models import User

router = APIRouter()

_SUPPORTED_MODES = {"static", "connected", "standalone"}


class CreateAppExportRequest(InputModel):
    itemId: str
    mode: str


class CreateAppExportResponse(BaseModel):
    jobId: str


class AppExportJobStatus(BaseModel):
    id: str
    status: str
    resultUrl: str | None
    error: str | None


def _require_export_read_access(session: Session, *, user: User, item_id: str) -> None:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.ITEM_NOT_FOUND, "item not found")


def get_appexports_bucket() -> str:
    return get_settings().s3_appexports_bucket


def get_task_deferrer() -> Callable[[str, str], None]:  # overridden in tests
    def deferrer(job_id: str, tenant_id: str) -> None:
        enqueue(build_app_export_task, job_id=job_id, tenant_id=tenant_id)

    return deferrer


@router.post("/app-exports", response_model=CreateAppExportResponse, status_code=202)
def create_app_export_route(
    body: CreateAppExportRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> CreateAppExportResponse:
    if body.mode not in _SUPPORTED_MODES:
        raise ApiError(
            422, ErrorCode.MODE_MUST_BE_ONE_OF, f"mode must be one of {sorted(_SUPPORTED_MODES)}"
        )
    _require_export_read_access(session, user=user, item_id=body.itemId)
    config_read = configs_repo.get_config_by_item(session, body.itemId)
    if config_read is not None and config_read.config.kind not in EXPORTABLE_KINDS:
        raise ApiError(
            422,
            ErrorCode.ITEM_KIND_IS_NOT_EXPORTABLE_APP_DASHBOARD_ONLY,
            f"item kind '{config_read.config.kind}' is not exportable (app/dashboard only)",
        )
    job = appexport_repo.create_job(
        session, tenant_id=user.tenant_id, item_id=body.itemId, user_id=user.id, mode=body.mode
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="appexport.create",
        object_type="app_export_job",
        object_id=job.id,
        payload={"itemId": body.itemId, "mode": body.mode},
    )
    session.commit()  # commit avant de déférer : même raison que export_routes/run_pipeline_route
    try:
        defer_task(job.id, user.tenant_id)
    except HTTPException:  # 503 : file indisponible, le job n'est pas laissé orphelin
        appexport_repo.mark_enqueue_failed(session, job_id=job.id)
        session.commit()
        raise
    return CreateAppExportResponse(jobId=job.id)


@router.get("/app-exports/jobs/{job_id}", response_model=AppExportJobStatus)
def get_app_export_job_route(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_appexports_bucket),
) -> AppExportJobStatus:
    job = appexport_repo.get_job(session, tenant_id=user.tenant_id, job_id=job_id)
    # Même règle que /export : initiateur ou porteur de data.manage.
    if job is None or (
        job.user_id != user.id and not has_privilege(session, user, Privilege.DATA_MANAGE.value)
    ):
        raise ApiError(404, ErrorCode.APP_EXPORT_JOB_NOT_FOUND, "app export job not found")
    _require_export_read_access(session, user=user, item_id=job.item_id)
    result_url = None
    if job.status == "done" and job.result_key:
        result_url = generate_presigned_get_url(s3, bucket=bucket, key=job.result_key)
    return AppExportJobStatus(id=job.id, status=job.status, resultUrl=result_url, error=job.error)
