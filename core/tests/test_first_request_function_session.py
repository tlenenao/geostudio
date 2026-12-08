# SPDX-License-Identifier: Apache-2.0
"""Revue T13 (jumelles de d05aebee) : à la toute première requête d'un compte, get_current_user
le crée dans la session de FONCTION, non committée. Une route qui vérifie un privilège ou écrit
un audit sur la session de REQUÊTE ne voit pas ce compte sous PostgreSQL (403, ou FK
audit_log.actor_id). Ces routes passent donc par `Depends(get_session, scope="function")`."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import make_engine, make_session_factory
from app.ingestion import routes as ingestion_routes
from app.main import create_app
from tests.test_ingestion_routes import _FakeS3Client, _tiny_gpkg_bytes


@pytest.fixture()
def client(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_ADMIN_SUBS", "boot,newadmin")
    app = create_app()
    s3 = _FakeS3Client()
    app.dependency_overrides[ingestion_routes.get_s3_client] = lambda: s3
    return TestClient(app), s3


def test_presign_on_the_first_request_of_a_new_account(client):
    c, _ = client
    r = c.post(
        "/v1/uploads/presign",
        json={"size": 10, "filename": "v.csv", "contentType": "text/csv"},
        headers={"Authorization": "Bearer mock:newcreator"},
    )
    assert r.status_code == 200, r.text


def test_inspect_on_the_first_request_of_a_new_account(client, tmp_path):
    c, s3 = client
    s3.objects["default/k.gpkg"] = _tiny_gpkg_bytes(tmp_path)
    r = c.post(
        "/v1/uploads/inspect",
        json={"key": "default/k.gpkg", "filename": "k.gpkg"},
        headers={"Authorization": "Bearer mock:newinspector"},
    )
    assert r.status_code == 200, r.text


def test_delete_extension_on_the_first_request_of_a_new_admin(client, core_db):
    """Le rôle Administrateur a déjà été créé (requête de `boot`) mais sans le privilège, comme
    avant une release qui l'y ajoute : seule la session de fonction voit la resynchronisation
    d'ensure_built_in_roles (non committée) ; la session de requête lirait l'ancien rôle."""
    from app.roles.models import Role

    c, _ = client
    body = {
        "id": "acme.gauge",
        "tag": "gauge-extension-widget",
        "label": "Jauge",
        "moduleUrl": "https://example.com/gauge.js",
        "integrity": "sha384-" + "A" * 64,
        "props": [],
        "defaultSize": {"w": 2, "h": 2},
    }
    boot = {"Authorization": "Bearer mock:boot"}
    assert c.post("/v1/extensions", json=body, headers=boot).status_code == 201
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        admin = s.scalars(select(Role).where(Role.slug == "admin")).one()
        admin.privileges = [p for p in admin.privileges if p != "admin.extensions.manage"]
        s.commit()
    engine.dispose()
    r = c.delete("/v1/extensions/acme.gauge", headers={"Authorization": "Bearer mock:newadmin"})
    assert r.status_code == 204, r.text
