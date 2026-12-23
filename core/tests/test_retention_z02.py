# SPDX-License-Identifier: Apache-2.0
"""Z02 : rétention configurable des notifications et des historiques d'exécution
(runs de pipeline, runs de rapport, évaluations d'alerte)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.alerts.models import AlertEvaluation
from app.compliance.retention import purge_expired_runs
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.notifications import repository as notifications_repo
from app.pipelines.models import PipelineRun
from app.reports.models import ReportRun
from app.settings import get_settings
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

NOW = datetime.now(UTC)


def _ago(days: int) -> datetime:
    return (NOW - timedelta(days=days)).replace(tzinfo=None)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    session = make_session_factory(engine)()
    tenant = get_or_create_default_tenant(session)
    user = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="a",
        username="alice",
        email=None,
        first_name="",
        last_name="",
    )
    session.commit()
    yield session, tenant, user
    session.close()


def _item(session, tenant, user, kind):
    item = items_repo.create_item(
        session, tenant_id=tenant.id, owner_id=user.id, resource_type=kind, title=kind
    )
    session.flush()
    return item


def test_notification_retention_is_configurable(env, monkeypatch):
    session, tenant, user = env
    monkeypatch.setenv("CORE_NOTIFICATIONS_READ_RETENTION_DAYS", "5")
    monkeypatch.setenv("CORE_NOTIFICATIONS_UNREAD_RETENTION_DAYS", "0")
    get_settings.cache_clear()
    ids = {}
    for name, days, read in (("read_old", 10, True), ("read_new", 2, True), ("unread", 900, False)):
        n = notifications_repo.create_notification(
            session,
            tenant_id=tenant.id,
            recipient_user_id=user.id,
            kind="pipeline",
            status="success",
            item_id=None,
            item_resource_type="pipeline",
            item_title="t",
        )
        n.created_at = _ago(days)
        n.read_at = n.created_at if read else None
        ids[name] = n.id
    session.commit()
    try:
        assert notifications_repo.purge_expired_notifications(session, now=NOW) == 1
    finally:
        get_settings.cache_clear()
    left = {n.id for n in session.query(notifications_repo.Notification).all()}
    # 0 = non lues conservées sans limite.
    assert left == {ids["read_new"], ids["unread"]}


def test_runs_retention_zero_keeps_everything(env):
    session, tenant, user = env
    item = _item(session, tenant, user, "pipeline")
    for i in range(3):
        session.add(
            PipelineRun(
                id=f"p{i}",
                tenant_id=tenant.id,
                pipeline_item_id=item.id,
                status="succeeded",
                created_at=_ago(400 + i),
            )
        )
    session.commit()
    assert purge_expired_runs(session, days=0, now=NOW) == 0
    assert session.query(PipelineRun).count() == 3


def test_runs_retention_purges_old_history_but_keeps_state_rows(env):
    session, tenant, user = env
    pipe = _item(session, tenant, user, "pipeline")
    report = _item(session, tenant, user, "report")
    alert = _item(session, tenant, user, "alert")
    lone = _item(session, tenant, user, "alert")

    def run(rid, days, status="succeeded", **kw):
        session.add(
            PipelineRun(
                id=rid,
                tenant_id=tenant.id,
                pipeline_item_id=pipe.id,
                status=status,
                created_at=_ago(days),
                **kw,
            )
        )

    run("p_old", 100)
    run("p_old_failed", 90, status="failed")
    run("p_old_running", 95, status="running")  # non terminal : jamais purgé
    run("p_old_resumable", 85, status="failed", resumable=True)  # racine de reprise
    run("p_new", 3)
    session.add_all(
        [
            ReportRun(
                id="r_old",
                tenant_id=tenant.id,
                report_item_id=report.id,
                created_at=_ago(100),
                notified_at=_ago(100),
            ),
            # Notification encore due (balayage de reprise) : conservé.
            ReportRun(
                id="r_old_unnotified",
                tenant_id=tenant.id,
                report_item_id=report.id,
                created_at=_ago(99),
            ),
            ReportRun(
                id="r_new",
                tenant_id=tenant.id,
                report_item_id=report.id,
                created_at=_ago(1),
                notified_at=_ago(1),
            ),
            AlertEvaluation(
                id="a_old",
                tenant_id=tenant.id,
                alert_rule_item_id=alert.id,
                state="ok",
                created_at=_ago(100),
            ),
            AlertEvaluation(
                id="a_new",
                tenant_id=tenant.id,
                alert_rule_item_id=alert.id,
                state="firing",
                created_at=_ago(1),
            ),
            # Seule (donc dernière) évaluation de sa règle : porte l'état courant, conservée.
            AlertEvaluation(
                id="a_lone",
                tenant_id=tenant.id,
                alert_rule_item_id=lone.id,
                state="firing",
                created_at=_ago(300),
            ),
        ]
    )
    session.commit()

    assert purge_expired_runs(session, days=30, now=NOW) == 4
    session.commit()
    assert {r.id for r in session.query(PipelineRun)} == {
        "p_old_running",
        "p_old_resumable",
        "p_new",
    }
    assert {r.id for r in session.query(ReportRun)} == {"r_old_unnotified", "r_new"}
    assert {r.id for r in session.query(AlertEvaluation)} == {"a_new", "a_lone"}


def test_runs_retention_keeps_latest_run_of_each_item_even_if_old(env):
    """La cadence des rapports et des pipelines planifiés dérive du dernier run."""
    session, tenant, user = env
    pipe = _item(session, tenant, user, "pipeline")
    session.add_all(
        [
            PipelineRun(
                id=rid,
                tenant_id=tenant.id,
                pipeline_item_id=pipe.id,
                status="succeeded",
                created_at=_ago(days),
            )
            for rid, days in (("older", 200), ("latest", 100))
        ]
    )
    session.commit()
    assert purge_expired_runs(session, days=30, now=NOW) == 1
    session.commit()
    assert [r.id for r in session.query(PipelineRun)] == ["latest"]


def test_runs_retention_setting_defaults_to_unlimited(monkeypatch):
    monkeypatch.delenv("CORE_RUNS_RETENTION_DAYS", raising=False)
    get_settings.cache_clear()
    try:
        s = get_settings()
        assert s.core_runs_retention_days == 0
        assert s.core_notifications_read_retention_days == 90
        assert s.core_notifications_unread_retention_days == 365
    finally:
        get_settings.cache_clear()
