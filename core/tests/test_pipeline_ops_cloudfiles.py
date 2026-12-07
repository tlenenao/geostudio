# SPDX-License-Identifier: Apache-2.0
"""Voie D FME : fichiers (reader.ftp / writer.ftp). reader.cloudfile et reader.arcgisonline ont
été retirés en v0.6 (DATA-08) ; l'analyse des formats (`_parse`) reste testée via reader.ftp."""

import ftplib
import io
import json

import duckdb
import pytest
from pydantic import ValidationError

from app.configs.schemas import PipelineNode
from app.db import init_db, make_engine, make_session_factory
from app.pipelines import egress as pipelines_egress
from app.pipelines.errors import PipelineCancelledError, PipelineRuntimeError
from app.pipelines.ops import cloudfiles as cf
from app.pipelines.ops.contracts import OPERATIONS, ops_catalog
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
_REAL_EGRESS_GUARD = pipelines_egress.assert_egress_allowed

LANE_OPS = {
    "reader.ftp",
    "writer.ftp",
}
CSV = b"id,nom\n1,a\n2,b\n"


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
        session, tenant_id=tenant.id, oidc_sub="u1", username="u1",
        email=None, first_name="", last_name="",
    )  # fmt: skip
    session.commit()
    return u


@pytest.fixture()
def conn():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()


@pytest.fixture(autouse=True)
def _local(monkeypatch):
    """Garde d'egress neutralisée (test dédié pour la vraie garde)."""
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", lambda url: None)


def _secret(session, tenant, user, name, payload):
    ct, nonce = encrypt(payload)
    secrets_repo.create_secret(
        session, tenant_id=tenant.id, created_by=user.id, name=name,
        kind=payload["kind"], ciphertext=ct, nonce=nonce,
    )  # fmt: skip


def _read(fn, conn, session, tenant, user, **params):
    return fn(
        conn, session=session, tenant_id=tenant.id, node_id="n", view_name="node_n",
        user=user, base_uri="", params=params,
    )  # fmt: skip


def test_lane_contracts_and_catalog():
    assert {c.op for c in cf.CONTRACTS} == LANE_OPS
    assert set(cf.READERS) == {o for o in LANE_OPS if o.startswith("reader.")}
    assert set(cf.WRITERS) == {"writer.ftp"}
    assert LANE_OPS <= set(ops_catalog())
    assert all(OPERATIONS[o].engine_license for o in LANE_OPS)


# ------------------------------------------------------------------ FTPS


class FakeFtp:
    instances: list = []
    store: dict = {}
    fail_login = False

    def __init__(self, context=None, timeout=None):
        self.context, self.timeout, self.calls = context, timeout, []
        FakeFtp.instances.append(self)

    def connect(self, host, port):
        self.calls.append(("connect", host, port))

    def login(self, user, pw):
        if FakeFtp.fail_login:
            raise ftplib.error_perm("530 no")
        self.calls.append(("login", user, pw))

    def prot_p(self):
        self.calls.append(("prot_p",))

    def retrbinary(self, cmd, cb):
        self.calls.append(("retr", cmd))
        data = FakeFtp.store[cmd.removeprefix("RETR ")]
        for i in range(0, len(data), 4):
            cb(data[i : i + 4])

    def storbinary(self, cmd, fp):
        self.calls.append(("stor", cmd))
        FakeFtp.store[cmd.removeprefix("STOR ")] = fp.read()

    def rename(self, a, b):
        self.calls.append(("rename", a, b))
        FakeFtp.store[b] = FakeFtp.store.pop(a)

    def delete(self, a):
        self.calls.append(("delete", a))
        FakeFtp.store.pop(a, None)

    def close(self):
        self.calls.append(("close",))


@pytest.fixture()
def ftp(monkeypatch, session, tenant, user):
    FakeFtp.instances, FakeFtp.store, FakeFtp.fail_login = [], {"/in.csv": CSV}, False
    monkeypatch.setattr(cf.ftplib, "FTP_TLS", FakeFtp)
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", lambda url: "203.0.113.9")
    _secret(session, tenant, user, "f", {"kind": "basic_auth", "username": "u", "password": "p",
            "baseUrl": "https://ftp.example.org"})  # fmt: skip
    return FakeFtp


def test_ftp_reader_uses_tls_pinned_ip_and_verified_cert(ftp, conn, session, tenant, user):
    _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org", path="/in.csv",
          secretName="f")  # fmt: skip
    inst = ftp.instances[0]
    assert inst.context.verify_mode.name == "CERT_REQUIRED" and inst.context.check_hostname
    assert ("connect", "203.0.113.9", 21) in inst.calls  # IP validée, pas le nom
    assert inst.calls.index(("prot_p",)) > inst.calls.index(("login", "u", "p"))
    assert inst.calls[-1] == ("close",)
    assert conn.execute("SELECT count(*) FROM node_n").fetchone() == (2,)


def test_ftp_secret_host_binding_and_injection(ftp, conn, session, tenant, user):
    with pytest.raises(PipelineRuntimeError, match="host/port must be"):
        _read(cf.read_ftp, conn, session, tenant, user, host="evil.example.org", path="/in.csv",
              secretName="f")  # fmt: skip
    assert ftp.instances == []  # aucune connexion, donc aucun identifiant envoyé
    for bad in ("/in.csv\r\nDELE x", "../x", "-l"):
        with pytest.raises(ValidationError):
            cf.ReaderFtpParams(host="ftp.example.org", path=bad, secretName="f")


def test_ftp_login_failure_and_caps(ftp, monkeypatch, conn, session, tenant, user):
    ftp.fail_login = True
    with pytest.raises(PipelineRuntimeError, match="FTPS connection failed"):
        _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org", path="/in.csv",
              secretName="f")  # fmt: skip
    ftp.fail_login = False
    monkeypatch.setattr(cf, "MAX_BYTES", 6)
    with pytest.raises(PipelineRuntimeError, match="larger than"):
        _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org", path="/in.csv",
              secretName="f")  # fmt: skip


def test_ftp_egress_guard(ftp, monkeypatch, conn, session, tenant, user):
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_EGRESS_GUARD)
    _secret(session, tenant, user, "loc", {"kind": "basic_auth", "username": "u", "password": "p",
            "baseUrl": "https://127.0.0.1"})  # fmt: skip
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _read(cf.read_ftp, conn, session, tenant, user, host="127.0.0.1", path="/in.csv",
              secretName="loc")  # fmt: skip
    assert ftp.instances == []


def _write(conn, session, tenant, user, sql, **kw):
    conn.execute(f"CREATE OR REPLACE TEMP TABLE inp AS {sql}")
    node = PipelineNode(id="w", kind="writer", op="writer.ftp", params={
        "host": "ftp.example.org", "path": "/out.csv", "secretName": "f", **kw})  # fmt: skip
    return cf.WRITERS["writer.ftp"](
        session, conn, node=node, view_by_node={"w": "inp"}, tenant_id=tenant.id, user=user,
        should_cancel=kw.pop("should_cancel", None),
    )  # fmt: skip


def test_ftp_writer_roundtrip_idempotent_and_audited(ftp, conn, session, tenant, user):
    from app.audit.models import AuditLog

    sql = "SELECT * FROM (VALUES (1,'a'),(2,'b')) t(id,nom)"
    stat = _write(conn, session, tenant, user, sql)
    first = ftp.store["/out.csv"]
    assert stat.rowCount == 2 and first.decode().splitlines() == ["id,nom", "1,a", "2,b"]
    _write(conn, session, tenant, user, sql)  # rejeu : même contenu, pas d'accumulation
    assert ftp.store["/out.csv"] == first
    assert session.query(AuditLog).filter_by(action="pipeline.external_write").count() == 2
    _write(conn, session, tenant, user, sql, format="jsonl")
    assert json.loads(ftp.store["/out.csv"].splitlines()[0]) == {"id": 1, "nom": "a"}


def test_ftp_writer_guards(ftp, monkeypatch, conn, session, tenant, user):
    with pytest.raises(PipelineRuntimeError, match="geometry"):
        _write(conn, session, tenant, user, "SELECT ST_Point(1,2) AS g")
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "1")
    with pytest.raises(PipelineRuntimeError, match="plafond"):
        _write(conn, session, tenant, user, "SELECT * FROM range(3) t(i)")
    monkeypatch.delenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS")
    conn.execute("CREATE OR REPLACE TEMP TABLE inp AS SELECT 1 AS i")
    node = PipelineNode(id="w", kind="writer", op="writer.ftp", params={
        "host": "ftp.example.org", "path": "/out.csv", "secretName": "f"})  # fmt: skip
    with pytest.raises(PipelineRuntimeError, match="cancelled"):
        cf.WRITERS["writer.ftp"](
            session,
            conn,
            node=node,
            view_by_node={"w": "inp"},
            tenant_id=tenant.id,
            user=user,
            should_cancel=lambda: True,
        )
    assert ftp.instances == [] and "/out.csv" not in ftp.store  # annulé avant toute connexion
    _write_empty = _write(conn, session, tenant, user, "SELECT 1 AS i WHERE false")
    assert _write_empty.rowCount == 0


def test_ftp_writer_is_atomic_via_part_file_and_cleans_up(
    ftp, monkeypatch, conn, session, tenant, user
):
    _write(conn, session, tenant, user, "SELECT 1 AS i")
    calls = ftp.instances[-1].calls
    assert ("stor", "STOR /out.csv.part") in calls and (
        "rename",
        "/out.csv.part",
        "/out.csv",
    ) in calls
    assert not any(c == ("stor", "STOR /out.csv") for c in calls)

    def boom(self, cmd, fp):
        self.calls.append(("stor", cmd))
        FakeFtp.store[cmd.removeprefix("STOR ")] = b"tron"
        raise OSError("coupure")

    old = ftp.store["/out.csv"]
    monkeypatch.setattr(FakeFtp, "storbinary", boom)
    with pytest.raises(PipelineRuntimeError, match="transfer failed"):
        _write(conn, session, tenant, user, "SELECT 2 AS i")
    assert ftp.store["/out.csv"] == old and "/out.csv.part" not in ftp.store


def test_ftp_writer_cancel_is_a_cancellation_not_a_failure(ftp, conn, session, tenant, user):
    """I1 : une annulation finit le run « cancelled » (PipelineCancelledError), jamais
    « failed » donc reprenable ; rien n'est transféré."""
    conn.execute("CREATE OR REPLACE TEMP TABLE inp AS SELECT 1 AS i")
    node = PipelineNode(id="w", kind="writer", op="writer.ftp", params={
        "host": "ftp.example.org", "path": "/cancel.csv", "secretName": "f"})  # fmt: skip
    with pytest.raises(PipelineCancelledError, match="cancelled"):
        cf.WRITERS["writer.ftp"](
            session, conn, node=node, view_by_node={"w": "inp"}, tenant_id=tenant.id,
            user=user, should_cancel=lambda: True,
        )  # fmt: skip
    assert "/cancel.csv" not in ftp.store


def test_ftp_secret_port_binding(ftp, conn, session, tenant, user):
    _secret(session, tenant, user, "f2", {"kind": "basic_auth", "username": "u", "password": "p",
            "baseUrl": "https://ftp.example.org:2121"})  # fmt: skip
    with pytest.raises(PipelineRuntimeError, match="host/port"):
        _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org", path="/in.csv",
              secretName="f2")  # fmt: skip
    _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org", port=2121,
          path="/in.csv", secretName="f2")  # fmt: skip


# ------------------------------------------------------------------ formats (via reader.ftp)


def _ftp_read(ftp, conn, session, tenant, user, body, fmt="csv"):
    ftp.store["/in.csv"] = body
    return _read(cf.read_ftp, conn, session, tenant, user, host="ftp.example.org",
                 path="/in.csv", secretName="f", format=fmt)  # fmt: skip


@pytest.mark.parametrize("fmt, body, msg", [
    ("csv", b"", "not valid csv"),
    ("geojson", b"{}", "not valid geojson"),
    ("jsonl", b"not json", "not valid jsonl"),
    ("parquet", b"nope", "not valid parquet"),
    ("csv", b"id,geometry\n1,x\n", "column collision"),
])  # fmt: skip
def test_degenerate_files(fmt, body, msg, ftp, conn, session, tenant, user):
    with pytest.raises(PipelineRuntimeError, match=msg):
        _ftp_read(ftp, conn, session, tenant, user, body, fmt)


def test_row_cap(ftp, monkeypatch, conn, session, tenant, user):
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "1")
    with pytest.raises(PipelineRuntimeError, match="plafond"):
        _ftp_read(ftp, conn, session, tenant, user, CSV)


def test_geojson_and_parquet(ftp, conn, session, tenant, user):
    import pandas as pd

    gj = {
        "features": [
            {
                "properties": {"n": 1, "o": {"k": 1}},
                "geometry": {"type": "Point", "coordinates": [2, 48]},
            },
            {"properties": {"n": 2}, "geometry": None},
        ]
    }
    _ftp_read(ftp, conn, session, tenant, user, json.dumps(gj).encode(), "geojson")
    assert conn.execute("SELECT n, ST_AsText(geometry) FROM node_n ORDER BY n").fetchall() == [
        (1, "POINT (2 48)"), (2, None)]  # fmt: skip
    conn.execute("DROP TABLE node_n")
    buf = io.BytesIO()
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(buf)
    _ftp_read(ftp, conn, session, tenant, user, buf.getvalue(), "parquet")
    assert conn.execute("SELECT sum(a) FROM node_n").fetchone() == (6,)


def test_parquet_decompression_bomb(ftp, monkeypatch, conn, session, tenant, user):
    import pandas as pd

    buf = io.BytesIO()
    pd.DataFrame({"a": ["x" * 10_000] * 2_000}).to_parquet(buf, compression="zstd")
    assert len(buf.getvalue()) < 100_000  # minuscule, ~20 Mo décompressés
    monkeypatch.setattr(cf, "MAX_BYTES", 1_000_000)  # plafond décompressé = 4 Mo
    with pytest.raises(PipelineRuntimeError, match="decompresses beyond"):
        _ftp_read(ftp, conn, session, tenant, user, buf.getvalue(), "parquet")
    # métadonnées mensongères : le contrôle par row group réel rattrape
    import pyarrow.parquet as pq

    class Liar(pq.ParquetFile):
        @property
        def metadata(self):
            real = super().metadata
            rg = type("R", (), {"total_byte_size": 1})()
            return type("M", (), {"num_rows": real.num_rows, "num_row_groups": real.num_row_groups,
                                  "row_group": lambda self, i: rg})()  # fmt: skip

    monkeypatch.setattr(pq, "ParquetFile", Liar)
    with pytest.raises(PipelineRuntimeError, match="decompresses beyond"):
        _ftp_read(ftp, conn, session, tenant, user, buf.getvalue(), "parquet")


def test_csv_serialization_neutralizes_formulas():
    # AUD-152 : writer.ftp CSV neutralise comme les autres sorties CSV (cell_safety).
    import pandas as pd

    from app.pipelines.ops.cloudfiles import _serialize

    frame = pd.DataFrame({"=cmd": ['=HYPERLINK("http://evil","x")', "ok"], "n": [-5, 1]})
    lines = _serialize(frame, "csv").decode().splitlines()
    assert lines[0] == "'=cmd,n"
    assert lines[1].startswith("\"'=HYPERLINK(")
    assert lines[1].endswith(",-5")  # un nombre typé négatif reste numérique
    assert lines[2] == "ok,1"
