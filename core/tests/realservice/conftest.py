# SPDX-License-Identifier: Apache-2.0
"""Socle des tests contre un vrai service conteneurisé (DATA-08, graduation des op).

Chaque test lit l'URL de son service dans CORE_TEST_<NOM>_URL (posée par
`scripts/ci/real-services.sh env <famille>`). Absente : skip en local, échec si
CORE_REQUIRE_REAL_SERVICES=1 (posé par le workflow connectors-real.yml), même patron
que CORE_REQUIRE_DB / CORE_REQUIRE_S3."""

import os
from urllib.parse import urlparse

import duckdb
import pytest

from app import egress_guard
from app.db import make_engine, make_session_factory
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="


def real_url(name: str) -> str:
    var = f"CORE_TEST_{name.upper()}_URL"
    url = os.environ.get(var, "")
    if not url:
        msg = f"{var} non défini — test contre {name} réel skippé"
        if os.environ.get("CORE_REQUIRE_REAL_SERVICES") == "1":
            pytest.fail(msg + " (CORE_REQUIRE_REAL_SERVICES=1 : service réel obligatoire)")
        pytest.skip(msg)
    return url


@pytest.fixture()
def loopback_egress(monkeypatch):
    """Les conteneurs écoutent sur 127.0.0.1, que la garde SSRF bloque à juste titre. Seul le
    bouclage local est rouvert ; les plages privées, métadonnées et link-local restent bloquées
    (la garde elle-même est testée par test_pipeline_egress.py). REV-437 : ces conteneurs
    n'écoutent pas sur 80/443 ; seuls les ports HTTP(S) des services de test déclarés
    (CORE_TEST_*_URL / CORE_TEST_S3_ENDPOINT) rejoignent CORE_EGRESS_ALLOWED_PORTS."""
    real = egress_guard.is_internal
    monkeypatch.setattr(egress_guard, "is_internal", lambda ip: not ip.is_loopback and real(ip))
    ports = {
        str(url.port)
        for name, value in os.environ.items()
        if name.startswith("CORE_TEST_")
        and (url := urlparse(value)).scheme in ("http", "https")
        and url.port
    }
    if ports:
        allowed = egress_guard.allowlist("core_egress_allowed_ports") | ports
        monkeypatch.setenv("CORE_EGRESS_ALLOWED_PORTS", ",".join(sorted(allowed)))


@pytest.fixture()
def rs_session(core_db, monkeypatch):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", TEST_MASTER_KEY)
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


@pytest.fixture()
def rs_tenant(rs_session):
    return get_or_create_default_tenant(rs_session)


@pytest.fixture()
def rs_user(rs_session, rs_tenant):
    return get_or_create_user(
        rs_session,
        tenant_id=rs_tenant.id,
        oidc_sub="rs",
        username="rs",
        email=None,
        first_name="",
        last_name="",
    )


def store_secret(session, tenant, user, name: str, payload: dict) -> None:
    ct, nonce = encrypt(payload)
    secrets_repo.create_secret(
        session,
        tenant_id=tenant.id,
        created_by=user.id,
        name=name,
        kind=payload["kind"],
        ciphertext=ct,
        nonce=nonce,
    )
    session.flush()


@pytest.fixture()
def duck():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()
