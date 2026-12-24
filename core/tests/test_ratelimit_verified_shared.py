# SPDX-License-Identifier: Apache-2.0
"""REV-404 : registre des jetons vérifiés partagé entre réplicas (backend Postgres).
Un jeton validé sur un réplica est compté sur son utilisateur dès sa 1re requête sur un autre."""

import pytest
from sqlalchemy import create_engine, text

from app.ratelimit import limiter
from app.ratelimit.limiter import caller_key, remember_verified_caller

pytestmark = pytest.mark.postgis


@pytest.fixture
def shared(test_db_url, monkeypatch):
    eng = create_engine(test_db_url)
    with eng.begin() as c:
        c.execute(
            text(
                "CREATE UNLOGGED TABLE IF NOT EXISTS rate_limit_verified_tokens ("
                "token_hash varchar(64) PRIMARY KEY, subject varchar NOT NULL, "
                "tenant varchar, owner varchar, expires_at timestamptz NOT NULL)"
            )
        )
        c.execute(
            text(
                "ALTER TABLE rate_limit_verified_tokens "
                "ADD COLUMN IF NOT EXISTS tenant varchar, ADD COLUMN IF NOT EXISTS owner varchar"
            )
        )
        c.execute(text("DELETE FROM rate_limit_verified_tokens"))
    monkeypatch.setattr(limiter, "shared_engine", lambda: eng)
    yield eng
    eng.dispose()


def test_a_token_verified_on_one_replica_is_known_on_another(shared):
    remember_verified_caller("Bearer tok-a", "user-1")
    limiter._verified.clear()  # autre réplica : registre mémoire vide
    assert caller_key("Bearer tok-a", "1.2.3.4") == "user:user-1"


def test_tenant_and_api_key_owner_survive_the_shared_registry(shared):
    """Z06 × REV-404 : sur un autre réplica, le plafond agrégé du tenant et le budget du
    créateur d'une clé d'API s'appliquent dès la 1re requête (sinon N réplicas = N budgets)."""
    remember_verified_caller("Bearer gsk_k1", "apikey:k1", "t-1", owner="u-owner")
    limiter._verified.clear()
    assert limiter._verified_entry("Bearer gsk_k1") == ("apikey:k1", "t-1", "u-owner")


def test_an_unknown_token_stays_counted_on_the_ip(shared):
    assert caller_key("Bearer never-validated", "1.2.3.4") == "anon:1.2.3.4"


def test_an_expired_shared_entry_is_ignored(shared):
    remember_verified_caller("Bearer tok-old", "user-1")
    with shared.begin() as c:
        c.execute(text("UPDATE rate_limit_verified_tokens SET expires_at = now() - interval '1 s'"))
    limiter._verified.clear()
    assert caller_key("Bearer tok-old", "1.2.3.4") == "anon:1.2.3.4"


def test_tokens_are_stored_hashed(shared):
    remember_verified_caller("Bearer secret-token", "user-1")
    with shared.connect() as c:
        rows = c.execute(text("SELECT token_hash FROM rate_limit_verified_tokens")).scalars().all()
    assert rows and all("secret-token" not in r and len(r) == 64 for r in rows)


def test_unreachable_database_never_breaks_auth_nor_the_limiter(monkeypatch):
    dead = create_engine("postgresql+psycopg://u:p@127.0.0.1:1/x")
    monkeypatch.setattr(limiter, "shared_engine", lambda: dead)
    remember_verified_caller("Bearer tok", "user-1")  # ne lève pas
    assert caller_key("Bearer tok", "1.2.3.4") == "user:user-1"  # registre local intact
    limiter._verified.clear()
    assert caller_key("Bearer tok", "1.2.3.4") == "anon:1.2.3.4"
