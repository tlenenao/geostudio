# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : reader.mongodb contre MongoDB en TLS, writer.rabbitmq contre RabbitMQ en TLS
(confirmation de l'éditeur, message obligatoire routé). Gardes exercées : egress, TLS exigé,
portée `baseUrl` du secret, message non routé."""

import os
import ssl
from urllib.parse import urlparse

import pika
import pytest
from pymongo import MongoClient

from app.configs.schemas import PipelineNode
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops import messaging
from app.pipelines.ops import mongodb as mongo_ops
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice


def _seed_mongo(url: str) -> None:
    client = MongoClient(url, tls=True, tlsCAFile=os.environ["SSL_CERT_FILE"])
    col = client["gs"]["towns"]
    col.delete_many({})
    col.insert_many(
        [
            {"_id": 1, "name": "Nord", "geo": {"pop": 10}},
            {"_id": 2, "name": "Sud", "geo": {"pop": 20}},
        ]
    )
    client.close()


def _read_mongo(rs_session, rs_tenant, rs_user, duck):
    return mongo_ops.READERS["reader.mongodb"](
        duck,
        session=rs_session,
        tenant_id=rs_tenant.id,
        node_id="m",
        params={"secretName": "mg", "database": "gs", "collection": "towns"},
        view_name="out",
        user=rs_user,
        base_uri="",
    )


def test_mongodb_reads_and_flattens(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("mongodb")
    _seed_mongo(url)
    store_secret(rs_session, rs_tenant, rs_user, "mg", {"kind": "mongodb_uri", "uri": url})
    _read_mongo(rs_session, rs_tenant, rs_user, duck)
    rows = duck.execute('SELECT name, CAST("geo.pop" AS INT) FROM out ORDER BY 1').fetchall()
    assert rows == [("Nord", 10), ("Sud", 20)]


def test_mongodb_egress_guard_blocks_loopback(rs_session, rs_tenant, rs_user, duck):
    url = real_url("mongodb")  # sans loopback_egress : la garde SSRF doit refuser 127.0.0.1
    store_secret(rs_session, rs_tenant, rs_user, "mg", {"kind": "mongodb_uri", "uri": url})
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _read_mongo(rs_session, rs_tenant, rs_user, duck)


def test_mongodb_refuses_clear_text(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("mongodb") + "&tls=false"
    store_secret(rs_session, rs_tenant, rs_user, "mg", {"kind": "mongodb_uri", "uri": url})
    with pytest.raises(PipelineRuntimeError, match="TLS"):
        _read_mongo(rs_session, rs_tenant, rs_user, duck)


@pytest.fixture()
def rabbit(rs_session, rs_tenant, rs_user, duck):
    url = urlparse(real_url("rabbitmq"))
    params = pika.URLParameters(url.geturl())
    params.ssl_options = pika.SSLOptions(ssl.create_default_context(), "localhost")
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.exchange_declare("gs-ex", exchange_type="direct", durable=False)
    q = ch.queue_declare("", exclusive=True).method.queue
    ch.queue_bind(q, "gs-ex", routing_key="geo")
    store_secret(
        rs_session,
        rs_tenant,
        rs_user,
        "s",
        {
            "kind": "basic_auth",
            "username": url.username,
            "password": url.password,
            "baseUrl": f"https://localhost:{url.port}",
        },
    )
    rs_session.commit()  # l'audit du writer s'écrit dans une session courte séparée
    duck.execute("CREATE TEMP TABLE inp AS SELECT * FROM (VALUES (1, 'a'), (2, 'b')) t(id, txt)")
    yield ch, q, url
    conn.close()


def _publish(rs_session, rs_tenant, rs_user, duck, url, **over):
    node = PipelineNode(
        id="w",
        kind="writer",
        op="writer.rabbitmq",
        params={
            "secretName": "s",
            "host": "localhost",
            "port": url.port,
            "exchange": "gs-ex",
            "routingKey": "geo",
            "messageIdColumn": "id",
            **over,
        },
    )
    return messaging.WRITERS["writer.rabbitmq"](
        rs_session,
        duck,
        node=node,
        view_by_node={"w": "inp"},
        tenant_id=rs_tenant.id,
        user=rs_user,
    )


def test_rabbitmq_publishes_confirmed_messages_over_tls(
    rs_session, rs_tenant, rs_user, duck, loopback_egress, rabbit
):
    ch, q, url = rabbit
    stat = _publish(rs_session, rs_tenant, rs_user, duck, url)
    assert stat.rowCount == 2
    got = [ch.basic_get(q, auto_ack=True)[1].message_id for _ in range(2)]
    assert sorted(got) == ["1", "2"]


def test_rabbitmq_unroutable_message_fails_the_node(
    rs_session, rs_tenant, rs_user, duck, loopback_egress, rabbit
):
    _, _, url = rabbit
    with pytest.raises(PipelineRuntimeError, match="publish refused"):
        _publish(rs_session, rs_tenant, rs_user, duck, url, routingKey="inconnu")


def test_rabbitmq_egress_guard_blocks_loopback(rs_session, rs_tenant, rs_user, duck, rabbit):
    _, _, url = rabbit  # sans loopback_egress
    with pytest.raises(PipelineRuntimeError, match="egress blocked"):
        _publish(rs_session, rs_tenant, rs_user, duck, url)


def test_rabbitmq_secret_scope_mismatch_refused(
    rs_session, rs_tenant, rs_user, duck, loopback_egress, rabbit
):
    _, _, url = rabbit
    with pytest.raises(PipelineRuntimeError, match="baseUrl"):
        _publish(rs_session, rs_tenant, rs_user, duck, url, port=url.port + 1)
