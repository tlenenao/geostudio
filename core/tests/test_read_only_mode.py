# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

READ_ONLY_MESSAGE = "Mode démo : lecture seule, écritures désactivées."


@pytest.fixture()
def env():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    return TestClient(app)


def test_instance_defaults_to_read_write(env):
    response = env.get("/v1/instance")
    assert response.status_code == 200
    assert response.json() == {
        "readOnly": False,
        "externalBasemapsEnabled": True,
        "etlEnabled": False,
        "exportEnabled": False,
        "appExportEnabled": False,
        "tileset3dEnabled": False,
        "terrain3dEnabled": False,
        "copilotEnabled": False,
        "adminToolsEnabled": False,
        "quotasEnabled": False,
        "rasterEnabled": False,
        "routingEnabled": False,
        "experimentalOpsEnabled": True,  # conftest.py allume le flag pour la suite
    }


def test_instance_reports_read_only_without_needing_auth(env, monkeypatch):
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    response = env.get("/v1/instance")
    assert response.status_code == 200
    assert response.json() == {
        "readOnly": True,
        "externalBasemapsEnabled": True,
        "etlEnabled": False,
        "exportEnabled": False,
        "appExportEnabled": False,
        "tileset3dEnabled": False,
        "terrain3dEnabled": False,
        "copilotEnabled": False,
        "adminToolsEnabled": False,
        "quotasEnabled": False,
        "rasterEnabled": False,
        "routingEnabled": False,
        "experimentalOpsEnabled": True,  # conftest.py allume le flag pour la suite
    }


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/v1/configs"),
        ("PATCH", "/v1/collections/does-not-exist"),
        ("DELETE", "/v1/configs/does-not-exist"),
        ("PUT", "/v1/collections/does-not-exist/items/1"),
        ("POST", "/v1/extensions"),
    ],
)
def test_read_only_mode_blocks_every_mutation_even_for_admin(env, monkeypatch, method, path):
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    response = env.request(method, path, json={})
    assert response.status_code == 403
    # RFC 7807 (SP-26 I3) : même forme que les exception handlers et le 429
    # du rate limiter, plus application/problem+json — pas le vieux format
    # plat {"detail": ...} qui précédait Task 3.
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "Forbidden",
        "status": 403,
        "detail": READ_ONLY_MESSAGE,
        "code": "read_only_mode",
    }


def test_read_only_mode_does_not_affect_reads(env, monkeypatch):
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    assert env.get("/v1/items").status_code == 200
    assert env.get("/v1/me").status_code == 200


def test_read_only_mode_off_by_default_leaves_mutations_working(env):
    response = env.post(
        "/v1/configs",
        json={"title": "T", "config": {"kind": "app", "layout": {"type": "grid", "items": []}}},
    )
    assert response.status_code == 201


def test_read_only_mode_does_not_block_the_aggregate_endpoint(env, monkeypatch):
    """POST /collections/{id}/aggregate est une lecture malgré son verbe HTTP
    (le corps est structuré, pas une liste de query params — cf. spec SP-11b) ;
    le exempter du garde read-only évite de casser tout widget Graphique/
    Indicateur dans une démo publique."""
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    response = env.post("/v1/collections/does-not-exist/aggregate", json={"groupBy": "x"})
    assert (
        response.status_code == 404
    )  # jamais 403 : passé le garde, arrêté par get_readable_collection


def test_analytics_sql_is_exempt_from_read_only(env, monkeypatch):
    """POST /analytics/sql est une lecture (SP-11c) malgré son verbe HTTP ;
    en mode démo lecture seule, le middleware ne doit pas le 403-er avant même
    que la route ne s'exécute. La fixture `env` authentifie un admin, qui
    porte tous les privilèges (Tâche 1, BUILT_IN_ROLE_PRIVILEGES) et passe
    donc le garde `require_privilege(analytics.sql_lab.access)` de la route
    (Tâche 11) — la requête aboutit en 200, ce qui prouve elle-même qu'elle a
    traversé le middleware read-only sans être 403-ée par lui."""
    import duckdb

    from app.features import routes as features_routes

    def fake_duckdb_factory():
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        return conn

    env.app.dependency_overrides[features_routes.get_duckdb_connection_factory] = lambda: (
        fake_duckdb_factory
    )
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    response = env.post("/v1/analytics/sql", json={"sql": "SELECT 1"})
    assert response.status_code == 200
    assert response.json() != {"detail": READ_ONLY_MESSAGE}


def test_read_only_mode_does_not_block_export_endpoints(env, monkeypatch):
    """POST .../export (mode agrégé) est une lecture malgré son verbe HTTP,
    même raisonnement que POST /collections/{id}/aggregate (SP-16a) : sans
    cette exemption, une démo publique en lecture seule casserait le bouton
    Exporter de tout widget analytique."""
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    resp = env.post("/v1/collections/does-not-exist/export?format=csv", json={"groupBy": "x"})
    assert (
        resp.status_code == 404
    )  # jamais 403 : passé le garde, arrêté par get_readable_collection

    resp = env.post("/v1/datasets/does-not-exist/arcgis/export?format=csv", json={"groupBy": "x"})
    assert resp.status_code == 404


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/v1/export", {"itemId": "x", "format": "pdf"}),
        ("/v1/app-exports", {"itemId": "x", "mode": "static"}),
        ("/v1/collections/c1/export/jobs/j1/cancel", {}),
    ],
)
def test_read_only_mode_blocks_export_job_creation(env, monkeypatch, path, body):
    """REV-358 : seuls les exports d'agrégat synchrones (lecture) sont exemptés ; tout POST
    qui crée (ou annule) un job d'export écrit en base et reste refusé en démo publique."""
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    resp = env.post(path, json=body)
    assert resp.status_code == 403
    assert resp.json()["detail"] == READ_ONLY_MESSAGE
