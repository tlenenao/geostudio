# SPDX-License-Identifier: Apache-2.0
import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import routes as features_routes
from app.features.repository import CursorError, FeaturePage, FilterError, encode_cursor
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _no_count():
    return lambda session, table_name: None


def _no_extent():
    return lambda session, info, tenant_id: None


INFO = TableInfo(
    table_name="incidents",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="titre", type="string", required=True)],
)

FEAT = {"type": "Feature", "id": 1, "geometry": None, "properties": {"titre": "a"}}


def fake_introspector(session, table_name):
    if table_name != "incidents":
        raise TableNotFound(table_name)
    return INFO


def make_fake_repo(matched=3, lower_bound=False):
    calls = {}

    def select_features(
        session,
        info,
        *,
        limit,
        offset,
        bbox=None,
        geom_intersects=None,
        filters=None,
        after=None,
        count_mode="exact",
    ):
        calls.update(
            limit=limit,
            offset=offset,
            bbox=bbox,
            geom_intersects=geom_intersects,
            filters=filters,
            after=after,
        )
        if after == "boom":
            raise CursorError("invalid cursor")
        if after == "bug":
            raise ValueError("bug interne sans rapport avec le curseur")
        if filters and "inconnu" in filters:
            raise FilterError("inconnu", "unknown filter property 'inconnu'")
        nxt = encode_cursor(1) if matched > offset + 1 else None
        return FeaturePage(
            features=[FEAT],
            number_matched=None if after else matched,
            number_returned=1,
            next_cursor=nxt,
            number_matched_lower_bound=lower_bound,
        )

    def get_feature(session, info, *, fid):
        return FEAT if fid == "1" else None

    return SimpleNamespace(select_features=select_features, get_feature=get_feature, calls=calls)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        regular = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="r",
            username="regular",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: fake_introspector
    app.dependency_overrides[collections_routes.get_ddl_applier] = lambda: (
        lambda session, table, tenant_id=None: None
    )
    fake_repo = make_fake_repo()
    app.dependency_overrides[features_routes.get_features_repo] = lambda: fake_repo
    # SQLite ne connaît ni SET LOCAL ROLE ni set_config : neutraliser le scope.
    app.dependency_overrides[features_routes.get_rls_scope] = lambda: features_routes.null_rls_scope
    client = TestClient(app)
    return app, client, admin, regular, fake_repo


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _register(app, client, admin, public=False):
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": public})


def test_items_returns_feature_collection_with_links(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    r = client.get("/v1/collections/incidents/items?limit=1&offset=1")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/geo+json")
    body = r.json()
    assert body["type"] == "FeatureCollection"
    assert body["numberMatched"] == 3 and body["numberReturned"] == 1
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert "cursor=" in rels["next"] and "offset=" not in rels["next"]
    assert "offset=0" in rels["prev"]
    assert repo.calls["limit"] == 1 and repo.calls["offset"] == 1


def test_limit_is_capped_not_rejected(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    assert client.get("/v1/collections/incidents/items?limit=99999").status_code == 200
    assert repo.calls["limit"] == 1000


def test_filters_forwarded_and_unknown_is_400(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    client.get("/v1/collections/incidents/items?titre=a&f=json")
    assert repo.calls["filters"] == {"titre": "a"}  # f/limit/offset/bbox réservés, exclus
    r = client.get("/v1/collections/incidents/items?inconnu=x")
    assert r.status_code == 400
    assert r.json()["errors"][0]["code"] == "unknown_filter"


def test_repeated_in_param_is_folded_with_literal_commas_and_legacy_kept(env):
    """REV-313 : `?t__in=a, b&t__in=c` = 2 valeurs littérales ; `?t__in=a,b` = ancien format."""
    from app.filter_values import split_in_values

    app, client, admin, _r, repo = env
    _register(app, client, admin)
    client.get("/v1/collections/incidents/items?titre__in=Paris, France&titre__in=Lyon")
    assert split_in_values(repo.calls["filters"]["titre__in"]) == ["Paris, France", "Lyon"]
    client.get("/v1/collections/incidents/items?titre__in=a,b")
    assert split_in_values(repo.calls["filters"]["titre__in"]) == ["a", "b"]


def test_bbox_parsing(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    client.get("/v1/collections/incidents/items?bbox=0.5,44.5,1.5,45.5")
    assert repo.calls["bbox"] == (0.5, 44.5, 1.5, 45.5)
    assert client.get("/v1/collections/incidents/items?bbox=zzz").status_code == 400
    # REV-353 : hors bornes / non fini = 400 RFC 7807, jamais 500
    for bad in ("999,0,0,0", "0,0,1,95", "nan,0,1,1", "inf,0,1,1"):
        r = client.get(f"/v1/collections/incidents/items?bbox={bad}")
        assert r.status_code == 400, bad
        assert r.json()["errors"][0]["code"] == "invalid_bbox"


def test_geom_intersects_parsing(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    geom = {"type": "Point", "coordinates": [1.0, 2.0]}
    r = client.get("/v1/collections/incidents/items", params={"geom_intersects": json.dumps(geom)})
    assert r.status_code == 200
    assert repo.calls["geom_intersects"] == geom
    r2 = client.get("/v1/collections/incidents/items", params={"geom_intersects": "not-json"})
    assert r2.status_code == 400
    assert r2.json()["errors"][0]["code"] == "invalid_geom_intersects"


def test_single_feature_and_404(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin)
    assert client.get("/v1/collections/incidents/items/1").json()["id"] == 1
    assert client.get("/v1/collections/incidents/items/999").status_code == 404


def _make_recording_rls_scope():
    calls = []

    @contextmanager
    def recording_rls_scope(session, tenant_id, *, masked=False):
        calls.append(masked)
        yield

    return recording_rls_scope, calls


def test_list_features_masks_when_privilege_absent(env):
    app, client, admin, regular, _fake_repo = env
    recording, calls = _make_recording_rls_scope()
    app.dependency_overrides[features_routes.get_rls_scope] = lambda: recording
    # public=True : sinon `regular` (aucun rôle sur mesure, ni owner ni admin)
    # se voit opposer un 404 par get_readable_collection avant même d'atteindre
    # `with rls(...)` — la spy resterait vide indépendamment du câblage sous
    # test, faussant la preuve.
    _register(app, client, admin, public=True)
    _as(app, regular)  # aucun rôle sur mesure -> pas de data.view_sensitive
    client.get("/v1/collections/incidents/items")
    assert calls == [True]

    calls.clear()
    _as(app, admin)  # bootstrap_admin -> rôle "admin" -> porte data.view_sensitive
    client.get("/v1/collections/incidents/items")
    assert calls == [False]


def test_anonymous_reads_public_only(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin, public=False)
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_current_user_optional)
    assert client.get("/v1/collections/incidents/items").status_code == 404
    _register(app, client, admin, public=True)  # re-register échoue (409) mais PATCH ok :
    _as(app, admin)
    client.patch("/v1/collections/incidents", json={"isPublic": True})
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_current_user_optional)
    res = client.get("/v1/collections/incidents/items")
    assert res.status_code == 200
    # Renforcement REV-077 (même défaut, second site trouvé par cette
    # spec) : sans cette ligne, une réponse à liste vide passait aussi.
    assert res.json()["numberReturned"] == 1
    assert res.json()["features"][0]["id"] == 1


def test_cursor_and_offset_rejected(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin)
    r = client.get("/v1/collections/incidents/items?cursor=abc&offset=5")
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "invalid_cursor"


def test_invalid_cursor_is_400(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin)
    r = client.get("/v1/collections/incidents/items?cursor=boom")
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "invalid_cursor"


def test_cursor_page_omits_number_matched_and_prev(env):
    app, client, admin, _r, repo = env
    _register(app, client, admin)
    body = client.get("/v1/collections/incidents/items?limit=1&cursor=abc").json()
    assert "numberMatched" not in body and repo.calls["after"] == "abc"
    assert {link["rel"] for link in body["links"]} == {"self", "next"}


def test_non_cursor_value_error_is_not_masked_as_invalid_cursor(env):
    app, client, admin, _r, _repo = env
    _register(app, client, admin)
    with pytest.raises(ValueError, match="bug interne"):
        client.get("/v1/collections/incidents/items?cursor=bug")


def test_lower_bound_flag_is_exposed_on_the_route(env):
    app, client, admin, _r, _repo = env
    app.dependency_overrides[features_routes.get_features_repo] = lambda: make_fake_repo(
        matched=100_000, lower_bound=True
    )
    _register(app, client, admin)
    body = client.get("/v1/collections/incidents/items?limit=1").json()
    assert body["numberMatched"] == 100_000 and body["numberMatchedLowerBound"] is True
