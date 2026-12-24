# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : writer.email contre Mailpit en STARTTLS ; reader.ftp/writer.ftp contre Pure-FTPd
en FTPS explicite (certificats de test : bundle.pem dans SSL_CERT_FILE). Gardes exercées : TLS
exigé par le serveur (clair refusé), egress FTPS, portée `baseUrl` du secret."""

import ftplib
import io
import ssl

import httpx
import pytest

from app.configs.schemas import PipelineNode
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops import cloudfiles, messaging
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice

MAILPIT_API = "http://localhost:8025/api/v1/messages"


def _send(rs_session, rs_tenant, rs_user, duck, *, use_tls: bool):
    store_secret(
        rs_session,
        rs_tenant,
        rs_user,
        "s",
        {
            "kind": "smtp",
            "host": "localhost",
            "port": 1025,
            "username": "gs",
            "password": "gs",
            "useTls": use_tls,
            "fromAddress": "noreply@geostudio.test",
        },
    )
    rs_session.commit()  # l'audit du writer s'écrit dans une session courte séparée
    duck.execute(
        "CREATE TEMP TABLE inp AS SELECT * FROM "
        "(VALUES (1,'a@x.test','un'),(2,'b@x.test','deux')) t(id,mail,txt)"
    )
    node = PipelineNode(
        id="w",
        kind="writer",
        op="writer.email",
        params={"secretName": "s", "toColumn": "mail", "subject": "Alerte", "bodyColumn": "txt"},
    )
    return messaging.WRITERS["writer.email"](
        rs_session,
        duck,
        node=node,
        view_by_node={"w": "inp"},
        tenant_id=rs_tenant.id,
        user=rs_user,
    )


def test_email_is_delivered_over_starttls(rs_session, rs_tenant, rs_user, duck):
    real_url("mailpit")
    httpx.delete(MAILPIT_API)
    stat = _send(rs_session, rs_tenant, rs_user, duck, use_tls=True)
    assert stat.rowCount == 2
    msgs = httpx.get(MAILPIT_API).json()["messages"]
    assert sorted(m["To"][0]["Address"] for m in msgs) == ["a@x.test", "b@x.test"]
    assert {m["Subject"] for m in msgs} == {"Alerte"}


def test_email_without_tls_is_refused_by_server(rs_session, rs_tenant, rs_user, duck):
    real_url("mailpit")
    httpx.delete(MAILPIT_API)
    with pytest.raises(PipelineRuntimeError, match="SMTP failure"):
        _send(rs_session, rs_tenant, rs_user, duck, use_tls=False)
    assert httpx.get(MAILPIT_API).json()["messages"] == []


def _ftp_secret(rs_session, rs_tenant, rs_user, base_url="https://localhost:21"):
    store_secret(
        rs_session,
        rs_tenant,
        rs_user,
        "s",
        {"kind": "basic_auth", "username": "gs", "password": "gs", "baseUrl": base_url},
    )
    rs_session.commit()  # l'audit du writer s'écrit dans une session courte séparée


def _write(rs_session, rs_tenant, rs_user, duck):
    duck.execute(
        "CREATE OR REPLACE TEMP TABLE inp AS SELECT * FROM (VALUES (1,'Nord'),(2,'Sud')) t(id,name)"
    )
    node = PipelineNode(
        id="w",
        kind="writer",
        op="writer.ftp",
        params={"secretName": "s", "host": "localhost", "path": "/towns.csv", "format": "csv"},
    )
    return cloudfiles.write_ftp(
        rs_session,
        duck,
        node=node,
        view_by_node={"w": "inp"},
        tenant_id=rs_tenant.id,
        user=rs_user,
    )


def _read(rs_session, rs_tenant, rs_user, duck):
    return cloudfiles.READERS["reader.ftp"](
        duck,
        session=rs_session,
        tenant_id=rs_tenant.id,
        node_id="r",
        params={"secretName": "s", "host": "localhost", "path": "/towns.csv", "format": "csv"},
        view_name="out",
        user=rs_user,
        base_uri="",
    )


def _ftps():
    """Accès FTPS direct (hors op) : prépare ou vérifie un fichier indépendamment de l'op testée."""
    ftp = ftplib.FTP_TLS(context=ssl.create_default_context())  # SSL_CERT_FILE = bundle de test
    ftp.connect("localhost", 21)
    ftp.login("gs", "gs")
    ftp.prot_p()
    return ftp


def test_ftps_writer_uploads_and_replaces(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    real_url("ftps")
    _ftp_secret(rs_session, rs_tenant, rs_user)
    _write(rs_session, rs_tenant, rs_user, duck)
    _write(rs_session, rs_tenant, rs_user, duck)  # rejeu idempotent : remplace, ne tronque pas
    buf = io.BytesIO()
    with _ftps() as ftp:
        ftp.retrbinary("RETR /towns.csv", buf.write)
        ftp.delete("/towns.csv")
    lines = buf.getvalue().decode().splitlines()
    assert lines[0].replace('"', "") == "id,name" and len(lines) == 3


def test_ftps_reader_reads_a_seeded_file(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    real_url("ftps")
    with _ftps() as ftp:
        ftp.storbinary("STOR /towns.csv", io.BytesIO(b"id,name\n1,Nord\n2,Sud\n"))
    _ftp_secret(rs_session, rs_tenant, rs_user)
    try:
        _read(rs_session, rs_tenant, rs_user, duck)
    finally:
        with _ftps() as ftp:
            ftp.delete("/towns.csv")
    rows = duck.execute("SELECT CAST(id AS INT), name FROM out ORDER BY 1").fetchall()
    assert rows == [(1, "Nord"), (2, "Sud")]


def test_ftps_egress_guard_blocks_loopback(rs_session, rs_tenant, rs_user, duck):
    real_url("ftps")  # sans loopback_egress : la garde SSRF doit refuser 127.0.0.1
    _ftp_secret(rs_session, rs_tenant, rs_user)
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _read(rs_session, rs_tenant, rs_user, duck)


def test_ftps_secret_scope_mismatch_refused(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    real_url("ftps")
    _ftp_secret(rs_session, rs_tenant, rs_user, base_url="https://autre.example")
    with pytest.raises(PipelineRuntimeError, match="baseUrl"):
        _read(rs_session, rs_tenant, rs_user, duck)
