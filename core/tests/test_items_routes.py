# SPDX-License-Identifier: Apache-2.0
import io

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.items import routes as items_routes
from app.items.storage import InMemoryThumbnailStore
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


@pytest.fixture()
def client(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as setup_session:
        tenant = get_or_create_default_tenant(setup_session)
        user = get_or_create_user(
            setup_session,
            tenant_id=tenant.id,
            oidc_sub="sub-1",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        # Repository functions only flush now; commit here to stand in for
        # "a prior successful request that provisioned this tenant/user".
        setup_session.commit()

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: user

    test_client = TestClient(app)
    test_client.session_factory = Session  # type: ignore[attr-defined]
    test_client.user = user  # type: ignore[attr-defined]
    test_client.tenant = tenant  # type: ignore[attr-defined]
    yield test_client
    engine.dispose()


def _seed_item(client, title="My App") -> str:
    # No linked Config/ConfigRevision needed here: these routes never look up
    # configId (see plan Architecture — app.items must not import app.configs).
    with client.session_factory() as session:
        item = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="app",
            title=title,
        )
        # create_item only flushes now; this block bypasses the request
        # boundary, so commit explicitly to persist the seed row.
        session.commit()
        return item.id


def test_get_item_returns_it(client):
    item_id = _seed_item(client)
    response = client.get(f"/v1/items/{item_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "My App"
    assert body["owner"] == "alice"


def test_get_item_missing_returns_404(client):
    assert client.get("/v1/items/nope").status_code == 404


def test_list_items_default_scope_all(client):
    _seed_item(client, title="One")
    _seed_item(client, title="Two")
    response = client.get("/v1/items")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["pageSize"] == 12


def test_list_items_page_zero_is_rejected(client):
    # Regression (SP-42, F-coeur-contenu-02): page/pageSize had no lower
    # bound — page=0 computes a negative OFFSET, which Postgres rejects with
    # a 500 (InvalidRowCountInResultOffsetClause) instead of a clean 422.
    _seed_item(client, title="One")
    response = client.get("/v1/items?page=0")
    assert response.status_code == 422


def test_list_items_negative_page_size_is_rejected(client):
    _seed_item(client, title="One")
    response = client.get("/v1/items?pageSize=-1")
    assert response.status_code == 422


def test_list_items_page_size_is_capped_for_rest_and_mcp_alike(client):
    """REV-323 B : plafond au point unique `list_items` (REST + MCP), 200 =
    plus grand pageSize réellement demandé par le shell."""
    _seed_item(client, title="One")
    body = client.get("/v1/items?pageSize=100000").json()
    assert body["pageSize"] == items_repo.MAX_PAGE_SIZE == 200


def test_list_items_sort_title_asc(client):
    _seed_item(client, title="Zorro")
    _seed_item(client, title="Alpha")
    response = client.get("/v1/items?sort=title_asc")
    assert response.status_code == 200
    titles = [i["title"] for i in response.json()["items"]]
    assert titles == ["Alpha", "Zorro"]


def test_list_items_owner_filter(client):
    with client.session_factory() as session:
        bob = get_or_create_user(
            session,
            tenant_id=client.tenant.id,
            oidc_sub="sub-bob",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        item = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=bob.id,
            resource_type="app",
            title="Bob item",
        )
        items_repo.update_item(
            session,
            tenant_id=client.tenant.id,
            item_id=item.id,
            title=None,
            abstract=None,
            keywords=None,
            is_published=True,
        )
        session.commit()
    _seed_item(client, title="Alice item")

    response = client.get("/v1/items?owner=bob")
    assert response.status_code == 200
    assert [i["title"] for i in response.json()["items"]] == ["Bob item"]


def test_list_items_repeated_keyword_query_param_is_and(client):
    # FastAPI/Starlette gère `list[str]` en query param répété nativement —
    # vérifié par ce test plutôt que supposé (piège CLAUDE.md n°3).
    with client.session_factory() as session:
        item_ab = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="app",
            title="AB",
        )
        item_a = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="app",
            title="A only",
        )
        items_repo.update_item(
            session,
            tenant_id=client.tenant.id,
            item_id=item_ab.id,
            title=None,
            abstract=None,
            keywords=["a", "b"],
            is_published=None,
        )
        items_repo.update_item(
            session,
            tenant_id=client.tenant.id,
            item_id=item_a.id,
            title=None,
            abstract=None,
            keywords=["a"],
            is_published=None,
        )
        session.commit()

    response = client.get("/v1/items?keyword=a&keyword=b")
    assert response.status_code == 200
    assert [i["title"] for i in response.json()["items"]] == ["AB"]


def test_list_items_bbox_filter(client):
    with client.session_factory() as session:
        inside = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="map",
            title="Inside",
        )
        inside.bbox_min_x, inside.bbox_min_y, inside.bbox_max_x, inside.bbox_max_y = (
            1.0,
            1.0,
            2.0,
            2.0,
        )
        outside = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="map",
            title="Outside",
        )
        outside.bbox_min_x, outside.bbox_min_y, outside.bbox_max_x, outside.bbox_max_y = (
            50.0,
            50.0,
            51.0,
            51.0,
        )
        session.commit()

    response = client.get("/v1/items?bbox=0,0,3,3")
    assert response.status_code == 200
    assert [i["title"] for i in response.json()["items"]] == ["Inside"]


def test_list_items_bbox_rejects_malformed_value(client):
    response = client.get("/v1/items?bbox=not,a,valid,bbox")
    assert response.status_code == 422


def test_list_items_bbox_rejects_non_finite_and_out_of_bounds(client):
    # REV-367 f : NaN/inf ou bornes hors EPSG:4326 -> 422, jamais un 500.
    for raw in ("nan,0,1,1", "0,0,inf,1", "0,0,500,1"):
        assert client.get(f"/v1/items?bbox={raw}").status_code == 422


def test_list_items_bbox_across_antimeridian(client):
    with client.session_factory() as session:
        for title, box in (
            ("Fiji", (178.0, -18.0, 179.0, -17.0)),
            ("Paris", (2.0, 48.0, 3.0, 49.0)),
        ):
            item = items_repo.create_item(
                session,
                tenant_id=client.tenant.id,
                owner_id=client.user.id,
                resource_type="map",
                title=title,
            )
            item.bbox_min_x, item.bbox_min_y, item.bbox_max_x, item.bbox_max_y = box
        session.commit()
    response = client.get("/v1/items?bbox=170,-20,-170,-10")
    assert [i["title"] for i in response.json()["items"]] == ["Fiji"]


def test_get_item_facets_returns_owners_and_keywords(client):
    with client.session_factory() as session:
        item = items_repo.create_item(
            session,
            tenant_id=client.tenant.id,
            owner_id=client.user.id,
            resource_type="app",
            title="A",
        )
        items_repo.update_item(
            session,
            tenant_id=client.tenant.id,
            item_id=item.id,
            title=None,
            abstract=None,
            keywords=["voirie"],
            is_published=None,
        )
        session.commit()

    response = client.get("/v1/items/facets")
    assert response.status_code == 200
    body = response.json()
    assert body["owners"] == [{"username": "alice", "count": 1}]
    assert body["keywords"] == [{"keyword": "voirie", "count": 1}]


def test_items_facets_route_not_shadowed_by_item_id_path_param(client):
    # /items/facets doit être servi par get_item_facets, pas interprété comme
    # GET /items/{item_id} avec item_id="facets" (ce qui donnerait 404) —
    # dépend de l'ordre de déclaration des routes dans routes.py.
    response = client.get("/v1/items/facets")
    assert response.status_code == 200
    assert "owners" in response.json()


def test_patch_item_updates_title(client):
    item_id = _seed_item(client)
    response = client.patch(f"/v1/items/{item_id}", json={"title": "Renamed"})
    assert response.status_code == 200
    assert response.json()["title"] == "Renamed"


def test_patch_item_missing_returns_404(client):
    assert client.patch("/v1/items/nope", json={"title": "x"}).status_code == 404


def test_updated_at_changes_after_edit_but_date_stays_the_creation_date(client):
    # SP-42 F-shell-api-07 : `date` reste `created_at` (rétrocompatibilité,
    # affiché « Créé » ailleurs) ; `updatedAt` est le nouveau champ distinct
    # que le shell doit lire pour son libellé « Modifié ».
    import time

    item_id = _seed_item(client)
    before = client.get(f"/v1/items/{item_id}").json()

    time.sleep(1.1)  # au-delà de la granularité seconde du type colonne
    patched = client.patch(f"/v1/items/{item_id}", json={"title": "Renamed"})
    assert patched.status_code == 200

    after = client.get(f"/v1/items/{item_id}").json()
    assert after["date"] == before["date"]
    assert after["updatedAt"] != before["updatedAt"]


def test_patch_item_if_match_stale_returns_412_fresh_passes(client):
    # REV-317 : `updatedAt` sert d'ETag ; version périmée -> 412, courante -> 200.
    import time

    item_id = _seed_item(client)
    first = client.get(f"/v1/items/{item_id}").json()["updatedAt"]
    time.sleep(1.1)
    ok = client.patch(
        f"/v1/items/{item_id}", json={"title": "A"}, headers={"If-Match": f'"{first}"'}
    )
    assert ok.status_code == 200
    stale = client.patch(
        f"/v1/items/{item_id}", json={"title": "B"}, headers={"If-Match": f'"{first}"'}
    )
    assert stale.status_code == 412
    assert client.get(f"/v1/items/{item_id}").json()["title"] == "A"
    fresh = ok.json()["updatedAt"]
    resp = client.patch(
        f"/v1/items/{item_id}", json={"title": "C"}, headers={"If-Match": f'"{fresh}"'}
    )
    assert resp.status_code == 200


def test_get_item_defaults_license_and_language(client):
    item_id = _seed_item(client)
    body = client.get(f"/v1/items/{item_id}").json()
    assert body["license"] == ""
    assert body["language"] == "fr"


def test_patch_item_updates_license_and_language(client):
    item_id = _seed_item(client)
    response = client.patch(f"/v1/items/{item_id}", json={"license": "cc-by-4.0", "language": "en"})
    assert response.status_code == 200
    body = response.json()
    assert body["license"] == "cc-by-4.0"
    assert body["language"] == "en"

    get_body = client.get(f"/v1/items/{item_id}").json()
    assert get_body["license"] == "cc-by-4.0"
    assert get_body["language"] == "en"


def test_patch_item_rejects_unknown_license(client):
    item_id = _seed_item(client)
    response = client.patch(f"/v1/items/{item_id}", json={"license": "bogus"})
    assert response.status_code == 422


def test_patch_item_rejects_unknown_language(client):
    item_id = _seed_item(client)
    response = client.patch(f"/v1/items/{item_id}", json={"language": "bogus"})
    assert response.status_code == 422


def test_upload_and_read_thumbnail(client):
    item_id = _seed_item(client)
    store = InMemoryThumbnailStore()
    client.app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: store

    upload = client.post(
        f"/v1/items/{item_id}/thumbnail",
        # Type déclaré faux : c'est le contenu (octets magiques PNG) qui fait foi (REV-443).
        files={"file": ("thumb.jpg", io.BytesIO(_PNG), "image/jpeg")},
    )
    assert upload.status_code == 204

    read = client.get(f"/v1/items/{item_id}/thumbnail")
    assert read.status_code == 200
    assert read.content == _PNG
    assert read.headers["content-type"] == "image/png"
    assert read.headers["x-content-type-options"] == "nosniff"
    assert read.headers["content-security-policy"] == "default-src 'none'; sandbox"


_PNG = b"\x89PNG\r\n\x1a\n" + bytes(24)


@pytest.mark.parametrize(
    "payload, declared",
    [
        (
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "image/svg+xml",
        ),
        (b"<html><script>alert(1)</script></html>", "image/png"),
        (b"%PDF-1.7", "image/png"),
    ],
    ids=["svg", "html-declared-png", "pdf-declared-png"],
)
def test_upload_thumbnail_rejects_content_that_is_not_a_raster_image(client, payload, declared):
    """REV-443 : liste fermée JPEG/PNG/GIF/WebP reconnue par les octets, jamais par l'en-tête."""
    item_id = _seed_item(client)
    store = InMemoryThumbnailStore()
    client.app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: store
    response = client.post(
        f"/v1/items/{item_id}/thumbnail", files={"file": ("t.png", io.BytesIO(payload), declared)}
    )
    assert response.status_code == 400
    assert response.json()["code"] == "file_must_be_an_image"
    assert store._objects == {}


def test_upload_thumbnail_reads_only_limit_plus_one_byte(monkeypatch):
    from types import SimpleNamespace

    from app.errors import ApiError

    class ReadSpy:
        requested_size = None

        def read(self, size=-1):
            self.requested_size = size
            return b"x" * size if size >= 0 else b"x" * (10 * 1024 * 1024)

    reader = ReadSpy()
    monkeypatch.setattr(items_routes.repo, "get_access_facts", lambda *a, **k: object())
    monkeypatch.setattr(items_routes, "can", lambda *a, **k: True)
    monkeypatch.setattr(items_routes, "require_kind_privilege", lambda *a, **k: None)

    with pytest.raises(ApiError) as exc:
        items_routes.upload_thumbnail(
            item_id="item-1",
            file=SimpleNamespace(content_type="image/png", file=reader),
            session=object(),
            user=SimpleNamespace(id="user-1", tenant_id="tenant-1"),
            store=InMemoryThumbnailStore(),
        )

    assert exc.value.status_code == 413
    assert reader.requested_size == items_routes._MAX_THUMBNAIL_BYTES + 1


def test_upload_thumbnail_rejects_payload_over_limit(client):
    item_id = _seed_item(client)
    payload = b"x" * (items_routes._MAX_THUMBNAIL_BYTES + 1)

    response = client.post(
        f"/v1/items/{item_id}/thumbnail",
        files={"file": ("thumb.png", io.BytesIO(payload), "image/png")},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "thumbnail_too_large"


def test_upload_thumbnail_rejects_non_image(client):
    item_id = _seed_item(client)
    store = InMemoryThumbnailStore()
    client.app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: store

    response = client.post(
        f"/v1/items/{item_id}/thumbnail",
        files={"file": ("doc.pdf", io.BytesIO(b"not-an-image"), "application/pdf")},
    )
    assert response.status_code == 400


def test_read_thumbnail_missing_returns_404(client):
    item_id = _seed_item(client)
    response = client.get(f"/v1/items/{item_id}/thumbnail")
    assert response.status_code == 404


def _other_user(client, username="mallory"):
    with client.session_factory() as session:
        tenant = get_or_create_default_tenant(session)
        user = get_or_create_user(
            session,
            tenant_id=tenant.id,
            oidc_sub=f"sub-{username}",
            username=username,
            email=None,
            first_name="",
            last_name="",
        )
        session.commit()
        session.refresh(user)
    return user


def test_get_item_invisible_to_non_owner_returns_404(client):
    item_id = _seed_item(client)
    mallory = _other_user(client)
    client.app.dependency_overrides[get_current_user] = lambda: mallory
    try:
        response = client.get(f"/v1/items/{item_id}")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 404


def test_patch_item_by_non_owner_returns_404(client):
    item_id = _seed_item(client)
    mallory = _other_user(client)
    client.app.dependency_overrides[get_current_user] = lambda: mallory
    try:
        response = client.patch(f"/v1/items/{item_id}", json={"title": "hijacked"})
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 404


def test_patch_item_by_group_viewer_returns_403(client):
    from app.sharing.models import Group, GroupMember, ItemShare

    item_id = _seed_item(client)
    bob = _other_user(client, "bob")
    with client.session_factory() as session:
        group = Group(
            id="g1", tenant_id=client.tenant.id, name="Reviewers", created_by=client.user.id
        )
        session.add(group)
        session.flush()
        session.add(GroupMember(group_id=group.id, user_id=bob.id, tenant_id=client.tenant.id))
        session.add(
            ItemShare(item_id=item_id, group_id=group.id, tenant_id=client.tenant.id, role="viewer")
        )
        session.commit()

    client.app.dependency_overrides[get_current_user] = lambda: bob
    try:
        get_response = client.get(f"/v1/items/{item_id}")
        patch_response = client.patch(f"/v1/items/{item_id}", json={"title": "hijacked"})
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert get_response.status_code == 200
    assert patch_response.status_code == 403


def test_upload_thumbnail_by_non_owner_returns_404(client):
    item_id = _seed_item(client)
    mallory = _other_user(client)
    store = InMemoryThumbnailStore()
    client.app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: store
    client.app.dependency_overrides[get_current_user] = lambda: mallory
    try:
        response = client.post(
            f"/v1/items/{item_id}/thumbnail",
            files={"file": ("thumb.png", io.BytesIO(b"x"), "image/png")},
        )
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 404


def test_get_sharing_defaults_to_private(client):
    item_id = _seed_item(client)
    response = client.get(f"/v1/items/{item_id}/sharing")
    assert response.status_code == 200
    assert response.json() == {"public": False, "groups": []}


def test_put_then_get_sharing_round_trips(client):
    from app.sharing.models import Group

    item_id = _seed_item(client)
    with client.session_factory() as session:
        session.add(
            Group(id="g1", tenant_id=client.tenant.id, name="Reviewers", created_by=client.user.id)
        )
        session.commit()

    put_response = client.put(
        f"/v1/items/{item_id}/sharing",
        json={"public": True, "groups": [{"groupId": "g1", "role": "viewer"}]},
    )
    assert put_response.status_code == 204

    get_response = client.get(f"/v1/items/{item_id}/sharing")
    assert get_response.status_code == 200
    assert get_response.json() == {
        "public": True,
        "groups": [{"groupId": "g1", "role": "viewer", "expiresAt": None, "name": "Reviewers"}],
    }


def test_put_sharing_with_unknown_group_returns_404(client):
    item_id = _seed_item(client)
    response = client.put(
        f"/v1/items/{item_id}/sharing",
        json={"public": False, "groups": [{"groupId": "nope", "role": "viewer"}]},
    )
    assert response.status_code == 404


def test_put_sharing_with_unknown_group_leaves_state_unchanged(client):
    from app.sharing.models import Group

    item_id = _seed_item(client)
    with client.session_factory() as session:
        session.add(
            Group(id="g-real", tenant_id=client.tenant.id, name="Real", created_by=client.user.id)
        )
        session.commit()

    # Establish a known-good baseline sharing state first.
    client.put(
        f"/v1/items/{item_id}/sharing",
        json={"public": True, "groups": [{"groupId": "g-real", "role": "viewer"}]},
    )

    # Attempt a rejected update mixing one real group with one unknown group.
    rejected = client.put(
        f"/v1/items/{item_id}/sharing",
        json={
            "public": False,
            "groups": [
                {"groupId": "g-real", "role": "editor"},
                {"groupId": "nope", "role": "viewer"},
            ],
        },
    )
    assert rejected.status_code == 404

    # The baseline state must be untouched.
    unchanged = client.get(f"/v1/items/{item_id}/sharing")
    assert unchanged.json() == {
        "public": True,
        "groups": [{"groupId": "g-real", "role": "viewer", "expiresAt": None, "name": "Real"}],
    }


def test_put_sharing_writes_audit_log(client):
    from sqlalchemy import select

    from app.audit.models import AuditLog

    item_id = _seed_item(client)
    client.put(f"/v1/items/{item_id}/sharing", json={"public": True, "groups": []})
    with client.session_factory() as session:
        actions = {r.action for r in session.scalars(select(AuditLog)).all()}
        assert "item.share" in actions


def test_get_sharing_invisible_to_non_owner_returns_404(client):
    item_id = _seed_item(client)
    mallory = _other_user(client)
    client.app.dependency_overrides[get_current_user] = lambda: mallory
    try:
        response = client.get(f"/v1/items/{item_id}/sharing")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 404


def test_put_sharing_by_group_viewer_returns_403(client):
    from app.sharing.models import Group, GroupMember, ItemShare

    item_id = _seed_item(client)
    bob = _other_user(client, "bob")
    with client.session_factory() as session:
        group = Group(
            id="g1", tenant_id=client.tenant.id, name="Reviewers", created_by=client.user.id
        )
        session.add(group)
        session.flush()
        session.add(GroupMember(group_id=group.id, user_id=bob.id, tenant_id=client.tenant.id))
        session.add(
            ItemShare(item_id=item_id, group_id=group.id, tenant_id=client.tenant.id, role="viewer")
        )
        session.commit()

    client.app.dependency_overrides[get_current_user] = lambda: bob
    try:
        response = client.put(f"/v1/items/{item_id}/sharing", json={"public": True, "groups": []})
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 403


@pytest.mark.strict_if_match
def test_patch_item_without_if_match_is_428(client):
    # REV-383 : If-Match obligatoire ; `*` = ecrasement explicite.
    item_id = _seed_item(client)
    r = client.patch(f"/v1/items/{item_id}", json={"title": "A"})
    assert r.status_code == 428
    assert r.headers["content-type"].startswith("application/problem+json")
    assert client.get(f"/v1/items/{item_id}").json()["title"] != "A"
    ok = client.patch(f"/v1/items/{item_id}", json={"title": "A"}, headers={"If-Match": "*"})
    assert ok.status_code == 200


def test_upload_thumbnail_refuses_an_infected_file(client, fake_clamd):
    """REV-451 : analyse antivirus avant stockage."""
    from tests.conftest import EICAR

    item_id = _seed_item(client)
    store = InMemoryThumbnailStore()
    client.app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: store
    response = client.post(
        f"/v1/items/{item_id}/thumbnail",
        files={"file": ("t.png", io.BytesIO(_PNG + EICAR), "image/png")},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "file_infected"
    assert store._objects == {}
