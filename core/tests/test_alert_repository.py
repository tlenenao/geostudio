# SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime, timedelta

from app.alerts import repository as alerts_repo
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _make_session():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return make_session_factory(engine)


def _alert_body(dataset_item_id: str, *, refresh_policy=None) -> dict:
    body = {
        "kind": "alert",
        "alert": {
            "datasetItemId": dataset_item_id,
            "query": {"agg": "count"},
            "condition": {"expr": "value > 100"},
            "refreshPolicy": refresh_policy or {"enabled": True, "cron": "*/5 * * * *"},
            "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
        },
    }
    return body


def _seed_alert_rule(session, *, tenant_id, owner_id, dataset_item_id="ds-1", refresh_policy=None):
    item = items_repo.create_item(
        session,
        tenant_id=tenant_id,
        owner_id=owner_id,
        resource_type="alert",
        title="Rule",
    )
    config = BuilderConfig.model_validate(
        _alert_body(dataset_item_id, refresh_policy=refresh_policy)
    )
    configs_repo.create_config(session, config, item_id=item.id, tenant_id=tenant_id)
    return item.id


def test_create_and_mark_evaluated_round_trip():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        s.commit()

        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id
        )
        assert evaluation.state == "pending"
        alerts_repo.mark_evaluated(
            s,
            evaluation_id=evaluation.id,
            value=150.0,
            state="firing",
            transitioned=True,
        )
        s.commit()

        latest = alerts_repo.get_latest_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id
        )
        assert latest is not None
        assert latest.state == "firing"
        assert latest.value == 150.0


def test_list_due_rules_includes_a_rule_with_no_prior_evaluation():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        s.commit()

        due = alerts_repo.list_due_rules(s)
        assert (rule_id, tenant.id) in due


def test_list_due_rules_excludes_a_disabled_rule():
    Session = _make_session()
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
        _seed_alert_rule(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            refresh_policy={"enabled": False, "cron": "*/5 * * * *"},
        )
        s.commit()

        assert alerts_repo.list_due_rules(s) == []


def test_list_due_rules_excludes_a_rule_evaluated_within_its_cron_interval():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id
        )
        alerts_repo.mark_evaluated(
            s, evaluation_id=evaluation.id, value=1.0, state="ok", transitioned=False
        )
        s.commit()

        assert alerts_repo.list_due_rules(s) == []


def test_list_due_rules_reclaims_a_stuck_pending_evaluation():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id
        )
        # Simulate a stuck evaluation: created long ago, never marked.
        evaluation.created_at = datetime.now(UTC) - timedelta(minutes=120)
        s.commit()

        assert (rule_id, tenant.id) in alerts_repo.list_due_rules(s)


def _pg_session(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    return make_session_factory(engine)


def _stale_rule(s, *, minutes):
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
    rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
    ev = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
    ev.created_at = datetime.now(UTC) - timedelta(minutes=minutes)
    s.commit()
    return tenant, rule_id, ev


def test_list_due_rules_closes_the_stale_pending_evaluation_it_reclaims(core_db):
    with _pg_session(core_db)() as s:
        tenant, rule_id, stale = _stale_rule(s, minutes=120)
        assert (rule_id, tenant.id) in alerts_repo.list_due_rules(s)
        s.commit()
        s.expire_all()
        closed = s.get(type(stale), stale.id)
        assert closed.state == "error"
        assert closed.error == alerts_repo.STALE_EVALUATION_ERROR


def test_list_due_rules_leaves_a_recent_pending_evaluation_alone(core_db):
    with _pg_session(core_db)() as s:
        tenant, rule_id, recent = _stale_rule(s, minutes=1)
        assert (rule_id, tenant.id) not in alerts_repo.list_due_rules(s)
        s.expire_all()
        assert s.get(type(recent), recent.id).state == "pending"


def test_list_evaluations_orders_most_recent_first():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        first = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        alerts_repo.mark_evaluated(
            s, evaluation_id=first.id, value=1.0, state="ok", transitioned=False
        )
        second = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        alerts_repo.mark_evaluated(
            s, evaluation_id=second.id, value=2.0, state="firing", transitioned=True
        )
        s.commit()

        rows = alerts_repo.list_evaluations(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        assert [r.id for r in rows] == [second.id, first.id]


def test_list_evaluations_respects_limit_and_offset():
    Session = _make_session()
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
        rule_id = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        for _ in range(5):
            alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_id)
        s.commit()

        page = alerts_repo.list_evaluations(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id, limit=2, offset=0
        )
        assert len(page) == 2
        page2 = alerts_repo.list_evaluations(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_id, limit=2, offset=4
        )
        assert len(page2) == 1


def test_get_latest_evaluations_for_items_returns_the_most_recent_evaluation_per_item():
    # GAP-64.1 (SP-49) : batch de get_latest_evaluation pour list_due_rules —
    # même patron falsifié que app.pipelines.repository (ordre d'insertion
    # différent de l'ordre chronologique attendu).
    Session = _make_session()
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
        rule_a = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        rule_b = _seed_alert_rule(s, tenant_id=tenant.id, owner_id=user.id)
        s.commit()
        now = datetime.now(UTC)
        eval_a1 = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_a)
        eval_a1.created_at = now - timedelta(minutes=30)
        eval_a2 = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_a)
        eval_a2.created_at = now - timedelta(minutes=10)
        eval_a3 = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_a)
        eval_a3.created_at = now - timedelta(minutes=20)
        eval_b1 = alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_b)
        s.commit()

        latest_by_item = alerts_repo.get_latest_evaluations_for_items(s, item_ids=[rule_a, rule_b])

        assert set(latest_by_item) == {rule_a, rule_b}
        assert latest_by_item[rule_a].id == eval_a2.id
        assert latest_by_item[rule_b].id == eval_b1.id


def test_get_latest_evaluations_for_items_returns_empty_dict_for_empty_input():
    Session = _make_session()
    with Session() as s:
        assert alerts_repo.get_latest_evaluations_for_items(s, item_ids=[]) == {}
