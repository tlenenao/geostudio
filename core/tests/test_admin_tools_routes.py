# SPDX-License-Identifier: Apache-2.0
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app import db
from app.admin_tools.tokens import mint_launch_token, mint_session_token
from app.auth.dependency import get_current_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.roles.repository import create_role
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role

_SECRET = "test-admin-tools-secret-padding-0123456"


@pytest.fixture(autouse=True)
def admin_tools_env(monkeypatch):
    monkeypatch.setenv("CORE_ADMIN_TOOLS_ENABLED", "true")
    monkeypatch.setenv("CORE_ADMIN_TOOLS_TOKEN_SECRET", _SECRET)
    monkeypatch.setenv("CORE_BASE_URL", "http://localhost:8200")


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    session_factory = make_session_factory(engine)
    with session_factory() as s:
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
        member = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="m",
            username="member",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=False,
        )
        s.commit()
        admin_id, member_id = admin.id, member.id

    app = create_app()

    def override_session():
        with request_scoped_session(session_factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session

    def use_as(user_id: str) -> None:
        def _dep():
            with request_scoped_session(session_factory) as session:
                return session.get(User, user_id)

        app.dependency_overrides[get_current_user] = _dep

    return TestClient(app), use_as, admin_id, member_id, session_factory


def test_routes_absent_when_disabled(core_db, monkeypatch):
    monkeypatch.setenv("CORE_ADMIN_TOOLS_ENABLED", "false")
    client = TestClient(create_app())
    response = client.post("/v1/admin-tools/launch/titiler")
    assert response.status_code == 404


def test_launch_requires_admin(env):
    client, use_as, _admin_id, member_id, _sf = env
    use_as(member_id)
    response = client.post("/v1/admin-tools/launch/titiler")
    assert response.status_code == 403


def test_launch_rejects_unknown_tool(env):
    client, use_as, admin_id, _member_id, _sf = env
    use_as(admin_id)
    response = client.post("/v1/admin-tools/launch/not-a-real-tool")
    assert response.status_code == 422


def test_launch_returns_session_url_for_admin(env):
    client, use_as, admin_id, _member_id, _sf = env
    use_as(admin_id)
    response = client.post("/v1/admin-tools/launch/titiler")
    assert response.status_code == 200
    body = response.json()
    # REV-442 : le jeton de lancement voyage dans le corps d'un POST, jamais dans l'URL.
    assert body["url"] == "http://localhost:8200/v1/admin-tools/session/titiler"
    assert body["token"]


def test_session_refuses_token_in_query_string(env):
    """REV-442 : l'ancien GET ?_at= (jeton dans l'URL, journaux, historique) n'existe plus."""
    client, _use_as, admin_id, _member_id, _sf = env
    token = mint_launch_token(sub=admin_id, tool="titiler")
    response = client.get(f"/v1/admin-tools/session/titiler?_at={token}", follow_redirects=False)
    assert response.status_code in (404, 405)
    assert "set-cookie" not in response.headers


def test_session_redirects_and_sets_cookie_on_valid_token(env):
    client, _use_as, admin_id, _member_id, _sf = env
    token = mint_launch_token(sub=admin_id, tool="titiler")
    response = client.post(
        "/v1/admin-tools/session/titiler", data={"token": token}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin/titiler/"
    set_cookie = response.headers["set-cookie"]
    # REV-433 (ASVS V3.3.1/V3.3.3) : préfixe __Host- = Secure, sans Domain, Path=/ imposés.
    assert set_cookie.startswith("__Host-gs_admin_session=")
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "samesite=strict" in set_cookie.lower()
    assert "Path=/;" in set_cookie or set_cookie.endswith("Path=/")
    assert "domain=" not in set_cookie.lower()


def test_verify_ignores_the_unprefixed_legacy_cookie(env):
    """Un cookie sans préfixe (posable par un sous-domaine ou en clair) n'ouvre rien."""
    client, _use_as, admin_id, _member_id, _sf = env
    client.cookies.set("gs_admin_session", mint_session_token(sub=admin_id))
    assert client.get("/v1/admin-tools/verify").status_code == 403


def test_session_rejects_expired_launch_token(env):
    client, _use_as, admin_id, _member_id, _sf = env
    now = int(time.time())
    expired = jwt.encode(
        {
            "typ": "admin_launch",
            "sub": admin_id,
            "tool": "titiler",
            "iat": now - 120,
            "exp": now - 60,
        },
        _SECRET,
        algorithm="HS256",
    )
    response = client.post(
        "/v1/admin-tools/session/titiler", data={"token": expired}, follow_redirects=False
    )
    assert response.status_code == 401


def test_session_rejects_tool_mismatch(env):
    client, _use_as, admin_id, _member_id, _sf = env
    token = mint_launch_token(sub=admin_id, tool="grafana")
    response = client.post(
        "/v1/admin-tools/session/titiler", data={"token": token}, follow_redirects=False
    )
    assert response.status_code == 401


def test_verify_accepts_valid_session_cookie(env):
    client, _use_as, admin_id, _member_id, _sf = env
    token = mint_session_token(sub=admin_id)
    client.cookies.set("__Host-gs_admin_session", token)
    response = client.get("/v1/admin-tools/verify")
    assert response.status_code == 200


def test_verify_rejects_missing_cookie(env):
    client, _use_as, _admin_id, _member_id, _sf = env
    response = client.get("/v1/admin-tools/verify")
    assert response.status_code == 403


def test_verify_rejects_expired_session_cookie(env):
    client, _use_as, admin_id, _member_id, _sf = env
    now = int(time.time())
    expired = jwt.encode(
        {"typ": "admin_session", "sub": admin_id, "iat": now - 2000, "exp": now - 1},
        _SECRET,
        algorithm="HS256",
    )
    client.cookies.set("__Host-gs_admin_session", expired)
    response = client.get("/v1/admin-tools/verify")
    assert response.status_code == 403


def test_verify_rejects_revoked_privilege(env):
    # SP-42 / F-securite-surfaces-03 : verify_admin_tool_session ne faisait
    # que décoder/vérifier la signature HMAC du cookie — aucune requête
    # base, aucun rappel de require_privilege/has_privilege. Un admin dont
    # le privilège settings.instance.manage est retiré EN COURS de session
    # (30 min de validité) gardait un accès live aux consoles
    # Titiler/Grafana jusqu'à expiration du cookie.
    client, _use_as, admin_id, _member_id, session_factory = env
    token = mint_session_token(sub=admin_id)
    client.cookies.set("__Host-gs_admin_session", token)
    assert client.get("/v1/admin-tools/verify").status_code == 200

    with session_factory() as s:
        tenant = get_or_create_default_tenant(s)
        low_priv_role = create_role(s, tenant_id=tenant.id, name="Sans privilège", privileges=[])
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=admin_id,
            role_id=low_priv_role.id,
            role_slug=low_priv_role.slug,
        )
        s.commit()

    # Même cookie (jamais invalidé) : doit désormais échouer.
    response = client.get("/v1/admin-tools/verify")
    assert response.status_code == 403, response.text


def test_launch_allowed_for_custom_role_with_settings_instance_manage(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import set_user_role

    client, use_as, _admin_id, member_id, session_factory = env

    with session_factory() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Infra",
            privileges=[Privilege.SETTINGS_INSTANCE_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=member_id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()

    use_as(member_id)
    response = client.post("/v1/admin-tools/launch/titiler")
    assert response.status_code == 200


def test_launch_rejected_for_custom_role_without_settings_instance_manage(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import set_user_role

    client, use_as, _admin_id, member_id, session_factory = env

    with session_factory() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=member_id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()

    use_as(member_id)
    response = client.post("/v1/admin-tools/launch/titiler")
    assert response.status_code == 403


def test_session_redirects_to_gateway_origin_when_configured(env, monkeypatch):
    """P17.03 (j08b-006) : le cœur ne sert pas /admin, la redirection vise Traefik."""
    monkeypatch.setenv("CORE_ADMIN_TOOLS_GATEWAY_URL", "https://gis.example.org/")
    client, _use_as, admin_id, _member_id, _sf = env
    token = mint_launch_token(sub=admin_id, tool="grafana")
    response = client.post(
        "/v1/admin-tools/session/grafana", data={"token": token}, follow_redirects=False
    )
    assert response.headers["location"] == "https://gis.example.org/admin/grafana/"


def test_instance_status_requires_privilege_and_degrades_per_probe(env):
    """P17.07 (j09-009) : 403 sans privilège ; sinon chaque sonde échoue seule
    (S3 injoignable en test ; les sondes Postgres répondent sur la base réelle)."""
    client, use_as, admin_id, member_id, _sf = env
    use_as(member_id)
    assert client.get("/v1/instance/status").status_code == 403
    use_as(admin_id)
    body = client.get("/v1/instance/status").json()
    assert body["postgres"]["ok"] is True
    assert body["s3"]["ok"] is False
    assert body["cdc"]["ok"] is True
    assert body["jobs"]["ok"] is True


def test_instance_status_reports_minio_console_published(env, monkeypatch):
    client, use_as, admin_id, _member_id, _sf = env
    use_as(admin_id)
    monkeypatch.setenv("CORE_MINIO_CONSOLE_PUBLISHED", "true")
    assert client.get("/v1/instance/status").json()["minioConsolePublished"] is True
    monkeypatch.delenv("CORE_MINIO_CONSOLE_PUBLISHED")
    assert client.get("/v1/instance/status").json()["minioConsolePublished"] is False


def test_launch_martin_is_rejected_since_geo23(env):
    """GEO-23 : Martin n'existe plus ; le lancer est une valeur d'outil invalide."""
    client, use_as, _admin_id, _member_id, _sf = env
    use_as(_admin_id)
    assert client.post("/v1/admin-tools/launch/martin").status_code == 422
    assert client.post("/v1/admin-tools/session/martin", data={"token": "x"}).status_code == 422
