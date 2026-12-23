# SPDX-License-Identifier: Apache-2.0
"""DATA-20 (REV-540) : `transform.subPipeline`, transformer réutilisable à version figée."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.configs.schemas import PipelinePayload
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.pipelines import runtime, subpipelines
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.subpipeline import execute_sub_pipeline
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _reader(nid="r1", collection="villes"):
    return {
        "id": nid,
        "kind": "reader",
        "op": "reader.collection",
        "params": {"collectionId": collection},
    }


def _writer(nid="w1", collection="sortie"):
    return {
        "id": nid,
        "kind": "writer",
        "op": "writer.collection",
        "params": {"collectionId": collection},
    }


def _sub(nid="s", pipeline_id="enfant", version=1, parameters=None):
    params = {"pipelineId": pipeline_id, "version": version}
    if parameters is not None:
        params["parameters"] = parameters
    return {"id": nid, "kind": "transform", "op": "transform.subPipeline", "params": params}


def _edges(*pairs):
    return [{"id": f"e{i}", "from": a, "to": b} for i, (a, b) in enumerate(pairs)]


def _parent() -> PipelinePayload:
    return PipelinePayload.model_validate(
        {"nodes": [_reader(), _sub(), _writer()], "edges": _edges(("r1", "s"), ("s", "w1"))}
    )


def _child(*, parameters=None) -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                _reader("in", "echantillon"),
                {
                    "id": "f",
                    "kind": "transform",
                    "op": "transform.filter",
                    "params": {"expr": "pop > {{param.seuil}}"},
                },
                {
                    "id": "d",
                    "kind": "transform",
                    "op": "transform.derive",
                    "params": {"column": "pop_double", "expr": "pop * 2"},
                },
                _writer("out", "echantillon_sortie"),
            ],
            "edges": _edges(("in", "f"), ("f", "d"), ("d", "out")),
            "parameters": parameters or [{"name": "seuil", "type": "integer", "default": 5}],
        }
    )


@pytest.fixture()
def fake_loader(monkeypatch):
    calls: list[tuple[str, int]] = []
    children: dict[str, PipelinePayload] = {"enfant": _child()}

    def load(session, *, tenant_id, user, pipeline_id, version):
        calls.append((pipeline_id, version))
        return children[pipeline_id]

    monkeypatch.setattr(subpipelines, "load_child", load)
    return children, calls


def test_expansion_splices_child_transforms_between_upstream_and_downstream(fake_loader):
    out = subpipelines.expand_subpipelines(None, _parent(), tenant_id="t", user=None)

    by_id = {n.id: n for n in out.nodes}
    # La dernière transformation enfant prend l'id du nœud : aval et aperçu `up_to` inchangés.
    assert set(by_id) == {"r1", "w1", "s__f", "s"}
    assert by_id["s"].op == "transform.derive"
    assert by_id["s__f"].params == {"expr": "pop > 5"}  # défaut du paramètre enfant
    assert {(e.from_, e.to) for e in out.edges} == {("r1", "s__f"), ("s__f", "s"), ("s", "w1")}
    assert len({e.id for e in out.edges}) == len(out.edges)
    assert fake_loader[1] == [("enfant", 1)]


def test_expansion_binds_child_parameters_from_the_node(fake_loader):
    parent = PipelinePayload.model_validate(
        {
            "nodes": [_reader(), _sub(parameters={"seuil": 8}), _writer()],
            "edges": _edges(("r1", "s"), ("s", "w1")),
        }
    )
    out = subpipelines.expand_subpipelines(None, parent, tenant_id="t", user=None)
    assert {n.id: n for n in out.nodes}["s__f"].params == {"expr": "pop > 8"}


def test_expansion_refuses_an_undeclared_child_parameter(fake_loader):
    parent = PipelinePayload.model_validate(
        {
            "nodes": [_reader(), _sub(parameters={"inconnu": 1}), _writer()],
            "edges": _edges(("r1", "s"), ("s", "w1")),
        }
    )
    with pytest.raises(PipelineRuntimeError, match="non déclaré"):
        subpipelines.expand_subpipelines(None, parent, tenant_id="t", user=None)


def test_expansion_is_a_no_op_without_sub_pipeline():
    payload = PipelinePayload.model_validate(
        {"nodes": [_reader(), _writer()], "edges": _edges(("r1", "w1"))}
    )
    assert subpipelines.expand_subpipelines(None, payload, tenant_id="t", user=None) is payload


def test_nested_sub_pipelines_are_expanded_and_depth_is_bounded(fake_loader):
    children, _ = fake_loader
    children["milieu"] = PipelinePayload.model_validate(
        {
            "nodes": [_reader("in"), _sub("m", "enfant"), _writer("out")],
            "edges": _edges(("in", "m"), ("m", "out")),
        }
    )
    parent = PipelinePayload.model_validate(
        {
            "nodes": [_reader(), _sub(pipeline_id="milieu"), _writer()],
            "edges": _edges(("r1", "s"), ("s", "w1")),
        }
    )
    out = subpipelines.expand_subpipelines(None, parent, tenant_id="t", user=None)
    assert {n.id for n in out.nodes} == {"r1", "w1", "s__m__f", "s"}

    # Un enfant qui se référence lui-même (ou une chaîne trop profonde) : refus borné.
    children["boucle"] = PipelinePayload.model_validate(
        {
            "nodes": [_reader("in"), _sub("b", "boucle"), _writer("out")],
            "edges": _edges(("in", "b"), ("b", "out")),
        }
    )
    parent.nodes[1].params["pipelineId"] = "boucle"
    with pytest.raises(PipelineRuntimeError, match="niveaux"):
        subpipelines.expand_subpipelines(None, parent, tenant_id="t", user=None)


@pytest.mark.parametrize(
    "child",
    [
        # deux lecteurs
        {
            "nodes": [_reader("a"), _reader("b"), _writer("out")],
            "edges": [
                {"id": "e1", "from": "a", "to": "out"},
                {"id": "e2", "from": "b", "to": "out", "role": "secondary"},
            ],
        },
        # aucune transformation
        {"nodes": [_reader("in"), _writer("out")], "edges": _edges(("in", "out"))},
        # deux écrivains
        {
            "nodes": [
                _reader("in"),
                {
                    "id": "f",
                    "kind": "transform",
                    "op": "transform.filter",
                    "params": {"expr": "1=1"},
                },
                _writer("o1"),
                _writer("o2"),
            ],
            "edges": _edges(("in", "f"), ("f", "o1"), ("f", "o2")),
        },
    ],
)
def test_child_must_have_one_input_one_output_and_a_transform(fake_loader, child):
    fake_loader[0]["enfant"] = PipelinePayload.model_validate(child)
    with pytest.raises(PipelineRuntimeError, match="enfant"):
        subpipelines.expand_subpipelines(None, _parent(), tenant_id="t", user=None)


def test_execute_guard_refuses_an_unexpanded_node():
    with pytest.raises(PipelineRuntimeError, match="expansion"):
        execute_sub_pipeline(None, input_view="a", view_name="b", params={})


def test_load_child_refuses_without_core_session():
    with pytest.raises(PipelineRuntimeError, match="hors du cœur"):
        subpipelines.load_child(None, tenant_id="t", user=None, pipeline_id="x", version=1)


def test_preview_runs_the_child_transforms(tmp_path, monkeypatch, fake_loader):
    from tests.test_pipeline_runtime import _row, _table_info_for, _write_partition

    _write_partition(tmp_path, rows=[_row(1, "Nord", 10), _row(2, "Sud", 5), _row(3, "Nord", 20)])
    monkeypatch.setattr(runtime, "_masked_fields", lambda *a, **k: frozenset())
    monkeypatch.setattr(
        runtime,
        "_table_info_for_collection",
        lambda session, collection_id: _table_info_for(collection_id),
    )
    monkeypatch.setattr(
        runtime,
        "_require_readable_collection_id",
        lambda session, *, tenant_id, user, collection_id: collection_id,
    )
    parent = PipelinePayload.model_validate(
        {
            "nodes": [_reader(), _sub(parameters={"seuil": 8}), _writer()],
            "edges": _edges(("r1", "s"), ("s", "w1")),
        }
    )
    rows = runtime.preview_pipeline(
        session=None,
        payload=parent,
        tenant_id="t1",
        user=None,
        up_to="s",
        endpoint_url="http://localhost:9000",
        access_key="x",
        secret_key="y",
        base_uri=str(tmp_path),
    )
    assert sorted((r["id"], r["pop_double"]) for r in rows) == [(1, 20), (3, 40)]


# ----------------------------------------------------------------- base réelle : droits, écriture


def _collection_sql(cid: str, *, owner: str, public: bool, editable: bool = True) -> str:
    return (
        "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, "
        "description, pk_column, geometry_column, is_public, editable, "
        "attachment_fields, license, license_uri, producer, contact, "
        "update_frequency, lineage, language, version, created_at, updated_at) "
        f"VALUES ('{cid}', :t, :{owner}, '{cid}', '{cid}', '', 'id', NULL, {public}, {editable}, "
        "'[]', '', '', '', '', '', '', 'fr', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    )


@pytest.fixture()
def env(core_db, monkeypatch):
    monkeypatch.setenv("CORE_ETL_ENABLED", "true")
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        users = {
            name: get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=name,
                username=name,
                email=None,
                first_name="",
                last_name="",
            )
            for name in ("alice", "bob")
        }
        ids = {"t": tenant.id, "alice": users["alice"].id, "bob": users["bob"].id}
        s.execute(text(_collection_sql("readable", owner="alice", public=True)), ids)
        s.execute(text(_collection_sql("writable", owner="alice", public=False)), ids)
        s.execute(text(_collection_sql("bobs", owner="bob", public=False)), ids)
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    current = {"user": users["alice"]}
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_current_user_optional] = lambda: current["user"]

    def as_user(name):
        current["user"] = users[name]

    return TestClient(app), as_user, Session, users


def _body(pipeline: dict) -> dict:
    return {"title": "P", "config": {"version": 1, "kind": "pipeline", "pipeline": pipeline}}


def _child_doc(writer_collection: str = "writable", transform: dict | None = None) -> dict:
    t = transform or {
        "id": "f",
        "kind": "transform",
        "op": "transform.filter",
        "params": {"expr": "1=1"},
    }
    return {
        "nodes": [_reader("in", "readable"), t, _writer("out", writer_collection)],
        "edges": _edges(("in", "f"), ("f", "out")),
    }


def _parent_doc(child_id: str, version: int = 1) -> dict:
    return {
        "nodes": [
            _reader("r1", "readable"),
            _sub("s", child_id, version),
            _writer("w1", "writable"),
        ],
        "edges": _edges(("r1", "s"), ("s", "w1")),
    }


def _create(client, pipeline: dict):
    return client.post("/v1/configs", json=_body(pipeline))


def test_parent_saves_with_a_readable_pinned_child(env):
    client, *_ = env
    child = _create(client, _child_doc())
    assert child.status_code == 201, child.text
    parent = _create(client, _parent_doc(child.json()["itemId"]))
    assert parent.status_code == 201, parent.text


def test_parent_refuses_a_missing_version_or_an_unreadable_child(env):
    client, as_user, *_ = env
    child_id = _create(client, _child_doc()).json()["itemId"]
    assert _create(client, _parent_doc(child_id, version=2)).status_code == 422
    assert _create(client, _parent_doc("inconnu")).status_code == 422
    as_user("bob")  # le pipeline enfant d'alice n'est pas partagé avec bob
    doc = _parent_doc(child_id)
    doc["nodes"][2] = _writer("w1", "bobs")
    response = _create(client, doc)
    assert response.status_code == 422
    assert "introuvable" in response.json()["detail"]


def test_child_nodes_are_checked_under_the_parent_author_identity(env):
    client, as_user, Session, _users = env
    as_user("bob")
    join = {
        "id": "f",
        "kind": "transform",
        "op": "transform.join",
        "params": {"withCollectionId": "bobs", "on": "id"},
    }
    child = _create(client, _child_doc("bobs", join))
    assert child.status_code == 201, child.text
    child_id = child.json()["itemId"]
    with Session() as s:
        s.execute(text("UPDATE items SET is_public = true WHERE id = :i"), {"i": child_id})
        s.commit()
    as_user("alice")  # lit le pipeline public de bob, mais pas la collection « bobs »
    response = _create(client, _parent_doc(child_id))
    assert response.status_code == 422
    assert "bobs" in response.json()["detail"]


def test_child_with_bad_ports_is_refused_at_save(env):
    client, *_ = env
    child_id = _create(
        client,
        {
            "nodes": [_reader("in", "readable"), _writer("out", "writable")],
            "edges": _edges(("in", "out")),
        },
    ).json()["itemId"]
    response = _create(client, _parent_doc(child_id))
    assert response.status_code == 422
    assert "transformation" in response.json()["detail"]


def test_a_referenced_child_cannot_be_deleted(env):
    client, *_ = env
    child_id = _create(client, _child_doc()).json()["itemId"]
    assert _create(client, _parent_doc(child_id)).status_code == 201
    response = client.delete(f"/v1/items/{child_id}")
    assert response.status_code == 409
    assert "pipeline" in response.json()["detail"]


def test_run_time_load_rechecks_read_access(env):
    client, _as_user, Session, users = env
    child_id = _create(client, _child_doc()).json()["itemId"]
    with Session() as s:
        payload = subpipelines.load_child(
            s,
            tenant_id=users["alice"].tenant_id,
            user=users["alice"],
            pipeline_id=child_id,
            version=1,
        )
        assert [n.id for n in payload.nodes] == ["in", "f", "out"]
        with pytest.raises(PipelineRuntimeError, match="introuvable"):
            subpipelines.load_child(
                s,
                tenant_id=users["bob"].tenant_id,
                user=users["bob"],
                pipeline_id=child_id,
                version=1,
            )


def test_a_pipeline_reusing_its_own_earlier_version_stays_deletable(env):
    """Une v2 qui réutilise la v1 du même pipeline ne doit pas bloquer sa propre suppression."""
    client, *_ = env
    item_id = _create(client, _child_doc()).json()["itemId"]
    doc = _parent_doc(item_id, version=1)
    put = client.put(
        f"/v1/configs/by-item/{item_id}",
        json={"version": 1, "kind": "pipeline", "pipeline": doc},
    )
    assert put.status_code == 200, put.text
    assert client.delete(f"/v1/items/{item_id}").status_code == 204
