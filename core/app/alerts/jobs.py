# SPDX-License-Identifier: Apache-2.0
"""Procrastinate tasks for AlertRule (design SP-16b §3) — mirrors
app.pipelines.jobs (SP-15a/h) exactly: a periodic sweep defers a per-rule
evaluation task, "pending" evaluations are created and committed BEFORE
deferring (same reason as run_pipeline_sweep_task: a worker could otherwise
pick up the task before the row is visible). v1 evaluates collection-sourced
datasets only — an arcgis-sourced dataset fails cleanly with an
AlertEvaluationError rather than being silently mis-evaluated (Global
Constraints)."""

import hashlib
import logging
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta

import duckdb
from sqlalchemy import select

from app.alerts import repository as alerts_repo
from app.alerts.models import AlertEvaluation
from app.alerts.notify import NotifyError, send_email, send_webhook
from app.analytics.aggregate import (
    UnknownAggregateField,
    _measure_label,
    _measures_for,
    apply_dataset,
    run_collection_aggregate,
)
from app.analytics.duckdb_conn import open_connection
from app.analytics.sql_sandbox import SqlSandboxError
from app.audit.writer import write_audit
from app.auth.dependency import is_read_only_mode
from app.collections import repository as collections_repo
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import masked_fields_for
from app.configs import repository as configs_repo
from app.configs.alert_condition import evaluate_condition
from app.configs.schemas import (
    AlertChannelEmail,
    AlertChannelWebhook,
    AlertRulePayload,
    render_message_template,
)
from app.db import request_scoped_session
from app.i18n_core import format_local, tr, with_default_tz
from app.items import repository as items_repo
from app.items.models import Item
from app.job_errors import INTERNAL_ERROR_MESSAGE
from app.jobs import app
from app.jobs.common import notify_best_effort, resolve_owner_user
from app.jobs.common import session_factory as _session_factory
from app.jobs.enqueue import enqueue
from app.outbox.emit import emit
from app.settings import get_settings
from app.sharing.authorization import can
from app.sharing.emit_filter import creator_can_read
from app.sharing.geo_limits import resolve_geo_limits
from app.sharing.repository import share_recipient_ids
from app.users.models import User
from app.users.repository import user_locale, user_timezone

logger = logging.getLogger(__name__)


class AlertEvaluationError(Exception):
    """Anything that keeps this evaluation from producing a value — always
    caught, always turns into an `error` evaluation row, never a crash."""


_TERMINAL_STATES = {"ok", "firing", "error"}


def _previous_terminal_evaluation(evaluations, *, current_evaluation_id: str):
    """Walk `evaluations` (most-recent-first, per list_evaluations) past the
    current evaluation AND any other leading "pending" rows, returning the
    first terminal-state (ok/firing/error) row.

    Two distinct evaluations can legitimately be "pending" at once: the
    current one being processed right now (committed before deferring, see
    sweep_alert_rules_task), and — when a worker crashed or was restarted
    mid-evaluation — an older one that list_due_rules reclaimed after
    _PENDING_RECLAIM_MINUTES and superseded with a fresh row. Both must be
    skipped; only a real terminal state counts as "the previous state",
    otherwise a reclaim spuriously looks like a transition out of "pending"
    even when the rule's actual state never changed.

    Returns None if the rule has no prior terminal evaluation at all (first
    real run)."""
    for evaluation in evaluations:
        if evaluation.id == current_evaluation_id:
            continue
        if evaluation.state not in _TERMINAL_STATES:
            continue
        if evaluation.error == alerts_repo.STALE_EVALUATION_ERROR:
            continue
        return evaluation
    return None


def _previous_terminal_state(evaluations, *, current_evaluation_id: str) -> str | None:
    previous = _previous_terminal_evaluation(
        evaluations, current_evaluation_id=current_evaluation_id
    )
    return previous.state if previous is not None else None


def _earlier_terminal(
    evaluations: Iterable[AlertEvaluation], *, current_evaluation_id: str
) -> Iterator[AlertEvaluation]:
    """Évaluations terminales réelles antérieures à la courante, plus récente d'abord (mêmes
    exclusions que _previous_terminal_evaluation)."""
    for evaluation in evaluations:
        if (
            evaluation.id != current_evaluation_id
            and evaluation.state in _TERMINAL_STATES
            and evaluation.error != alerts_repo.STALE_EVALUATION_ERROR
        ):
            yield evaluation


def _consecutive_breaches(
    evaluations: Iterable[AlertEvaluation], *, current_evaluation_id: str
) -> int:
    """K05 : nombre d'évaluations antérieures consécutives où la condition tenait. Une
    évaluation en `error` (condition inconnue) est ignorée : elle n'interrompt pas la série."""
    count = 0
    for evaluation in _earlier_terminal(evaluations, current_evaluation_id=current_evaluation_id):
        if evaluation.state == "error":
            continue
        if evaluation.condition_met is not True:
            break
        count += 1
    return count


def _last_decided_state(
    evaluations: Iterable[AlertEvaluation], *, current_evaluation_id: str
) -> str | None:
    """K05 : dernier état `ok`/`firing` (une erreur transitoire ne clôt pas un épisode)."""
    return next(
        (
            e.state
            for e in _earlier_terminal(evaluations, current_evaluation_id=current_evaluation_id)
            if e.state != "error"
        ),
        None,
    )


def _episode_acknowledged(
    evaluations: Iterable[AlertEvaluation], *, current_evaluation_id: str
) -> bool:
    """K05 : l'épisode `firing` en cours (lignes `firing` consécutives) a-t-il été accusé."""
    for evaluation in _earlier_terminal(evaluations, current_evaluation_id=current_evaluation_id):
        if evaluation.state != "firing":
            return False
        if evaluation.acknowledged_at is not None:
            return True
    return False


# P20.03 : une livraison échouée est retentée à l'évaluation suivante (même
# état), au plus _MAX_NOTIFY_RETRIES fois d'affilée — vers les seuls canaux
# non livrés (REV-277d, notify_channels).
_MAX_NOTIFY_RETRIES = 5


def _should_retry_notification(evaluations, *, current_evaluation_id: str, new_state: str) -> bool:
    terminal = [
        e for e in evaluations if e.id != current_evaluation_id and e.state in _TERMINAL_STATES
    ]
    if not terminal or terminal[0].state != new_state:
        return False
    consecutive = 0
    for e in terminal:
        if e.notify_status != "failed":
            break
        consecutive += 1
    return 0 < consecutive <= _MAX_NOTIFY_RETRIES


def _analytics_base_uri() -> str:
    # Mirrors app.pipelines.jobs._analytics_base_uri exactly (same env var,
    # same fallback) — S3_CDC_BUCKET_BASE_URI is the test seam that points
    # run_collection_aggregate at local-disk GeoParquet fixtures instead of
    # a real S3/MinIO endpoint (see test_alert_jobs.py's `env` fixture).
    override = get_settings().s3_cdc_bucket_base_uri  # test seam, local-disk fixtures
    if override:
        return override
    bucket = get_settings().s3_cdc_bucket
    return f"s3://{bucket}/cdc"


def _get_alert_payload(session, *, item_id: str) -> AlertRulePayload:
    config = configs_repo.get_config_by_item(session, item_id)
    if config is None or config.config.kind != "alert":
        raise AlertEvaluationError(f"alert rule '{item_id}' not found")
    payload = config.config.alert
    assert payload is not None
    return payload


def _owner_user(session, *, tenant_id: str, item_id: str) -> User:
    # Same double-verification pattern as app.pipelines.jobs._acting_user:
    # evaluation runs with the RULE OWNER's permissions, re-checked at
    # evaluation time, never an implicit admin bypass.
    #
    # SP-43 Tâche 6 : corps migré vers app.jobs.common.resolve_owner_user
    # (identique) ; ce thin wrapper reconvertit son LookupError générique en
    # AlertEvaluationError — appelé depuis evaluate_alert_task, où cette
    # exception détermine le RÉSULTAT de l'évaluation (state="error"), pas
    # seulement une notification best-effort : ne jamais fusionner ce
    # comportement avec _notify (forme propre, webhook/email par canal,
    # HORS PÉRIMÈTRE de app.jobs.common.notify_best_effort — cf. note de
    # conception de la Tâche 6).
    try:
        return resolve_owner_user(session, tenant_id=tenant_id, item_id=item_id)
    except LookupError as exc:
        raise AlertEvaluationError(str(exc)) from exc


_ZERO_ON_EMPTY_AGGS = frozenset({"count", "countDistinct", "sum"})


def _measure_values(session, *, user: User, payload: AlertRulePayload) -> dict[str, float]:
    """Valeur de chaque mesure de la règle, par libellé, dans l'ordre déclaré (la première
    est la `value` historique)."""
    dataset_config = configs_repo.get_config_by_item(session, payload.datasetItemId)
    if dataset_config is None or dataset_config.config.kind != "dataset":
        raise AlertEvaluationError(f"dataset '{payload.datasetItemId}' not found")
    dataset = dataset_config.config.dataset
    assert dataset is not None

    # REV-119 : résout les mesures {metric} sur les métriques nommées du dataset.
    try:
        query = apply_dataset(payload.query, dataset)
    except UnknownAggregateField as exc:
        raise AlertEvaluationError(f"métrique inconnue : {exc.message}") from exc

    if dataset.source != "collection":
        raise AlertEvaluationError(
            f"alert evaluation only supports collection-sourced datasets (got '{dataset.source}')"
        )

    facts = items_repo.get_access_facts(
        session, tenant_id=user.tenant_id, item_id=payload.datasetItemId
    )
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise AlertEvaluationError(f"dataset '{payload.datasetItemId}' not readable by rule owner")

    collection_id = dataset.collectionId
    assert collection_id is not None
    col = collections_repo.get_collection(
        session, tenant_id=user.tenant_id, collection_id=collection_id
    )
    if col is None:
        raise AlertEvaluationError(f"collection '{collection_id}' not found")
    # GAP-27 : l'agrégat DuckDB lit le lac, hors RLS — refus (fail-closed) si le
    # propriétaire de la règle est limité géographiquement sur cette collection.
    if col.table_name in resolve_geo_limits(session, tenant_id=user.tenant_id, user_id=user.id):
        raise AlertEvaluationError("collection soumise à une limite géographique : alerte refusée")
    table_info = introspect_table(session, col.table_name)
    if payload.window is not None:
        # K05 : fenêtre glissante = borne basse typée sur un champ date/heure.
        window_field = payload.window.field
        col_type = next((c.type for c in table_info.columns if c.name == window_field), None)
        if col_type not in ("date", "datetime"):
            raise AlertEvaluationError(
                f"fenêtre : le champ « {window_field} » n'est pas une date ou une date-heure"
            )
        since = datetime.now(UTC) - timedelta(minutes=payload.window.minutes)
        key = f"{window_field}__gte"
        # DATA-13 : le filtre du dataset prime — la fenêtre ne peut que resserrer sa borne basse.
        existing = query.filters.get(key)
        if existing is not None:
            try:
                bound = datetime.fromisoformat(existing)
            except ValueError as exc:
                raise AlertEvaluationError(f"fenêtre : borne « {key} » illisible") from exc
            # Le lac compare en TIMESTAMPTZ sous TimeZone=UTC : une borne naïve est en UTC.
            since = max(since, bound if bound.tzinfo else bound.replace(tzinfo=UTC))
        query = query.model_copy(update={"filters": {**query.filters, key: since.isoformat()}})

    # GAP-22 (Finding I1, revue finale de branche) : ce 4e site réel
    # d'appel à run_collection_aggregate avait été manqué par l'inventaire
    # du plan d'origine (seules les 2 routes REST + 1 outil MCP avaient été
    # câblés). Sans ce masquage, un utilisateur qui peut créer une règle
    # d'alerte sur un dataset adossé à une collection — mais qui n'a pas
    # data.view_sensitive — pouvait lire la valeur réelle d'un agrégat sur
    # une colonne sensible via le résultat évalué de l'alerte (envoyé à un
    # webhook/e-mail). Même idiome que features/routes.py::aggregate_features.
    masked_fields = masked_fields_for(session, user, col)

    conn = open_connection(
        endpoint_url=get_settings().required("s3_endpoint_url"),
        access_key=get_settings().required("s3_access_key"),
        secret_key=get_settings().required("s3_secret_key"),
    )
    try:
        try:
            category_key, rows = run_collection_aggregate(
                conn,
                base_uri=_analytics_base_uri(),
                tenant_id=col.tenant_id,
                collection_id=col.id,
                table_info=table_info,
                request=with_default_tz(query, user.timezone),
                masked_fields=masked_fields,
            )
        except UnknownAggregateField as exc:
            # Un champ masqué (GAP-22) est rejeté comme "inconnu" par
            # _validate_fields — c'est le résultat attendu d'un défaut de
            # privilège, pas une "erreur inattendue" : sans cette conversion,
            # le filet générique de evaluate_alert_task le journalise en
            # ERROR avec une trace complète et affiche "erreur interne" à
            # l'auteur de la règle pour un cas parfaitement déterministe (même
            # esprit que aggregate_features, qui renvoie un 400 propre).
            raise AlertEvaluationError(
                f"l'agrégat référence un champ masqué ou inconnu : {exc.message}"
            ) from exc
    finally:
        conn.close()

    if len(rows) != 1:
        raise AlertEvaluationError(
            f"alert query must reduce to exactly one row (got {len(rows)}) — "
            "this should be impossible given AlertRulePayload's single-scalar validation"
        )
    # Must match aggregate.py's own row-keying exactly (_measures_for +
    # _measure_label): a rule saved with `measures: [{"agg": "sum", "field":
    # "amount"}]` (no explicit label) rows out keyed "sum_amount", not
    # "value" — reusing the real helpers (rather than re-deriving the label
    # here) is what keeps the two in agreement regardless of which
    # schema-legal query shape (top-level agg/field vs. a one-element
    # measures list, labelled or not) was used.
    row = rows[0]
    values: dict[str, float] = {}
    for measure in _measures_for(query):
        label = _measure_label(measure)
        if label not in row:
            raise AlertEvaluationError(
                f"expected measure '{label}' not present in aggregate result"
            )
        if row[label] is None and measure.agg in _ZERO_ON_EMPTY_AGGS:
            # P25 : sans groupBy l'agrégat rend toujours UNE ligne, lac vide compris
            # (REV-277c) ; somme d'un ensemble vide = NULL -> 0.
            values[label] = 0.0
            continue
        if row[label] is None:
            # Depuis SP-23, median/percentile/stddev n'ont pas de COALESCE (design
            # §3.1) : « indéfini n'est pas zéro ». float(None) lèverait un
            # TypeError, avalé par le filet large de evaluate_alert_task en un
            # « erreur interne : float() argument must be… » que l'utilisateur ne
            # peut pas interpréter. Message explicite, conformément à la règle
            # SP-16b « échouer proprement plutôt que mal-évaluer en silence ».
            raise AlertEvaluationError(
                f"l'agrégat « {label} » n'a pas de valeur définie sur cette fenêtre "
                "(médiane, centile ou écart-type sur un ensemble vide, non numérique "
                "ou d'une seule ligne)"
            )
        values[label] = float(row[label])
    return values


def _render_message(payload: AlertRulePayload, *, rule_name: str, value: float, state: str) -> str:
    # REV-444 : même fonction que la sonde de validation ; un gabarit ancien
    # refusé lève ValueError sans allocation (filet de _notify plus bas).
    return render_message_template(
        payload.messageTemplate,
        {
            "ruleName": rule_name,
            "value": value,
            "state": state,
            "datasetName": payload.datasetItemId,
        },
    )


def _channel_key(channel: AlertChannelWebhook | AlertChannelEmail) -> str:
    # Empreinte, jamais l'URL en clair : une URL de webhook peut porter un jeton.
    return hashlib.sha256(channel.model_dump_json().encode()).hexdigest()[:16]


def _notify(
    session,
    *,
    tenant_id: str,
    item_id: str,
    payload: AlertRulePayload,
    rule_name: str,
    value: float,
    state: str,
    values: dict[str, float] | None = None,
    actor_id: str | None = None,
    skip: frozenset[str] = frozenset(),
) -> tuple[str, str | None, dict[str, str]]:
    """Retourne (notify_status, notify_error, statut par canal) : "delivered"
    si tous les canaux ont livré, sinon "failed" + motifs joints (P20.01/03).
    Les canaux de `skip` (déjà livrés lors de l'épisode) ne sont pas renvoyés
    et restent "delivered" (REV-277d)."""
    message = _render_message(payload, rule_name=rule_name, value=value, state=state)
    failures: list[str] = []
    channels: dict[str, str] = {}
    for channel in payload.channels:
        key = _channel_key(channel)
        if key in skip:
            channels[key] = "delivered"
            continue
        success = False
        error_detail = None
        try:
            if isinstance(channel, AlertChannelWebhook):
                send_webhook(
                    channel,
                    session=session,
                    tenant_id=tenant_id,
                    item_id=item_id,
                    payload={
                        "ruleName": rule_name,
                        "state": state,
                        "value": value,
                        # K05 : chaque mesure d'un seuil composé, par libellé.
                        "values": values if values is not None else {"value": value},
                        "message": message,
                    },
                )
            elif isinstance(channel, AlertChannelEmail):
                send_email(
                    session,
                    tenant_id=tenant_id,
                    item_id=item_id,
                    channel=channel,
                    subject=tr(
                        "alert.subject",
                        user_locale(session, actor_id),
                        rule=rule_name,
                        state=state,
                    ),
                    body=message
                    + tr(
                        "mail.at",
                        user_locale(session, actor_id),
                        at=format_local(datetime.now(UTC), user_timezone(session, actor_id), None),
                    ),
                )
            success = True
        except NotifyError as exc:
            error_detail = str(exc)
            failures.append(f"{channel.kind}: {exc}")
            logger.warning("alert notification failed for rule %s: %s", item_id, exc)
        channels[key] = "delivered" if success else "failed"
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_kind="agent",
            action="alert.notify",
            object_type="item",
            object_id=item_id,
            payload={
                "channel": channel.kind,
                "state": state,
                "success": success,
                "error": error_detail,
            },
        )
    if failures:
        return "failed", "; ".join(failures), channels
    return "delivered", None, channels


@app.task(queue="maintenance")
def evaluate_alert_task(evaluation_id: str, tenant_id: str) -> None:
    if is_read_only_mode():
        # c02-008 : mode lecture seule/démo — même court-circuit que le balayage.
        logger.info("mode lecture seule : évaluation d'alerte %s ignorée", evaluation_id)
        return
    factory = _session_factory()

    with request_scoped_session(factory) as session:
        evaluation = alerts_repo.get_evaluation(
            session, tenant_id=tenant_id, evaluation_id=evaluation_id
        )
        if evaluation is None:
            logger.error("alert evaluation %s introuvable (tenant %s)", evaluation_id, tenant_id)
            return
        item_id = evaluation.alert_rule_item_id
        # P20.06 : les audits d'évaluation/notification portent le propriétaire de la
        # règle (actor_kind reste "agent"), pour que « Mes tâches » les retrouve.
        owner_id = session.scalar(
            select(Item.owner_id).where(Item.id == item_id, Item.tenant_id == tenant_id)
        )

    with request_scoped_session(factory) as session:
        try:
            payload = _get_alert_payload(session, item_id=item_id)
            user = _owner_user(session, tenant_id=tenant_id, item_id=item_id)
            values = _measure_values(session, user=user, payload=payload)
            value = next(iter(values.values()))

            conn = open_connection(
                endpoint_url=get_settings().required("s3_endpoint_url"),
                access_key=get_settings().required("s3_access_key"),
                secret_key=get_settings().required("s3_secret_key"),
            )
            try:
                condition_holds = evaluate_condition(conn, payload.condition.expr, value, values)
            except (duckdb.Error, SqlSandboxError) as exc:
                # K05 : une condition qui cite une mesure absente (seuil composé) est une
                # erreur de la règle, affichée telle quelle à son auteur.
                raise AlertEvaluationError(f"condition invalide : {exc}") from exc
            finally:
                conn.close()

            # NOT get_latest_evaluation(...): by construction, THIS evaluation
            # (still "pending" in the DB at this point, see get_evaluation
            # above) is always the most recently created row for this rule —
            # get_latest_evaluation would return it right back, and excluding
            # it by id would just null the result out every single time,
            # never actually reaching the real previous evaluation behind it.
            # list_evaluations (already ordered most-recent-first) lets us
            # walk past self AND any other leading "pending" rows (a worker
            # crash/restart can leave a stuck pending evaluation that
            # list_due_rules later reclaims and supersedes — see
            # _previous_terminal_state) instead of relying on ordering alone.
            history = alerts_repo.list_evaluations(
                session, tenant_id=tenant_id, alert_rule_item_id=item_id
            )
            previous_state = _previous_terminal_state(history, current_evaluation_id=evaluation_id)
            # K05 : `forEvaluations` dépassements consécutifs avant de déclencher ; une règle
            # déjà `firing` le reste tant que la condition tient.
            breaches = (
                1 + _consecutive_breaches(history, current_evaluation_id=evaluation_id)
                if condition_holds
                else 0
            )
            new_state = (
                "firing"
                if condition_holds
                and (
                    _last_decided_state(history, current_evaluation_id=evaluation_id) == "firing"
                    or breaches >= payload.condition.forEvaluations
                )
                else "ok"
            )
            # P20.05 : la première observation à « ok » est silencieuse ; la première
            # à « firing » notifie, comme tout changement d'état ensuite.
            transitioned = (
                new_state == "firing" if previous_state is None else previous_state != new_state
            )
            # K05 : épisode accusé = plus de relance ; épisode `firing` dont la notification a
            # été réduite au silence = livré une fois le silence levé (`carry`).
            acknowledged = (
                not transitioned
                and new_state == "firing"
                and _episode_acknowledged(history, current_evaluation_id=evaluation_id)
            )
            previous = _previous_terminal_evaluation(history, current_evaluation_id=evaluation_id)
            carry = (
                not transitioned
                and not acknowledged
                and new_state == "firing"
                and previous is not None
                and previous.notify_status == "silenced"
            )
            # P20.03 : même état que l'évaluation précédente dont la livraison a échoué.
            retry = (
                not transitioned
                and not acknowledged
                and not carry
                and _should_retry_notification(
                    history, current_evaluation_id=evaluation_id, new_state=new_state
                )
            )
            silenced = payload.silencedUntil is not None and datetime.now(UTC) < (
                payload.silencedUntil
            )
            # REV-277d : canaux déjà livrés pendant cet épisode, à ne pas renvoyer.
            delivered: frozenset[str] = frozenset()
            if retry:
                done = (previous.notify_channels if previous is not None else None) or {}
                delivered = frozenset(k for k, s in done.items() if s == "delivered")

            alerts_repo.mark_evaluated(
                session,
                evaluation_id=evaluation_id,
                value=value,
                state=new_state,
                transitioned=transitioned,
                condition_met=condition_holds,
            )
            if transitioned and new_state == "firing":
                # GEO-22 / P5 : sans `value` ; livré aux seuls créateurs pouvant lire la règle.
                facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=item_id)
                emit(
                    session,
                    tenant_id=tenant_id,
                    event_type="alert.fired",
                    payload={"itemId": item_id},
                    only_if=creator_can_read(session, facts),
                )
            write_audit(
                session,
                tenant_id=tenant_id,
                actor_id=owner_id,
                actor_kind="agent",
                action="alert.evaluate",
                object_type="item",
                object_id=item_id,
                payload={
                    "value": value,
                    "state": new_state,
                    "transitioned": transitioned,
                    "conditionMet": condition_holds,
                },
            )
        except AlertEvaluationError as exc:
            alerts_repo.mark_evaluated(
                session,
                evaluation_id=evaluation_id,
                value=None,
                state="error",
                transitioned=False,
                error=str(exc),
            )
            write_audit(
                session,
                tenant_id=tenant_id,
                actor_id=owner_id,
                actor_kind="agent",
                action="alert.evaluate",
                object_type="item",
                object_id=item_id,
                payload={"error": str(exc)},
            )
            return
        except Exception:  # toute erreur inattendue finit "error", jamais un run zombie
            logger.exception("alert evaluation %s : erreur inattendue", evaluation_id)
            # Si l'exception vient d'une vraie erreur DB survenue plus haut
            # dans le chemin succès (ex. write_audit), la transaction
            # Postgres est laissée "aborted" : toute nouvelle commande sur
            # CETTE session échouerait avec InFailedSqlTransaction, une
            # exception non interceptée qui s'échapperait de ce bloc except
            # lui-même et laisserait l'évaluation "pending" pour toujours au
            # lieu de "error" (cf. AlertEvaluationError, docstring : "always
            # caught, always turns into an error evaluation row, never a
            # crash"). rollback() rend la session réutilisable AVANT de
            # retenter des écritures — même patron que
            # app.reports.jobs._record_trigger_failure (ligne 149). Un
            # rollback sur une session déjà saine (l'exception d'origine
            # n'a jamais touché la DB) est un no-op sans effet de bord.
            session.rollback()
            error_detail = INTERNAL_ERROR_MESSAGE
            alerts_repo.mark_evaluated(
                session,
                evaluation_id=evaluation_id,
                value=None,
                state="error",
                transitioned=False,
                error=error_detail,
            )
            # Sibling of the AlertEvaluationError branch above: an
            # unexpected error (SqlSandboxError statement timeout, a DuckDB
            # IOException on a collection with no CDC data yet, a KeyError
            # from a missing S3_* env var, ...) is still a real evaluation
            # transition to "error" and must be audited exactly like the
            # "expected" error path is — this was previously missing here.
            write_audit(
                session,
                tenant_id=tenant_id,
                actor_id=owner_id,
                actor_kind="agent",
                action="alert.evaluate",
                object_type="item",
                object_id=item_id,
                payload={"error": error_detail},
            )
            return

        # The measured state (ok/firing/error above) is already durably
        # recorded (mark_evaluated + write_audit, still uncommitted but
        # flushed in this same transaction) BEFORE notification is even
        # attempted. Notification failures below are deliberately confined
        # to their own broad try/except and their own audit entry — they
        # must never reach mark_evaluated again for this evaluation. If they
        # did (as before this fix), an unguarded failure inside _notify or
        # _render_message (a KeyError/IndexError/ValueError from a malformed
        # messageTemplate, or a non-NotifyError exception from secret
        # decryption) would propagate to a generic handler that overwrites
        # the just-recorded real ok/firing state with "error" — making the
        # NEXT tick see "error" as the previous state, re-derive
        # transitioned=True, and re-notify every channel indefinitely,
        # including ones that already succeeded.
        if (transitioned or retry or carry) and silenced:
            alerts_repo.mark_notified(session, evaluation_id=evaluation_id, status="silenced")
        elif transitioned or retry or carry:
            item = items_repo.get_item(session, tenant_id=tenant_id, item_id=item_id)
            rule_name = item.title if item else item_id
            notify_status: str | None
            notify_error: str | None
            notify_channels: dict[str, str] | None
            try:
                notify_status, notify_error, notify_channels = _notify(
                    session,
                    tenant_id=tenant_id,
                    item_id=item_id,
                    payload=payload,
                    rule_name=rule_name,
                    value=value,
                    values=values,
                    state=new_state,
                    actor_id=owner_id,
                    skip=delivered,
                )
            except Exception:
                # _notify itself already catches NotifyError per-channel and
                # audits per-channel; this is the backstop for anything else
                # (e.g. _render_message on a malformed
                # template — save-time validation in
                # AlertRulePayload._require_valid_message_template makes this
                # unreachable for new rules, but pre-existing rules saved
                # before that validator existed are still possible).
                logger.exception(
                    "alert notification pipeline %s : erreur inattendue", evaluation_id
                )
                notify_status, notify_error = "failed", INTERNAL_ERROR_MESSAGE
                notify_channels = None  # inconnu : la relance visera tous les canaux
                write_audit(
                    session,
                    tenant_id=tenant_id,
                    actor_id=owner_id,
                    actor_kind="agent",
                    action="alert.notify",
                    object_type="item",
                    object_id=item_id,
                    payload={
                        "channel": None,
                        "state": new_state,
                        "success": False,
                        "error": notify_error,
                    },
                )
            alerts_repo.mark_notified(
                session,
                evaluation_id=evaluation_id,
                status=notify_status,
                error=notify_error,
                channels=notify_channels,
            )
            # P20.12 : notification in-app au propriétaire (alerte déclenchée ou
            # livraison en échec) — une fois par épisode, à la transition
            # seulement, jamais à chaque relance (REV-277d). Session dédiée.
            if (
                owner_id is not None
                and not retry
                and (notify_status == "failed" or new_state == "firing")
            ):
                message = notify_error or _render_message(
                    payload, rule_name=rule_name, value=value, state=new_state
                )
                # AUD-130 : une alerte déclenchée notifie aussi les membres des groupes avec
                # lesquels elle est partagée ; un échec de livraison reste l'affaire du
                # propriétaire seul.
                recipients = {owner_id}
                if new_state == "firing":
                    recipients |= _share_recipients(tenant_id=tenant_id, item_id=item_id)
                for recipient in sorted(recipients):
                    notify_best_effort(
                        _session_factory(),
                        tenant_id=tenant_id,
                        recipient_user_id=recipient,
                        kind="alert",
                        status="failure",
                        item_id=item_id,
                        item_resource_type="alert",
                        item_title=rule_name,
                        error=message,
                    )


def _share_recipients(*, tenant_id: str, item_id: str) -> set[str]:
    try:
        with request_scoped_session(_session_factory()) as session:
            return set(share_recipient_ids(session, tenant_id=tenant_id, item_id=item_id))
    except Exception:  # best-effort, comme notify_best_effort
        logger.exception("alerte : échec de la résolution des membres des groupes de partage")
        return set()


@app.periodic(cron="*/5 * * * *")
@app.task(queue="maintenance", queueing_lock="sweep_alert_rules_task")
def sweep_alert_rules_task(timestamp: int) -> None:
    if is_read_only_mode():
        logger.info("mode lecture seule : balayage d'alertes ignoré")
        return
    factory = _session_factory()
    with request_scoped_session(factory) as session:
        due = alerts_repo.list_due_rules(session)
        for item_id, tenant_id in due:
            evaluation = alerts_repo.create_evaluation(
                session, tenant_id=tenant_id, alert_rule_item_id=item_id
            )
            # Commit avant de déférer — même raison que run_pipeline_sweep_task.
            session.commit()
            # Defer en échec : file indisponible, on arrête le balayage ; cette évaluation
            # (`pending`) revient après _PENDING_RECLAIM_MINUTES, les règles restantes au
            # tick suivant.
            if not enqueue(
                evaluate_alert_task,
                best_effort=True,
                attempts=1,
                evaluation_id=evaluation.id,
                tenant_id=tenant_id,
            ):
                break  # file indisponible : les lignes restantes attendent le tick suivant
