# SPDX-License-Identifier: Apache-2.0
"""REV-413 : premières connexions concurrentes d'un utilisateur OIDC neuf, sur une vraie base,
chaque requête dans sa propre transaction (comme get_session), sans aucun bouchon.
Rouges si l'on retire le savepoint de get_or_create_user (PendingRollbackError) ou la garde
`if new_user in session` (InvalidRequestError, la course que contournait --retries=1)."""

import threading
import uuid
from collections.abc import Callable

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.auth import dependency
from app.db import init_db, make_engine, make_session_factory
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.sharing.claim_sync import apply_from_token_claims
from app.tenants.repository import get_or_create_default_tenant
from app.users import repository as repo
from app.users.models import User

N = 8
ISS = "https://keycloak.example/realms/geostudio"


def _burst(fn: Callable[[int], object]) -> list[object]:
    """Lance N appels de `fn` alignés sur une barrière ; renvoie résultats ou exceptions."""
    barrier = threading.Barrier(N)
    results: list[object] = []

    def run(i: int) -> None:
        barrier.wait()
        try:
            results.append(fn(i))
        except Exception as exc:  # noqa: BLE001
            results.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(N)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def _login_in_own_transaction(factory, sub: str) -> str:
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        user = repo.get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub=sub,
            username="alice",
            email=None,
            first_name="A",
            last_name="B",
        )
        apply_from_token_claims(s, tenant_id=tenant.id, user_id=user.id, claims={})
        s.commit()
        return user.id


def test_concurrent_first_logins_on_empty_database(core_db):
    """Base vierge : tenant, rôles prédéfinis et utilisateur créés par la même rafale."""
    engine = make_engine(core_db)
    init_db(engine)
    factory = make_session_factory(engine)
    sub = f"burst-{uuid.uuid4().hex}"
    results = _burst(lambda _i: _login_in_own_transaction(factory, sub))
    assert all(isinstance(r, str) for r in results), results
    assert len(set(results)) == 1
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(User).where(User.oidc_sub == sub)) == 1
    engine.dispose()


def test_concurrent_first_logins_with_existing_tenant_and_roles(core_db):
    """Cas des personas : tenant et rôles déjà là, seul l'utilisateur est neuf."""
    engine = make_engine(core_db)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        ensure_built_in_roles(s, tenant_id=get_or_create_default_tenant(s).id)
        s.commit()
    for _ in range(5):
        sub = f"burst-{uuid.uuid4().hex}"
        results = _burst(lambda _i, sub=sub: _login_in_own_transaction(factory, sub))
        assert all(isinstance(r, str) for r in results), results


# FastAPI résout certaines dépendances à la requête : son avertissement pydantic, promu en
# erreur par la configuration pytest, n'a rien à voir avec la course étudiée ici.
@pytest.mark.filterwarnings("ignore::pydantic.warnings.UnsupportedFieldAttributeWarning")
def test_concurrent_first_login_requests_over_http(core_db, monkeypatch):
    """Même rafale par la vraie pile HTTP (middlewares, get_session, get_current_user)."""
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", ISS)
    monkeypatch.setenv("CORE_OIDC_AUDIENCE", "geostudio-core")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class _SigningKey:
        def __init__(self) -> None:
            self.key = key.public_key()

    class _Jwks:
        def get_signing_key_from_jwt(self, _t):
            return _SigningKey()

    monkeypatch.setattr(dependency, "_jwks_client", lambda: _Jwks())
    engine = make_engine(core_db)
    init_db(engine)
    client = TestClient(create_app(), raise_server_exceptions=False)
    paths = ["/v1/me", "/v1/items", "/v1/notifications", "/v1/me/preferences"]
    for round_ in range(10):
        claims = {"sub": f"http-{uuid.uuid4().hex}", "aud": "geostudio-core", "iss": ISS}
        headers = {"Authorization": f"Bearer {jwt.encode(claims, key, algorithm='RS256')}"}
        statuses = _burst(
            lambda i, h=headers: client.get(paths[i % len(paths)], headers=h).status_code
        )
        assert all(isinstance(s, int) and s < 500 for s in statuses), (round_, statuses)
    engine.dispose()
