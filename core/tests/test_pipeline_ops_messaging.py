# SPDX-License-Identifier: Apache-2.0
"""Voie E FME : messagerie (writer.email, writer.rabbitmq). Aucun réseau : SMTP et pika sont
remplacés ; les gardes (portée du secret, egress, plafonds, annulation, audit) sont, elles,
réelles. Les autres op de messagerie ont été retirées en v0.6 (DATA-08, cf.
test_pipeline_removed_ops.py)."""

import json
from types import SimpleNamespace

import duckdb
import pika
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.audit.models import AuditLog
from app.configs.schemas import PipelineNode
from app.db import init_db, make_engine, make_session_factory
from app.pipelines import egress as pipelines_egress
from app.pipelines.errors import PipelineCancelledError, PipelineRuntimeError
from app.pipelines.ops import messaging
from app.pipelines.ops.contracts import OPERATIONS, ops_catalog
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
_REAL_EGRESS_GUARD = pipelines_egress.assert_egress_allowed
_REAL_BUILD_SESSION = pipelines_egress.build_guarded_session

WRITERS = {"writer.email", "writer.rabbitmq"}
READERS: set[str] = set()
LANE_OPS = WRITERS | READERS


@pytest.fixture()
def session(core_db, monkeypatch):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", TEST_MASTER_KEY)
    engine = make_engine(core_db)
    init_db(engine)
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


@pytest.fixture()
def tenant(session):
    # Commité : l'audit passe par une session séparée (FK audit_log.tenant_id).
    t = get_or_create_default_tenant(session)
    session.commit()
    return t


@pytest.fixture()
def user(session, tenant):
    u = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="u1",
        username="u1",
        email=None,
        first_name="",
        last_name="",
    )
    session.commit()
    return u


@pytest.fixture()
def conn():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()


@pytest.fixture(autouse=True)
def _no_sleep_no_guard(monkeypatch):
    monkeypatch.setattr(messaging.time, "sleep", lambda s: None)
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", lambda url: None)


def _secret(session, tenant, user, name, payload):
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


def _write(op, conn, session, tenant, user, params, sql, *, cancel=None):
    conn.execute(f"CREATE OR REPLACE TEMP TABLE inp AS {sql}")
    node = PipelineNode(id="w", kind="writer", op=op, params={"secretName": "s", **params})
    return messaging.WRITERS[op](
        session,
        conn,
        node=node,
        view_by_node={"w": "inp"},
        tenant_id=tenant.id,
        user=user,
        should_cancel=cancel,
    )


def _audits(session, op):
    return [
        a
        for a in session.scalars(
            select(AuditLog).where(AuditLog.action == "pipeline.external_write")
        )
        if a.payload["op"] == op
    ]


ROWS3 = "SELECT * FROM (VALUES (1,'a@x.org','hello <!channel> & co'),(2,'b@x.org','two'),(3,'c@x.org','three')) t(id,mail,txt)"  # noqa: E501


def test_lane_contracts_and_catalog():
    assert {c.op for c in messaging.CONTRACTS} == LANE_OPS
    assert set(messaging.WRITERS) == WRITERS
    assert set(messaging.READERS) == READERS
    assert LANE_OPS <= set(ops_catalog())
    assert all(OPERATIONS[o].engine_license for o in LANE_OPS)


# ------------------------------------------------------------------ gardes communes (sur RabbitMQ)

RMQ = {"host": "mq.example.org", "exchange": "ex", "routingKey": "geo"}


# ------------------------------------------------------------------ Emailer


def _smtp_secret(session, tenant, user, **kw):
    _secret(
        session,
        tenant,
        user,
        "s",
        {
            "kind": "smtp",
            "host": "smtp.x.org",
            "port": 587,
            "username": "u",
            "password": "p",
            "useTls": True,
            "fromAddress": "noreply@x.org",
            **kw,
        },
    )


def test_email_sends_one_message_per_row_on_one_connection(
    monkeypatch, conn, session, tenant, user
):
    from unittest.mock import MagicMock, patch

    _smtp_secret(session, tenant, user)
    with patch("app.secrets.smtp_send.smtplib.SMTP") as smtp_cls:
        smtp = smtp_cls.return_value.__enter__.return_value = MagicMock()
        stat = _write(
            "writer.email",
            conn,
            session,
            tenant,
            user,
            {"toColumn": "mail", "subject": "Alerte", "bodyColumn": "txt"},
            ROWS3,
        )
    assert stat.rowCount == 3 and smtp_cls.call_count == 1
    smtp.starttls.assert_called_once()
    msgs = [c.args[0] for c in smtp.send_message.call_args_list]
    assert [m["To"] for m in msgs] == ["a@x.org", "b@x.org", "c@x.org"]
    assert msgs[0]["From"] == "noreply@x.org" and msgs[0]["Subject"] == "Alerte"


def test_email_rejects_bad_recipient_domain_and_header_injection(conn, session, tenant, user):
    from unittest.mock import MagicMock, patch

    _smtp_secret(session, tenant, user)
    p = {"toColumn": "mail", "subject": "S"}
    with patch("app.secrets.smtp_send.smtplib.SMTP") as smtp_cls:
        smtp = smtp_cls.return_value.__enter__.return_value = MagicMock()
        with pytest.raises(PipelineRuntimeError, match="domain not allowed"):
            _write(
                "writer.email",
                conn,
                session,
                tenant,
                user,
                {**p, "allowedRecipientDomains": ["corp.fr"]},
                ROWS3,
            )
        with pytest.raises(PipelineRuntimeError, match="invalid recipient"):
            _write(
                "writer.email",
                conn,
                session,
                tenant,
                user,
                p,
                "SELECT E'a@x.org\\nBcc: evil@x.org' AS mail",
            )
    smtp.send_message.assert_not_called()
    with pytest.raises(ValidationError):
        messaging.WriterEmailParams(secretName="s", toColumn="m", subject="a\nBcc: x@y.z")


def test_email_refuses_plaintext_smtp_to_remote_host(conn, session, tenant, user):
    _smtp_secret(session, tenant, user, useTls=False) if False else _secret(
        session,
        tenant,
        user,
        "s",
        {
            "kind": "smtp",
            "host": "smtp.x.org",
            "port": 25,
            "username": "u",
            "password": "p",
            "useTls": False,
            "fromAddress": "a@x.org",
        },
    )
    from unittest.mock import patch

    with patch("app.secrets.smtp_send.smtplib.SMTP") as smtp_cls:
        with pytest.raises(PipelineRuntimeError, match="TLS"):
            _write(
                "writer.email",
                conn,
                session,
                tenant,
                user,
                {"toColumn": "mail", "subject": "S"},
                ROWS3,
            )
        smtp_cls.assert_not_called()


# ------------------------------------------------------------------ RabbitMQ


class _FakeChannel:
    def __init__(self, conn):
        self.c = conn

    def confirm_delivery(self):
        pass

    def basic_publish(self, exchange, key, body, props, mandatory=False):
        if self.c.unroutable:
            raise pika.exceptions.UnroutableError([])
        self.c.published.append((exchange, key, json.loads(body), props.message_id, mandatory))

    def basic_get(self, queue, auto_ack=False):
        if not self.c.inbox:
            return None, None, None
        body, mid = self.c.inbox.pop(0)
        return (
            SimpleNamespace(routing_key="rk", redelivered=False),
            SimpleNamespace(message_id=mid),
            body,
        )

    def basic_recover(self, requeue=False):
        self.c.recovered = requeue


class _FakeMq:
    def __init__(self):
        self.published, self.inbox, self.unroutable = [], [], False
        self.recovered = None
        self.closed = False
        self.params = None

    def channel(self):
        return _FakeChannel(self)

    def close(self):
        self.closed = True


@pytest.fixture()
def mq(monkeypatch):
    fake = _FakeMq()

    def factory(params):
        fake.params = params
        return fake

    monkeypatch.setattr(pika, "BlockingConnection", factory)
    return fake


def _amqp_secret(session, tenant, user, base="https://mq.example.org:5671"):
    _secret(
        session,
        tenant,
        user,
        "s",
        {"kind": "basic_auth", "username": "u", "password": "p", "baseUrl": base},
    )


def test_rabbitmq_publish_confirmed_mandatory_and_stable_ids(mq, conn, session, tenant, user):
    _amqp_secret(session, tenant, user)
    p = {"host": "mq.example.org", "exchange": "ex", "routingKey": "geo", "messageIdColumn": "id"}
    stat = _write("writer.rabbitmq", conn, session, tenant, user, p, ROWS3)
    assert stat.rowCount == 3 and mq.closed
    assert [(m[0], m[1], m[3], m[4]) for m in mq.published] == [
        ("ex", "geo", "1", True),
        ("ex", "geo", "2", True),
        ("ex", "geo", "3", True),
    ]  # noqa: E501
    assert mq.params.ssl_options is not None and mq.params.port == 5671  # TLS toujours
    mq.unroutable = True
    with pytest.raises(PipelineRuntimeError, match="UnroutableError"):
        _write("writer.rabbitmq", conn, session, tenant, user, p, ROWS3)


def test_rabbitmq_secret_must_be_bound_to_the_host(mq, conn, session, tenant, user):
    _amqp_secret(session, tenant, user, base="https://other.example.org:5671")
    with pytest.raises(PipelineRuntimeError, match="baseUrl must be"):
        _write(
            "writer.rabbitmq",
            conn,
            session,
            tenant,
            user,
            {"host": "mq.example.org", "routingKey": "k"},
            ROWS3,
        )
    assert mq.published == [] and mq.params is None  # aucune connexion ouverte


def test_rabbitmq_egress_blocked(monkeypatch, mq, conn, session, tenant, user):
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_EGRESS_GUARD)
    _amqp_secret(session, tenant, user, base="https://127.0.0.1:5671")
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _write(
            "writer.rabbitmq",
            conn,
            session,
            tenant,
            user,
            {"host": "127.0.0.1", "routingKey": "k"},
            ROWS3,
        )
    assert mq.params is None


def test_cap_cancel_and_audit_before_effect(mq, conn, session, tenant, user):
    _amqp_secret(session, tenant, user)
    with pytest.raises(PipelineRuntimeError, match="plafond de 2"):
        _write("writer.rabbitmq", conn, session, tenant, user, {**RMQ, "maxMessages": 2}, ROWS3)
    assert mq.published == [] and _audits(session, "writer.rabbitmq") == []  # rien n'est parti
    n = {"c": 0}

    def cancel():
        n["c"] += 1
        return n["c"] > 1  # annule avant le 2e message

    with pytest.raises(PipelineCancelledError, match="cancelled after 1"):  # I1 : pas « failed »
        _write("writer.rabbitmq", conn, session, tenant, user, RMQ, ROWS3, cancel=cancel)
    assert len(mq.published) == 1
    audits = _audits(session, "writer.rabbitmq")
    assert len(audits) == 1 and audits[0].payload["messages"] == 3  # audit commité avant l'envoi


def test_empty_input_sends_nothing(mq, conn, session, tenant, user):
    _amqp_secret(session, tenant, user)
    stat = _write("writer.rabbitmq", conn, session, tenant, user, RMQ, ROWS3 + " WHERE false")
    assert stat.rowCount == 0 and mq.published == []


def test_column_missing_is_a_clean_error(mq, conn, session, tenant, user):
    _amqp_secret(session, tenant, user)
    with pytest.raises(PipelineRuntimeError, match="column\\(s\\) not found"):
        _write(
            "writer.rabbitmq",
            conn,
            session,
            tenant,
            user,
            {**RMQ, "payloadColumns": ["nope"]},
            ROWS3,
        )


def test_wrong_secret_kind_refused(mq, conn, session, tenant, user):
    _secret(session, tenant, user, "s", {"kind": "bearer_token", "token": "T0K"})
    with pytest.raises(PipelineRuntimeError, match="expected"):
        _write("writer.rabbitmq", conn, session, tenant, user, RMQ, ROWS3)
    assert mq.params is None


def test_run_session_is_never_committed_by_a_writer(monkeypatch, mq, conn, session, tenant, user):
    """Piège revues B/D : commiter la session du run casserait sa transaction (rollback F5)."""
    _amqp_secret(session, tenant, user)

    def boom(*a, **k):
        raise AssertionError("session du run commitée")

    monkeypatch.setattr(session, "commit", boom)
    stat = _write("writer.rabbitmq", conn, session, tenant, user, RMQ, ROWS3)
    assert stat.rowCount == 3 and len(_audits(session, "writer.rabbitmq")) == 1


def test_email_egress_guard_blocks_internal_and_metadata_hosts(
    monkeypatch, conn, session, tenant, user
):
    from unittest.mock import patch

    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_EGRESS_GUARD)
    for host in ("169.254.169.254", "10.0.0.5"):
        _secret(
            session,
            tenant,
            user,
            f"s-{host}",
            {
                "kind": "smtp",
                "host": host,
                "port": 587,
                "username": "u",
                "password": "p",
                "useTls": True,
                "fromAddress": "a@x.org",
            },
        )
        with patch("app.secrets.smtp_send.smtplib.SMTP") as smtp_cls:
            with pytest.raises(PipelineRuntimeError, match="egress blocked"):
                _write(
                    "writer.email",
                    conn,
                    session,
                    tenant,
                    user,
                    {"secretName": f"s-{host}", "toColumn": "mail", "subject": "S"},
                    ROWS3,
                )
            smtp_cls.assert_not_called()


def test_email_local_relay_exemption_is_development_only(monkeypatch, conn, session, tenant, user):
    """Revue T8 : hors CORE_ENV=development, host=localhost passe par la garde d'egress
    (SSRF aveugle vers les ports locaux sinon)."""
    from unittest.mock import patch

    from app.settings import reset_settings

    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_EGRESS_GUARD)
    _secret(
        session,
        tenant,
        user,
        "s-local",
        {
            "kind": "smtp",
            "host": "localhost",
            "port": 587,
            "username": "u",
            "password": "p",
            "useTls": True,
            "fromAddress": "a@x.org",
        },
    )
    monkeypatch.setenv("CORE_ENV", "staging")
    reset_settings()
    try:
        with patch("app.secrets.smtp_send.smtplib.SMTP"):
            with pytest.raises(PipelineRuntimeError, match="egress blocked"):
                _write(
                    "writer.email",
                    conn,
                    session,
                    tenant,
                    user,
                    {"secretName": "s-local", "toColumn": "mail", "subject": "S"},
                    ROWS3,
                )
    finally:
        monkeypatch.setenv("CORE_ENV", "development")
        reset_settings()
