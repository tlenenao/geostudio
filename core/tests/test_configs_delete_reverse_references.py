# SPDX-License-Identifier: Apache-2.0
"""SP-42/F-coeur-contenu-04 : DELETE /items/{id} (ou /configs/by-item/{id})
sur un Dataset encore référencé par une AlertRule (alert.datasetItemId)
laissait cette AlertRule orpheline silencieusement (204, aucun signal).
Patron de fixture copié de test_alert_routes.py::_setup (mêmes contraintes :
CORE_AUTH_MODE=mock résout toujours oidc_sub="mock-sub", donc l'utilisateur
propriétaire des items créés directement via le repository doit avoir cet
oidc_sub exact pour que app.sharing.authorization.can autorise les requêtes
HTTP réelles)."""

from fastapi.testclient import TestClient

from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _setup(monkeypatch, core_db):
    db_url = core_db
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
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Dataset",
        )
        dataset_config = BuilderConfig.model_validate(
            {
                "kind": "dataset",
                "dataset": {"source": "collection", "collectionId": "col1"},
            }
        )
        configs_repo.create_config(s, dataset_config, item_id=dataset_item.id, tenant_id=tenant.id)
        rule_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="alert",
            title="High counts",
        )
        alert_config = BuilderConfig.model_validate(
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
        configs_repo.create_config(s, alert_config, item_id=rule_item.id, tenant_id=tenant.id)
        s.commit()
        dataset_item_id, rule_item_id = dataset_item.id, rule_item.id
    client = TestClient(app)
    client.headers["Authorization"] = "Bearer mock:alice"
    return client, dataset_item_id, rule_item_id


def test_delete_item_refuses_when_an_alert_rule_still_references_it(monkeypatch, core_db):
    client, dataset_item_id, rule_item_id = _setup(monkeypatch, core_db)

    response = client.delete(f"/v1/items/{dataset_item_id}")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Suppression impossible : encore utilisé par une règle d'alerte. "
        "Supprimez d'abord ces éléments."
    )
    # ni le Dataset ni sa config n'ont été supprimés (refus, pas suppression
    # partielle) :
    assert client.get(f"/v1/items/{dataset_item_id}").status_code == 200
    assert client.get(f"/v1/configs/by-item/{dataset_item_id}").status_code == 200
    # l'AlertRule référençant toujours ce Dataset n'a pas été altérée :
    still_referenced = client.get(f"/v1/configs/by-item/{rule_item_id}").json()
    assert still_referenced["config"]["alert"]["datasetItemId"] == dataset_item_id


def test_delete_config_by_item_refuses_when_an_alert_rule_still_references_it(monkeypatch, core_db):
    client, dataset_item_id, _rule_item_id = _setup(monkeypatch, core_db)

    response = client.delete(f"/v1/configs/by-item/{dataset_item_id}")

    assert response.status_code == 409
    assert client.get(f"/v1/items/{dataset_item_id}").status_code == 200


def test_delete_item_succeeds_once_the_referencing_alert_rule_is_gone(monkeypatch, core_db):
    # Contre-épreuve : une fois la seule référence levée, la suppression du
    # Dataset redevient possible (pas un verrou permanent).
    client, dataset_item_id, rule_item_id = _setup(monkeypatch, core_db)
    assert client.delete(f"/v1/items/{rule_item_id}").status_code == 204

    response = client.delete(f"/v1/items/{dataset_item_id}")
    assert response.status_code == 204


def test_delete_config_by_id_refuses_when_an_alert_rule_still_references_it(monkeypatch, core_db):
    # P09.02 / c02-002 : la 3e route de suppression portait pas la garde.
    client, dataset_item_id, _rule_item_id = _setup(monkeypatch, core_db)
    config_id = client.get(f"/v1/configs/by-item/{dataset_item_id}").json()["id"]

    response = client.delete(f"/v1/configs/{config_id}")

    assert response.status_code == 409
    assert client.get(f"/v1/items/{dataset_item_id}").status_code == 200


def test_delete_item_refuses_a_map_still_referenced_by_an_app_widget(monkeypatch, core_db):
    # D13 : un widget carte à `props.mapItemId` est une référence inverse comme les autres.
    client, dataset_item_id, _rule_item_id = _setup(monkeypatch, core_db)
    Session = make_session_factory(make_engine(core_db))
    with Session() as s:
        tenant_id = get_or_create_default_tenant(s).id
        owner_id = items_repo.get_access_facts(
            s, tenant_id=tenant_id, item_id=dataset_item_id
        ).owner_id
        map_item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="Carte"
        )
        app_item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="app", title="App"
        )
        map_config = BuilderConfig.model_validate(
            {
                "kind": "map",
                "map": {"basemap": {"style": "s"}, "view": {"center": [0, 0], "zoom": 2}},
            }
        )
        configs_repo.create_config(s, map_config, item_id=map_item.id, tenant_id=tenant_id)
        widget = {"id": "w", "widget": "map", "x": 0, "y": 0, "w": 4, "h": 4}
        app_config = BuilderConfig.model_validate(
            {
                "kind": "app",
                "layout": {
                    "type": "grid",
                    "items": [{**widget, "props": {"mapItemId": map_item.id}}],
                },
            }
        )
        configs_repo.create_config(s, app_config, item_id=app_item.id, tenant_id=tenant_id)
        s.commit()
        map_item_id = map_item.id

    response = client.delete(f"/v1/items/{map_item_id}")

    assert response.status_code == 409
    assert "une application" in response.json()["detail"]


def _app_with_map_ref(s, *, tenant_id, owner_id, ref, title="App"):
    app_item = items_repo.create_item(
        s, tenant_id=tenant_id, owner_id=owner_id, resource_type="app", title=title
    )
    ref = app_item.id if ref is None else ref
    widget = {
        "id": "w",
        "widget": "map",
        "x": 0,
        "y": 0,
        "w": 4,
        "h": 4,
        "props": {"mapItemId": ref},
    }
    config = BuilderConfig.model_validate(
        {"kind": "app", "layout": {"type": "grid", "items": [widget]}}
    )
    configs_repo.create_config(s, config, item_id=app_item.id, tenant_id=tenant_id)
    return app_item.id


def _map_item(s, *, tenant_id, owner_id):
    map_item = items_repo.create_item(
        s, tenant_id=tenant_id, owner_id=owner_id, resource_type="map", title="Carte"
    )
    configs_repo.create_config(
        s,
        BuilderConfig.model_validate(
            {
                "kind": "map",
                "map": {"basemap": {"style": "s"}, "view": {"center": [0, 0], "zoom": 2}},
            }
        ),
        item_id=map_item.id,
        tenant_id=tenant_id,
    )
    return map_item.id


def _owner(s, dataset_item_id):
    tenant_id = get_or_create_default_tenant(s).id
    facts = items_repo.get_access_facts(s, tenant_id=tenant_id, item_id=dataset_item_id)
    return tenant_id, facts.owner_id


def test_delete_guard_ignores_self_reference_and_non_map_targets(monkeypatch, core_db):
    # Suivi revue T8 : seule une carte référencée est protégée ; une app qui se référence
    # elle-même, ou un `mapItemId` pointant un dataset, ne bloque aucune suppression.
    client, dataset_item_id, _rule = _setup(monkeypatch, core_db)
    Session = make_session_factory(make_engine(core_db))
    with Session() as s:
        tenant_id, owner_id = _owner(s, dataset_item_id)
        self_app = _app_with_map_ref(s, tenant_id=tenant_id, owner_id=owner_id, ref=None)
        other = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="dashboard", title="D"
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {"kind": "dashboard", "layout": {"type": "grid", "items": []}}
            ),
            item_id=other.id,
            tenant_id=tenant_id,
        )
        _app_with_map_ref(s, tenant_id=tenant_id, owner_id=owner_id, ref=other.id, title="B")
        s.commit()
        other_id = other.id

    assert client.delete(f"/v1/items/{self_app}").status_code == 204
    assert client.delete(f"/v1/items/{other_id}").status_code == 204


def test_put_config_refuses_map_item_id_not_a_readable_map(monkeypatch, core_db):
    client, dataset_item_id, _rule = _setup(monkeypatch, core_db)
    Session = make_session_factory(make_engine(core_db))
    with Session() as s:
        tenant_id, owner_id = _owner(s, dataset_item_id)
        stranger = get_or_create_user(
            s,
            tenant_id=tenant_id,
            oidc_sub="other-sub",
            username="other",
            email=None,
            first_name="O",
            last_name="O",
        )
        private_map = _map_item(s, tenant_id=tenant_id, owner_id=stranger.id)
        own_map = _map_item(s, tenant_id=tenant_id, owner_id=owner_id)
        app_id = _app_with_map_ref(s, tenant_id=tenant_id, owner_id=owner_id, ref=own_map)
        s.commit()

    def put(ref):
        widget = {
            "id": "w",
            "widget": "map",
            "x": 0,
            "y": 0,
            "w": 4,
            "h": 4,
            "props": {"mapItemId": ref},
        }
        return client.put(
            f"/v1/configs/by-item/{app_id}",
            json={"kind": "app", "layout": {"type": "grid", "items": [widget]}},
            headers={"If-Match": "*"},
        )

    for bad in (dataset_item_id, private_map, "nope"):
        response = put(bad)
        assert response.status_code == 422, (bad, response.text)
        assert "mapItemId" in response.json()["detail"]
    # Une app (migrée ou non) qui référence une carte lisible reste ré-enregistrable.
    assert put(own_map).status_code == 200


def test_put_config_keeps_an_already_referenced_unreadable_map(monkeypatch, core_db):
    # Suivi revue T9 : une référence déjà présente n'exige plus `can(read)` (co-éditeur dont le
    # partage de la carte a expiré) ; une référence NOUVELLE illisible, ou une non-carte, reste
    # refusée.
    client, dataset_item_id, _rule = _setup(monkeypatch, core_db)
    Session = make_session_factory(make_engine(core_db))
    with Session() as s:
        tenant_id, owner_id = _owner(s, dataset_item_id)
        stranger = get_or_create_user(
            s,
            tenant_id=tenant_id,
            oidc_sub="other-sub",
            username="other",
            email=None,
            first_name="O",
            last_name="O",
        )
        kept_map = _map_item(s, tenant_id=tenant_id, owner_id=stranger.id)
        new_map = _map_item(s, tenant_id=tenant_id, owner_id=stranger.id)
        app_id = _app_with_map_ref(s, tenant_id=tenant_id, owner_id=owner_id, ref=kept_map)
        bad_app = _app_with_map_ref(s, tenant_id=tenant_id, owner_id=owner_id, ref=dataset_item_id)
        s.commit()

    def put(item_id, *refs):
        items = [
            {
                "id": f"w{i}",
                "widget": "map",
                "x": 0,
                "y": 0,
                "w": 4,
                "h": 4,
                "props": {"mapItemId": ref},
            }
            for i, ref in enumerate(refs)
        ]
        return client.put(
            f"/v1/configs/by-item/{item_id}",
            json={"kind": "app", "layout": {"type": "grid", "items": items}},
            headers={"If-Match": "*"},
        )

    assert put(app_id, kept_map).status_code == 200
    added = put(app_id, kept_map, new_map)
    assert added.status_code == 422, added.text
    assert new_map in added.json()["detail"]
    assert put(bad_app, dataset_item_id).status_code == 422
