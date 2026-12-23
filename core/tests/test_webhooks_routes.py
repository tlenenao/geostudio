# SPDX-License-Identifier: Apache-2.0
"""Routes /v1/webhooks et /v1/file-triggers (ARC4-F6) : garde de privilège, egress à la
création, jamais de secret dans la réponse, rejeu."""

import socket
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.roles.repository import ensure_built_in_roles
from app.secrets import crypto as secrets_crypto
from app.secrets import repository as secrets_repo
from app.secrets.schemas import SECRET_PAYLOAD_ADAPTER, BearerTokenPayload, S3CredentialsPayload
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role

KEY_B64 = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="


def _client(core_db, monkeypatch, *, admin: bool):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", KEY_B64)
    real_getaddrinfo = socket.getaddrinfo

    def fake_getaddrinfo(host, *a, **k):
        if host in ("localhost", "127.0.0.1"):  # la base PostGIS de test reste joignable
            return real_getaddrinfo(host, *a, **k)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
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
            bootstrap_admin=True,
        )
        ct, nonce = secrets_crypto.encrypt(
            SECRET_PAYLOAD_ADAPTER.dump_python(BearerTokenPayload(token="topsecret"))
        )
        secrets_repo.create_secret(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            name="sig",
            kind="bearer_token",
            ciphertext=ct,
            nonce=nonce,
        )
        if not admin:  # le 1er utilisateur d'un tenant est admin : l'appelant est un 2e compte
            user = get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub="b",
                username="bob",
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
                role_slug="reader",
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
    client.session_factory = Session  # type: ignore[attr-defined]
    return client


_BODY = {"url": "https://hook.example.test/in", "eventTypes": ["item.created"], "secretName": "sig"}


def test_requires_automation_privilege(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=False)
    assert client.get("/v1/webhooks").status_code == 403
    assert client.post("/v1/webhooks", json=_BODY).status_code == 403
    assert client.get("/v1/file-triggers").status_code == 403


def test_private_url_is_rejected_at_creation(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    for url in ("http://127.0.0.1/hook", "http://192.168.1.10/hook", "http://10.0.0.5/hook"):
        r = client.post("/v1/webhooks", json={**_BODY, "url": url})
        assert r.status_code == 422, url


def test_webhooks_are_capped_per_tenant(core_db, monkeypatch):
    from app.webhooks import routes as webhook_routes

    monkeypatch.setattr(webhook_routes, "MAX_WEBHOOKS_PER_TENANT", 2, raising=False)
    client = _client(core_db, monkeypatch, admin=True)
    assert [client.post("/v1/webhooks", json=_BODY).status_code for _ in range(3)] == [
        201,
        201,
        409,
    ]


def test_unknown_secret_is_rejected(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    assert client.post("/v1/webhooks", json={**_BODY, "secretName": "nope"}).status_code == 422


def test_crud_and_replay_never_expose_the_secret(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    r = client.post("/v1/webhooks", json=_BODY)
    assert r.status_code == 201
    hook = r.json()
    assert "topsecret" not in r.text and hook["enabled"] is True
    assert [h["id"] for h in client.get("/v1/webhooks").json()] == [hook["id"]]

    with client.session_factory() as s:
        s.add(
            OutboxEvent(
                id="e1",
                tenant_id=s.get(OutboundWebhook, hook["id"]).tenant_id,
                webhook_id=hook["id"],
                event_type="item.created",
                payload={},
                status="failed",
                attempts=5,
            )
        )
        s.commit()
    assert client.get(f"/v1/webhooks/{hook['id']}/deliveries").json()[0]["status"] == "failed"
    assert client.post(f"/v1/webhooks/{hook['id']}/deliveries/e1/replay").status_code == 202
    assert client.get(f"/v1/webhooks/{hook['id']}/deliveries").json()[0]["status"] == "pending"

    r = client.patch(f"/v1/webhooks/{hook['id']}", json={"enabled": False})
    assert r.json()["enabled"] is False
    # destination désactivée : le rejeu est refusé explicitement
    assert client.post(f"/v1/webhooks/{hook['id']}/deliveries/e1/replay").status_code == 409
    assert client.delete(f"/v1/webhooks/{hook['id']}").status_code == 204
    assert client.get("/v1/webhooks").json() == []


def _add_secret(client, name, payload):
    with client.session_factory() as s:
        owner = s.scalars(select(User).where(User.username == "alice")).one()
        ct, nonce = secrets_crypto.encrypt(SECRET_PAYLOAD_ADAPTER.dump_python(payload))
        secrets_repo.create_secret(
            s,
            tenant_id=owner.tenant_id,
            created_by=owner.id,
            name=name,
            kind=payload.kind,
            ciphertext=ct,
            nonce=nonce,
        )
        s.commit()


def test_rotate_secret_keeps_the_previous_one_for_a_grace_window(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    hook = client.post("/v1/webhooks", json=_BODY).json()
    assert hook["previousSecretName"] is None and hook["previousSecretExpiresAt"] is None
    _add_secret(client, "sig2", BearerTokenPayload(token="newsecret"))
    url = f"/v1/webhooks/{hook['id']}/rotate-secret"

    assert client.post(url, json={"secretName": "nope"}).status_code == 422
    assert client.post(url, json={"secretName": "sig", "graceHours": 0}).status_code == 422
    assert client.post(url, json={"secretName": "sig2", "graceHours": 169}).status_code == 422

    before = datetime.now(UTC)
    r = client.post(url, json={"secretName": "sig2", "graceHours": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "newsecret" not in r.text and "topsecret" not in r.text
    assert (body["secretName"], body["previousSecretName"]) == ("sig2", "sig")
    expires = datetime.fromisoformat(body["previousSecretExpiresAt"])
    assert timedelta(hours=2) <= expires - before < timedelta(hours=2, minutes=1)
    with client.session_factory() as s:
        audit = s.scalars(select(AuditLog).where(AuditLog.action == "webhook.rotate_secret")).one()
        assert audit.object_id == hook["id"]
        assert audit.payload == {"secretName": "sig2", "previousSecretName": "sig", "graceHours": 2}

    # graceHours=0 : coupure immédiate (fuite suspectée), aucune signature précédente
    r = client.post(url, json={"secretName": "sig", "graceHours": 0})
    assert r.status_code == 200
    assert (r.json()["secretName"], r.json()["previousSecretName"]) == ("sig", None)


def test_rotate_checks_the_secret_against_the_webhook_owner(core_db, monkeypatch):
    """La livraison lit le secret au nom de `created_by` : un admin qui fait tourner le
    webhook d'un autre vers un secret que ce dernier ne peut pas utiliser casserait la
    livraison (puis désactivation auto après 5 échecs) ; la route doit refuser."""
    client = _client(core_db, monkeypatch, admin=True)
    _add_secret(client, "sig-alice", BearerTokenPayload(token="alice"))
    with client.session_factory() as s:
        alice = s.scalars(select(User).where(User.username == "alice")).one()
        bob = get_or_create_user(
            s,
            tenant_id=alice.tenant_id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        roles = ensure_built_in_roles(s, tenant_id=alice.tenant_id)
        set_user_role(
            s,
            tenant_id=alice.tenant_id,
            user_id=bob.id,
            role_id=roles["reader"].id,
            role_slug="reader",
        )
        ct, nonce = secrets_crypto.encrypt(
            SECRET_PAYLOAD_ADAPTER.dump_python(BearerTokenPayload(token="bob"))
        )
        for name in ("sig-bob", "sig-bob2"):
            secrets_repo.create_secret(
                s,
                tenant_id=alice.tenant_id,
                created_by=bob.id,
                name=name,
                kind="bearer_token",
                ciphertext=ct,
                nonce=nonce,
            )
        hook = OutboundWebhook(
            id="hook-bob",
            tenant_id=alice.tenant_id,
            url=_BODY["url"],
            event_types=["item.created"],
            secret_name="sig-bob",
            created_by=bob.id,
        )
        s.add(hook)
        s.commit()

    url = "/v1/webhooks/hook-bob/rotate-secret"
    assert client.post(url, json={"secretName": "sig-alice"}).status_code == 422
    r = client.post(url, json={"secretName": "sig-bob2"})
    assert r.status_code == 200 and r.json()["secretName"] == "sig-bob2"


def test_rotate_requires_a_bearer_token(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    hook = client.post("/v1/webhooks", json=_BODY).json()
    _add_secret(client, "s3", S3CredentialsPayload(awsAccessKeyId="a", awsSecretAccessKey="b"))
    r = client.post(f"/v1/webhooks/{hook['id']}/rotate-secret", json={"secretName": "s3"})
    assert r.status_code == 422


def test_rotate_requires_the_automation_privilege(core_db, monkeypatch):
    reader = _client(core_db, monkeypatch, admin=False)
    assert (
        reader.post("/v1/webhooks/x/rotate-secret", json={"secretName": "sig"}).status_code == 403
    )


def test_delivery_journal_filters_by_status_and_shows_the_payload(core_db, monkeypatch):
    client = _client(core_db, monkeypatch, admin=True)
    hook = client.post("/v1/webhooks", json=_BODY).json()
    with client.session_factory() as s:
        tenant_id = s.get(OutboundWebhook, hook["id"]).tenant_id
        for i, status in enumerate(("delivered", "failed", "pending")):
            s.add(
                OutboxEvent(
                    id=f"e{i}",
                    tenant_id=tenant_id,
                    webhook_id=hook["id"],
                    event_type="item.created",
                    payload={"event": "item.created", "itemId": f"i{i}"},
                    status=status,
                )
            )
        s.commit()
    base = f"/v1/webhooks/{hook['id']}/deliveries"
    assert len(client.get(base).json()) == 3
    failed = client.get(base, params={"status": "failed"}).json()
    assert [(d["id"], d["payload"]["itemId"]) for d in failed] == [("e1", "i1")]
    assert client.get(base, params={"status": "bogus"}).status_code == 422
