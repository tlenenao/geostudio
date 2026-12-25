# SPDX-License-Identifier: Apache-2.0
"""Marque blanche (T13) : CRUD sous tenant.brand.manage, audit, CSS public avec ETag."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.looks.models import TenantBrandRow
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from tests.factories import act_as
from tests.test_looks_brand import COBALT

BRAND = {"accent": COBALT, "radius": "sharp", "fontUi": "plex-sans"}
CSS = "/v1/looks/tenant-default.css"


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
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
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        creator = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="c",
            username="creator",
            email=None,
            first_name="",
            last_name="",
        )
        creator.role_id = roles["creator"].id
        s.add(Tenant(id="other", slug="other", name="Other"))
        s.commit()
        s.refresh(admin)
        s.refresh(creator)
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    return app, TestClient(app), Session, admin, creator


def test_admin_sets_brand_css_is_served_then_brand_is_removed(env):
    app, client, Session, admin, creator = env
    act_as(app, admin)
    assert client.get("/v1/tenant/brand").status_code == 404
    assert client.get(CSS).status_code == 404
    put = client.put("/v1/tenant/brand", json=BRAND)
    assert put.status_code == 200, put.text
    assert put.json()["accent"]["600"] == "#1d4ed8" and put.json()["density"] == "standard"
    act_as(app, creator)  # lecture ouverte à tout utilisateur du tenant
    assert client.get("/v1/tenant/brand").json() == put.json()

    app.dependency_overrides.pop(get_current_user)  # CSS public : aucun jeton
    css = client.get(CSS)
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert css.headers["cache-control"] == "public, no-cache"
    assert '[data-look="tenant-default"]' in css.text and "--gs-accent: #1d4ed8;" in css.text
    etag = css.headers["etag"]
    again = client.get(CSS, headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.headers["etag"] == etag and again.content == b""
    assert client.get(CSS, headers={"If-None-Match": '"autre"'}).status_code == 200

    act_as(app, admin)
    client.put("/v1/tenant/brand", json={**BRAND, "radius": "rounded"})
    assert client.get(CSS).headers["etag"] != etag  # la modification invalide le cache
    assert client.delete("/v1/tenant/brand").status_code == 204
    assert client.get(CSS).status_code == 404
    assert client.delete("/v1/tenant/brand").status_code == 404

    with Session() as s:
        actions = s.scalars(
            select(AuditLog.action)
            .where(AuditLog.object_type == "tenant_brand")
            .order_by(AuditLog.id)
        ).all()
    assert actions == ["tenant.brand.update", "tenant.brand.update", "tenant.brand.delete"]


def test_writing_the_brand_requires_tenant_brand_manage(env):
    app, client, Session, _admin, creator = env
    act_as(app, creator)
    assert client.put("/v1/tenant/brand", json=BRAND).status_code == 403
    assert client.delete("/v1/tenant/brand").status_code == 403
    with Session() as s:
        assert s.scalar(select(TenantBrandRow)) is None


@pytest.mark.parametrize(
    "body",
    [
        {**BRAND, "accent": {**COBALT, "600": "#1d4ed8;}*{background:url(//evil.example)}"}},
        {**BRAND, "fontUi": 'x";}*{color:red'},
        {**BRAND, "css": "body{background:url(//evil.example)}"},
        {**BRAND, "accent": {k: "#9fc5ff" for k in COBALT}},  # contraste insuffisant
    ],
)
def test_malicious_or_unreadable_brand_is_refused_and_nothing_is_stored(env, body):
    app, client, Session, admin, _creator = env
    act_as(app, admin)
    assert client.put("/v1/tenant/brand", json=body).status_code == 422
    with Session() as s:
        assert s.scalar(select(TenantBrandRow)) is None


def test_brand_is_scoped_to_the_callers_tenant(env):
    app, client, _Session, admin, _creator = env
    act_as(app, admin)
    client.put("/v1/tenant/brand", json=BRAND)
    assert client.get("/v1/looks/tenant-other.css").status_code == 404


def test_tampered_row_never_reaches_the_css(env):
    """Revalidation à la lecture : une ligne altérée en base sert 404 (look par défaut)."""
    app, client, Session, admin, _creator = env
    act_as(app, admin)
    client.put("/v1/tenant/brand", json=BRAND)
    with Session() as s:
        row = s.get(TenantBrandRow, "default")
        row.document = {**row.document, "accent": {**COBALT, "600": "red;}*{x:url(//e)"}}
        s.commit()
    assert client.get(CSS).status_code == 404


def test_brand_stored_under_an_older_contrast_list_is_still_served(env):
    """Montée de version : une liste de paires durcie ne retire pas la marque déjà en place."""
    app, client, Session, admin, _creator = env
    act_as(app, admin)
    client.put("/v1/tenant/brand", json=BRAND)
    low = {k: "#9fc5ff" for k in COBALT}
    with Session() as s:
        s.get(TenantBrandRow, "default").document = {**BRAND, "accent": low}
        s.commit()
    assert client.get("/v1/tenant/brand").json()["accent"] == low
    assert client.get(CSS).status_code == 200
    assert client.put("/v1/tenant/brand", json={**BRAND, "accent": low}).status_code == 422


@pytest.mark.parametrize("path", ['/v1/looks/tenant-x"]{}.css', "/v1/looks/tenant-a%20b.css"])
def test_unsafe_tenant_id_in_the_path_is_404(env, path):
    _app, client, *_ = env
    assert client.get(path).status_code == 404
