# SPDX-License-Identifier: Apache-2.0
"""Routes REST du Pipeline (SP-15a) — montées uniquement quand
CORE_ETL_ENABLED est actif (app.main, à la construction de l'app, jamais
par requête : cf. design §3.2 et ce plan, Global Constraints)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import croniter
from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analytics.sql_sandbox import SqlSandboxError
from app.audit.writer import write_audit
from app.auth.dependency import forbid_api_key, get_current_user
from app.collections.deps import get_ddl_applier, get_introspector
from app.collections.introspection import Introspector
from app.collections.provisioning import create_empty_collection
from app.collections.schemas import EmptyCollectionColumn
from app.configs.schemas import PipelinePayload
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.pipelines import repository as pipelines_repo
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.models import PipelineRun
from app.pipelines.ops.contracts import ops_catalog
from app.pipelines.runtime import (
    describe_pipeline_output,
    preview_pipeline,
)
from app.pipelines.service import (
    create_webhook_token_service,
    default_task_deferrer,
    require_pipeline_access,
    require_pipeline_config,
    retry_pipeline_run_service,
    revoke_webhook_token_service,
    run_pipeline_service,
    trigger_pipeline_by_webhook_service,
)
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.kind_registry import privilege_for_kind
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sql_ident import is_reserved_column
from app.users.models import User

router = APIRouter()


def iso_utc(dt: datetime | None) -> str | None:
    """AUD-088 F11 : les colonnes sont des DateTime naïfs en UTC ; sans suffixe, le
    navigateur les lit en heure locale (décalage d'1-2 h affiché)."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


class RunResponse(BaseModel):
    runId: str


class RunRequest(InputModel):
    """Corps optionnel de POST /pipelines/{id}/run et /trigger (ARC-K2/F3).

    Les `params` sont conservés EN CLAIR dans pipeline_runs et l'audit : n'y mettez
    jamais de secret (utilisez le coffre de secrets des connecteurs)."""

    params: dict[str, Any] = Field(default_factory=dict)


# REV-464 : statuts écrits sur pipeline_runs (défaut `queued`, transitions de repository/jobs).
PipelineRunStatus = Literal[
    "queued",
    "running",
    "succeeded",
    "succeeded_with_rejects",
    "failed",
    "cancel_requested",
    "cancelled",
    "retrying",
]


class RunStatus(BaseModel):
    id: str
    status: PipelineRunStatus
    startedAt: str | None
    finishedAt: str | None
    error: str | None
    nodeStats: dict[str, Any]
    params: dict[str, Any] | None = None
    attempt: int = 1
    nextRetryAt: str | None = None
    resumeOf: str | None = None
    # Des points de reprise existent encore : « Reprendre » évite de rejouer les nœuds réussis.
    resumable: bool = False
    # AUD-087 : nœud fautif d'un run en échec, quand il est connu.
    failedNodeId: str | None = None


class WebhookTokenCreated(BaseModel):
    id: str
    token: str
    createdAt: str


class WebhookTokenSummary(BaseModel):
    id: str
    createdAt: str
    lastUsedAt: str | None


class PipelinePreviewRequest(InputModel):
    pipeline: PipelinePayload | None = None
    # Valeurs de `{{param.x}}` pour l'aperçu (défauts déclarés sinon).
    params: dict[str, Any] | None = None


class NextRunResponse(BaseModel):
    nextRun: str
    # Revue L5 I7 : coupe-circuit ouvert (3 échecs consécutifs) — seulement si `itemId`.
    scheduleSuspended: bool = False


def get_task_deferrer() -> Callable[[str, str], None]:  # overridden in tests
    return default_task_deferrer()


@router.get("/pipelines/ops")
def get_pipeline_ops(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return ops_catalog()


@router.get("/pipelines/next-run", response_model=NextRunResponse)
def get_pipeline_next_run(
    cron: str = Query(...),
    tz: str = Query("UTC", max_length=64),
    itemId: str | None = Query(None),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> NextRunResponse:
    suspended = False
    if itemId is not None:
        require_pipeline_access(session, user=user, item_id=itemId, action="read")
        suspended = pipelines_repo.schedule_suspended(session, item_id=itemId)
    if len(cron.split()) != 5 or not croniter.croniter.is_valid(cron):
        raise ApiError(400, ErrorCode.INVALID_CRON_EXPRESSION, f"invalid cron expression: {cron!r}")
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:  # OSError : nom trop long
        raise ApiError(
            400, ErrorCode.FUSEAU_HORAIRE_INCONNU, f"fuseau horaire inconnu : {tz!r}"
        ) from exc
    try:
        next_tick = croniter.croniter(cron, datetime.now(zone)).get_next(datetime)
    except croniter.CroniterBadDateError as exc:
        raise ApiError(
            400,
            ErrorCode.CRON_EXPRESSION_HAS_NO_FUTURE_OCCURRENCE,
            f"cron expression has no future occurrence: {cron!r}",
        ) from exc
    return NextRunResponse(nextRun=next_tick.isoformat(), scheduleSuspended=suspended)


class RetryRequest(InputModel):
    # True : rejoue tout depuis le début (« Rejouer ») ; False : reprend au nœud en échec.
    fromStart: bool = False


# Déclarée AVANT les routes à paramètre de chemin : /pipelines/runs/... ne doit pas
# être capturée par /pipelines/{item_id}/...
@router.post("/pipelines/runs/{run_id}/retry", response_model=RunResponse, status_code=202)
def retry_pipeline_run_route(
    run_id: str,
    body: RetryRequest | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> RunResponse:
    new_id = retry_pipeline_run_service(
        session,
        user=user,
        run_id=run_id,
        defer_task=defer_task,
        from_start=bool(body and body.fromStart),
    )
    return RunResponse(runId=new_id)


@router.post("/pipelines/{item_id}/run", response_model=RunResponse, status_code=202)
def run_pipeline_route(
    item_id: str,
    body: RunRequest | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> RunResponse:
    run_id = run_pipeline_service(
        session,
        user=user,
        item_id=item_id,
        defer_task=defer_task,
        params=body.params if body else None,
    )
    return RunResponse(runId=run_id)


def _shows_lake_lag(session: Session, user: User) -> bool:
    return has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value)


def _node_stats_for(node_stats: dict[str, Any], show_lag: bool) -> dict[str, Any]:
    """DATA-03 (revue T19) : `lakeLagBytes` est persisté dans node_stats quand un
    exploitant lance le run ; il n'est rendu qu'à un LECTEUR exploitant
    (`settings.instance.manage`), comme sur /aggregate."""
    if show_lag or not node_stats:
        return node_stats
    return {
        k: {f: v for f, v in s.items() if f != "lakeLagBytes"} if isinstance(s, dict) else s
        for k, s in node_stats.items()
    }


def _run_status(r: PipelineRun, *, show_lag: bool) -> RunStatus:
    return RunStatus(
        id=r.id,
        # Colonne texte ; ses valeurs sont celles du Literal (REV-464), revalidées par pydantic.
        status=cast(PipelineRunStatus, r.status),
        startedAt=iso_utc(r.started_at),
        finishedAt=iso_utc(r.finished_at),
        error=r.error,
        nodeStats=_node_stats_for(r.node_stats, show_lag),
        params=r.params,
        attempt=r.attempt,
        nextRetryAt=iso_utc(r.next_retry_at),
        resumeOf=r.resume_of,
        resumable=r.status == "failed" and r.resumable,
        failedNodeId=r.failed_node_id,
    )


@router.post("/pipelines/{item_id}/runs/{run_id}/cancel", response_model=RunStatus)
def cancel_pipeline_run_route(
    item_id: str,
    run_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> RunStatus:
    """t03b-009 : demande l'arrêt d'un run en file ou en cours (effectif entre
    deux lots d'écriture)."""
    require_pipeline_access(session, user=user, item_id=item_id, action="write")
    run = pipelines_repo.get_run(session, tenant_id=user.tenant_id, run_id=run_id)
    if run is None or run.pipeline_item_id != item_id:
        raise ApiError(404, ErrorCode.RUN_NOT_FOUND, "run not found")
    if run.status in ("cancel_requested", "cancelled"):
        # idempotent (REV-275 c) : déjà demandé, pas de nouvel audit
        return _run_status(run, show_lag=_shows_lake_lag(session, user))
    if run.status not in ("queued", "running", "retrying"):
        raise ApiError(
            409, ErrorCode.RUN_IS_CANNOT_BE_CANCELLED, f"run is {run.status}, cannot be cancelled"
        )
    if pipelines_repo.request_cancel(session, run) not in ("cancelled", "cancel_requested"):
        # Le run a fini entre la lecture et l'UPDATE conditionnel : rien annulé, pas d'audit.
        session.rollback()
        raise ApiError(
            409, ErrorCode.RUN_IS_CANNOT_BE_CANCELLED, f"run is {run.status}, cannot be cancelled"
        )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="pipeline.run.cancel",
        object_type="pipeline_run",
        object_id=run.id,
        payload={"pipelineItemId": item_id},
    )
    session.commit()
    return _run_status(run, show_lag=_shows_lake_lag(session, user))


_RUNS_MAX_LIMIT = 1000


@router.get("/pipelines/{item_id}/runs", response_model=list[RunStatus])
def list_pipeline_runs(
    item_id: str,
    limit: int = Query(100, ge=1),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[RunStatus]:
    require_pipeline_access(session, user=user, item_id=item_id, action="read")
    require_pipeline_config(session, item_id)
    limit = min(limit, _RUNS_MAX_LIMIT)
    runs = pipelines_repo.list_runs(
        session, tenant_id=user.tenant_id, pipeline_item_id=item_id, limit=limit, offset=offset
    )
    show_lag = _shows_lake_lag(session, user)
    return [_run_status(r, show_lag=show_lag) for r in runs]


class ReaderStateEntry(BaseModel):
    nodeId: str
    cursor: str


@router.get("/pipelines/{item_id}/reader-state", response_model=list[ReaderStateEntry])
def get_reader_state_route(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[ReaderStateEntry]:
    """Curseurs de lecture incrémentale par nœud reader (ARC-K2/F4)."""
    require_pipeline_access(session, user=user, item_id=item_id, action="read")
    states = pipelines_repo.get_reader_states(
        session, tenant_id=user.tenant_id, pipeline_item_id=item_id
    )
    return [ReaderStateEntry(nodeId=n, cursor=c) for n, c in sorted(states.items())]


@router.delete("/pipelines/{item_id}/reader-state", status_code=204)
def reset_reader_state_route(
    item_id: str,
    nodeId: str | None = Query(None),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> None:
    """Réinitialise le curseur (un nœud, ou tous) : le prochain run relit tout."""
    require_pipeline_access(session, user=user, item_id=item_id, action="write")
    removed = pipelines_repo.delete_reader_states(
        session, tenant_id=user.tenant_id, pipeline_item_id=item_id, node_id=nodeId
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="pipeline.reader_state.reset",
        object_type="pipeline",
        object_id=item_id,
        payload={"nodeId": nodeId, "removed": removed},
    )
    session.commit()


def _preview_kwargs(session: Session, user: User) -> dict[str, Any]:
    return {
        "session": session,
        "tenant_id": user.tenant_id,
        "user": user,
        "endpoint_url": (get_settings().s3_endpoint_url or ""),
        "access_key": (get_settings().s3_access_key or ""),
        "secret_key": (get_settings().s3_secret_key or ""),
        "base_uri": f"s3://{get_settings().s3_cdc_bucket}/cdc",
    }


def _run_preview(
    session: Session,
    user: User,
    payload: PipelinePayload,
    up_to: str,
    params: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    try:
        return preview_pipeline(
            **_preview_kwargs(session, user), payload=payload, up_to=up_to, params=params
        )
    # AUD-087 : une expression refusée par le bac à sable ou un paramètre invalide est un
    # refus métier (400), jamais un 500.
    except (PipelineRuntimeError, SqlSandboxError, ValueError) as exc:
        raise ApiError(400, ErrorCode.PIPELINE_PREVIEW_FAILED, str(exc)) from exc


_DUCKDB_TO_SQL: dict[
    str, Literal["text", "integer", "bigint", "double precision", "boolean", "date", "timestamptz"]
] = {
    "VARCHAR": "text",
    "BOOLEAN": "boolean",
    "TINYINT": "integer",
    "SMALLINT": "integer",
    "INTEGER": "integer",
    "BIGINT": "bigint",
    "HUGEINT": "bigint",
    "FLOAT": "double precision",
    "DOUBLE": "double precision",
    "DATE": "date",
    "TIMESTAMP": "timestamptz",
    "TIMESTAMP WITH TIME ZONE": "timestamptz",
}
_GEOM_MULTI = {
    "POINT": "MultiPoint",
    "MULTIPOINT": "MultiPoint",
    "LINESTRING": "MultiLineString",
    "MULTILINESTRING": "MultiLineString",
    "POLYGON": "MultiPolygon",
    "MULTIPOLYGON": "MultiPolygon",
}
# Colonnes posées par create_empty_collection elle-même (ou la géométrie, portée à part).
_RESERVED_TARGET_COLUMNS = {"geometry"}


class TargetCollectionRequest(InputModel):
    title: str = Field(min_length=1, max_length=200)
    pipeline: PipelinePayload
    writerNodeId: str


class TargetCollectionCreated(BaseModel):
    collectionId: str


# Déclarée AVANT les routes /pipelines/{item_id}/… (même raison que /pipelines/preview).
@router.post(
    "/pipelines/target-collection",
    response_model=TargetCollectionCreated,
    status_code=201,
    dependencies=[
        Depends(RequirePrivilege(privilege_for_kind("pipeline"))),
        Depends(RequirePrivilege(Privilege.DATA_MANAGE.value)),  # = POST /collections/empty (DDL)
    ],
)
def create_pipeline_target_collection_route(
    body: TargetCollectionRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
    introspect: Introspector = Depends(get_introspector),
    apply_ddl: Callable[..., Any] = Depends(get_ddl_applier),
) -> TargetCollectionCreated:
    """AUD-088 F2 : crée une collection vide au schéma du flux qui alimente un writer."""
    pred = next((e.from_ for e in body.pipeline.edges if e.to == body.writerNodeId), None)
    if pred is None:
        raise ApiError(400, ErrorCode.LE_WRITER_N_A_PAS_D_ENTR_E, "le writer n'a pas d'entrée")
    try:
        schema = describe_pipeline_output(
            **_preview_kwargs(session, user), payload=body.pipeline, up_to=pred
        )
    except (PipelineRuntimeError, SqlSandboxError, ValueError) as exc:
        raise ApiError(400, ErrorCode.PIPELINE_PREVIEW_FAILED, str(exc)) from exc
    kinds = {_GEOM_MULTI.get(t) for t in schema.geometry_types}
    if None in kinds or len(kinds) > 1:
        raise ApiError(
            400,
            ErrorCode.G_OM_TRIES_H_T_ROG_NES_EN_SORTIE_FILTRER_PAR_TYPE_AVANT_D_CRIRE,
            f"géométries hétérogènes en sortie ({', '.join(schema.geometry_types)}) : "
            "filtrer par type avant d'écrire",
        )
    if not kinds and any(n == "geometry" for n, _ in schema.columns):
        raise ApiError(
            400,
            ErrorCode.TYPE_DE_G_OM_TRIE_IND_TERMIN_LE_FLUX_NE_PRODUIT_AUCUNE_G_OM_TRIE,
            "type de géométrie indéterminé : le flux ne produit aucune géométrie non nulle",
        )
    try:
        columns = [
            EmptyCollectionColumn(name=n, sqlType=_DUCKDB_TO_SQL.get(t.split("(")[0], "text"))
            for n, t in schema.columns
            if n.lower() not in _RESERVED_TARGET_COLUMNS and not is_reserved_column(n)
        ]
    except ValueError as exc:  # nom de colonne trop long ou réservé
        raise ApiError(400, ErrorCode.INVALID_COLUMN_NAME, str(exc)) from exc
    geometry_type = kinds.pop() if kinds else None
    target = create_empty_collection(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        title=body.title,
        columns=columns,
        geometry_type=geometry_type,  # type: ignore[arg-type]
        srid=schema.srid if geometry_type else None,
        introspect=introspect,
        apply_ddl=apply_ddl,
    )
    return TargetCollectionCreated(collectionId=target.id)


class PipelineDraftPreviewRequest(InputModel):
    pipeline: PipelinePayload
    params: dict[str, Any] | None = None


# Déclarée AVANT /pipelines/{item_id}/preview (sinon « preview » serait pris pour un item_id).
@router.post(
    "/pipelines/preview", dependencies=[Depends(RequirePrivilege(privilege_for_kind("pipeline")))]
)
def preview_unsaved_pipeline_route(
    body: PipelineDraftPreviewRequest,
    upTo: str = Query(...),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """AUD-009 : aperçu d'un pipeline jamais enregistré (pas encore d'item). Même porte que
    la création d'un pipeline ; les lectures restent soumises à can() nœud par nœud."""
    return _run_preview(session, user, body.pipeline, upTo, body.params)


@router.post("/pipelines/{item_id}/preview")
def preview_pipeline_route(
    item_id: str,
    upTo: str = Query(...),
    body: PipelinePreviewRequest | None = None,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    require_pipeline_access(session, user=user, item_id=item_id, action="write")
    config = require_pipeline_config(session, item_id)
    payload = body.pipeline if body and body.pipeline is not None else config.config.pipeline
    assert payload is not None
    return _run_preview(session, user, payload, upTo, body.params if body else None)


@router.post(
    "/pipelines/{item_id}/webhook-tokens",
    response_model=WebhookTokenCreated,
    status_code=201,
    dependencies=[Depends(forbid_api_key)],  # AUD-094 : session interactive seulement
)
def create_webhook_token_route(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> WebhookTokenCreated:
    token, raw = create_webhook_token_service(session, user=user, item_id=item_id)
    return WebhookTokenCreated(id=token.id, token=raw, createdAt=iso_utc(token.created_at) or "")


@router.get("/pipelines/{item_id}/webhook-tokens", response_model=list[WebhookTokenSummary])
def list_webhook_tokens_route(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[WebhookTokenSummary]:
    require_pipeline_access(session, user=user, item_id=item_id, action="read")
    rows = pipelines_repo.list_webhook_tokens_for_pipeline(
        session, tenant_id=user.tenant_id, pipeline_item_id=item_id
    )
    return [
        WebhookTokenSummary(
            id=r.id,
            createdAt=iso_utc(r.created_at) or "",
            lastUsedAt=iso_utc(r.last_used_at),
        )
        for r in rows
    ]


@router.delete("/pipelines/{item_id}/webhook-tokens/{token_id}", status_code=204)
def delete_webhook_token_route(
    item_id: str,
    token_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> None:
    revoke_webhook_token_service(session, user=user, item_id=item_id, token_id=token_id)


@router.post("/pipelines/{item_id}/trigger", response_model=RunResponse, status_code=202)
def trigger_pipeline_webhook_route(
    item_id: str,
    body: RunRequest | None = None,
    authorization: str | None = Header(default=None, include_in_schema=False),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    session: Session = Depends(get_session, scope="function"),
    defer_task: Callable[[str, str], None] = Depends(get_task_deferrer),
) -> RunResponse:
    """Seule route de tout le dépôt sans Depends(get_current_user) — un
    appelant externe (CI, capteur IoT) n'a pas de session OIDC : le secret
    bearer remplace entièrement l'authentification OIDC pour cette route
    précise. GAP-24, SP-53."""
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, ErrorCode.MISSING_BEARER_TOKEN, "missing bearer token")
    raw_token = authorization.removeprefix("Bearer ")
    run_id = trigger_pipeline_by_webhook_service(
        session,
        item_id=item_id,
        raw_token=raw_token,
        defer_task=defer_task,
        params=body.params if body else None,
        idempotency_key=idempotency_key,
    )
    return RunResponse(runId=run_id)
