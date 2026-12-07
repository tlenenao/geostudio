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
