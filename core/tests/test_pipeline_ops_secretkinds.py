# SPDX-License-Identifier: Apache-2.0
"""Voie R FME : kinds de secret `oauth2_client` (retiré en v0.6, DATA-08 : plus de création,
payload encore lisible) et `mongodb_uri` (reader.mongodb)."""

import datetime as dt

import bson
import duckdb
import pytest
from bson.raw_bson import RawBSONDocument
from pydantic import ValidationError

from app.db import init_db, make_engine, make_session_factory
from app.pipelines import egress as pipelines_egress
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops import mongodb as dbio2
from app.pipelines.ops.contracts import OPERATIONS, ops_catalog
from app.pipelines.registries import READERS
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.secrets.schemas import SECRET_PAYLOAD_ADAPTER, SecretCreate
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
_REAL_EGRESS_GUARD = pipelines_egress.assert_egress_allowed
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
    return get_or_create_default_tenant(session)


@pytest.fixture()
def user(session, tenant):
    return get_or_create_user(
        session, tenant_id=tenant.id, oidc_sub="u1", username="u1",
        email=None, first_name="", last_name="",
    )  # fmt: skip


@pytest.fixture()
def conn():
    c = duckdb.connect(":memory:")
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()


@pytest.fixture(autouse=True)
def _local(monkeypatch):
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", lambda url: None)


def _secret(session, tenant, user, name, payload):
    ct, nonce = encrypt(payload)
    secrets_repo.create_secret(
        session, tenant_id=tenant.id, created_by=user.id, name=name,
        kind=payload["kind"], ciphertext=ct, nonce=nonce,
    )  # fmt: skip
    session.commit()


def _read(fn, conn, session, tenant, user, **params):
    return fn(
        conn, session=session, tenant_id=tenant.id, node_id="n", view_name="node_n",
        user=user, base_uri="", params=params,
    )  # fmt: skip


# ------------------------------------------------------------------ schémas


def test_oauth2_client_schema():
    ok = SecretCreate.model_validate({"name": "dbx", "payload": {
        "kind": "oauth2_client", "grantType": "refresh_token", "tokenUrl": "https://t.example/tok",
        "clientId": "c", "clientSecret": "s", "refreshToken": "r", "baseUrl": "https://api.example",
    }})  # fmt: skip
    assert ok.payload.kind == "oauth2_client" and ok.payload.refreshToken == "r"
    base = {"kind": "oauth2_client", "tokenUrl": "https://t.example/tok", "clientId": "c",
            "clientSecret": "s"}  # fmt: skip
    assert SECRET_PAYLOAD_ADAPTER.validate_python(base).grantType == "client_credentials"
    with pytest.raises(ValidationError, match="refreshToken is required"):
        SECRET_PAYLOAD_ADAPTER.validate_python({**base, "grantType": "refresh_token"})
    for bad in ("ftp://t.example", "https://u:p@t.example/tok", "https://t.example/?a=1"):
        with pytest.raises(ValidationError):
            SECRET_PAYLOAD_ADAPTER.validate_python({**base, "tokenUrl": bad})


def test_mongodb_uri_schema():
    p = SECRET_PAYLOAD_ADAPTER.validate_python({"kind": "mongodb_uri", "uri": "mongodb+srv://h"})
    assert p.uri == "mongodb+srv://h"
    with pytest.raises(ValidationError):
        SECRET_PAYLOAD_ADAPTER.validate_python({"kind": "mongodb_uri", "uri": "http://h"})


# ------------------------------------------------------------------ reader.mongodb


class _FakeCursor(list):
    pass


class _FakeClient:
    instances: list = []
    docs: list = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.closed = False
        self.find_args = None
        _FakeClient.instances.append(self)

    def __getitem__(self, db):
        client = self

        class _Db:
            def __getitem__(self, coll):
                class _Coll:
                    def find(self, flt, **kw):
                        client.find_args = (db, coll, flt, kw)
                        return iter([RawBSONDocument(bson.encode(d)) for d in _FakeClient.docs])

                return _Coll()

        return _Db()

    def close(self):
        self.closed = True


@pytest.fixture()
def mongo(monkeypatch):
    _FakeClient.instances = []
    _FakeClient.docs = []
    monkeypatch.setattr(dbio2, "MongoClient", _FakeClient)
    return _FakeClient


def test_mongodb_lane_contract_and_registry():
    assert {c.op for c in dbio2.CONTRACTS} == {"reader.mongodb"}
    assert READERS["reader.mongodb"] is dbio2.read_mongodb
    assert "reader.mongodb" in ops_catalog()
    assert "pymongo (Apache-2.0)" in OPERATIONS["reader.mongodb"].engine_license


def test_mongodb_reads_flattens_and_types(mongo, conn, session, tenant, user):
    oid = bson.ObjectId()
    mongo.docs = [
        {"_id": oid, "name": "a", "addr": {"city": "Tulle", "zip": 19000}, "tags": ["x", "y"],
         "at": dt.datetime(2026, 1, 2, 3, 4, 5), "loc": {"type": "Point", "coordinates": [1, 2]},
         "mixed": 1},
        {"_id": bson.ObjectId(), "name": "b", "loc": {"type": "Nope"}, "mixed": "deux"},
    ]  # fmt: skip
    _secret(session, tenant, user, "m", {"kind": "mongodb_uri",
            "uri": "mongodb://u:pw@db.example:27018/shop?authSource=admin"})  # fmt: skip
    srid = _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m",
                 collection="clients", geometryField="loc", projection=["name", "addr"],
                 filter={"name": {"$in": ["a", "b"]}}, maxDocuments=5)  # fmt: skip
    assert srid == 4326
    client = mongo.instances[0]
    assert client.closed
    kw = client.kwargs
    assert kw["host"] == "db.example" and kw["port"] == 27018
    assert kw["directConnection"] is True and kw["tls"] is True
    assert kw["username"] == "u" and kw["authSource"] == "admin"
    db, coll, flt, find_kw = client.find_args
    assert (db, coll, flt) == ("shop", "clients", {"name": {"$in": ["a", "b"]}})
    assert find_kw["projection"] == {"name": 1, "addr": 1} and find_kw["limit"] == 6
    rows = conn.execute(
        'SELECT _id, name, "addr.city", "addr.zip", tags, "at", ST_AsText(geometry), mixed, _error '
        "FROM node_n ORDER BY name"
    ).fetchall()
    assert rows[0][0] == str(oid)
    assert rows[0][1:6] == ("a", "Tulle", 19000, '["x", "y"]', dt.datetime(2026, 1, 2, 3, 4, 5))
    assert rows[0][6] == "POINT (1 2)" and rows[0][7] == "1" and rows[0][8] is None
    assert rows[1][6] is None and "not valid GeoJSON" in rows[1][8]  # erreur par ligne


def test_mongodb_uri_security(mongo, monkeypatch, conn, session, tenant, user):
    cases = {
        "nontls": ("mongodb://db.example/d?tls=false", "TLS with certificate"),
        "insecure": ("mongodb://db.example/d?tlsInsecure=true", "TLS with certificate"),
        "badcert": ("mongodb://db.example/d?tlsAllowInvalidCertificates=true", "TLS with"),
        "aws": ("mongodb://u:p@db.example/d?authMechanism=MONGODB-AWS", "authMechanism"),
        "garbage": ("mongodb://u:SECRETPW@db.example/d?proxyHost=x", "invalid MongoDB URI"),
    }
    for name, (uri, msg) in cases.items():
        _secret(session, tenant, user, name, {"kind": "mongodb_uri", "uri": uri})
        with pytest.raises(PipelineRuntimeError, match=msg) as exc:
            _read(dbio2.read_mongodb, conn, session, tenant, user, secretName=name,
                  collection="c")  # fmt: skip
        assert "SECRETPW" not in str(exc.value)
    assert mongo.instances == []  # aucune connexion tentée
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_EGRESS_GUARD)
    _secret(session, tenant, user, "local", {"kind": "mongodb_uri",
            "uri": "mongodb://u:p@127.0.0.1:27017/d"})  # fmt: skip
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="local",
              collection="c")  # fmt: skip
    assert mongo.instances == []
    _secret(session, tenant, user, "pg", {"kind": "postgres_dsn", "dsn": "postgresql://h/d"})
    with pytest.raises(PipelineRuntimeError, match="expected mongodb_uri"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="pg", collection="c")


@pytest.mark.parametrize("params", [
    {"collection": "system.users"},
    {"collection": "$cmd"},
    {"collection": "c", "filter": {"$where": "sleep(1)"}},
    {"collection": "c", "filter": {"a": {"$elemMatch": {"$function": {}}}}},
    {"collection": "c", "projection": ["$x"]},
    {"collection": "c", "database": "a/b"},
])  # fmt: skip
def test_mongodb_params_rejected(params):
    with pytest.raises(ValidationError):
        dbio2.ReaderMongoDbParams(secretName="m", **params)


def test_mongodb_caps_and_degenerate(mongo, monkeypatch, conn, session, tenant, user):
    _secret(session, tenant, user, "m", {"kind": "mongodb_uri", "uri": "mongodb://db.example/d"})
    # maxDocuments = limite de l'auteur : tronque sans erreur
    mongo.docs = [{"i": i} for i in range(5)]
    _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c",
          maxDocuments=3)  # fmt: skip
    assert conn.execute("SELECT count(*) FROM node_n").fetchone() == (3,)
    conn.execute("DROP TABLE node_n")
    # plafond plateforme : erreur explicite, jamais une troncature silencieuse
    monkeypatch.setattr(dbio2, "_max_rows", lambda: 2)
    with pytest.raises(PipelineRuntimeError, match="plafond de 2 lignes"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")
    monkeypatch.setattr(dbio2, "MAX_BYTES", 10)
    with pytest.raises(PipelineRuntimeError, match="larger than 10 bytes"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c",
              maxDocuments=1)  # fmt: skip
    monkeypatch.setattr(dbio2, "MAX_BYTES", 10**8)
    # collection vide : vue créée, colonne _error seule
    mongo.docs = []
    _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")
    assert conn.execute("SELECT count(*) FROM node_n").fetchone() == (0,)
    conn.execute("DROP TABLE node_n")
    # champ « geometry » sans geometryField : collision explicite
    mongo.docs = [{"geometry": 1}]
    with pytest.raises(PipelineRuntimeError, match="column collision"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")
    # collision après aplatissement : erreur sur la ligne seulement
    mongo.docs = [{"a": {"b": 1}, "a.b": 2}, {"a": {"b": 3}}]
    _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")
    rows = conn.execute('SELECT "a.b", _error FROM node_n ORDER BY "a.b" NULLS FIRST').fetchall()
    assert rows[0][0] is None and "twice" in rows[0][1] and rows[1] == (3, None)


def test_mongodb_no_database(mongo, conn, session, tenant, user):
    _secret(session, tenant, user, "m", {"kind": "mongodb_uri", "uri": "mongodb://db.example"})
    with pytest.raises(PipelineRuntimeError, match="no database"):
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")


def test_mongodb_review_minors(mongo, monkeypatch, conn, session, tenant, user):
    deep: dict = {"a": 1}
    for _ in range(3000):
        deep = {"$and": [deep]}
    for bad in ({"geometryField": "loc.geo"}, {"filter": deep}):
        with pytest.raises(ValidationError):
            dbio2.ReaderMongoDbParams(secretName="m", collection="c", **bad)
    _secret(session, tenant, user, "m", {"kind": "mongodb_uri", "uri": "mongodb://db.example/d"})
    # champ « Geometry » (casse différente) avec geometryField : erreur sur la ligne
    mongo.docs = [{"Geometry": 1, "loc": {"type": "Point", "coordinates": [0, 0]}}]
    _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c",
          geometryField="loc")  # fmt: skip
    assert "reserved column" in conn.execute("SELECT _error FROM node_n").fetchone()[0]
    # construction du client dans le try : message assaini
    from pymongo.errors import ConfigurationError

    def boom(**kw):
        raise ConfigurationError("mongodb://u:SECRETPW@db.example détail brut")

    monkeypatch.setattr(dbio2, "MongoClient", boom)
    with pytest.raises(PipelineRuntimeError, match=r"MongoDB error \(ConfigurationError\)") as e:
        _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m", collection="c")
    assert "SECRETPW" not in str(e.value)


def test_mongodb_filter_accepts_extended_json(mongo, conn, session, tenant, user):
    # AUD-081 : {"$oid"} et {"$date"} deviennent des types BSON avant find().
    _secret(session, tenant, user, "m", {"kind": "mongodb_uri",
            "uri": "mongodb://u:pw@db.example:27018/shop"})  # fmt: skip
    flt = {
        "_id": {"$oid": "6500aaaaaaaaaaaaaaaaaaaa"},
        "d": {"$gte": {"$date": "2024-01-01T00:00:00Z"}},
    }
    _read(dbio2.read_mongodb, conn, session, tenant, user, secretName="m",
          collection="c", filter=flt)  # fmt: skip
    got = mongo.instances[0].find_args[2]
    assert got["_id"] == bson.ObjectId("6500aaaaaaaaaaaaaaaaaaaa")
    assert isinstance(got["d"]["$gte"], dt.datetime)


def test_lane_modules_have_domain_names():
    from app.pipelines.ops.contracts import LANE_MODULES

    names = {m.__name__.rsplit(".", 1)[1] for m in LANE_MODULES}
    assert not names & {"geom2", "raster2", "readers2", "dbio2", "reliquats"}
    assert {
        "geometry",
        "raster_processing",
        "gdal_readers",
        "mongodb",
        "srid_join_topojson",
    } <= names
