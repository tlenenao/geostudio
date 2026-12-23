# SPDX-License-Identifier: Apache-2.0
from fastapi.testclient import TestClient

from app.alerts import jobs as alerts_jobs
from app.alerts import repository as alerts_repo
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _setup(core_db, monkeypatch, *, extra_evaluations: int = 0):
    db_url = core_db
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    app = create_app()
    engine = make_engine(db_url)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        # app.auth.dependency.get_current_user's mock-mode branch always
        # resolves to this fixed identity (oidc_sub="mock-sub",
        # username="mockuser"), ignoring the bearer token's content beyond
        # the "Bearer " prefix — so the acting user for real HTTP requests
        # must be created with this exact oidc_sub for ownership checks
        # (app.sharing.authorization.can) to line up with items created
        # directly through the repository below (same idiom as
        # test_alert_validation.py).
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
        )
        dataset_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Dataset",
        )
        rule_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="High counts",
        )
        config = BuilderConfig.model_validate(
            {
                "kind": "alert",
                "alert": {
                    "datasetItemId": dataset_item.id,
                    "query": {"agg": "count"},
                    "condition": {"expr": "value > 100"},
                    "refreshPolicy": {"enabled": True, "cron": "*/5 * * * *"},
                    "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
                },
            }
        )
        configs_repo.create_config(s, config, item_id=rule_item.id, tenant_id=tenant.id)
        evaluation = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_item.id
        )
        alerts_repo.mark_evaluated(
            s, evaluation_id=evaluation.id, value=150.0, state="firing", transitioned=True
        )
        for _ in range(extra_evaluations):
            alerts_repo.create_evaluation(s, tenant_id=tenant.id, alert_rule_item_id=rule_item.id)
        s.commit()
        dataset_item_id, rule_item_id = dataset_item.id, rule_item.id
    client = TestClient(app)
    client.headers["Authorization"] = "Bearer mock:alice"
    return client, dataset_item_id, rule_item_id


def test_list_alerts_for_dataset_returns_the_rule(core_db, monkeypatch):
    client, dataset_item_id, rule_item_id = _setup(core_db, monkeypatch)
    resp = client.get(f"/v1/datasets/{dataset_item_id}/alerts")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["itemId"] == rule_item_id
    assert body[0]["title"] == "High counts"


def test_list_alerts_for_dataset_is_empty_for_an_unrelated_dataset(core_db, monkeypatch):
    client, _dataset_item_id, _rule_item_id = _setup(core_db, monkeypatch)
    resp = client.get("/v1/datasets/unrelated-id/alerts")
    assert resp.status_code == 200
    assert resp.json() == []


def test_get_alert_evaluations_returns_history_most_recent_first(core_db, monkeypatch):
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch)
    resp = client.get(f"/v1/alerts/{rule_item_id}/evaluations")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["state"] == "firing"
    assert body[0]["value"] == 150.0


def test_get_alert_evaluations_accepts_limit_and_offset(core_db, monkeypatch):
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch, extra_evaluations=4)
    resp = client.get(f"/v1/alerts/{rule_item_id}/evaluations?limit=2&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    resp2 = client.get(f"/v1/alerts/{rule_item_id}/evaluations?limit=2&offset=4")
    assert len(resp2.json()) == 1


def test_get_alert_evaluations_404s_for_an_unknown_rule(core_db, monkeypatch):
    client, *_ = _setup(core_db, monkeypatch)
    resp = client.get("/v1/alerts/does-not-exist/evaluations")
    assert resp.status_code == 404


def test_evaluate_alert_now_404s_for_an_unknown_rule(core_db, monkeypatch):
    client, *_ = _setup(core_db, monkeypatch)
    resp = client.post("/v1/alerts/does-not-exist/evaluate")
    assert resp.status_code == 404


def test_evaluate_alert_now_defers_evaluation_and_returns_202(core_db, monkeypatch):
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch)
    deferred: list[dict] = []
    monkeypatch.setattr(alerts_jobs.evaluate_alert_task, "defer", lambda **kw: deferred.append(kw))
    resp = client.post(f"/v1/alerts/{rule_item_id}/evaluate")
    assert resp.status_code == 202
    body = resp.json()
    assert "evaluationId" in body
    # Revue finale Vague C (point 4c) : première évaluation d'une règle,
    # aucune "pending" préexistante à réutiliser.
    assert body["created"] is True
    assert len(deferred) == 1
    assert deferred[0]["evaluation_id"] == body["evaluationId"]


def test_evaluate_alert_now_404s_for_a_non_alert_item(core_db, monkeypatch):
    # Revue finale Vague C (point 4a) : avant l'extraction de
    # evaluate_alert_now_service, cette route ne vérifiait jamais
    # `config.kind == "alert"` — n'importe quel item en écriture (ici un
    # dataset, dont mockuser est propriétaire) pouvait créer une
    # `alert_evaluation` et déférer un job voué à échouer. dataset_item_id a
    # bien une config (kind="dataset") mais pas de kind="alert" : doit 404
    # exactement comme un item inconnu.
    client, dataset_item_id, _rule_item_id = _setup(core_db, monkeypatch)
    resp = client.post(f"/v1/alerts/{dataset_item_id}/evaluate")
    assert resp.status_code == 404


def test_evaluate_alert_now_reuses_a_recent_pending_evaluation(core_db, monkeypatch):
    # Revue finale Vague C (point 4c) : une évaluation "pending" créée par un
    # appel précédent (manuel ou balayage périodique), plus jeune que
    # app.alerts.repository._PENDING_RECLAIM_MINUTES, doit être réutilisée
    # telle quelle plutôt que dupliquée — même discipline que
    # list_due_rules côté balayage.
    db_url = core_db
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    app = create_app()
    engine = make_engine(db_url)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
        )
        dataset_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=user.id, resource_type="dataset", title="Dataset"
        )
        rule_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=user.id, resource_type="alert", title="High counts"
        )
        config = BuilderConfig.model_validate(
            {
                "kind": "alert",
                "alert": {
                    "datasetItemId": dataset_item.id,
                    "query": {"agg": "count"},
                    "condition": {"expr": "value > 100"},
                    "refreshPolicy": {"enabled": True, "cron": "*/5 * * * *"},
                    "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
                },
            }
        )
        configs_repo.create_config(s, config, item_id=rule_item.id, tenant_id=tenant.id)
        # Évaluation laissée "pending" (jamais mark_evaluated) : simule un
        # déclenchement précédent encore en cours de traitement par le worker.
        pending = alerts_repo.create_evaluation(
            s, tenant_id=tenant.id, alert_rule_item_id=rule_item.id
        )
        s.commit()
        rule_item_id, pending_id = rule_item.id, pending.id

    client = TestClient(app)
    client.headers["Authorization"] = "Bearer mock:alice"
    deferred: list[dict] = []
    monkeypatch.setattr(alerts_jobs.evaluate_alert_task, "defer", lambda **kw: deferred.append(kw))

    resp = client.post(f"/v1/alerts/{rule_item_id}/evaluate")
    assert resp.status_code == 202
    body = resp.json()
    assert body["evaluationId"] == pending_id
    assert body["created"] is False
    # Aucun second job déféré : la "pending" existante est réutilisée telle
    # quelle, pas dupliquée.
    assert deferred == []


def test_evaluation_status_exposes_delivery_failure(monkeypatch):
    # P20.01 : champs additifs notifyStatus/notifyError dans l'historique
    from app.alerts.routes import EvaluationStatus

    s = EvaluationStatus(
        id="e",
        value=1.0,
        state="firing",
        transitioned=True,
        error=None,
        notifyStatus="failed",
        notifyError="webhook: 500",
        createdAt="2026-10-02T00:00:00",
    )
    assert s.model_dump()["notifyStatus"] == "failed"


def test_acknowledge_marks_the_firing_episode_and_is_listed(core_db, monkeypatch):
    # K05 : accusé de réception de l'épisode en cours (dernière évaluation "firing").
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch)
    resp = client.post(f"/v1/alerts/{rule_item_id}/acknowledge")
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "firing"
    assert body["acknowledgedBy"] and body["acknowledgedAt"]
    listed = client.get(f"/v1/alerts/{rule_item_id}/evaluations").json()
    assert listed[0]["acknowledgedBy"] == body["acknowledgedBy"]


def test_acknowledge_ignores_a_pending_evaluation_ahead_of_the_firing_one(core_db, monkeypatch):
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch, extra_evaluations=1)
    resp = client.post(f"/v1/alerts/{rule_item_id}/acknowledge")
    assert resp.status_code == 200 and resp.json()["state"] == "firing"


def test_acknowledge_refuses_a_rule_that_is_not_firing(core_db, monkeypatch):
    client, _dataset_item_id, rule_item_id = _setup(core_db, monkeypatch)
    assert client.post(f"/v1/alerts/{rule_item_id}/acknowledge").status_code == 200
    # Déjà accusée : 409, pas un second accusé qui écraserait l'auteur.
    resp = client.post(f"/v1/alerts/{rule_item_id}/acknowledge")
    assert resp.status_code == 409
    assert resp.json()["code"] == "alert_not_firing"


def test_acknowledge_404s_for_an_unknown_rule(core_db, monkeypatch):
    client, *_ = _setup(core_db, monkeypatch)
    assert client.post("/v1/alerts/nope/acknowledge").status_code == 404
