# SPDX-License-Identifier: Apache-2.0
"""GET /configs/by-item/{item_id} accepte un jeton invité (GAP-19, Tâche 3) —
premier chemin HTTP de bout en bout prouvant qu'un GuestActor (app.configs.
guest_access, Tâche 1) peut lire un config sans Authorization, seulement via
X-Share-Link-Token. Patron `.pop()` réutilisé de
test_features_routes_read.py::test_anonymous_reads_public_only."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import repository as collections_repo
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

_SECRET = "test-configs-guest-access-secret-pad0"


@pytest.fixture(autouse=True)
def share_link_secret(monkeypatch):
    monkeypatch.setenv("CORE_SHARE_LINK_TOKEN_SECRET", _SECRET)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="o",
            username="owner",
            email=None,
            first_name="",
            last_name="",
        )
        # test_guest_token_for_a_non_app_dashboard_item_gets_404 crée un
        # config kind="dataset" référençant cette collection : le
        # validateur app.collections.dataset_validation exige qu'elle
        # existe réellement (get_collection), sinon POST /v1/configs
        # échoue en 422 avant même d'atteindre la route sous test — écart
        # trouvé par rapport au texte du brief, corrigé ici plutôt que
        # dans un fichier de config à part (patron
        # tests/test_dataset_source_pipeline_validation.py::_seed_collection).
        collections_repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            table_name="incidents",
            title="Incidents",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column=None,
            geometry_type=None,
            srid=None,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    client.session_factory = Session  # type: ignore[attr-defined]
    client.tenant_id = tenant.id  # type: ignore[attr-defined]
    return app, client


def _create_app_config(client, *, data_sources):
    body = {
        "kind": "app",
        "dataSources": data_sources,
        "layout": {"type": "grid", "items": []},
    }
    created = client.post("/v1/configs", json={"title": "App", "config": body}).json()
    return created["itemId"]


def _create_link_token(client, item_id: str) -> str:
    created = client.post(f"/v1/items/{item_id}/share-links", json={"ttlDays": 7}).json()
    return created["url"].rsplit("/", 1)[-1]


def test_guest_token_grants_access_to_the_root_app_config(env):
    app, client = env
    item_id = _create_app_config(
        client,
        data_sources=[
            {
                "id": "ds1",
                "type": "features",
                "service": "core",
                "layer": "incidents",
                "query": {},
            },
        ],
    )
    token = _create_link_token(client, item_id)

    # Retire les overrides posés pour la préparation : la requête suivante
    # doit être traitée par le VRAI get_current_user_optional (aucune
    # Authorization envoyée, seul le header invité compte).
    app.dependency_overrides.pop(get_current_user)
    response = client.get(f"/v1/configs/by-item/{item_id}", headers={"X-Share-Link-Token": token})

    assert response.status_code == 200
    assert response.json()["itemId"] == item_id


def test_guest_read_does_not_compute_config_warnings(env, monkeypatch):
    from app.configs import routes

    app, client = env
    item_id = _create_app_config(client, data_sources=[])
    token = _create_link_token(client, item_id)
    app.dependency_overrides.pop(get_current_user)

    def boom(*a, **k):
        raise AssertionError("avertissements calculés pour un invité")

    monkeypatch.setattr(routes, "with_warnings", boom)
    r = client.get(f"/v1/configs/by-item/{item_id}", headers={"X-Share-Link-Token": token})
    assert r.status_code == 200
    assert r.json()["warnings"] == []


def test_guest_token_for_a_non_app_dashboard_item_gets_404(env):
    app, client = env
    body = {
        "kind": "dataset",
        "dataset": {"source": "collection", "collectionId": "incidents", "columns": {}},
    }
    created = client.post("/v1/configs", json={"title": "D", "config": body}).json()
    item_id = created["itemId"]
    token = _create_link_token(client, item_id)

    app.dependency_overrides.pop(get_current_user)
    response = client.get(f"/v1/configs/by-item/{item_id}", headers={"X-Share-Link-Token": token})

    assert response.status_code == 404
    # La résolution publique de métadonnées, elle, continue de fonctionner :
    # inchangée par ce chantier.
    resolved = client.get(f"/v1/share-links/{token}")
    assert resolved.status_code == 200
    assert resolved.json()["itemId"] == item_id
    assert resolved.json()["tenantId"] == "default"  # feuille de la marque, page d'embed


def test_revoked_token_behaves_exactly_like_no_token(env):
    app, client = env
    item_id = _create_app_config(client, data_sources=[])
    created = client.post(f"/v1/items/{item_id}/share-links", json={"ttlDays": 7}).json()
    token = created["url"].rsplit("/", 1)[-1]
    link_id = client.get(f"/v1/items/{item_id}/share-links").json()[0]["id"]
    client.delete(f"/v1/items/{item_id}/share-links/{link_id}")

    app.dependency_overrides.pop(get_current_user)
    with_token = client.get(f"/v1/configs/by-item/{item_id}", headers={"X-Share-Link-Token": token})
    without_token = client.get(f"/v1/configs/by-item/{item_id}")

    assert with_token.status_code == without_token.status_code == 404


def test_guest_token_cannot_read_a_dataset_item_its_sharer_cannot_read(env):
    """Trouvaille de la revue finale de branche GAP-19, démontrée par PoC :
    `resolve_guest_scope` suit `DataSource.datasetId` vers l'item dataset
    dès qu'il existe dans le MÊME tenant (cloisonnement tenant, Tâche 1),
    mais ne vérifiait jusqu'ici RIEN de plus — un auteur d'App pouvait
    référencer le `datasetId` de n'importe quel item du tenant, y compris
    un dataset privé d'un tiers jamais partagé avec lui, et un jeton invité
    pour son App donnait alors accès au payload complet de ce dataset
    (requêtes SQL/pipeline incluses). Corrigé en recoupant avec
    can(user_id=guest.created_by, ...) sur CET item précis avant de lever le
    404. Le config app lui-même (racine du jeton) reste lisible : seul
    l'item secondaire référencé par datasetId, hors de portée légitime du
    créateur du lien, doit rester 404."""
    app, client = env
    Session = client.session_factory
    tenant_id = client.tenant_id
    with Session() as s:
        app_creator = get_or_create_user(
            s,
            tenant_id=tenant_id,
            oidc_sub="app-creator",
            username="app-creator",
            email=None,
            first_name="",
            last_name="",
        )
        stranger = get_or_create_user(
            s,
            tenant_id=tenant_id,
            oidc_sub="stranger",
            username="stranger",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()

    # `stranger` possède un dataset privé, jamais partagé avec `app_creator`.
    app.dependency_overrides[get_current_user] = lambda: stranger
    dataset_body = {
        "kind": "dataset",
        "dataset": {"source": "collection", "collectionId": "incidents", "columns": {}},
    }
    dataset_item_id = client.post(
        "/v1/configs", json={"title": "Dataset privé de stranger", "config": dataset_body}
    ).json()["itemId"]

    # `app_creator` crée une App qui référence ce dataset par datasetId —
    # sans jamais avoir eu le droit de le lire lui-même — puis un lien de
    # partage pour SA App (droits réels sur sa propre App, jamais sur le
    # dataset de stranger).
    app.dependency_overrides[get_current_user] = lambda: app_creator
    app_item_id = _create_app_config(
        client,
        data_sources=[
            {
                "id": "ds1",
                "type": "features",
                "service": "core",
                "layer": "",
                "datasetId": dataset_item_id,
                "query": {},
            },
        ],
    )
    token = _create_link_token(client, app_item_id)

    app.dependency_overrides.pop(get_current_user)

    # La racine (l'App elle-même) reste lisible : son créateur a bien le
    # droit de la partager.
    root = client.get(f"/v1/configs/by-item/{app_item_id}", headers={"X-Share-Link-Token": token})
    assert root.status_code == 200

    # Le dataset référencé, lui, reste 404 : `owner` (créateur du lien) n'a
    # jamais eu le droit de le lire — la portée du jeton ne peut pas excéder
    # ce que son créateur peut lui-même lire.
    leaked = client.get(
        f"/v1/configs/by-item/{dataset_item_id}", headers={"X-Share-Link-Token": token}
    )
    assert leaked.status_code == 404


def test_authenticated_user_unaffected_by_guest_wiring(env):
    app, client = env
    item_id = _create_app_config(client, data_sources=[])
    # Utilisateur réel, AUCUN jeton invité : le comportement doit être
    # strictement celui d'avant ce chantier.
    app.dependency_overrides[get_current_user_optional] = lambda: client.app.dependency_overrides[
        get_current_user
    ]()
    response = client.get(f"/v1/configs/by-item/{item_id}")
    assert response.status_code == 200
    assert response.json()["itemId"] == item_id


# C1 (revue finale v0.5-F) : un widget carte à `mapItemId` sur une app/un site
# public lit l'item `map` par cette route, sans session ni jeton invité. Seule
# porte : can(user anonyme, "read", carte) — aucune lecture transitive via l'app
# (D13) ; élargissement restreint à kind="map".


def _create_config(client, kind: str) -> str:
    bodies = {
        "map": {
            "kind": "map",
            "map": {"basemap": {"style": "s"}, "view": {"center": [0, 0], "zoom": 2}},
        },
        "app": {"kind": "app", "dataSources": [], "layout": {"type": "grid", "items": []}},
    }
    created = client.post("/v1/configs", json={"title": kind, "config": bodies[kind]})
    assert created.status_code in (200, 201), created.text
    return created.json()["itemId"]


def _publish(client, item_id: str) -> None:
    from app.items.models import Item

    with client.session_factory() as s:
        s.get(Item, item_id).is_published = True
        s.commit()


@pytest.mark.parametrize(
    ("kind", "published", "expected"),
    [
        ("map", True, 200),
        ("map", False, 404),
        ("app", True, 404),
    ],
)
def test_anonymous_reads_only_a_published_map(env, kind, published, expected):
    app, client = env
    item_id = _create_config(client, kind)
    if published:
        _publish(client, item_id)
    app.dependency_overrides.pop(get_current_user)

    response = client.get(f"/v1/configs/by-item/{item_id}")

    assert response.status_code == expected
    if expected == 200:
        assert response.json()["config"]["kind"] == "map"


def test_anonymous_never_reads_a_map_only_public_to_the_tenant(env):
    """`is_public` = tout le tenant authentifié, jamais l'anonyme (seul `is_published` l'est,
    comme /public/items et l'audience anonyme du moteur de dépendances) — suivi revue t3."""
    from app.items.models import Item

    app, client = env
    item_id = _create_config(client, "map")
    with client.session_factory() as s:
        s.get(Item, item_id).is_public = True
        s.commit()
    app.dependency_overrides.pop(get_current_user)

    assert client.get(f"/v1/configs/by-item/{item_id}").status_code == 404


def test_anonymous_never_reads_a_deprecated_published_map(env):
    """REV-490 / Z06 : un item déprécié n'est plus servi en anonyme, comme `/public/items`."""
    from app.items.models import Item

    app, client = env
    item_id = _create_config(client, "map")
    with client.session_factory() as s:
        item = s.get(Item, item_id)
        item.is_published = True
        item.content_status = "deprecated"
        s.commit()
    app.dependency_overrides.pop(get_current_user)

    assert client.get(f"/v1/configs/by-item/{item_id}").status_code == 404
    assert client.get(f"/v1/public/configs/by-item/{item_id}").status_code == 404
