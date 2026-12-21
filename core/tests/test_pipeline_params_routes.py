# SPDX-License-Identifier: Apache-2.0
"""ARC-K2/F3 : paramètres de run au niveau REST/webhook (sqlite, sans exécution)."""

from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.items import repository as items_repo
from app.pipelines import routes as pipelines_routes
from tests.test_pipeline_routes import _make_app, _promote_owner_to_admin


def _seed(client, parameters):
    Session = client.session_factory
    with Session() as s:
        item = items_repo.create_item(
            s,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="pipeline",
            title="P",
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "version": 1,
                    "kind": "pipeline",
                    "pipeline": {
                        "parameters": parameters,
                        "nodes": [
                            {
                                "id": "r1",
                                "kind": "reader",
                                "op": "reader.collection",
                                "params": {"collectionId": "x"},
                            },
                            {
                                "id": "w1",
                                "kind": "writer",
                                "op": "writer.export",
                                "params": {"format": "csv", "key": "o-{{param.suffix}}.csv"},
                            },
                        ],
                        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                    },
                }
            ),
            item_id=item.id,
            tenant_id=client.tenant.id,
        )
        s.commit()
        return item.id


_PARAMS = [{"name": "suffix", "type": "string", "required": True}]


def test_run_with_missing_required_param_is_422_and_defers_nothing(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed(client, _PARAMS)
    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: (
        lambda *_: (_ for _ in ()).throw(AssertionError("deferred"))
    )
    r = client.post(f"/v1/pipelines/{item_id}/run")
    assert r.status_code == 422
    assert "suffix" in r.text
    r = client.post(f"/v1/pipelines/{item_id}/run", json={"params": {"suffix": 3}})
    assert r.status_code == 422  # mal typé
    r = client.post(f"/v1/pipelines/{item_id}/run", json={"params": {"nope": "x"}})
    assert r.status_code == 422  # non déclaré


def test_run_historizes_params(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed(client, _PARAMS)
    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: lambda *_: None
    r = client.post(f"/v1/pipelines/{item_id}/run", json={"params": {"suffix": "a'b"}})
    assert r.status_code == 202, r.text
    runs = client.get(f"/v1/pipelines/{item_id}/runs").json()
    assert runs[0]["params"] == {"suffix": "a'b"}


def test_trigger_webhook_accepts_params(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed(client, _PARAMS)
    _promote_owner_to_admin(client)
    token = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()["token"]
    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: lambda *_: None
    h = {"Authorization": f"Bearer {token}"}
    assert client.post(f"/v1/pipelines/{item_id}/trigger", headers=h).status_code == 422
    r = client.post(f"/v1/pipelines/{item_id}/trigger", headers=h, json={"params": {"suffix": "z"}})
    assert r.status_code == 202, r.text
    assert client.get(f"/v1/pipelines/{item_id}/runs").json()[0]["params"] == {"suffix": "z"}


def test_reader_state_routes_list_and_reset(core_db, monkeypatch):
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed(client, _PARAMS)
    with client.session_factory() as s:
        pipelines_repo.upsert_reader_states(
            s,
            tenant_id=client.tenant.id,
            pipeline_item_id=item_id,
            cursors={"r1": "5", "r2": "7"},
        )
        s.commit()
    assert client.get(f"/v1/pipelines/{item_id}/reader-state").json() == [
        {"nodeId": "r1", "cursor": "5"},
        {"nodeId": "r2", "cursor": "7"},
    ]
    assert client.delete(f"/v1/pipelines/{item_id}/reader-state?nodeId=r1").status_code == 204
    states = client.get(f"/v1/pipelines/{item_id}/reader-state").json()
    assert [e["nodeId"] for e in states] == ["r2"]
    assert client.delete(f"/v1/pipelines/{item_id}/reader-state").status_code == 204
    assert client.get(f"/v1/pipelines/{item_id}/reader-state").json() == []


def test_retry_route_404_unknown_409_not_failed_and_202_failed(core_db, monkeypatch):
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed(client, _PARAMS)
    deferred = []
    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: (
        lambda *a: deferred.append(a)
    )
    assert client.post("/v1/pipelines/runs/nope/retry").status_code == 404
    with client.session_factory() as s:
        run = pipelines_repo.create_run(
            s, tenant_id=client.tenant.id, pipeline_item_id=item_id, params={"suffix": "a"}
        )
        s.commit()
        run_id = run.id
    assert client.post(f"/v1/pipelines/runs/{run_id}/retry").status_code == 409  # queued
    with client.session_factory() as s:
        pipelines_repo.mark_failed(s, run_id=run_id, error="boom")
        s.commit()
    r = client.post(f"/v1/pipelines/runs/{run_id}/retry", json={"fromStart": False})
    assert r.status_code == 202, r.text
    runs = {x["id"]: x for x in client.get(f"/v1/pipelines/{item_id}/runs").json()}
    new = runs[r.json()["runId"]]
    assert new["params"] == {"suffix": "a"} and new["resumeOf"] == run_id
    assert deferred == [(r.json()["runId"], client.tenant.id)]
    assert client.post(f"/v1/pipelines/runs/{run_id}/retry").status_code == 409  # déjà une reprise
