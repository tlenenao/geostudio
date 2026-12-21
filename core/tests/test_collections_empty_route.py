# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import Base, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis


@pytest.fixture()
def pg_app(core_db, pg_engine):
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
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
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    client = TestClient(app)
    yield client
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE items, configs, config_revisions, collections, "
                "audit_log, users, tenants CASCADE"
            )
        )


def test_creates_a_readable_empty_collection_for_a_regular_non_admin_user(pg_app):
    resp = pg_app.post(
        "/v1/collections/empty",
        json={
            "title": "Ma requête",
            "columns": [{"name": "commune", "sqlType": "text"}],
            "geometryType": None,
            "srid": None,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["featureCount"] == 0
    assert pg_app.get(f"/v1/collections/{body['id']}").status_code == 200


def test_items_can_be_written_into_a_fresh_empty_collection(pg_app):
    # P10.04 : tenant_id (NOT NULL sans défaut) est une colonne réservée,
    # jamais exigée comme propriété par validate_feature.
    cid = pg_app.post(
        "/v1/collections/empty",
        json={"title": "Sortie", "columns": [{"name": "commune", "sqlType": "text"}]},
    ).json()["id"]
    resp = pg_app.post(
        f"/v1/collections/{cid}/items",
        json={"type": "Feature", "properties": {"commune": "Tulle"}, "geometry": None},
    )
    assert resp.status_code == 201, resp.text


def test_rate_limited_after_budget_exhausted(pg_app):
    # Budget "collections_empty" = 5/60s (limiter.py) — la 6e création en
    # boucle serrée doit être coupée, DDL réel ou pas.
    for i in range(5):
        resp = pg_app.post(
            "/v1/collections/empty",
            json={"title": f"Requête {i}", "columns": [{"name": "x", "sqlType": "text"}]},
        )
        assert resp.status_code == 201
    resp = pg_app.post(
        "/v1/collections/empty",
        json={"title": "Requête 6", "columns": [{"name": "x", "sqlType": "text"}]},
    )
    assert resp.status_code == 429


def test_rejects_an_unknown_sql_type_with_422(pg_app):
    resp = pg_app.post(
        "/v1/collections/empty",
        json={
            "title": "Injection",
            "columns": [{"name": "x", "sqlType": "text); DROP TABLE users; --"}],
        },
    )
    assert resp.status_code == 422


_COL = {"name": "x", "sqlType": "text"}


@pytest.mark.parametrize(
    "body",
    [
        # Noms de colonne : doublon (insensible à la casse, DuckDB l'est), NUL, contrôle,
        # substitut isolé (non encodable en UTF-8), trop long en octets, réservé en majuscules.
        {"title": "t", "columns": [_COL, {"name": "X", "sqlType": "integer"}]},
        {"title": "t", "columns": [{"name": "a\x00b", "sqlType": "text"}]},
        {"title": "t", "columns": [{"name": "a\nb", "sqlType": "text"}]},
        {"title": "t", "columns": [{"name": "a\ud800", "sqlType": "text"}]},
        {"title": "t", "columns": [{"name": "é" * 40, "sqlType": "text"}]},
        {"title": "t", "columns": [{"name": "ID", "sqlType": "text"}]},
        # Titre : NUL refusé par Postgres (text), substitut isolé non encodable.
        {"title": "a\x00b", "columns": [_COL]},
        {"title": "a\ud800", "columns": [_COL]},
        # srid hors des valeurs PostGIS (1..998999) : un entier hors int32 cassait le DDL.
        {"title": "t", "columns": [_COL], "geometryType": "Point", "srid": 0},
        {"title": "t", "columns": [_COL], "geometryType": "Point", "srid": -4326},
        {"title": "t", "columns": [_COL], "geometryType": "Point", "srid": 999000},
        {"title": "t", "columns": [_COL], "geometryType": "Point", "srid": 2**31},
    ],
)
def test_schema_rejects_bodies_that_used_to_break_the_ddl(body):
    from pydantic import ValidationError

    from app.collections.schemas import EmptyCollectionCreate

    with pytest.raises(ValidationError):
        EmptyCollectionCreate.model_validate(body)


def test_schema_still_accepts_a_legit_body():
    from app.collections.schemas import EmptyCollectionCreate

    body = {
        "title": "Équipements",
        "columns": [{"name": "nom_é", "sqlType": "text"}, {"name": "Nom2", "sqlType": "integer"}],
        "geometryType": "Point",
        "srid": 2154,
    }
    assert EmptyCollectionCreate.model_validate(body).srid == 2154


@pytest.mark.parametrize(
    "body",
    [
        {"title": "t", "columns": [_COL, {"name": "x", "sqlType": "integer"}]},
        {"title": "t", "columns": [{"name": "a\x00b", "sqlType": "text"}]},
        {"title": "t", "columns": [_COL], "geometryType": "Point", "srid": 2**40},
    ],
)
def test_route_answers_422_problem_json_instead_of_500(pg_app, body):
    resp = pg_app.post("/v1/collections/empty", json=body)
    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_reader_without_data_manage_cannot_create_an_empty_collection(core_db, pg_engine):
    # SP-42, correctif 1 (F-securite-autorisation-01) : cette route exécute du
    # DDL (création de table PostGIS) — réservée à data.manage (Créateur
    # l'a, Lecteur non), même privilège que POST /uploads.
    from app.roles.repository import ensure_built_in_roles
    from app.users.repository import set_user_role

    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="r",
            username="reader",
            email=None,
            first_name="",
            last_name="",
        )
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=user.id,
            role_id=roles["reader"].id,
            role_slug=roles["reader"].slug,
        )
        s.commit()
    # Même détail que côté ingestion : l'objet retourné par le dependency
    # override est une instance detachée figée, jamais re-fetchée par
    # requête — la muter directement reflète le rôle changé côté DB.
    user.role_id = roles["reader"].id
    user.is_admin = False

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    client = TestClient(app)
    try:
        resp = client.post(
            "/v1/collections/empty",
            json={
                "title": "Ma requête",
                "columns": [{"name": "commune", "sqlType": "text"}],
                "geometryType": None,
                "srid": None,
            },
        )
        assert resp.status_code == 403
    finally:
        with pg_engine.begin() as conn:
            conn.execute(
                text(
                    "TRUNCATE items, configs, config_revisions, collections, "
                    "audit_log, users, tenants CASCADE"
                )
            )
