# SPDX-License-Identifier: Apache-2.0
"""REV-423 (OIDC Back-Channel Logout 1.0, ASVS V7.4.1/V7.2.4) : une déconnexion faite hors du
shell (console Keycloak, autre client) révoque côté cœur les jetons déjà émis au sujet."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth import dependency
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user

ISSUER = "https://keycloak.example/realms/geostudio"
EVENT = "http://schemas.openid.net/event/backchannel-logout"
URL = "/v1/auth/backchannel-logout"


class _Key:
    def __init__(self, key):
        self.key = key


class _Jwks:
    def __init__(self, key):
        self._key = key

    def get_signing_key_from_jwt(self, token):
        return _Key(self._key.public_key())


@pytest.fixture()
def env(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    monkeypatch.delenv("CORE_OIDC_BACKCHANNEL_AUDIENCES", raising=False)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(dependency, "_jwks_client", lambda: _Jwks(key))
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="sub-1",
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

    def token(key_=key, **over):
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": "geostudio-shell",
            "iat": now,
            "exp": now + 120,
            "jti": "j-1",
            "sub": "sub-1",
            "sid": "sid-1",
            "events": {EVENT: {}},
            **over,
        }
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, key_, algorithm="RS256")

    yield TestClient(app), Session, token
    engine.dispose()


def _user(Session):
    with Session() as s:
        return s.scalar(select(User).where(User.oidc_sub == "sub-1"))


def test_a_valid_logout_token_revokes_the_subject_tokens(env):
    client, Session, token = env
    before = int(time.time()) - 30
    res = client.post(URL, data={"logout_token": token()}, headers={"X-Request-ID": "bcl-1"})
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "no-store"
    user = _user(Session)
    assert user.tokens_valid_after is not None
    # Le jeton d'accès émis avant la déconnexion est désormais refusé (même porte que /me/sign-out).
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        dependency.reject_token_issued_before_sign_out(user, {"iat": before})
    assert exc.value.status_code == 401
    with Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "user.backchannel_logout")).one()
        assert (row.actor_kind, row.object_id, row.request_id) == ("system", user.id, "bcl-1")


def _accepted(user, iat):
    try:
        dependency.reject_token_issued_before_sign_out(user, {"iat": iat})
    except Exception:
        return False
    return True


def test_a_late_or_replayed_token_spares_the_session_reopened_since(env):
    """#356 : la révocation porte sur l'heure d'émission du logout token, pas de réception."""
    client, Session, token = env
    issued = int(time.time()) - 180
    late = token(iat=issued)
    assert client.post(URL, data={"logout_token": late}).status_code == 200
    user = _user(Session)
    assert not _accepted(user, issued - 1)
    assert not _accepted(user, issued)  # même seconde : dans le doute, révoqué
    assert _accepted(user, issued + 60)  # session rouverte avant la réception
    assert client.post(URL, data={"logout_token": late}).status_code == 200  # rejeu : sans effet
    assert _user(Session).tokens_valid_after == user.tokens_valid_after
    with Session() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.action == "user.backchannel_logout")).all()
        assert len(rows) == 1


def test_the_cutoff_never_moves_back(env):
    client, Session, token = env
    now = int(time.time())
    client.post(URL, data={"logout_token": token(iat=now)})
    newer = _user(Session).tokens_valid_after
    client.post(URL, data={"logout_token": token(iat=now - 200)})
    assert _user(Session).tokens_valid_after == newer


def test_an_unknown_subject_is_not_an_error_and_not_audited(env):
    client, Session, token = env
    res = client.post(URL, data={"logout_token": token(sub="ghost")})
    assert res.status_code == 200
    with Session() as s:
        assert s.scalars(select(AuditLog)).all() == []


def _forged():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize(
    "over",
    [
        {"iss": "https://evil.example/realms/x"},
        {"aud": "someone-else"},
        {"events": None},
        {"events": {"http://schemas.openid.net/event/other": {}}},
        {"nonce": "n"},  # interdit dans un logout token
        {"sub": None, "sid": None},
        {"sub": None},  # sid seul : aucune session par sid côté cœur, rien à révoquer
        {"jti": None},
        {"iat": None},
        {"iat": int(time.time()) - 3600, "exp": int(time.time()) + 60},  # émis il y a une heure
        {"iat": int(time.time()) + 3600, "exp": int(time.time()) + 7200},  # émis dans le futur
        {"exp": int(time.time()) - 10},
    ],
    ids=lambda o: ",".join(f"{k}={'-' if v is None else 'x'}" for k, v in o.items()),
)
def test_an_invalid_logout_token_is_refused_and_revokes_nothing(env, over):
    client, Session, token = env
    res = client.post(URL, data={"logout_token": token(**over)})
    assert res.status_code == 400, res.text
    assert res.headers["cache-control"] == "no-store"
    assert _user(Session).tokens_valid_after is None


def test_a_token_signed_by_another_key_is_refused(env):
    client, Session, token = env
    forged = jwt.encode(
        {
            "iss": ISSUER,
            "aud": "geostudio-shell",
            "iat": int(time.time()),
            "jti": "j",
            "sub": "sub-1",
            "events": {EVENT: {}},
        },
        _forged(),
        algorithm="RS256",
    )
    # Le faux JWKS ne vérifie que sa propre clé : la signature ne correspond pas.
    assert client.post(URL, data={"logout_token": forged}).status_code == 400
    assert _user(Session).tokens_valid_after is None


def test_an_access_token_is_not_a_logout_token(env):
    client, Session, token = env
    access = token(aud="geostudio-core", events=None, jti=None)
    assert client.post(URL, data={"logout_token": access}).status_code == 400
    assert _user(Session).tokens_valid_after is None


@pytest.mark.parametrize("data", [{}, {"logout_token": ""}, {"logout_token": "not-a-jwt"}])
def test_a_missing_or_malformed_token_is_a_400(env, data):
    client, _, _ = env
    assert client.post(URL, data=data).status_code == 400


def test_the_endpoint_does_not_exist_in_mock_mode(env, monkeypatch):
    client, _, token = env
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    assert client.post(URL, data={"logout_token": token()}).status_code == 404


def test_the_audience_list_is_configurable(env, monkeypatch):
    client, Session, token = env
    monkeypatch.setenv("CORE_OIDC_BACKCHANNEL_AUDIENCES", "other-app, geostudio-shell")
    assert client.post(URL, data={"logout_token": token(aud="other-app")}).status_code == 200
