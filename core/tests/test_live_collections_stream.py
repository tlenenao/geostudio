# SPDX-License-Identifier: Apache-2.0
"""Z07 / ADR 0026 : flux SSE des versions de collections (mise à jour live d'un widget)."""

import json

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.collections.repository import create_collection
from app.features import live
from app.features.tile_cache import data_version
from app.main import create_app
from tests.test_notifications_routes import _make_client


def _fast(monkeypatch, lifetime=0.3):
    monkeypatch.setattr(live, "POLL_INTERVAL_S", 0.05)
    monkeypatch.setattr(live, "STREAM_LIFETIME_S", lifetime)
    live._leases.clear()


def _collection(s, tenant, owner, name, *, public=False):
    create_collection(
        s,
        tenant_id=tenant.id,
        owner_id=owner.id,
        table_name=name,
        title=name,
        description="",
        is_public=public,
        pk_column="id",
        geometry_column=None,
        geometry_type=None,
        srid=None,
    )


def _events(text: str) -> list[dict]:
    out = []
    for block in text.split("\n\n"):
        lines = block.split("\n")
        if "event: changes" in lines:
            data = next(ln for ln in lines if ln.startswith("data: "))
            out.append(json.loads(data[len("data: ") :]))
    return out


def test_stream_pushes_initial_versions_then_each_change(core_db, monkeypatch):
    _fast(monkeypatch)
    client, Session, tenant, user, _ = _make_client(core_db)
    with Session() as s:
        _collection(s, tenant, user, "live_a")
        _collection(s, tenant, user, "live_b")
        s.commit()
    # Version « a » : 1 puis 2 dès le 3e tick (une écriture), « b » jamais écrite (None).
    calls = {"live_a": 0}

    def fake_version(_session, table_name):
        if table_name == "live_b":
            return None
        calls["live_a"] += 1
        return 1 if calls["live_a"] < 3 else 2

    monkeypatch.setattr(live, "data_version", fake_version)
    res = client.get("/v1/live/collections", params={"ids": ["live_a", "live_b"]})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = _events(res.text)
    # Synchronisation initiale puis un seul événement au changement ; chaînes (> 2^53 en JS).
    assert events == [
        {"versions": {"live_a": "1", "live_b": None}},
        {"versions": {"live_a": "2", "live_b": None}},
    ]
    assert ": ping" in res.text  # inchangé -> battement de coeur


def test_stream_reads_the_real_tile_version(core_db, monkeypatch):
    _fast(monkeypatch)
    client, Session, tenant, user, _ = _make_client(core_db)
    with Session() as s:
        _collection(s, tenant, user, "live_real")
        s.commit()
    res = client.get("/v1/live/collections", params={"ids": "live_real"})
    assert _events(res.text)[0] == {"versions": {"live_real": None}}  # aucune écriture journalisée
    with Session() as s:
        s.execute(
            text(
                "INSERT INTO collection_tile_versions (table_name, tenant_id, n, created_at) "
                "VALUES ('live_real', :t, 3, now())"
            ),
            {"t": tenant.id},
        )
        expected = str(data_version(s, "live_real"))
        s.commit()
    res = client.get("/v1/live/collections", params={"ids": "live_real"})
    assert _events(res.text)[0] == {"versions": {"live_real": expected}}
    assert int(expected) > 2**53  # époque << 40 : d'où la chaîne


def test_stream_refuses_an_unreadable_collection(core_db, monkeypatch):
    _fast(monkeypatch, lifetime=60.0)
    client, Session, tenant, user, other = _make_client(core_db)
    with Session() as s:
        _collection(s, tenant, user, "live_mine")
        _collection(s, tenant, other, "live_private")
        s.commit()
    for _ in range(live.MAX_STREAMS_PER_USER - 1):
        assert live.try_acquire(tenant.id, user.id)
    res = client.get("/v1/live/collections", params={"ids": ["live_mine", "live_private"]})
    assert res.status_code == 404  # illisible = absente ; aucun flux ouvert
    assert live.try_acquire(tenant.id, user.id)  # le refus n'a pas consommé le dernier bail


def test_stream_requires_auth():
    res = TestClient(create_app()).get("/v1/live/collections", params={"ids": "x"})
    assert res.status_code in (401, 403)


def test_stream_bounds_the_number_of_collections(core_db, monkeypatch):
    _fast(monkeypatch)
    client, *_ = _make_client(core_db)
    ids = [f"c{i}" for i in range(live.MAX_COLLECTIONS + 1)]
    assert client.get("/v1/live/collections", params={"ids": ids}).status_code == 422
    assert client.get("/v1/live/collections").status_code == 422


def test_stream_limits_per_user(core_db, monkeypatch):
    _fast(monkeypatch, lifetime=60.0)
    client, Session, tenant, user, other = _make_client(core_db)
    with Session() as s:
        _collection(s, tenant, user, "live_c")
        s.commit()
    for _ in range(live.MAX_STREAMS_PER_USER):
        assert live.try_acquire(tenant.id, user.id)
    res = client.get("/v1/live/collections", params={"ids": "live_c"})
    assert res.status_code == 429
    assert res.json()["code"] == "too_many_live_streams"
    assert res.headers["retry-after"] == "10"
    assert live.try_acquire(tenant.id, other.id)  # un autre utilisateur n'est pas bloqué
