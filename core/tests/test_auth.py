# SPDX-License-Identifier: Apache-2.0
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth import dependency


def test_mock_mode_resolves_mockuser(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    user = dependency.get_current_user(authorization="Bearer anything", session=session)
    assert user.username == "mockuser"


def test_missing_bearer_prefix_raises_401(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization="not-a-bearer-token", session=session)
    assert exc_info.value.status_code == 401


class _FakeSigningKey:
    def __init__(self, key):
        self.key = key


class _FakeJWKSClient:
    def __init__(self, public_key):
        self._public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return _FakeSigningKey(self._public_key)


def test_missing_bearer_prefix_never_resolves_tenant(monkeypatch, session):
    # REV-012 : get_current_user résolvait (et créait au besoin) le tenant
    # par défaut AVANT de vérifier l'en-tête Authorization — toute requête
    # non authentifiée sur une route protégée faisait donc un accès base
    # avant son 401. Un tenant qui explose à la résolution ne doit jamais
    # être atteint quand le header est absent/mal formé.
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    from fastapi import HTTPException

    def _boom(_session):
        raise AssertionError("tenant resolution must not run before the Bearer check")

    monkeypatch.setattr(dependency, "get_or_create_default_tenant", _boom)

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization="not-a-bearer-token", session=session)
    assert exc_info.value.status_code == 401

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization="", session=session)
    assert exc_info.value.status_code == 401


def test_oidc_mode_validates_and_provisions_user(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    token = jwt.encode(
        {
            "sub": "sub-123",
            "aud": "geostudio-core",
            "iss": "https://keycloak.example/realms/geostudio",
            "preferred_username": "alice",
            "email": "alice@example.com",
            "given_name": "Alice",
            "family_name": "Doe",
        },
        private_key,
        algorithm="RS256",
    )
    monkeypatch.setattr(dependency, "_jwks_client", lambda: _FakeJWKSClient(public_key))

    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert user.username == "alice"
    assert user.email == "alice@example.com"


def test_a_validated_token_is_rate_limited_on_its_subject(monkeypatch, session):
    from app.ratelimit.limiter import caller_key

    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {
            "sub": "sub-rl",
            "aud": "geostudio-core",
            "iss": "https://keycloak.example/realms/geostudio",
        },
        private_key,
        algorithm="RS256",
    )
    monkeypatch.setattr(
        dependency, "_jwks_client", lambda: _FakeJWKSClient(private_key.public_key())
    )
    assert caller_key(f"Bearer {token}", "9.9.9.9") == "anon:9.9.9.9"
    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert caller_key(f"Bearer {token}", "9.9.9.9") == f"user:{user.id}"


def test_oidc_mode_rejects_wrong_audience(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    from fastapi import HTTPException

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    token = jwt.encode(
        {
            "sub": "sub-123",
            "aud": "someone-else",
            "iss": "https://keycloak.example/realms/geostudio",
        },
        private_key,
        algorithm="RS256",
    )
    monkeypatch.setattr(dependency, "_jwks_client", lambda: _FakeJWKSClient(public_key))

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert exc_info.value.status_code == 401


def test_oidc_mode_rejects_a_signed_token_without_sub(monkeypatch, session):
    # REV-457 (DAST OIDC) : un client Keycloak sans le scope `basic` émet un jeton signé,
    # audience et émetteur justes, mais sans `sub` : KeyError, donc 500 au lieu de 401.
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    from fastapi import HTTPException

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        {"aud": "geostudio-core", "iss": "https://keycloak.example/realms/geostudio"},
        private_key,
        algorithm="RS256",
    )
    monkeypatch.setattr(
        dependency, "_jwks_client", lambda: _FakeJWKSClient(private_key.public_key())
    )

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert exc_info.value.status_code == 401


def test_oidc_mode_rejects_wrong_issuer(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    from fastapi import HTTPException

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    token = jwt.encode(
        {
            "sub": "sub-123",
            "aud": "geostudio-core",
            "iss": "https://someone-else.example/realms/other",
        },
        private_key,
        algorithm="RS256",
    )
    monkeypatch.setattr(dependency, "_jwks_client", lambda: _FakeJWKSClient(public_key))

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert exc_info.value.status_code == 401


class _RaisingJWKSClient:
    def __init__(self, exc):
        self._exc = exc

    def get_signing_key_from_jwt(self, token):
        raise self._exc


def test_jwks_connection_error_returns_503(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    from fastapi import HTTPException

    monkeypatch.setattr(
        dependency,
        "_jwks_client",
        lambda: _RaisingJWKSClient(jwt.PyJWKClientConnectionError("network down")),
    )

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization="Bearer sometoken", session=session)
    assert exc_info.value.status_code == 503


def test_jwks_unknown_kid_returns_401(monkeypatch, session):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    from fastapi import HTTPException

    monkeypatch.setattr(
        dependency,
        "_jwks_client",
        lambda: _RaisingJWKSClient(jwt.PyJWKClientError("Unable to find a signing key")),
    )

    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization="Bearer sometoken", session=session)
    assert exc_info.value.status_code == 401


def test_jwks_client_is_memoized(monkeypatch):
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    dependency._jwks_client.cache_clear()

    client1 = dependency._jwks_client()
    client2 = dependency._jwks_client()

    assert client1 is client2


def test_analyst_subs_parses_env(monkeypatch):
    from app.auth.dependency import analyst_subs

    monkeypatch.setenv("CORE_ANALYST_SUBS", " a , b ,, c ")
    assert analyst_subs() == {"a", "b", "c"}


def test_analyst_subs_empty_when_unset(monkeypatch):
    from app.auth.dependency import analyst_subs

    monkeypatch.delenv("CORE_ANALYST_SUBS", raising=False)
    assert analyst_subs() == set()


def _admin_token(monkeypatch, sub, **claims):
    """S05/REV-419 : jeton OIDC d'un compte promu admin (CORE_ADMIN_SUBS)."""
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.example/realms/geostudio")
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    monkeypatch.setenv("CORE_ADMIN_SUBS", sub)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        dependency, "_jwks_client", lambda: _FakeJWKSClient(private_key.public_key())
    )
    payload = {
        "sub": sub,
        "aud": "geostudio-core",
        "iss": "https://keycloak.example/realms/geostudio",
    }
    return jwt.encode({**payload, **claims}, private_key, algorithm="RS256")


@pytest.mark.parametrize(
    "claims", [{}, {"amr": ["pwd"]}, {"amr": "otp"}, {"amr": [{"x": 1}]}, {"acr": "1"}]
)
def test_an_admin_without_a_second_factor_is_refused(monkeypatch, session, claims):
    from fastapi import HTTPException

    token = _admin_token(monkeypatch, "sub-admin", **claims)
    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "second_factor_required"
    from app.i18n_core import translate_detail

    assert translate_detail(exc_info.value.detail, "fr").startswith("Second facteur requis")


def test_an_admin_with_an_otp_amr_is_accepted(monkeypatch, session):
    token = _admin_token(monkeypatch, "sub-admin", amr=["otp"])
    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert user.is_admin


def test_a_non_admin_needs_no_second_factor(monkeypatch, session):
    token = _admin_token(monkeypatch, "sub-admin")
    monkeypatch.setenv("CORE_ADMIN_SUBS", "someone-else")
    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert not user.is_admin


def test_the_mcp_actor_of_an_admin_needs_a_second_factor(monkeypatch, session):
    """Jumelle MCP (piège 14) : même porte que le chemin REST."""
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.mcp.tools.identity import resolve_actor

    monkeypatch.setenv("CORE_ADMIN_SUBS", "sub-admin")
    with pytest.raises(HTTPException) as exc_info:
        resolve_actor(session, SimpleNamespace(subject="sub-admin", claims={"amr": ["pwd"]}))
    assert exc_info.value.status_code == 403
    assert resolve_actor(session, SimpleNamespace(subject="sub-admin", claims={"amr": ["otp"]}))


@pytest.mark.parametrize("privilege", ["admin.users.manage", "compliance.manage"])
def test_a_custom_role_with_admin_privileges_needs_a_second_factor(monkeypatch, session, privilege):
    """Revue S05 : un rôle sur mesure porteur de `admin.users.manage` administre sans
    `is_admin` (set_user_role ne le pose que pour le slug `admin`) : même porte."""
    from fastapi import HTTPException

    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    token = _admin_token(monkeypatch, "sub-custom")
    monkeypatch.setenv("CORE_ADMIN_SUBS", "someone-else")
    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    role = create_role(
        session,
        tenant_id=user.tenant_id,
        name="Gestion des comptes",
        privileges=["admin.users.manage"],
    )
    set_user_role(
        session, tenant_id=user.tenant_id, user_id=user.id, role_id=role.id, role_slug=role.slug
    )
    assert not user.is_admin
    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "second_factor_required"


def test_a_custom_role_without_admin_privileges_needs_no_second_factor(monkeypatch, session):
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    token = _admin_token(monkeypatch, "sub-custom")
    monkeypatch.setenv("CORE_ADMIN_SUBS", "someone-else")
    user = dependency.get_current_user(authorization=f"Bearer {token}", session=session)
    role = create_role(
        session, tenant_id=user.tenant_id, name="Cartographe", privileges=["maps.manage"]
    )
    set_user_role(
        session, tenant_id=user.tenant_id, user_id=user.id, role_id=role.id, role_slug=role.slug
    )
    assert dependency.get_current_user(authorization=f"Bearer {token}", session=session) is not None


def _user_token(monkeypatch, iat):
    """REV-423 : jeton OIDC ordinaire (pas admin) émis à `iat` (None = sans iat)."""
    token = _admin_token(monkeypatch, "sub-user", **({} if iat is None else {"iat": iat}))
    monkeypatch.setenv("CORE_ADMIN_SUBS", "someone-else")
    return token


def test_a_token_issued_before_sign_out_is_refused(monkeypatch, session):
    """REV-423 (ASVS V7.4.1) : après déconnexion, le jeton encore valide est refusé."""
    import time
    from datetime import UTC, datetime

    from fastapi import HTTPException

    now = int(time.time())
    old = _user_token(monkeypatch, now - 10)
    user = dependency.get_current_user(authorization=f"Bearer {old}", session=session)
    user.tokens_valid_after = datetime.fromtimestamp(now - 5, UTC)
    session.flush()
    with pytest.raises(HTTPException) as exc_info:
        dependency.get_current_user(authorization=f"Bearer {old}", session=session)
    assert exc_info.value.status_code == 401
    # Fermé par défaut : sans iat, impossible de prouver qu'il est postérieur.
    with pytest.raises(HTTPException):
        dependency.get_current_user(
            authorization=f"Bearer {_user_token(monkeypatch, None)}", session=session
        )
    fresh = _user_token(monkeypatch, now)
    assert dependency.get_current_user(authorization=f"Bearer {fresh}", session=session)


def test_the_mcp_actor_refuses_a_token_issued_before_sign_out(monkeypatch, session):
    """Jumelle MCP (piège 14) : même date limite que le chemin REST."""
    import time
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.mcp.tools.identity import resolve_actor

    now = int(time.time())
    user = resolve_actor(session, SimpleNamespace(subject="sub-mcp", claims={"iat": now - 10}))
    user.tokens_valid_after = datetime.fromtimestamp(now - 5, UTC)
    session.flush()
    with pytest.raises(HTTPException) as exc_info:
        resolve_actor(session, SimpleNamespace(subject="sub-mcp", claims={"iat": now - 10}))
    assert exc_info.value.status_code == 401
    assert resolve_actor(session, SimpleNamespace(subject="sub-mcp", claims={"iat": now}))
