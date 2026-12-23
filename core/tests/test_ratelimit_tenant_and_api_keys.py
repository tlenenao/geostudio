# SPDX-License-Identifier: Apache-2.0
"""Z06 (REV-490) : budget propre à chaque clé d'API, plafond agrégé par tenant (opt-in), groupe
`config-read` des lectures de config, budgets visibles dans l'administration."""

import pytest

from app.main import _EXPORT_PATH_RE
from app.ratelimit.limiter import (
    RateLimiter,
    caller_key,
    effective_budgets,
    limit_request,
    remember_verified_caller,
    route_group,
)
from app.settings import get_settings


@pytest.fixture(autouse=True)
def _no_tenant_multiplier(monkeypatch):
    monkeypatch.delenv("CORE_RATELIMIT_TENANT_MULTIPLIER", raising=False)


@pytest.mark.parametrize("path", ["/v1/configs/by-item/i1", "/v1/public/configs/by-item/i1"])
def test_config_reads_have_their_own_group(path):
    assert route_group(path, "GET", _EXPORT_PATH_RE) == "config-read"
    assert route_group(path, "PUT", _EXPORT_PATH_RE) is None


def test_tenant_budgets_are_off_by_default():
    assert not any(g.endswith(":tenant") for g in effective_budgets())


def test_tenant_budget_is_the_caller_budget_times_the_multiplier(monkeypatch):
    monkeypatch.setenv("CORE_RATELIMIT_TENANT_MULTIPLIER", "3")
    budgets = effective_budgets()
    assert budgets["sql:tenant"] == 30
    assert budgets["share-link:tenant"] == 3 * get_settings().core_ratelimit_share_link_per_min


def test_tenant_cap_is_shared_by_all_verified_callers_of_a_tenant(monkeypatch):
    monkeypatch.setenv("CORE_RATELIMIT_TENANT_MULTIPLIER", "2")
    lim = RateLimiter()
    for i in range(3):
        remember_verified_caller(f"Bearer z06-u{i}", f"z06-u{i}", "t-z06")

    def hit(i):
        auth = f"Bearer z06-u{i}"
        return limit_request(lim, auth, caller_key(auth, "1.2.3.4", "sql"), "sql")

    assert all(hit(0) for _ in range(10))
    assert all(hit(1) for _ in range(10))
    # tenant à 20/min (2 x 10) : le 3e utilisateur est refusé alors que son propre budget est vierge
    assert not hit(2)
    # un autre tenant n'est pas touché
    remember_verified_caller("Bearer z06-other", "z06-other", "t-other")
    assert limit_request(lim, "Bearer z06-other", "user:z06-other", "sql")


def test_a_caller_over_its_own_budget_does_not_drain_the_tenant(monkeypatch):
    monkeypatch.setenv("CORE_RATELIMIT_TENANT_MULTIPLIER", "2")
    lim = RateLimiter()
    remember_verified_caller("Bearer z06-a", "z06-a", "t-drain")
    remember_verified_caller("Bearer z06-b", "z06-b", "t-drain")
    for _ in range(50):  # 10 acceptées, 40 refusées sur le budget propre
        limit_request(lim, "Bearer z06-a", "user:z06-a", "sql")
    assert all(limit_request(lim, "Bearer z06-b", "user:z06-b", "sql") for _ in range(10))


def test_two_api_keys_of_one_user_do_not_double_the_creator_budget():
    lim = RateLimiter()
    remember_verified_caller("Bearer gsk_z06-k1", "apikey:k1", "t-keys", owner="z06-owner")
    remember_verified_caller("Bearer gsk_z06-k2", "apikey:k2", "t-keys", owner="z06-owner")
    remember_verified_caller("Bearer z06-owner-jwt", "z06-owner", "t-keys")

    def hit(auth):
        return limit_request(lim, auth, caller_key(auth, "1.2.3.4", "sql"), "sql")

    assert all(hit("Bearer gsk_z06-k1") for _ in range(6))
    assert sum(hit("Bearer gsk_z06-k2") for _ in range(10)) == 4  # 10/min pour tout le compte
    assert not hit("Bearer z06-owner-jwt")  # la session interactive partage ce budget


def test_anonymous_callers_never_consume_a_tenant_budget(monkeypatch):
    monkeypatch.setenv("CORE_RATELIMIT_TENANT_MULTIPLIER", "1")
    lim = RateLimiter()
    for i in range(20):
        assert limit_request(lim, None, f"anon:10.0.0.{i}", "sql")


def test_middleware_applies_the_tenant_cap_to_api_keys(core_db, monkeypatch):
    """Bout en bout (middleware) : deux clés d'un même tenant (multiplicateur 1) partagent le
    plafond du tenant."""
    from fastapi.testclient import TestClient

    from app.apikeys import service
    from app.db import init_db, make_engine, make_session_factory
    from app.main import create_app
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_RATELIMIT_TENANT_MULTIPLIER", "1")
    engine = make_engine(core_db)
    init_db(engine)
    with make_session_factory(engine)() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="z06-mw",
            username="z06-mw",
            email=None,
            first_name="",
            last_name="",
        )
        tokens = [
            service.create_api_key(s, user=user, name=f"k{i}", expires_in_days=1)[1]
            for i in range(2)
        ]
        s.commit()
    client = TestClient(create_app(), raise_server_exceptions=False)

    def sql(token):
        return client.post(
            "/v1/analytics/sql",
            json={"sql": "select 1"},
            headers={"Authorization": f"Bearer {token}"},
        ).status_code

    # 1re requête de chaque clé : comptée sur l'IP (jeton pas encore vérifié), puis le jeton est
    # enregistré (sujet + tenant) par l'authentification.
    assert sql(tokens[0]) != 429
    assert sql(tokens[1]) != 429
    for _ in range(10):  # budget propre de la clé 0 = plafond du tenant = 10/min
        assert sql(tokens[0]) != 429
    # la clé 1 n'a rien consommé en propre : seul le plafond du tenant la refuse
    assert sql(tokens[1]) == 429
