# SPDX-License-Identifier: Apache-2.0
"""UX-05/UX-22 : 5 gabarits vedettes, instanciés avec leurs données d'exemple."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.builder_templates import build_config_from_template, template_ids, template_sample
from app.configs.document_validation import widget_nodes
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

FEATURED = {
    "tableau-de-bord-territorial",
    "application-de-saisie",
    "story-cartographique",
    "portail-de-donnees",
    "suivi-de-chantier",
}


def _nodes(config):
    return {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}


def test_exactly_five_featured_templates_each_with_a_sample():
    featured = {tid for tid in template_ids() if template_sample(tid) is not None}
    assert featured == FEATURED


def test_sample_props_replace_map_placeholders_and_fill_fields():
    config = build_config_from_template(
        "tableau-de-bord-territorial", {"communes": "col-1"}, sample_maps={"communes": "map-1"}
    )
    nodes = _nodes(config)
    assert nodes["tpl-terr-map"]["props"]["mapItemId"] == "map-1"
    assert nodes["tpl-terr-chart"]["props"]["categoryField"] == "departement"
    assert config.dataSources[0].layer == "col-1"


def test_without_sample_maps_the_template_is_unchanged():
    config = build_config_from_template("tableau-de-bord-territorial")
    assert "mapItemId" not in _nodes(config)["tpl-terr-map"]["props"]


@pytest.mark.postgis
def test_instance_with_sample_creates_a_ready_app(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="alice",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    res = client.post(
        "/v1/templates/suivi-de-chantier/instances",
        json={"title": "Mes chantiers", "withSample": True},
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "app"
    with factory() as s:
        config = configs_repo.get_config_by_item(s, res.json()["itemId"]).config
        assert config.dataSources[0].layer != "chantiers"  # lié à la vraie collection
        map_ref = _nodes(config)["tpl-works-map"]["props"]["mapItemId"]
        assert map_ref and map_ref != "$map:chantiers"
    assert client.post("/v1/templates/nope/instances", json={"title": "x"}).status_code == 404


def _client_for(core_db, username, *, admin):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub=username,
            username=username,
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=admin,
        )
        if not admin:  # conftest pose CORE_DEFAULT_ROLE=creator : Lecteur assigné explicitement
            user.role_id = ensure_built_in_roles(s, tenant_id=tenant.id)["reader"].id
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), factory


def test_resolve_omits_a_map_reference_whose_map_was_deleted():
    config = build_config_from_template("suivi-de-chantier", {"chantiers": "c1"}, sample_maps={})
    assert "mapItemId" not in _nodes(config)["tpl-works-map"]["props"]


@pytest.mark.postgis
def test_instantiating_after_deleting_the_sample_map_still_works(core_db):
    client, factory = _client_for(core_db, "carol", admin=True)
    assert client.post("/v1/samples/chantiers/load").status_code == 200
    map_pk = client.post("/v1/samples/chantiers/load").json()["mapItemId"]
    assert client.delete(f"/v1/items/{map_pk}").status_code == 204
    res = client.post(
        "/v1/templates/suivi-de-chantier/instances", json={"title": "x", "withSample": True}
    )
    assert res.status_code == 201, res.text


@pytest.mark.postgis
def test_with_sample_is_refused_on_a_non_featured_template(core_db):
    client, _ = _client_for(core_db, "dave", admin=True)
    res = client.post(
        "/v1/templates/comparateur-de-cartes/instances", json={"title": "x", "withSample": True}
    )
    assert res.status_code == 422


@pytest.mark.postgis
def test_reader_cannot_instantiate_with_sample(core_db):
    client, _ = _client_for(core_db, "erin", admin=False)
    res = client.post(
        "/v1/templates/suivi-de-chantier/instances", json={"title": "x", "withSample": True}
    )
    assert res.status_code == 403


@pytest.mark.postgis
def test_featured_site_template_instantiates_with_a_slug(core_db):
    client, _ = _client_for(core_db, "frank", admin=True)
    res = client.post(
        "/v1/templates/portail-de-donnees/instances",
        json={"title": "Portail", "withSample": True, "slug": "portail-frank"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "site"
