# SPDX-License-Identifier: Apache-2.0
"""P13.06 (c01-007) : une tuile servie à un utilisateur authentifié (colonne
sensible possible) n'est jamais `Cache-Control: public`, et porte `Vary`."""

import os

os.environ.setdefault("CORE_SECRETS_MASTER_KEY", "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=")
os.environ.setdefault("CORE_ENV", "development")

from contextlib import contextmanager  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.auth.dependency import get_current_user_optional  # noqa: E402
from app.collections.introspection import ColumnInfo, TableInfo  # noqa: E402
from app.collections.routes import get_introspector  # noqa: E402
from app.features import tiles as tiles_module  # noqa: E402
from app.features.routes import get_masked_for_user, get_rls_scope  # noqa: E402
from app.main import create_app  # noqa: E402


class _RecordingSession:
    def __init__(self):
        self.calls = []

    def execute(self, statement, params=None):
        self.calls.append((str(statement), params))
        return SimpleNamespace(first=lambda: (b"\x1a\x02", 1))


def _tile_client(core_db, monkeypatch, *, session=None, rls=None):
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")  # hors sujet ici : pas de sonde

    @contextmanager
    def null_scope(session, tenant_id, *, masked=False):
        yield

    info = TableInfo(
        table_name="employees",
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=[
            ColumnInfo(name="id", type="integer", required=False),
            ColumnInfo(name="nom", type="string", required=True),
            ColumnInfo(name="salary", type="integer", required=False),
        ],
    )
    col = SimpleNamespace(
        id="employees",
        table_name="employees",
        tenant_id="default",
        is_public=True,
        sensitive_fields=["salary"],
    )
    app = create_app()
    session = session or _RecordingSession()
    monkeypatch.setattr(tiles_module, "get_collection_for_read", lambda s, u, c, *, guest=None: col)
    monkeypatch.setattr(tiles_module, "quote_ident", lambda s, name: f'"{name}"')
    app.dependency_overrides[db.get_session] = lambda: session
    app.dependency_overrides[get_current_user_optional] = lambda: SimpleNamespace(id="u")
    app.dependency_overrides[get_introspector] = lambda: lambda s, t: info
    app.dependency_overrides[get_rls_scope] = lambda: rls or null_scope
    app.dependency_overrides[get_masked_for_user] = lambda: False  # porte data.view_sensitive
    return TestClient(app), session


_TILE = "/v1/collections/employees/tiles/0/0/0.mvt"
_AUTH = {"Authorization": "Bearer x"}


def test_privileged_tile_of_public_collection_is_private_and_varies(core_db, monkeypatch):
    client, session = _tile_client(core_db, monkeypatch)
    r = client.get(_TILE, headers=_AUTH)
    assert r.status_code == 200
    assert '"salary"' in session.calls[1][0]  # colonne sensible projetée dans la tuile
    assert r.headers["cache-control"] == "private, max-age=300"
    assert r.headers["vary"] == "Authorization"


def test_tile_etag_revalidates_to_304(core_db, monkeypatch):
    # REV-283b : une tuile inchangée se revalide sans renvoyer ses octets.
    client, _session = _tile_client(core_db, monkeypatch)
    etag = client.get(_TILE, headers=_AUTH).headers["etag"]
    assert etag.startswith('"') and len(etag) == 34
    for candidate in (etag, f"W/{etag}", f'"autre", {etag}'):
        r = client.get(_TILE, headers={**_AUTH, "If-None-Match": candidate})
        assert r.status_code == 304, candidate
        assert r.content == b""
        assert r.headers["etag"] == etag
        assert r.headers["vary"] == "Authorization"  # conservé (c01-007)


def test_tile_with_stale_etag_is_served_in_full(core_db, monkeypatch):
    client, _session = _tile_client(core_db, monkeypatch)
    r = client.get(_TILE, headers={**_AUTH, "If-None-Match": '"perime"'})
    assert r.status_code == 200
    assert r.content == b"\x1a\x02"


def test_version_is_read_before_the_tile_sql_and_a_hit_runs_no_tile_sql(core_db, monkeypatch):
    import functools

    from app.features import tile_cache

    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "1048576")
    tile_cache.clear()

    class _Session(_RecordingSession):
        def execute(self, statement, params=None):
            self.calls.append((str(statement), params))
            if "collection_tile_versions" in str(statement):
                return SimpleNamespace(scalar=lambda: 7)  # somme, puis époque (même valeur)
            return SimpleNamespace(first=lambda: (b"\x1a\x02", 1), scalar=lambda: 0)

    @contextmanager
    def scope(session, tenant_id, *, masked=False, geo_limits=None):
        yield

    client, session = _tile_client(
        core_db, monkeypatch, session=_Session(), rls=functools.partial(scope, geo_limits={})
    )
    client.get("/v1/collections/employees/tiles/3/1/2.mvt")
    sqls = [s for s, _ in session.calls]
    v = next(i for i, s in enumerate(sqls) if "collection_tile_versions" in s)
    t = next(i for i, s in enumerate(sqls) if "ST_AsMVT" in s)
    assert v < t
    session.calls.clear()
    r = client.get("/v1/collections/employees/tiles/3/1/2.mvt")
    assert r.headers["x-tile-cache"] == "hit"
    assert not any("ST_AsMVT" in s for s, _ in session.calls)
    tile_cache.clear()
