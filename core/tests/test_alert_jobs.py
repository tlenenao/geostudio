# SPDX-License-Identifier: Apache-2.0
"""evaluate_alert_task (SP-16b) against real Postgres+DuckDB — mirrors
test_pipeline_jobs.py's postgis-marked fixture exactly (real collection
table, real CDC GeoParquet partition on local disk via
S3_CDC_BUCKET_BASE_URI)."""

import geopandas as gpd
import pytest
from procrastinate import testing
from shapely.geometry import Point
from sqlalchemy import select, text

from app.alerts import jobs as alert_jobs
from app.alerts import repository as alerts_repo
from app.audit.models import AuditLog
from app.collections.ddl import apply_collection_ddl
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import Base, make_session_factory
from app.items import repository as items_repo  # noqa: F401 -- registers Item on Base.metadata
from app.items.models import Item
from app.job_errors import INTERNAL_ERROR_MESSAGE
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis


def _write_partition(base_dir, *, tenant_id, collection_id, rows):
    partition_dir = (
        base_dir / f"tenant_id={tenant_id}" / f"collection_id={collection_id}" / "dt=2026-08-07"
    )
    partition_dir.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    gdf.to_parquet(partition_dir / "part-1.parquet")


def _alert_body(dataset_item_id, *, expr="value > 2", query=None):
    return {
        "kind": "alert",
        "alert": {
            "datasetItemId": dataset_item_id,
            "query": query or {"agg": "count"},
            "condition": {"expr": expr},
            "refreshPolicy": {"enabled": True, "cron": "*/5 * * * *"},
            "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
        },
    }


@pytest.fixture()
def env(pg_engine, monkeypatch, tmp_path):
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.execute(
            text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, description, "
                "pk_column, geometry_column, is_public, editable, created_at, updated_at) "
                "VALUES ('incidents', :t, :o, 'incidents', 'Incidents', '', 'id', "
                "'geometry', false, true, "
                "now(), now())"
            ),
            {"t": tenant.id, "o": user.id},
        )
        s.execute(
            text(
                "CREATE TABLE incidents (id SERIAL PRIMARY KEY, tenant_id VARCHAR, "
                "category VARCHAR, geometry geometry(Point, 4326))"
            )
        )
        apply_collection_ddl(s, "incidents")

        dataset_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Incidents dataset",
        )
        dataset_config = BuilderConfig.model_validate(
            {
                "kind": "dataset",
                "dataset": {"source": "collection", "collectionId": "incidents", "columns": {}},
            }
        )
        configs_repo.create_config(s, dataset_config, item_id=dataset_item.id, tenant_id=tenant.id)

        alert_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="Trop d'incidents",
        )
        alert_config = BuilderConfig.model_validate(_alert_body(dataset_item.id))
        configs_repo.create_config(s, alert_config, item_id=alert_item.id, tenant_id=tenant.id)
        s.commit()
        alert_item_id = alert_item.id

    _write_partition(
        tmp_path,
        tenant_id=tenant.id,
        collection_id="incidents",
        rows=[
            {
                "id": 1,
                "category": "a",
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(1.0, 45.0),
            },
            {
                "id": 2,
                "category": "b",
                "_op": "insert",
                "_lsn": 2,
                "_ts": 1.0,
                "geometry": Point(1.1, 45.1),
            },
            {
                "id": 3,
                "category": "c",
                "_op": "insert",
                "_lsn": 3,
                "_ts": 1.0,
                "geometry": Point(1.2, 45.2),
            },
        ],
    )
    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))

    in_memory = testing.InMemoryConnector()
    with alert_jobs.app.replace_connector(in_memory) as app:
        yield app, Session, tenant, alert_item_id
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "DROP TABLE incidents; "
                "TRUNCATE alert_evaluations, items, configs, config_revisions, collections, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_evaluate_alert_task_transitions_ok_to_firing_and_notifies(env, monkeypatch):
    app, Session, tenant, alert_item_id = env
    with Session() as s:
        s.add(
            OutboundWebhook(
                id="hk",
                tenant_id=tenant.id,
                url="https://example.invalid/h",
                event_types=["alert.fired"],
                secret_name="x",
                created_by=s.scalar(select(Item.owner_id).where(Item.id == alert_item_id)),
            )
        )
        s.commit()
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )

    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id

    alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert latest.state == "firing"  # count=3 > 2
        assert latest.value == 3.0
        assert latest.transitioned is True
    assert len(sent) == 1
    assert sent[0]["state"] == "firing"
    # GEO-22 / P5 : alert.fired part dans l'outbox, sans `value`.
    with Session() as s:
        evs = s.scalars(select(OutboxEvent).where(OutboxEvent.event_type == "alert.fired")).all()
        assert [(e.webhook_id, e.payload["itemId"]) for e in evs] == [("hk", alert_item_id)]
        assert "value" not in evs[0].payload


def test_evaluate_alert_task_does_not_renotify_while_state_is_stable(env, monkeypatch):
    _, Session, tenant, alert_item_id = env
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )

    for _ in range(2):
        with Session() as s:
            evaluation = alerts_repo.create_evaluation(
                s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
            )
            s.commit()
            evaluation_id = evaluation.id
        # A fresh InMemoryConnector per iteration, not the one shared by the
        # `env` fixture: InMemoryConnector.run_worker() opens a fresh asyncio
        # event loop (asyncio.run) and closes it at the end of that call —
        # the connector's `_loop` reference (used by a later `.defer()`'s
        # notify) then points at a CLOSED loop, so reusing the same
        # connector for a second defer+run_worker cycle raises "RuntimeError:
        # Event loop is closed". No other test in this suite loops
        # defer+run_worker on one connector (confirmed by inspection of
        # test_pipeline_jobs.py/test_harvest_jobs.py/etc — each calls it
        # once per fixture-provided connector); replacing the connector
        # again here for each cycle sidesteps the staleness instead of
        # relying on that never-before-exercised reuse.
        with alert_jobs.app.replace_connector(testing.InMemoryConnector()) as app:
            alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
            app.run_worker(wait=False, queues=["maintenance"])

    # Two evaluations, both "firing" (count=3 > 2 both times): only the
    # FIRST should have notified — the second is a stable repeat.
    assert len(sent) == 1
    with Session() as s:
        rows = alerts_repo.list_evaluations(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert [r.transitioned for r in rows] == [False, True]  # most-recent first


def test_evaluate_alert_task_marks_error_on_arcgis_sourced_dataset(
    pg_engine, monkeypatch, tmp_path
):
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        dataset_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Arcgis dataset",
        )
        dataset_config = BuilderConfig.model_validate(
            {
                "kind": "dataset",
                "dataset": {"source": "arcgis", "arcgisItemId": "external-1", "columns": {}},
            }
        )
        configs_repo.create_config(s, dataset_config, item_id=dataset_item.id, tenant_id=tenant.id)
        alert_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="Arcgis alert",
        )
        alert_config = BuilderConfig.model_validate(_alert_body(dataset_item.id))
        configs_repo.create_config(s, alert_config, item_id=alert_item.id, tenant_id=tenant.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item.id
        )
        s.commit()
        alert_item_id, evaluation_id = alert_item.id, evaluation.id

    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))

    in_memory = testing.InMemoryConnector()
    with alert_jobs.app.replace_connector(in_memory) as app:
        alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
        app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert latest.state == "error"
        assert "collection-sourced" in latest.error

    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE alert_evaluations, items, configs, config_revisions, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_evaluate_alert_task_evaluates_a_measures_declared_rule_without_explicit_label(
    pg_engine, monkeypatch, tmp_path
):
    # Regression (final-review Finding 1): a rule saved with `query:
    # {"measures": [{"agg": "count"}]}` (schema-legal, no explicit label)
    # used to compute label=None in _measure_value while aggregate.py's own
    # row-keying (_measures_for + _measure_label) keys the row "count" —
    # "None not in row" was always true, so this shape could never evaluate.
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.execute(
            text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, description, "
                "pk_column, geometry_column, is_public, editable, created_at, updated_at) "
                "VALUES ('incidents', :t, :o, 'incidents', 'Incidents', '', 'id', "
                "'geometry', false, true, "
                "now(), now())"
            ),
            {"t": tenant.id, "o": user.id},
        )
        s.execute(
            text(
                "CREATE TABLE incidents (id SERIAL PRIMARY KEY, tenant_id VARCHAR, "
                "category VARCHAR, geometry geometry(Point, 4326))"
            )
        )
        apply_collection_ddl(s, "incidents")

        dataset_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Incidents dataset",
        )
        dataset_config = BuilderConfig.model_validate(
            {
                "kind": "dataset",
                "dataset": {"source": "collection", "collectionId": "incidents", "columns": {}},
            }
        )
        configs_repo.create_config(s, dataset_config, item_id=dataset_item.id, tenant_id=tenant.id)

        alert_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="Measures alert",
        )
        alert_config = BuilderConfig.model_validate(
            _alert_body(dataset_item.id, query={"measures": [{"agg": "count"}]})
        )
        configs_repo.create_config(s, alert_config, item_id=alert_item.id, tenant_id=tenant.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item.id
        )
        s.commit()
        alert_item_id, evaluation_id = alert_item.id, evaluation.id

    _write_partition(
        tmp_path,
        tenant_id=tenant.id,
        collection_id="incidents",
        rows=[
            {
                "id": 1,
                "category": "a",
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(1.0, 45.0),
            },
            {
                "id": 2,
                "category": "b",
                "_op": "insert",
                "_lsn": 2,
                "_ts": 1.0,
                "geometry": Point(1.1, 45.1),
            },
            {
                "id": 3,
                "category": "c",
                "_op": "insert",
                "_lsn": 3,
                "_ts": 1.0,
                "geometry": Point(1.2, 45.2),
            },
        ],
    )
    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))

    in_memory = testing.InMemoryConnector()
    with alert_jobs.app.replace_connector(in_memory) as app:
        alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
        app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert latest.state == "firing"  # count=3 > 2
        assert latest.value == 3.0
        assert latest.error is None

    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "DROP TABLE incidents; "
                "TRUNCATE alert_evaluations, items, configs, config_revisions, collections, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_notify_failure_does_not_overwrite_measured_state_or_cause_renotify(env, monkeypatch):
    # Regression (final-review Finding 2): a non-NotifyError exception
    # escaping the notification step (e.g. .format() on a malformed
    # template, or a decryption error) used to propagate to the task's
    # outer generic `except Exception`, which called mark_evaluated(...,
    # state="error") a SECOND time — overwriting the just-recorded real
    # "firing" state. Next tick then saw "error" as the previous state,
    # treated "firing" as a fresh transition, and re-notified every
    # channel indefinitely (including ones that already succeeded).
    app, Session, tenant, alert_item_id = env
    monkeypatch.setattr(
        alert_jobs,
        "send_webhook",
        lambda channel, payload, **_kw: (_ for _ in ()).throw(
            ValueError("boom, not a NotifyError")
        ),
    )

    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id

    alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        # The real measured state must survive the notification failure.
        assert latest.state == "firing"  # count=3 > 2
        assert latest.value == 3.0
        assert latest.transitioned is True

        notify_rows = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "alert.notify", AuditLog.object_id == alert_item_id
            )
        ).all()
        assert len(notify_rows) == 1
        assert notify_rows[0].payload["success"] is False

    # Second tick: state is still "firing" (webhook keeps failing the same
    # way) — this must NOT be treated as a fresh transition (the previous
    # state was correctly recorded as "firing", not corrupted to "error"),
    # but since P20.03 the failed delivery is RETRIED once (retry, not
    # transition).
    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id

    with alert_jobs.app.replace_connector(testing.InMemoryConnector()) as app2:
        alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
        app2.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert latest.state == "firing"
        assert latest.transitioned is False  # stable repeat, not a transition
        assert latest.notify_status == "failed"  # P20.03 : retry attempted, still failing

        notify_rows = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "alert.notify", AuditLog.object_id == alert_item_id
            )
        ).all()
        assert len(notify_rows) == 2  # P20.03 : the failed delivery was retried


def test_evaluate_alert_task_writes_audit_log_on_unexpected_error(env, monkeypatch):
    # Regression (final-review Finding 3): the generic `except Exception`
    # branch changed evaluation.state to "error" but never wrote an
    # audit_log entry, unlike its AlertEvaluationError sibling — silently
    # dropping the audit trail for the most likely real production failures
    # (SqlSandboxError timeout, DuckDB IOException, missing S3_* env var...).
    app, Session, tenant, alert_item_id = env
    monkeypatch.setattr(
        alert_jobs,
        "_measure_values",
        lambda session, *, user, payload: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id

    alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        assert latest.state == "error"
        assert latest.error == INTERNAL_ERROR_MESSAGE

        rows = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "alert.evaluate", AuditLog.object_id == alert_item_id
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].payload["error"] == INTERNAL_ERROR_MESSAGE


def test_evaluate_alert_task_reports_an_undefined_aggregate_instead_of_an_internal_error(
    env, monkeypatch
):
    """Depuis SP-23, median/percentile/stddev peuvent légitimement rendre NULL
    (pas de COALESCE, design §3.1). `float(None)` produisait un TypeError avalé
    par le filet large de la tâche, donc un message « erreur interne : float()
    argument must be… » illisible (revue finale SP-23, I4b)."""
    app, Session, tenant, alert_item_id = env
    with Session() as s:
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        existing = configs_repo.get_config_by_item(s, alert_item_id)
        dataset_item_id = existing.config.alert.datasetItemId
        alert_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="Médiane indéfinie",
        )
        # `category` est une colonne texte : TRY_CAST(... AS DOUBLE) la met
        # toute à NULL, donc QUANTILE_CONT rend NULL — l'agrégat n'a pas de
        # valeur définie sur cette fenêtre.
        alert_config = BuilderConfig.model_validate(
            _alert_body(dataset_item_id, query={"agg": "median", "field": "category"})
        )
        configs_repo.create_config(s, alert_config, item_id=alert_item.id, tenant_id=tenant.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item.id
        )
        s.commit()
        undefined_alert_item_id, evaluation_id = alert_item.id, evaluation.id

    alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["maintenance"])

    with Session() as s:
        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=undefined_alert_item_id
        )
        assert latest.state == "error"
        assert "pas de valeur définie" in latest.error
        assert "erreur interne" not in latest.error


def test_evaluate_alert_task_recovers_from_a_poisoned_session_on_success_path(env, monkeypatch):
    # Regression (SP-42, F-coeur-automatisation-03): evaluate_alert_task
    # shares ONE session across the success path (mark_evaluated +
    # write_audit) and the generic `except Exception` fallback. If the
    # success path's write_audit (its FIRST call) raises a real DB error,
    # the transaction is left aborted — the except block then retries
    # mark_evaluated/write_audit on that SAME poisoned session, which
    # raises a fresh InFailedSqlTransaction that escapes evaluate_alert_task
    # entirely (uncaught), leaving the evaluation "pending" forever instead
    # of "error" — contradicting AlertEvaluationError's own docstring
    # ("always caught, always turns into an error evaluation row, never a
    # crash"). A session.rollback() before the fallback's writes is the fix
    # (same pattern already used by app.reports.jobs._record_trigger_failure).
    app, Session, tenant, alert_item_id = env
    monkeypatch.setattr(
        alert_jobs, "_measure_values", lambda session, *, user, payload: {"value": 5.0}
    )
    monkeypatch.setattr(
        alert_jobs, "evaluate_condition", lambda conn, expr, value, values: value > 2
    )

    original_write_audit = alert_jobs.write_audit
    call_count = {"n": 0}

    def poisoning_write_audit(session, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            # A real DB error on the success path's write_audit call,
            # aborting the current Postgres transaction.
            session.execute(text("SELECT 1/0"))
            return None
        return original_write_audit(session, **kwargs)

    monkeypatch.setattr(alert_jobs, "write_audit", poisoning_write_audit)

    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id

    # No exception should escape: AlertEvaluationError's own docstring
    # promises "always caught, always turns into an error evaluation row,
    # never a crash" — a poisoned session must not break that promise.
    alert_jobs.evaluate_alert_task(evaluation_id=evaluation_id, tenant_id=tenant.id)

    with Session() as s:
        latest = alerts_repo.get_evaluation(s, tenant_id=tenant.id, evaluation_id=evaluation_id)
        assert latest.state == "error"


def _setup_sensitive_alert(
    pg_engine, *, owner_bootstrap_admin: bool
) -> tuple[object, object, str, str]:
    """Collection avec une colonne `salary` marquée sensible
    (`sensitive_fields`), une règle d'alerte qui somme cette colonne, et un
    propriétaire soit admin (porte data.view_sensitive par défaut), soit un
    utilisateur `creator` ordinaire (ne le porte pas, BUILT_IN_ROLE_PRIVILEGES)
    — GAP-22, Finding I1 (revue finale de branche) : `_measure_value`
    n'appelait `run_collection_aggregate` sans jamais passer `masked_fields`,
    4e site réel manqué par l'inventaire du plan d'origine."""
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="owner",
            username="owner",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=owner_bootstrap_admin,
        )
        # REV-276 : le propriétaire de la COLLECTION lit en clair ; le masquage
        # visé ici est celui du propriétaire de l'alerte, étranger à la collection.
        col_owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="col-owner",
            username="col-owner",
            email=None,
            first_name="",
            last_name="",
        )
        s.flush()
        s.execute(
            text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, "
                "description, pk_column, geometry_column, is_public, editable, "
                "sensitive_fields, created_at, updated_at) "
                "VALUES ('salaries', :t, :o, 'salaries', 'Salaries', '', 'id', "
                "'geometry', false, true, '[\"salary\"]', now(), now())"
            ),
            {"t": tenant.id, "o": col_owner.id},
        )
        s.execute(
            text(
                "CREATE TABLE salaries (id SERIAL PRIMARY KEY, tenant_id VARCHAR, "
                "salary INTEGER, geometry geometry(Point, 4326))"
            )
        )
        apply_collection_ddl(s, "salaries")

        dataset_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            resource_type="dataset",
            title="Salaries dataset",
        )
        dataset_config = BuilderConfig.model_validate(
            {
                "kind": "dataset",
                "dataset": {"source": "collection", "collectionId": "salaries", "columns": {}},
            }
        )
        configs_repo.create_config(s, dataset_config, item_id=dataset_item.id, tenant_id=tenant.id)

        alert_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            resource_type="alert",
            title="Salary sum",
        )
        alert_config = BuilderConfig.model_validate(
            _alert_body(
                dataset_item.id,
                expr="value > 0",
                query={"agg": "sum", "field": "salary"},
            )
        )
        configs_repo.create_config(s, alert_config, item_id=alert_item.id, tenant_id=tenant.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item.id
        )
        s.commit()
        alert_item_id, evaluation_id = alert_item.id, evaluation.id

    return Session, tenant, alert_item_id, evaluation_id


def _teardown_sensitive_alert(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "DROP TABLE IF EXISTS salaries; "
                "TRUNCATE alert_evaluations, items, configs, config_revisions, collections, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_evaluate_alert_task_masks_sensitive_column_for_owner_without_privilege(
    pg_engine, monkeypatch, tmp_path
):
    Session, tenant, alert_item_id, evaluation_id = _setup_sensitive_alert(
        pg_engine, owner_bootstrap_admin=False
    )
    try:
        # 45000€ réel — s'il fuit, l'évaluation réussirait avec value=45000.0
        # au lieu d'échouer proprement en "error" (champ masqué => inconnu
        # pour run_collection_aggregate).
        _write_partition(
            tmp_path,
            tenant_id=tenant.id,
            collection_id="salaries",
            rows=[
                {
                    "id": 1,
                    "salary": 45000,
                    "_op": "insert",
                    "_lsn": 1,
                    "_ts": 1.0,
                    "geometry": Point(1.0, 45.0),
                }
            ],
        )
        monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
        monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
        monkeypatch.setenv("S3_ACCESS_KEY", "x")
        monkeypatch.setenv("S3_SECRET_KEY", "y")
        monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))

        in_memory = testing.InMemoryConnector()
        with alert_jobs.app.replace_connector(in_memory) as app:
            alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
            app.run_worker(wait=False, queues=["maintenance"])

        with Session() as s:
            latest = alerts_repo.get_latest_evaluation(
                s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
            )
            # Le champ masqué n'existe plus pour run_collection_aggregate :
            # l'évaluation échoue proprement, la valeur réelle (45000) ne
            # transite JAMAIS par `value` ni par une notification.
            assert latest.state == "error"
            assert latest.value is None
            assert "salary" in latest.error
            # Revue finale de branche (finding N1) : ce résultat est un
            # défaut de privilège déterministe, pas un bug — UnknownAggregateField
            # doit être converti en AlertEvaluationError par _measure_value
            # (message clair), jamais retomber sur le filet générique
            # `except Exception` d'evaluate_alert_task ("erreur interne", avec
            # trace complète journalisée en ERROR pour un cas normal).
            assert "erreur interne" not in latest.error
    finally:
        _teardown_sensitive_alert(pg_engine)


def test_evaluate_alert_task_reads_sensitive_column_for_owner_with_privilege(
    pg_engine, monkeypatch, tmp_path
):
    Session, tenant, alert_item_id, evaluation_id = _setup_sensitive_alert(
        pg_engine, owner_bootstrap_admin=True
    )
    try:
        _write_partition(
            tmp_path,
            tenant_id=tenant.id,
            collection_id="salaries",
            rows=[
                {
                    "id": 1,
                    "salary": 45000,
                    "_op": "insert",
                    "_lsn": 1,
                    "_ts": 1.0,
                    "geometry": Point(1.0, 45.0),
                }
            ],
        )
        monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
        monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
        monkeypatch.setenv("S3_ACCESS_KEY", "x")
        monkeypatch.setenv("S3_SECRET_KEY", "y")
        monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))

        in_memory = testing.InMemoryConnector()
        with alert_jobs.app.replace_connector(in_memory) as app:
            alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
            app.run_worker(wait=False, queues=["maintenance"])

        with Session() as s:
            latest = alerts_repo.get_latest_evaluation(
                s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
            )
            assert latest.state == "firing"
            assert latest.value == 45000.0
    finally:
        _teardown_sensitive_alert(pg_engine)


def _run_eval(env_tuple, *, fresh_connector=True):
    _, Session, tenant, alert_item_id = env_tuple
    with Session() as s:
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id
        )
        s.commit()
        evaluation_id = evaluation.id
    with alert_jobs.app.replace_connector(testing.InMemoryConnector()) as app:
        alert_jobs.evaluate_alert_task.defer(evaluation_id=evaluation_id, tenant_id=tenant.id)
        app.run_worker(wait=False, queues=["maintenance"])
    with Session() as s:
        return alerts_repo.get_evaluation(s, tenant_id=tenant.id, evaluation_id=evaluation_id)


def _set_expr(env_tuple, expr):
    _, Session, tenant, alert_item_id = env_tuple
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        body = cfg.config.model_dump()
        body["alert"]["condition"] = {"expr": expr}
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(body), tenant_id=tenant.id
        )
        s.commit()


def test_first_observation_ok_is_silent_but_first_firing_notifies(env, monkeypatch):
    # P20.05 (j09-004)
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    _set_expr(env, "value > 100")
    first = _run_eval(env)
    assert first.state == "ok" and first.transitioned is False and first.notify_status is None
    assert sent == []
    _set_expr(env, "value > 2")
    second = _run_eval(env)
    assert second.state == "firing" and second.transitioned is True
    assert second.notify_status == "delivered"
    assert len(sent) == 1


def test_failed_delivery_is_exposed_retried_then_stops_once_delivered(env, monkeypatch):
    # P20.01 + P20.03 (j09-003, j09b-004)
    calls = []

    def flaky(channel, payload, **_kw):
        calls.append(payload)
        if len(calls) < 3:
            raise alert_jobs.NotifyError("webhook delivery failed: 500")

    monkeypatch.setattr(alert_jobs, "send_webhook", flaky)
    e1 = _run_eval(env)
    assert e1.notify_status == "failed" and "500" in e1.notify_error
    e2 = _run_eval(env)  # même état : retentée
    assert e2.transitioned is False and e2.notify_status == "failed"
    e3 = _run_eval(env)
    assert e3.notify_status == "delivered" and e3.notify_error is None
    e4 = _run_eval(env)  # livrée : plus de renvoi
    assert e4.notify_status is None
    assert len(calls) == 3


def test_the_test_worker_runs_no_periodic_job():
    connector = testing.InMemoryConnector()
    with alert_jobs.app.replace_connector(connector) as app:
        app.run_worker(wait=False, queues=["maintenance"])
    assert connector.jobs == {}


def test_retry_is_bounded(env, monkeypatch):
    calls = []

    def always_fail(channel, payload, **_kw):
        calls.append(1)
        raise alert_jobs.NotifyError("down")

    monkeypatch.setattr(alert_jobs, "send_webhook", always_fail)
    for _ in range(alert_jobs._MAX_NOTIFY_RETRIES + 3):
        _run_eval(env)
    assert len(calls) == alert_jobs._MAX_NOTIFY_RETRIES + 1


def test_count_on_a_collection_without_data_evaluates_to_zero(env, monkeypatch, tmp_path_factory):
    # P20.02 (j09-013)
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path_factory.mktemp("empty-lake")))
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    _set_expr(env, "value < 1")
    ev = _run_eval(env)
    assert ev.state == "firing" and ev.value == 0.0 and ev.error is None


def test_audits_carry_the_owner_and_firing_notifies_in_app(env, monkeypatch):
    # P20.06 (j09-008) + P20.12 (j09-015)
    from app.notifications.models import Notification

    _, Session, tenant, alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    _run_eval(env)
    with Session() as s:
        owner_id = s.execute(
            text("SELECT owner_id FROM items WHERE id = :i"), {"i": alert_item_id}
        ).scalar_one()
        actors = set(
            s.scalars(
                select(AuditLog.actor_id).where(
                    AuditLog.object_id == alert_item_id,
                    AuditLog.action.in_(["alert.evaluate", "alert.notify"]),
                )
            )
        )
        assert actors == {owner_id}
        notif = s.scalars(select(Notification).where(Notification.kind == "alert")).one()
        assert notif.recipient_user_id == owner_id and notif.item_id == alert_item_id


def test_firing_alert_also_notifies_members_of_shared_groups(env, monkeypatch):
    """AUD-130 : une alerte partagée à un groupe notifie aussi ses membres actifs."""
    from datetime import UTC, datetime

    from app.notifications.models import Notification
    from app.sharing.models import Group, GroupMember, ItemShare

    _, Session, tenant, alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    with Session() as s:
        owner = s.execute(
            text("SELECT owner_id FROM items WHERE id = :i"), {"i": alert_item_id}
        ).scalar_one()
        bob = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="bob", username="bob", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        gone = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="gone", username="gone", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        gone.erased_at = datetime.now(UTC).replace(tzinfo=None)
        s.add(Group(id="g1", tenant_id=tenant.id, name="Équipe", created_by=owner))
        s.flush()
        for uid in (bob.id, gone.id):
            s.add(GroupMember(group_id="g1", user_id=uid, tenant_id=tenant.id))
        s.add(ItemShare(item_id=alert_item_id, group_id="g1", tenant_id=tenant.id, role="viewer"))
        s.commit()
        bob_id = bob.id
    _run_eval(env)
    with Session() as s:
        recipients = set(
            s.scalars(select(Notification.recipient_user_id).where(Notification.kind == "alert"))
        )
    assert recipients == {owner, bob_id}


def _set_channels(env_tuple, channels):
    _, Session, tenant, alert_item_id = env_tuple
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        body = cfg.config.model_dump()
        body["alert"]["channels"] = channels
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(body), tenant_id=tenant.id
        )
        s.commit()


def test_retry_resends_only_to_channels_that_failed(env, monkeypatch):
    """REV-277d : le canal a livré au 1er envoi, b a échoué → la relance ne
    vise que b (plus de doublon sur a)."""
    a, b = "https://a.example.test/hook", "https://b.example.test/hook"
    _set_channels(env, [{"kind": "webhook", "url": a}, {"kind": "webhook", "url": b}])
    calls = []

    def send(channel, payload, **_kw):
        calls.append(channel.url)
        if channel.url == b and calls.count(b) == 1:
            raise alert_jobs.NotifyError("webhook delivery failed: 500")

    monkeypatch.setattr(alert_jobs, "send_webhook", send)
    e1 = _run_eval(env)
    assert e1.notify_status == "failed"
    assert sorted(e1.notify_channels.values()) == ["delivered", "failed"]
    e2 = _run_eval(env)
    assert e2.notify_status == "delivered"
    assert set(e2.notify_channels.values()) == {"delivered"}
    assert calls == [a, b, b]


def test_in_app_notification_is_posted_once_per_episode(env, monkeypatch):
    """REV-277d : déclenchement + deux relances = une seule notification in-app."""
    from app.notifications.models import Notification

    _, Session, _tenant, _alert_item_id = env
    sent = []

    def flaky(channel, payload, **_kw):
        sent.append(1)
        if len(sent) < 3:
            raise alert_jobs.NotifyError("webhook delivery failed: 500")

    monkeypatch.setattr(alert_jobs, "send_webhook", flaky)
    for _ in range(3):
        _run_eval(env)
    assert len(sent) == 3
    with Session() as s:
        assert len(s.scalars(select(Notification).where(Notification.kind == "alert")).all()) == 1


def test_alert_resolves_named_metric_of_its_dataset(env, monkeypatch):
    """REV-119 : mesure {metric} résolue sur les métriques du dataset de la règle."""
    _, Session, tenant, alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        body = cfg.config.model_dump()
        dataset_item_id = body["alert"]["datasetItemId"]
        body["alert"]["query"] = {"measures": [{"metric": "nb"}]}
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(body), tenant_id=tenant.id
        )
        dcfg = configs_repo.get_config_by_item(s, dataset_item_id)
        dbody = dcfg.config.model_dump()
        dbody["dataset"]["metrics"] = {"nb": {"agg": "count"}}
        configs_repo.update_config(
            s, dcfg.id, BuilderConfig.model_validate(dbody), tenant_id=tenant.id
        )
        s.commit()
    evaluation = _run_eval(env)
    assert evaluation.state == "firing"  # count=3 > 2
    assert evaluation.value == 3.0


def test_alert_unknown_metric_is_an_error_state(env, monkeypatch):
    _, Session, tenant, alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        body = cfg.config.model_dump()
        body["alert"]["query"] = {"measures": [{"metric": "absente"}]}
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(body), tenant_id=tenant.id
        )
        s.commit()
    evaluation = _run_eval(env)
    assert evaluation.state == "error"


def test_alert_on_filtered_dataset_counts_only_filtered_rows(env, monkeypatch):
    """DATA-13 : le filtre de présentation du dataset s'applique à l'évaluation."""
    _, Session, tenant, alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        dataset_item_id = cfg.config.alert.datasetItemId
        dcfg = configs_repo.get_config_by_item(s, dataset_item_id)
        dbody = dcfg.config.model_dump()
        dbody["dataset"]["filters"] = {"category__in": "a,b"}
        configs_repo.update_config(
            s, dcfg.id, BuilderConfig.model_validate(dbody), tenant_id=tenant.id
        )
        s.commit()
    evaluation = _run_eval(env)
    assert evaluation.value == 2.0
    assert evaluation.state == "ok"  # 2 > 2 faux


# --- K05 : seuils composés, fenêtres, silences, accusé de réception ---------------------


def _patch_alert(env_tuple, **changes):
    _, Session, tenant, alert_item_id = env_tuple
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, alert_item_id)
        body = cfg.config.model_dump(mode="json")
        body["alert"].update(changes)
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(body), tenant_id=tenant.id
        )
        s.commit()


def test_composite_threshold_binds_every_measure(env, monkeypatch):
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    _patch_alert(
        env,
        query={
            "measures": [
                {"agg": "count", "label": "n"},
                {"agg": "countDistinct", "field": "category", "label": "cats"},
            ]
        },
        condition={"expr": "n > 2 AND cats >= 3"},
    )
    ev = _run_eval(env)
    assert ev.state == "firing" and ev.value == 3.0  # value = première mesure
    assert sent[0]["values"] == {"n": 3.0, "cats": 3.0}
    _patch_alert(env, condition={"expr": "n > 2 AND cats > 3"})
    assert _run_eval(env).state == "ok"


def test_condition_on_an_unknown_measure_is_an_explicit_error(env, monkeypatch):
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    _patch_alert(env, condition={"expr": "absente > 1"})
    ev = _run_eval(env)
    assert ev.state == "error"
    assert ev.error != INTERNAL_ERROR_MESSAGE and "absente" in ev.error


def test_for_evaluations_requires_consecutive_breaches_before_firing(env, monkeypatch):
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    _patch_alert(env, condition={"expr": "value > 2", "forEvaluations": 2})
    first = _run_eval(env)
    assert first.state == "ok" and first.condition_met is True and sent == []
    second = _run_eval(env)
    assert second.state == "firing" and second.transitioned is True
    assert len(sent) == 1
    # Une évaluation sous le seuil remet le compteur à zéro.
    _patch_alert(env, condition={"expr": "value > 100", "forEvaluations": 2})
    assert _run_eval(env).state == "ok"
    _patch_alert(env, condition={"expr": "value > 2", "forEvaluations": 2})
    assert _run_eval(env).state == "ok"


def test_transient_error_does_not_end_a_persistent_firing_episode(env, monkeypatch):
    """Revue K05 : firing -> error -> condition toujours vraie ne doit pas repasser par
    un faux « retour à la normale » quand forEvaluations > 1."""
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    ok_expr = {"expr": "value > 2", "forEvaluations": 2}
    _patch_alert(env, condition=ok_expr)
    assert _run_eval(env).state == "ok"
    # Une erreur entre deux dépassements n'interrompt pas la série.
    _patch_alert(env, condition={"expr": "absente > 1", "forEvaluations": 2})
    assert _run_eval(env).state == "error"
    _patch_alert(env, condition=ok_expr)
    assert _run_eval(env).state == "firing"
    _patch_alert(env, condition={"expr": "absente > 1", "forEvaluations": 2})
    assert _run_eval(env).state == "error"
    # Seuil de persistance relevé pendant l'épisode : il reste `firing` malgré l'erreur.
    _patch_alert(env, condition={"expr": "value > 2", "forEvaluations": 10})
    assert _run_eval(env).state == "firing"
    assert "ok" not in [p["state"] for p in sent]


def test_window_counts_only_recent_rows(env, monkeypatch, tmp_path):
    from datetime import UTC, datetime, timedelta

    _, Session, tenant, _alert_item_id = env
    monkeypatch.setattr(alert_jobs, "send_webhook", lambda *a, **k: None)
    with Session() as s:
        s.execute(text("ALTER TABLE incidents ADD COLUMN reported_at TIMESTAMPTZ"))
        s.commit()
    now = datetime.now(UTC)
    ages = [timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=5)]
    _write_partition(
        tmp_path,
        tenant_id=tenant.id,
        collection_id="incidents",
        rows=[
            {
                "id": i,
                "category": "a",
                "reported_at": (now - age).isoformat(),
                "_op": "insert",
                "_lsn": i,
                "_ts": 1.0,
                "geometry": Point(1.0, 45.0),
            }
            for i, age in enumerate(ages, start=1)
        ],
    )
    _patch_alert(env, window={"field": "reported_at", "minutes": 60})
    ev = _run_eval(env)
    assert ev.value == 2.0 and ev.state == "ok"  # 2 > 2 faux
    _patch_alert(env, window={"field": "category", "minutes": 60})
    ev = _run_eval(env)
    assert ev.state == "error" and "category" in ev.error

    # Revue K05 : la fenêtre n'élargit jamais une borne basse plus stricte du dataset.
    _patch_alert(env, window={"field": "reported_at", "minutes": 600})
    with Session() as s:
        alert = configs_repo.get_config_by_item(s, _alert_item_id).config.alert
        dcfg = configs_repo.get_config_by_item(s, alert.datasetItemId)
        dbody = dcfg.config.model_dump()
        since = (now - timedelta(minutes=10)).isoformat()
        dbody["dataset"]["filters"] = {"reported_at__gte": since}
        configs_repo.update_config(
            s, dcfg.id, BuilderConfig.model_validate(dbody), tenant_id=tenant.id
        )
        s.commit()
    assert _run_eval(env).value == 1.0
    # ... et une fenêtre plus stricte que le filtre du dataset s'applique toujours.
    _patch_alert(env, window={"field": "reported_at", "minutes": 1})
    assert _run_eval(env).value == 0.0


def test_silence_suppresses_notifications_then_delivers_once_it_ends(env, monkeypatch):
    from app.notifications.models import Notification

    _, Session, _tenant, _alert_item_id = env
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    _patch_alert(env, silencedUntil="2999-01-01T00:00:00Z")
    first = _run_eval(env)
    assert first.state == "firing" and first.notify_status == "silenced"
    second = _run_eval(env)
    assert second.notify_status == "silenced"
    assert sent == []
    with Session() as s:
        assert s.scalars(select(Notification).where(Notification.kind == "alert")).all() == []
    _patch_alert(env, silencedUntil=None)
    third = _run_eval(env)
    assert third.notify_status == "delivered" and len(sent) == 1
    assert _run_eval(env).notify_status is None  # épisode notifié : plus de renvoi
    assert len(sent) == 1
    with Session() as s:
        assert len(s.scalars(select(Notification).where(Notification.kind == "alert")).all()) == 1


def test_silenced_recovery_is_not_replayed_after_the_silence(env, monkeypatch):
    sent = []
    monkeypatch.setattr(
        alert_jobs, "send_webhook", lambda channel, payload, **_kw: sent.append(payload)
    )
    _patch_alert(env, silencedUntil="2999-01-01T00:00:00Z")
    _run_eval(env)  # firing, silencée
    _patch_alert(env, condition={"expr": "value > 100"})
    assert _run_eval(env).notify_status == "silenced"  # retour à ok, silencé
    _patch_alert(env, silencedUntil=None)
    assert _run_eval(env).notify_status is None
    assert sent == []


def test_acknowledged_episode_stops_notification_retries(env, monkeypatch):
    _, Session, tenant, alert_item_id = env
    calls = []

    def always_fail(channel, payload, **_kw):
        calls.append(1)
        raise alert_jobs.NotifyError("down")

    monkeypatch.setattr(alert_jobs, "send_webhook", always_fail)
    first = _run_eval(env)
    assert first.notify_status == "failed"
    with Session() as s:
        acked = alerts_repo.acknowledge_latest_firing(
            s, tenant_id=tenant.id, alert_rule_item_id=alert_item_id, user_id="u-1"
        )
        s.commit()
    assert acked is not None and acked.id == first.id
    second = _run_eval(env)
    assert second.state == "firing" and second.notify_status is None
    assert len(calls) == 1
    # Nouvel épisode : l'accusé ne survit pas au retour à ok.
    _patch_alert(env, condition={"expr": "value > 100"})
    _run_eval(env)
    _patch_alert(env, condition={"expr": "value > 2"})
    assert _run_eval(env).transitioned is True
    assert len(calls) == 3  # retour à ok notifié (échec) + nouveau déclenchement
