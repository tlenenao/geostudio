# SPDX-License-Identifier: Apache-2.0
"""I01 : OGC API Processes Part 1 (Core, ogc-process-description, json) sur les pipelines.

Chaque pipeline lisible est un processus asynchrone (`async-execute` seul) : ses paramètres de
run publiés (ARC-K2/F3) sont ses entrées, un job est un run (`pipeline_runs`). Aucune porte
nouvelle : description = lecture de l'item, exécution = `run_pipeline_service` (mêmes gardes
que POST /pipelines/{id}/run), statut et résultats = lecture de l'item du run. Monté avec le
routeur des pipelines (CORE_ETL_ENABLED)."""

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.clock import iso_z
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError, problem
from app.input_model import InputModel
from app.items import repository as items_repo
from app.items.models import Item
from app.items.schemas import ItemRead
from app.pipelines import repository as pipelines_repo
from app.pipelines.models import PipelineRun
from app.pipelines.routes import (
    _node_stats_for,
    _shows_lake_lag,
    get_task_deferrer,
)
from app.pipelines.service import (
    require_pipeline_access,
    require_pipeline_config,
    run_pipeline_service,
)
from app.users.models import User

router = APIRouter(tags=["ogc-processes"])

_EXC = "http://www.opengis.net/def/exceptions/ogcapi-processes-1/1.0"
_REL = "http://www.opengis.net/def/rel/ogc/1.0"
_ASYNC = ["async-execute"]
_PARAM_SCHEMAS: dict[str, dict[str, Any]] = {
    "string": {"type": "string"},
    "number": {"type": "number"},
    "integer": {"type": "integer"},
    "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"},
}
# Statuts de pipeline_runs -> statusCode OGC (cancelled = dismissed : arrêt demandé).
_STATUS = {
    "queued": "accepted",
    "pending": "accepted",
    "running": "running",
    "retrying": "running",
    "cancel_requested": "running",
    "succeeded": "successful",
    "succeeded_with_rejects": "successful",
    "failed": "failed",
    "cancelled": "dismissed",
}


class ExecuteRequest(InputModel):
    # `outputs`, `response`, `subscriber` (OGC API Processes Part 1) acceptés et ignorés : une seule
    # sortie, par valeur. Tout autre champ est refusé (REV-449).
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: dict[str, Any] | None = None
    response: Literal["raw", "document"] | None = None
    subscriber: dict[str, Any] | None = None


def _v1(request: Request) -> str:
    return f"{str(request.base_url).rstrip('/')}/v1"


def _readable_pipeline(session: Session, user: User, process_id: str) -> Item:
    """404 `no-such-process` pour un pipeline absent OU illisible (on ne révèle pas l'existence)."""
    try:
        require_pipeline_access(session, user=user, item_id=process_id, action="read")
        require_pipeline_config(session, process_id)
    except ApiError as exc:
        raise ApiError(404, exc.code, "no such process", type_=f"{_EXC}/no-such-process") from exc
    item = session.get(Item, process_id)
    assert item is not None  # garanti par require_pipeline_access
    return item


def _summary(v1: str, item: Item | ItemRead) -> dict[str, Any]:
    pid = item.id if isinstance(item, Item) else item.pk
    return {
        "id": pid,
        "title": item.title,
        "description": item.abstract or "",
        "version": "1.0.0",
        "jobControlOptions": _ASYNC,
        "outputTransmission": ["value"],
        "links": [
            {
                "rel": "self",
                "type": "application/json",
                "href": f"{v1}/processes/{pid}",
            },
            {
                "rel": f"{_REL}/execute",
                "type": "application/json",
                "href": f"{v1}/processes/{pid}/execution",
            },
        ],
    }


@router.get("/processes")
def list_processes(
    request: Request,
    limit: int = Query(100, ge=1, le=items_repo.MAX_PAGE_SIZE),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    page = items_repo.list_items(
        session,
        tenant_id=user.tenant_id,
        current_user_id=user.id,
        q=None,
        resource_type="pipeline",
        scope="all",
        page=1,
        page_size=limit,
    )
    v1 = _v1(request)
    # ponytail: une seule page (limit <= 200) ; lien `next` quand un tenant dépasse 200 pipelines.
    return {
        "processes": [_summary(v1, read) for read in page.items],
        "links": [{"rel": "self", "type": "application/json", "href": f"{v1}/processes"}],
    }


@router.get("/processes/{process_id}")
def describe_process(
    process_id: str,
    request: Request,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    item = _readable_pipeline(session, user, process_id)
    payload = require_pipeline_config(session, process_id).config.pipeline
    assert payload is not None
    inputs = {}
    for p in payload.parameters:
        schema = dict(_PARAM_SCHEMAS[p.type])
        if p.default is not None:
            schema["default"] = p.default
        inputs[p.name] = {
            "title": p.name,
            "schema": schema,
            "minOccurs": 1 if p.required and p.default is None else 0,
            "maxOccurs": 1,
        }
    return {
        **_summary(_v1(request), item),
        "inputs": inputs,
        "outputs": {
            "nodeStats": {
                "title": "Statistiques par nœud du run",
                "description": "Lignes lues/écrites/rejetées par nœud ; les données produites "
                "sont dans les collections ou exports cibles des writers du pipeline.",
                "schema": {"type": "object"},
            }
        },
    }


def _status_info(v1: str, run: PipelineRun) -> dict[str, Any]:
    status = _STATUS.get(run.status, "running")
    links = [{"rel": "self", "type": "application/json", "href": f"{v1}/jobs/{run.id}"}]
    if status == "successful":
        links.append(
            {
                "rel": f"{_REL}/results",
                "type": "application/json",
                "href": f"{v1}/jobs/{run.id}/results",
            }
        )
    info: dict[str, Any] = {
        "jobID": run.id,
        "processID": run.pipeline_item_id,
        "type": "process",
        "status": status,
        "created": iso_z(run.created_at),
        "started": iso_z(run.started_at),
        "finished": iso_z(run.finished_at),
        "links": links,
    }
    if run.error:
        info["message"] = run.error
    return info


@router.post("/processes/{process_id}/execution", status_code=201)
def execute_process(
    process_id: str,
    request: Request,
    body: ExecuteRequest | None = None,
    prefer: str | None = Header(None),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> JSONResponse:
    _readable_pipeline(session, user, process_id)
    run_id = run_pipeline_service(
        session,
        user=user,
        item_id=process_id,
        defer_task=defer_task,
        params=body.inputs if body else None,
    )
    run = pipelines_repo.get_run(session, tenant_id=user.tenant_id, run_id=run_id)
    assert run is not None
    v1 = _v1(request)
    headers = {"Location": f"{v1}/jobs/{run_id}"}
    # Seul mode supporté : asynchrone, même sans `Prefer` (/req/core/process-execute-default-
    # execution-mode) ; la préférence n'est confirmée que si le client l'a exprimée.
    if prefer and "respond-async" in prefer:
        headers["Preference-Applied"] = "respond-async"
    return JSONResponse(_status_info(v1, run), status_code=201, headers=headers)


def _readable_run(session: Session, user: User, job_id: str) -> PipelineRun:
    run = pipelines_repo.get_run(session, tenant_id=user.tenant_id, run_id=job_id)
    try:
        if run is None:
            raise ApiError(404, ErrorCode.RUN_NOT_FOUND, "run not found")
        require_pipeline_access(session, user=user, item_id=run.pipeline_item_id, action="read")
    except ApiError as exc:
        raise ApiError(
            404, ErrorCode.RUN_NOT_FOUND, "no such job", type_=f"{_EXC}/no-such-job"
        ) from exc
    return run


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return _status_info(_v1(request), _readable_run(session, user, job_id))


@router.get("/jobs/{job_id}/results", response_model=None)
def get_job_results(
    job_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict[str, Any] | JSONResponse:
    run = _readable_run(session, user, job_id)
    status = _STATUS.get(run.status, "running")
    if status in ("failed", "dismissed"):
        # /req/core/job-results-failed : exception décrivant la cause, statut 4xx/5xx.
        return problem(500, ErrorCode.JOB_FAILED, run.error or f"job {status}")
    if status != "successful":
        raise ApiError(
            404,
            ErrorCode.JOB_RESULT_NOT_READY,
            "result not ready",
            type_=f"{_EXC}/result-not-ready",
        )
    return {"nodeStats": _node_stats_for(run.node_stats, _shows_lake_lag(session, user))}
