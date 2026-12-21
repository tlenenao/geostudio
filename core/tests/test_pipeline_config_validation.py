# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.configs import pipeline_validation as pipeline_validation_module
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _linear_pipeline(**overrides) -> dict:
    body = {
        "title": "Nettoyer villes",
        "config": {
            "version": 1,
            "kind": "pipeline",
            "pipeline": {
                "nodes": [
                    {
                        "id": "r1",
                        "kind": "reader",
                        "op": "reader.collection",
                        "params": {"collectionId": "villes"},
                    },
                    {
                        "id": "w1",
                        "kind": "writer",
                        "op": "writer.collection",
                        "params": {"collectionId": "villes_propres"},
                    },
                ],
                "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
            },
        },
    }
    body.update(overrides)
    return body


@pytest.fixture()
def env(core_db, monkeypatch):
    # Fake validators, isolating THIS task's structural (cycle/edge-count)
    # logic from Task 5's real op-catalog/collection checks. Using
    # monkeypatch.setitem (not a direct register_pipeline_node_validator
    # call) matters: _node_validators is a module-level global dict with no
    # reset between tests — a direct call here would permanently overwrite
    # whatever app.pipelines.config_validation registered at import time
    # (Task 5), and that overwrite would leak into test_pipeline_node_validation.py's
    # tests if this file happens to run first in the same pytest session
    # (it does, alphabetically: "config_validation" < "node_validation").
    # monkeypatch.setitem restores the previous value automatically at
    # teardown, so this file can never leak state into another test file
    # regardless of execution order.
    monkeypatch.setitem(
        pipeline_validation_module._node_validators,
        "reader.collection",
        lambda session, node, edges, user: None,
    )
    monkeypatch.setitem(
        pipeline_validation_module._node_validators,
        "writer.collection",
        lambda session, node, edges, user: None,
    )
    monkeypatch.setitem(
        pipeline_validation_module._node_validators,
        "reader.connector.postgres",
        lambda session, node, edges, user: None,
    )

    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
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
        s.commit()
    monkeypatch.setenv("CORE_ETL_ENABLED", "true")
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    return TestClient(app)


def test_valid_linear_pipeline_saves(env):
    response = env.post("/v1/configs", json=_linear_pipeline())
    assert response.status_code == 201


def test_disabled_capability_refuses_pipeline_creation(monkeypatch, env):
    monkeypatch.setenv("CORE_ETL_ENABLED", "false")
    response = env.post("/v1/configs", json=_linear_pipeline())
    assert response.status_code == 403


def test_disabled_capability_does_not_affect_other_kinds(monkeypatch, env):
    monkeypatch.setenv("CORE_ETL_ENABLED", "false")
    response = env.post(
        "/v1/configs",
        json={
            "title": "App",
            "config": {"kind": "app", "layout": {"type": "grid", "items": []}},
        },
    )
    assert response.status_code == 201


def test_cyclic_graph_rejected(env):
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"].append(
        {"id": "t1", "kind": "transform", "op": "transform.filter", "params": {"expr": "1=1"}}
    )
    body["config"]["pipeline"]["edges"] = [
        {"id": "e1", "from": "r1", "to": "t1"},
        {"id": "e2", "from": "t1", "to": "w1"},
        {"id": "e3", "from": "w1", "to": "t1"},
    ]
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 422
    assert "acyclic" in response.json()["detail"]


def test_node_with_two_incoming_edges_rejected(env):
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"].append(
        {
            "id": "r2",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "quartiers"},
        }
    )
    body["config"]["pipeline"]["edges"].append({"id": "e2", "from": "r2", "to": "w1"})
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 422
    assert "one incoming edge" in response.json()["detail"]


def test_node_with_two_secondary_incoming_edges_rejected(env):
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"] += [
        {
            "id": "r2",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "quartiers"},
        },
        {
            "id": "r3",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "quartiers2"},
        },
    ]
    body["config"]["pipeline"]["edges"] += [
        {"id": "e2", "from": "r2", "to": "w1", "role": "secondary"},
        {"id": "e3", "from": "r3", "to": "w1", "role": "secondary"},
    ]
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 422
    assert "one secondary incoming edge" in response.json()["detail"]


def test_node_with_one_primary_and_one_secondary_incoming_edge_is_not_a_topology_error(env):
    # Régression : ce n'est PAS "2 arêtes entrantes" au sens de la garde de
    # topologie (une primaire + une secondaire est la forme normale d'un op
    # binaire) — la sauvegarde peut échouer pour une AUTRE raison (op non
    # binaire, Task 7), mais jamais sur _check_topology elle-même.
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"].append(
        {
            "id": "r2",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "quartiers"},
        }
    )
    body["config"]["pipeline"]["edges"].append(
        {"id": "e2", "from": "r2", "to": "w1", "role": "secondary"}
    )
    response = env.post("/v1/configs", json=body)
    # w1 est writer.collection (pas un op binaire) : Task 7 le rejette, mais
    # PAS avec le message de _check_topology — on vérifie juste l'absence de
    # "one secondary incoming edge" / "one incoming edge" ici, la garde de
    # forme (Task 7) est testée séparément dans test_pipeline_node_validation.py.
    assert "incoming edge" not in response.json().get("detail", "")


def test_reader_connector_node_saves_without_secret_or_query_check(env):
    # Design §6 : seule la FORME des params est vérifiée à la sauvegarde —
    # ni l'existence de "does-not-exist" comme secret, ni la validité SQL de
    # "not even sql" sont vérifiées ici (elles échoueraient proprement à
    # l'EXÉCUTION, cf. test_pipeline_runtime.py). Une sauvegarde réussie ici
    # n'est pas un bug.
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"].append(
        {
            "id": "r2",
            "kind": "reader",
            "op": "reader.connector.postgres",
            "params": {"secretName": "does-not-exist", "query": "not even sql"},
        }
    )
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 201


def test_pipeline_payload_round_trips_canvas_notes(env):
    body = _linear_pipeline()
    body["config"]["pipeline"]["notes"] = [
        {
            "id": "note-1",
            "label": "Étape de nettoyage",
            "x": 10,
            "y": 20,
            "width": 200,
            "height": 120,
        }
    ]
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 201
    item_id = response.json()["itemId"]
    fetched = env.get(f"/v1/configs/by-item/{item_id}")
    assert fetched.json()["config"]["pipeline"]["notes"] == [
        {
            "id": "note-1",
            "label": "Étape de nettoyage",
            "x": 10,
            "y": 20,
            "width": 200,
            "height": 120,
        }
    ]


def test_pipeline_payload_defaults_notes_to_empty_list(env):
    response = env.post("/v1/configs", json=_linear_pipeline())
    assert response.status_code == 201
    item_id = response.json()["itemId"]
    fetched = env.get(f"/v1/configs/by-item/{item_id}")
    assert fetched.json()["config"]["pipeline"]["notes"] == []


# --- P18.02 (j06-002) : formes de graphe que run_pipeline ne sait pas exécuter ---


def _with(nodes_extra=(), edges=None, drop_edges=False) -> dict:
    body = _linear_pipeline()
    p = body["config"]["pipeline"]
    p["nodes"].extend(nodes_extra)
    if edges is not None:
        p["edges"] = edges
    return body


_R2 = {"id": "r2", "kind": "reader", "op": "reader.collection", "params": {"collectionId": "v"}}
_W2 = {"id": "w2", "kind": "writer", "op": "writer.collection", "params": {"collectionId": "x"}}


@pytest.mark.parametrize(
    ("extra", "edges", "needle"),
    [
        ((), [], "has no incoming edge"),  # writer sans entrée
        ((_R2,), [{"id": "e", "from": "r1", "to": "r2"}], "reader and cannot have an incoming"),
        (
            (_W2,),
            [
                {"id": "e1", "from": "r1", "to": "w1"},
                {"id": "e2", "from": "w1", "to": "w2"},
            ],
            "writer and cannot have an outgoing",
        ),
        (
            (_R2,),
            [
                {"id": "e1", "from": "r1", "to": "w1"},
                {"id": "e2", "from": "r2", "to": "w1", "role": "secondary"},
            ],
            "accepts no secondary input",
        ),
    ],
)
def test_unexecutable_topologies_are_rejected_with_actionable_message(env, extra, edges, needle):
    response = env.post("/v1/configs", json=_with(extra, edges))
    assert response.status_code == 422
    assert needle in response.json()["detail"]


# --- P18.08 (j06b-012) : cron à 5 champs exigé à l'écriture, pas à la relecture ---


def _with_cron(cron: str) -> dict:
    body = _linear_pipeline()
    body["config"]["pipeline"]["refreshPolicy"] = {"enabled": True, "cron": cron}
    return body


def test_six_field_cron_is_rejected_on_write(env):
    response = env.post("/v1/configs", json=_with_cron("0 */5 * * * *"))
    assert response.status_code == 422
    assert "cron" in str(response.json()["detail"])


def test_stored_six_field_cron_still_loads():
    # Une config enregistrée avant P18.08 ne doit pas devenir illisible
    # (GET, balayage, édition) : le contrôle vit à l'écriture seulement.
    from app.configs.schemas import BuilderConfig

    BuilderConfig.model_validate(_with_cron("0 */5 * * * *")["config"])


def test_writing_a_config_with_a_removed_op_is_a_422_naming_the_op(env):
    """DATA-08 : refus nommant l'op et son remplacement, pas le générique « unknown op »."""
    body = _linear_pipeline()
    body["config"]["pipeline"]["nodes"][0]["op"] = "reader.cloudfile"
    response = env.post("/v1/configs", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "removed_op"
    assert "reader.cloudfile" in response.json()["detail"]
