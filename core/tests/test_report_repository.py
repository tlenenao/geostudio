# SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime, timedelta

from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.items.models import Item
from app.reports import repository as reports_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _make_session(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    return make_session_factory(engine)


def _report_body(cron="*/5 * * * *", enabled=True) -> dict:
    return {
        "kind": "report",
        "report": {
            "bookmarkItemId": "bookmark-1",
            "refreshPolicy": {"enabled": enabled, "cron": cron},
            "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
        },
    }


def _seed_report(session, *, tenant_id, owner_id, **body_kwargs) -> str:
    item = items_repo.create_item(
        session,
        tenant_id=tenant_id,
        owner_id=owner_id,
        resource_type="report",
        title="Report",
    )
    config = BuilderConfig.model_validate(_report_body(**body_kwargs))
    configs_repo.create_config(session, config, item_id=item.id, tenant_id=tenant_id)
    return item.id


def test_create_run_and_get_run_round_trip(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        run = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-1"
        )
        s.commit()

        fetched = reports_repo.get_run(s, tenant_id=tenant.id, run_id=run.id)
        assert fetched is not None
        assert fetched.export_job_id == "job-1"
        assert fetched.notified_at is None


def test_list_runs_orders_most_recent_first(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        first = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-1"
        )
        second = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-2"
        )
        s.commit()

        runs = reports_repo.list_runs(s, tenant_id=tenant.id, report_item_id=report_id)
        assert [r.id for r in runs] == [second.id, first.id]


def test_list_runs_respects_limit_and_offset(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        for i in range(5):
            reports_repo.create_run(
                s, tenant_id=tenant.id, report_item_id=report_id, export_job_id=f"job-{i}"
            )
        s.commit()

        page = reports_repo.list_runs(
            s, tenant_id=tenant.id, report_item_id=report_id, limit=2, offset=0
        )
        assert len(page) == 2
        page2 = reports_repo.list_runs(
            s, tenant_id=tenant.id, report_item_id=report_id, limit=2, offset=4
        )
        assert len(page2) == 1


def test_get_latest_run_returns_none_when_no_run_exists(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        assert reports_repo.get_latest_run(s, tenant_id=tenant.id, report_item_id=report_id) is None


def test_mark_notified_sets_timestamp(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        run = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-1"
        )
        s.commit()

        reports_repo.mark_notified(s, run_id=run.id)
        s.commit()

        fetched = reports_repo.get_run(s, tenant_id=tenant.id, run_id=run.id)
        assert fetched.notified_at is not None


def test_list_unnotified_runs_excludes_already_notified(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        notified = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-1"
        )
        pending = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-2"
        )
        s.commit()
        reports_repo.mark_notified(s, run_id=notified.id)
        s.commit()

        unnotified = reports_repo.list_unnotified_runs(s)
        assert [r.id for r in unnotified] == [pending.id]


def test_list_due_reports_returns_report_with_no_prior_run(core_db):
    Session = _make_session(core_db)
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
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        s.get(Item, report_id).created_at = datetime.now(UTC) - timedelta(minutes=10)
        s.commit()

        due = reports_repo.list_due_reports(s)
        assert (report_id, tenant.id) in due


def test_list_due_reports_first_run_waits_for_next_cron_tick_after_creation(core_db):
    # j09b-013 : un cron annuel ne se déclenche pas au premier balayage venu.
    Session = _make_session(core_db)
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
        yearly = _seed_report(s, tenant_id=tenant.id, owner_id=user.id, cron="0 3 1 1 *")
        s.commit()

        assert reports_repo.list_due_reports(s) == []

        s.get(Item, yearly).created_at = datetime.now(UTC) - timedelta(days=400)
        s.commit()
        assert (yearly, tenant.id) in reports_repo.list_due_reports(s)


def test_list_due_reports_ignores_disabled_refresh_policy(core_db):
    Session = _make_session(core_db)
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
        _seed_report(s, tenant_id=tenant.id, owner_id=user.id, enabled=False)
        s.commit()

        assert reports_repo.list_due_reports(s) == []


def test_list_due_reports_respects_cron_cadence_against_last_run(core_db):
    Session = _make_session(core_db)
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
        # Every 5 minutes, and the only run just happened — not due yet.
        # NOT "1 minute ago": the next slot of */5 is computed from the last
        # run, so a run backdated by a minute is genuinely due whenever the
        # test straddles a 5-minute boundary — a ~20% flake, observed.
        report_id = _seed_report(s, tenant_id=tenant.id, owner_id=user.id, cron="*/5 * * * *")
        run = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_id, export_job_id="job-1"
        )
        s.commit()
        run.created_at = datetime.now(UTC)
        s.commit()

        assert reports_repo.list_due_reports(s) == []


def test_get_latest_runs_for_items_returns_the_most_recent_run_per_item(core_db):
    # GAP-64.1 (SP-49) : batch de get_latest_run pour list_due_reports —
    # même patron falsifié que app.pipelines.repository (ordre d'insertion
    # différent de l'ordre chronologique attendu).
    from datetime import timedelta

    Session = _make_session(core_db)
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
        report_a = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        report_b = _seed_report(s, tenant_id=tenant.id, owner_id=user.id)
        s.commit()
        now = datetime.now(UTC)
        run_a1 = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_a, export_job_id="job-a1"
        )
        run_a1.created_at = now - timedelta(minutes=30)
        run_a2 = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_a, export_job_id="job-a2"
        )
        run_a2.created_at = now - timedelta(minutes=10)
        run_a3 = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_a, export_job_id="job-a3"
        )
        run_a3.created_at = now - timedelta(minutes=20)
        run_b1 = reports_repo.create_run(
            s, tenant_id=tenant.id, report_item_id=report_b, export_job_id="job-b1"
        )
        s.commit()

        latest_by_item = reports_repo.get_latest_runs_for_items(s, item_ids=[report_a, report_b])

        assert set(latest_by_item) == {report_a, report_b}
        assert latest_by_item[report_a].id == run_a2.id
        assert latest_by_item[report_b].id == run_b1.id


def test_get_latest_runs_for_items_returns_empty_dict_for_empty_input(core_db):
    Session = _make_session(core_db)
    with Session() as s:
        assert reports_repo.get_latest_runs_for_items(s, item_ids=[]) == {}
