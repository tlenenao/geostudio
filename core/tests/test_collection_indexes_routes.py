# SPDX-License-Identifier: Apache-2.0
"""Spec 0181 / GEO-08 : index d'attribut déclaratifs, sous admin.collections.manage."""

import pytest

from app.collections import indexes_routes
from tests.test_ogc_discovery import (  # noqa: F401  (fixture, collection `incidents`)
    _as,
    _register,
    env,
)


@pytest.fixture()
def deferred(env):  # noqa: F811
    app, *_ = env
    calls: list = []
    app.dependency_overrides[indexes_routes.get_index_task_deferrer] = lambda: (
        lambda action, index_id, tenant_id: calls.append((action, index_id))
    )
    return calls


def test_create_list_and_delete_an_index(env, deferred):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    r = client.post("/v1/collections/incidents/indexes", json={"field": "titre", "kind": "trgm"})
    assert r.status_code == 202, r.text
    idx = r.json()
    assert idx["status"] == "pending" and deferred == [("build", idx["id"])]
    listed = client.get("/v1/collections/incidents/indexes").json()["indexes"]
    assert [i["field"] for i in listed] == ["titre"]
    d = client.delete(f"/v1/collections/incidents/indexes/{idx['id']}")
    assert d.status_code == 202 and d.json()["status"] == "dropping"
    assert deferred[-1] == ("drop", idx["id"])


def test_unknown_field_trgm_on_non_text_and_duplicate_are_refused(env, deferred):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "nope"}).status_code == 422
    )
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "tenant_id"}).status_code
        == 422
    )
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 202
    )
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 409
    )


def test_cap_of_eight_indexes(env, deferred, monkeypatch):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    monkeypatch.setattr(indexes_routes, "MAX_INDEXES_PER_COLLECTION", 1)
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 202
    )
    r = client.post("/v1/collections/incidents/indexes", json={"field": "titre", "kind": "trgm"})
    assert r.status_code == 409


def test_reader_without_privilege_is_refused(env, deferred):  # noqa: F811
    app, client, admin, regular, _repo = env
    _register(app, client, admin)
    _as(app, regular)
    assert client.get("/v1/collections/incidents/indexes").status_code == 403
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 403
    )


def test_index_name_is_short_and_stable():
    a = indexes_routes.index_name("t" * 50, "f" * 128, "trgm")
    assert a == indexes_routes.index_name("t" * 50, "f" * 128, "trgm")
    assert a.startswith("gsx_") and len(a.encode()) <= 63
    assert a != indexes_routes.index_name("t" * 50, "f" * 128, "btree")


def test_primary_key_and_sensitive_field_are_refused(env, deferred):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    assert client.post("/v1/collections/incidents/indexes", json={"field": "id"}).status_code == 422
    assert (
        client.patch("/v1/collections/incidents", json={"sensitiveFields": ["titre"]}).status_code
        == 200
    )
    assert (
        client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 422
    )


def test_queue_down_gives_503_and_leaves_the_row_for_the_sweep(env, monkeypatch):  # noqa: F811
    """Suivi revue t9 : deferrer réel, `.defer` en échec -> 503 après commit ; la ligne reste
    `pending`/`dropping`, reprise par `sweep_collection_indexes_task` (piège n°14)."""
    from app.collections import jobs as collection_jobs

    def down(**_kw):
        raise RuntimeError("pool fermé")

    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda _s: None)
    monkeypatch.setattr(collection_jobs.build_collection_index_task, "defer", down)
    monkeypatch.setattr(collection_jobs.drop_collection_index_task, "defer", down)
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    r = client.post("/v1/collections/incidents/indexes", json={"field": "titre"})
    assert r.status_code == 503, r.text
    [idx] = client.get("/v1/collections/incidents/indexes").json()["indexes"]
    assert idx["status"] == "pending"
    d = client.delete(f"/v1/collections/incidents/indexes/{idx['id']}")
    assert d.status_code == 503, d.text
    [idx] = client.get("/v1/collections/incidents/indexes").json()["indexes"]
    assert idx["status"] == "dropping"
