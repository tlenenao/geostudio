# SPDX-License-Identifier: Apache-2.0
"""Tools MCP du domaine alerts : explain_alert_rule (SP-43 Étape 8 — extrait
de app/mcp/tools.py), create_alert_rule/run_alert_rule (SP-53, GAP-48).

create_alert_rule mirrors POST /configs kind="alert" (app/alerts/routes.py
docstring: "Create/update/delete of the rule itself are handled entirely by
the generic /configs routes") — décalque quasi exact de
mcp/tools/pipelines.py::create_pipeline, kind="alert" au lieu de
"pipeline". run_alert_rule reprend désormais exactement la même séquence
que POST /alerts/{item_id}/evaluate — les deux appellent
app.alerts.service.evaluate_alert_now_service (revue finale Vague C, point
4 : avant cette extraction, ce tool n'exigeait que "read" là où la route
REST exigeait "write", ne vérifiait jamais `config.kind == "alert"`, et ne
dédoublonnait pas une évaluation "pending" récente comme le fait le
balayage périodique). Les deux tools sont montés inconditionnellement (pas
de garde CORE_ETL_ENABLED, comme les routes REST /alerts/*)."""

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.alerts import repository as alerts_repo
from app.alerts.service import acknowledge_alert_service, evaluate_alert_now_service
from app.audit.writer import write_audit
from app.auth.dependency import is_read_only_mode
from app.configs import repository as configs_repo
from app.configs.schemas import AlertRulePayload, BuilderConfig
from app.configs.service import create_config_service
from app.db import request_scoped_session
from app.items import repository as items_repo
from app.items.schemas import ItemRead
from app.mcp.tools.identity import (
    http_exception_to_value_error,
    resolve_actor,
    without_thumbnail_url,
)
from app.mcp.tools.write_tools import write_tool
from app.sharing.authorization import can


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    @write_tool
    async def create_alert_rule(
        ctx: Context,
        title: str,
        datasetItemId: str,
        query: dict,
        condition: dict,
        refreshPolicy: dict,
        channels: list[dict],
        messageTemplate: str = "Alert {ruleName}: value={value} ({state})",
        window: dict | None = None,
        silencedUntil: str | None = None,
    ) -> ItemRead:
        """Create an AlertRule — mirrors POST /configs with kind="alert".
        K05 : up to 5 `query.measures`, each bound by its label in `condition.expr`
        (composite threshold); `condition.forEvaluations` consecutive breaches before
        firing; `window` = {field, minutes} sliding window on a date/datetime field;
        `silencedUntil` (ISO 8601 with offset) mutes notifications. Registered
        unconditionally (alerts are not gated by CORE_ETL_ENABLED, unlike pipelines). SP-53."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            # Dicts bruts de l'outil MCP : validés par pydantic comme un corps REST.
            payload = AlertRulePayload.model_validate(
                {
                    "datasetItemId": datasetItemId,
                    "query": query,
                    "condition": condition,
                    "refreshPolicy": refreshPolicy,
                    "channels": channels,
                    "messageTemplate": messageTemplate,
                    "window": window,
                    "silencedUntil": silencedUntil,
                }
            )
            config = BuilderConfig(kind="alert", alert=payload)
            try:
                created = create_config_service(session, config, title=title, user=user)
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            write_audit(
                session,
                tenant_id=user.tenant_id,
                actor_id=user.id,
                actor_kind="agent",
                action="item.create",
                object_type="item",
                object_id=created.item.id,
                payload={"title": title},
            )
            write_audit(
                session,
                tenant_id=user.tenant_id,
                actor_id=user.id,
                actor_kind="agent",
                action="config.create",
                object_type="config",
                object_id=created.config.id,
                payload={"title": title, "kind": "alert"},
            )
            result = items_repo.get_item(
                session, tenant_id=user.tenant_id, item_id=created.item.id, current_user_id=user.id
            )
            assert result is not None
            return without_thumbnail_url(result)

    @server.tool()
    @write_tool
    async def run_alert_rule(ctx: Context, alertRuleId: str) -> dict:
        """Defer an immediate evaluation of an AlertRule — mirrors, for a
        single rule, what sweep_alert_rules_task does for all due rules.
        Same route as REST since revue finale Vague C (point 4):
        POST /alerts/{item_id}/evaluate calls the exact same service
        (app.alerts.service.evaluate_alert_now_service) — "write" access
        required, `config.kind == "alert"` checked, a recent "pending"
        evaluation deduplicated rather than re-created. SP-53.
        Refused in read-only mode (P20.09 : crée une alert_evaluation et
        défère un job qui notifie webhook/e-mail)."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            try:
                evaluation_id, created = evaluate_alert_now_service(
                    session, user=user, item_id=alertRuleId
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"evaluationId": evaluation_id, "created": created}

    @server.tool()
    @write_tool
    async def acknowledge_alert(ctx: Context, alertRuleId: str) -> dict:
        """Acknowledge the current firing episode of an AlertRule — stops notification
        retries and the delivery deferred by a silence until the rule recovers. Same
        service as POST /alerts/{item_id}/acknowledge ("write" access; refused if the
        rule is not firing or already acknowledged). K05."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            try:
                evaluation = acknowledge_alert_service(
                    session, user=user, item_id=alertRuleId, actor_kind="agent"
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"evaluationId": evaluation.id, "acknowledgedBy": evaluation.acknowledged_by}

    @server.tool()
    async def explain_alert_rule(ctx: Context, alertRuleId: str) -> dict:
        """Describe an AlertRule (dataset, condition, schedule, current
        state) without evaluating it — mirrors explain_pipeline's shape.
        Registered unconditionally (no capability flag). SP-16b."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            config = configs_repo.get_config_by_item(session, alertRuleId)
            if config is None or config.config.kind != "alert":
                raise ValueError("alert rule not found")
            facts = items_repo.get_access_facts(
                session, tenant_id=user.tenant_id, item_id=alertRuleId
            )
            if facts is None or not can(session, user_id=user.id, action="read", item=facts):
                raise ValueError("alert rule not found")
            item = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=alertRuleId)
            if item is None:
                raise ValueError("alert rule not found")
            payload = config.config.alert
            assert payload is not None
            latest = alerts_repo.get_latest_evaluation(
                session,
                tenant_id=user.tenant_id,
                alert_rule_item_id=alertRuleId,
            )
            return {
                "title": item.title,
                "datasetItemId": payload.datasetItemId,
                "condition": payload.condition.expr,
                "forEvaluations": payload.condition.forEvaluations,
                "window": payload.window.model_dump() if payload.window else None,
                "silencedUntil": (
                    payload.silencedUntil.isoformat() if payload.silencedUntil else None
                ),
                "refreshPolicy": payload.refreshPolicy.model_dump(),
                "channels": [c.kind for c in payload.channels],
                "currentState": latest.state if latest else "pending",
            }
