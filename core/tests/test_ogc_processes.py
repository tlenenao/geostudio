# SPDX-License-Identifier: Apache-2.0
"""I01 : OGC API Processes Part 1 (Core) — les pipelines exécutables exposés comme processus
asynchrones. Preuve des classes annoncées (ADR 0032, aucune ETS Processes jouée) :
http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf/core
http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf/ogc-process-description
http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf/json"""

import pytest

from app.auth.dependency import get_current_user, get_current_user_optional
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.items import repository as items_repo
from app.pipelines import repository as pipelines_repo
from app.pipelines import routes as pipelines_routes
from app.users.models import User
from app.users.repository import get_or_create_user
from tests.test_pipeline_routes import _make_app

pytestmark = pytest.mark.postgis

_CONF = "http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf"
_EXC = "http://www.opengis.net/def/exceptions/ogcapi-processes-1/1.0"


def _seed_pipeline(client, title, parameters=()):
    Session = client.session_factory
    with Session() as s:
        item = items_repo.create_item(
            s,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="pipeline",
            title=title,
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "version": 1,
                    "kind": "pipeline",
                    "pipeline": {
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
                                "params": {"format": "csv", "key": "o.csv"},
                            },
                        ],
                        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                        "parameters": list(parameters),
                    },
                }
            ),
            item_id=item.id,
            tenant_id=client.tenant.id,
        )
        s.commit()
        return item.id


@pytest.fixture
def client(core_db, monkeypatch):
    c = _make_app(core_db, monkeypatch, etl_enabled=True)
    c.deferred = []
    c.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: (
        lambda run_id, tenant_id: c.deferred.append(run_id)
    )
    return c


def _as_bob(client):
    with client.session_factory() as s:
        bob = get_or_create_user(
            s,
            tenant_id=client.tenant.id,
            oidc_sub="bob",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        bob = s.get(User, bob.id)
        s.expunge(bob)
    client.app.dependency_overrides[get_current_user] = lambda: bob
    client.app.dependency_overrides[get_current_user_optional] = lambda: bob


def test_processes_absent_when_etl_disabled(core_db, monkeypatch):
    c = _make_app(core_db, monkeypatch, etl_enabled=False)
    assert c.get("/v1/processes").status_code == 404
    assert c.get("/v1/jobs/x").status_code == 404
    assert not [u for u in c.get("/v1/conformance").json()["conformsTo"] if "processes" in u]


def test_three_pipelines_are_listed_as_async_processes(client):
    ids = {_seed_pipeline(client, f"P{i}") for i in range(3)}
    body = client.get("/v1/processes").json()
    assert {p["id"] for p in body["processes"]} == ids
    for p in body["processes"]:
        assert p["jobControlOptions"] == ["async-execute"]
        assert any(link["rel"] == "self" for link in p["links"])
    conforms = client.get("/v1/conformance").json()["conformsTo"]
    for cls in ("core", "ogc-process-description", "json"):
        assert f"{_CONF}/{cls}" in conforms
    rels = {link["rel"] for link in client.get("/v1/").json()["links"]}
    assert "http://www.opengis.net/def/rel/ogc/1.0/processes" in rels


def test_process_description_maps_parameters_to_inputs(client):
    pid = _seed_pipeline(
        client,
        "Avec paramètres",
        [
            {"name": "seuil", "type": "number", "required": True},
            {"name": "jour", "type": "date", "default": "2026-01-01"},
        ],
    )
    body = client.get(f"/v1/processes/{pid}").json()
    assert body["id"] == pid and body["title"] == "Avec paramètres"
    assert body["inputs"]["seuil"]["schema"] == {"type": "number"}
    assert body["inputs"]["seuil"]["minOccurs"] == 1
    assert body["inputs"]["jour"]["schema"] == {
        "type": "string",
        "format": "date",
        "default": "2026-01-01",
    }
    assert body["inputs"]["jour"]["minOccurs"] == 0
    assert "nodeStats" in body["outputs"]


def test_unknown_process_is_an_ogc_no_such_process_exception(client):
    r = client.get("/v1/processes/nope")
    assert r.status_code == 404
    assert r.json()["type"] == f"{_EXC}/no-such-process"
    r = client.post("/v1/processes/nope/execution", json={"inputs": {}})
    assert r.status_code == 404
    assert r.json()["type"] == f"{_EXC}/no-such-process"


def test_execution_is_async_and_job_status_follows_the_run(client):
    pid = _seed_pipeline(client, "Exéc", [{"name": "seuil", "type": "integer", "required": True}])
    r = client.post(
        f"/v1/processes/{pid}/execution",
        json={"inputs": {"seuil": 3}},
        headers={"Prefer": "respond-async"},
    )
    assert r.status_code == 201, r.text
    job_id = r.json()["jobID"]
    assert client.deferred == [job_id]
    assert r.headers["location"].endswith(f"/v1/jobs/{job_id}")
    assert r.headers["preference-applied"] == "respond-async"
    assert r.json()["status"] == "accepted" and r.json()["processID"] == pid

    with client.session_factory() as s:
        assert pipelines_repo.get_run(s, tenant_id=client.tenant.id, run_id=job_id).params == {
            "seuil": 3
        }

    res = client.get(f"/v1/jobs/{job_id}/results")
    assert res.status_code == 404 and res.json()["type"] == f"{_EXC}/result-not-ready"

    with client.session_factory() as s:
        pipelines_repo.mark_running(s, run_id=job_id)
        s.commit()
    assert client.get(f"/v1/jobs/{job_id}").json()["status"] == "running"

    with client.session_factory() as s:
        pipelines_repo.mark_succeeded(s, run_id=job_id, node_stats={"w1": {"rowsOut": 7}})
        s.commit()
    status = client.get(f"/v1/jobs/{job_id}").json()
    assert status["status"] == "successful"
    assert any(link["rel"].endswith("/results") for link in status["links"])
    res = client.get(f"/v1/jobs/{job_id}/results")
    assert res.status_code == 200
    assert res.json() == {"nodeStats": {"w1": {"rowsOut": 7}}}


def test_failed_job_results_carry_the_error(client):
    pid = _seed_pipeline(client, "Échec")
    job_id = client.post(f"/v1/processes/{pid}/execution", json={}).json()["jobID"]
    with client.session_factory() as s:
        pipelines_repo.mark_running(s, run_id=job_id)
        pipelines_repo.mark_failed(s, run_id=job_id, error="boum")
        s.commit()
    status = client.get(f"/v1/jobs/{job_id}").json()
    assert status["status"] == "failed" and status["message"] == "boum"
    res = client.get(f"/v1/jobs/{job_id}/results")
    assert res.status_code == 500 and res.json()["detail"] == "boum"


def test_invalid_inputs_are_refused_without_a_job(client):
    pid = _seed_pipeline(client, "Req", [{"name": "seuil", "type": "integer", "required": True}])
    r = client.post(f"/v1/processes/{pid}/execution", json={"inputs": {}})
    assert r.status_code == 422
    assert client.deferred == []


def test_processes_and_jobs_follow_item_permissions(client):
    pid = _seed_pipeline(client, "Privé")
    job_id = client.post(f"/v1/processes/{pid}/execution", json={}).json()["jobID"]
    _as_bob(client)
    assert client.get("/v1/processes").json()["processes"] == []
    r = client.get(f"/v1/jobs/{job_id}")
    assert r.status_code == 404 and r.json()["type"] == f"{_EXC}/no-such-job"
    assert client.get(f"/v1/jobs/{job_id}/results").status_code == 404
    assert client.get(f"/v1/processes/{pid}").status_code == 404

    # Lisible (public) mais pas exécutable : 403, aucun job créé.
    with client.session_factory() as s:
        items_repo.set_is_public(s, tenant_id=client.tenant.id, item_id=pid, is_public=True)
        s.commit()
    assert client.get(f"/v1/processes/{pid}").status_code == 200
    assert client.post(f"/v1/processes/{pid}/execution", json={}).status_code == 403
    assert len(client.deferred) == 1
