# SPDX-License-Identifier: Apache-2.0
"""REV-430 (ASVS V16.2.1) : toute ligne d'audit écrite pendant une requête porte son `request_id`
et l'IP du client ; hors requête (jobs), les deux restent NULL. Hors du hachage, comme le payload
(l'IP est une donnée personnelle, effacée avec le compte)."""

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit import chain
from app.audit.models import AuditLog
from app.audit.retention import row_to_dict
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.compliance.service import anonymize_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user


@pytest.fixture()
def env(core_db):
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

    def current(session=Depends(db.get_session, scope="function")):
        return session.scalar(select(User))

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = current
    yield TestClient(app), Session
    engine.dispose()


def test_a_request_audit_row_carries_request_id_and_ip(env):
    client, Session = env
    res = client.post("/v1/me/sign-out", headers={"X-Request-ID": "req-abc.123"})
    assert res.status_code == 204, res.text
    with Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "user.sign_out")).one()
        assert row.request_id == "req-abc.123"
        assert row.ip == "testclient"  # scope["client"] du TestClient


def test_an_audit_row_outside_any_request_has_no_context(env):
    _, Session = env
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        write_audit(
            s,
            tenant_id=tenant.id,
            actor_id=None,
            actor_kind="system",
            action="job.tick",
            object_type="job",
            object_id="1",
        )
        row = s.scalars(select(AuditLog)).one()
        assert (row.request_id, row.ip) == (None, None)


def test_the_context_does_not_enter_the_hash_chain_but_is_archived(env):
    """Un scellement d'avant la colonne reste valide : le hachage ne couvre ni IP ni request_id."""
    client, Session = env
    client.post("/v1/me/sign-out", headers={"X-Request-ID": "r1"})
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        chain.seal_all(s, tenant.id)
        row = s.scalars(select(AuditLog)).one()
        assert chain.verify(s, tenant.id)["ok"]
        archived = row_to_dict(row)
        assert (archived["requestId"], archived["ip"]) == ("r1", "testclient")
        restored = chain.rows_from_archive([archived])[0]
        assert (restored.request_id, restored.ip) == ("r1", "testclient")
        # Une archive d'avant REV-430 (sans les clés) se relit toujours.
        legacy = {k: v for k, v in archived.items() if k not in ("requestId", "ip")}
        assert chain.rows_from_archive([legacy])[0].ip is None


def test_erasing_the_account_erases_the_ip_but_keeps_the_trace(env):
    client, Session = env
    client.post("/v1/me/sign-out", headers={"X-Request-ID": "r2"})
    with Session() as s:
        user = s.scalar(select(User))
        anonymize_user(s, tenant_id=user.tenant_id, user_id=user.id, actor_id=None)
        s.flush()
        row = s.scalars(select(AuditLog).where(AuditLog.action == "user.sign_out")).one()
        assert row.ip is None
        assert row.request_id == "r2"


def test_erasing_oneself_leaves_no_ip_behind_even_on_the_erasure_row(env):
    client, Session = env
    client.post("/v1/me/sign-out")
    res = client.post(
        "/v1/compliance/users/me/erase",
        json={"confirmUsername": "alice"},
        headers={"X-Request-ID": "r3"},
    )
    assert res.status_code == 204, res.text
    with Session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.action == "user.erase")).one()
        assert (row.request_id, row.ip) == ("r3", None)
        assert [r.ip for r in s.scalars(select(AuditLog)) if r.ip is not None] == []


def test_an_administrator_erasing_someone_else_keeps_their_own_ip(env, monkeypatch):
    client, Session = env
    monkeypatch.setattr("app.audit.writer.current_client_ip", lambda: "203.0.113.9")
    with Session() as s:
        user = s.scalar(select(User))
        admin = get_or_create_user(
            s,
            tenant_id=user.tenant_id,
            oidc_sub="sub-admin",
            username="root",
            email=None,
            first_name="",
            last_name="",
        )
        anonymize_user(s, tenant_id=user.tenant_id, user_id=user.id, actor_id=admin.id)
        row = s.scalars(select(AuditLog).where(AuditLog.action == "user.erase")).one()
        assert (row.actor_id, row.ip) == (admin.id, "203.0.113.9")


def test_the_ip_is_the_one_rewritten_by_the_inner_proxy_middleware():
    """ProxyHeadersMiddleware est plus interne que RequestIdMiddleware : l'IP doit se lire à la
    demande, pas à l'entrée (sinon l'audit porterait l'IP du proxy)."""
    import asyncio

    from app import observability

    seen = []

    async def inner(scope, receive, send):
        scope["client"] = ("203.0.113.7", 1)  # ce que fait ProxyHeadersMiddleware
        seen.append(observability.current_client_ip())

    scope = {"type": "http", "headers": [], "client": ("10.0.0.1", 9)}
    asyncio.run(observability.RequestIdMiddleware(inner)(scope, None, None))
    assert seen == ["203.0.113.7"]
