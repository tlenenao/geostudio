# SPDX-License-Identifier: Apache-2.0
"""Routes /items/{id}/share-links (create/list/revoke) + /share-links/{token}
(résolution publique, sans authentification utilisateur) — GAP-12."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

# >=32 bytes, même contrainte que test_export_tokens.py (InsecureKeyLengthWarning
# promue en échec dur par ce dépôt, filterwarnings = ["error", ...]).
_SECRET = "test-share-link-routes-secret-padding-0"


@pytest.fixture(autouse=True)
def share_link_secret(monkeypatch):
    monkeypatch.setenv("CORE_SHARE_LINK_TOKEN_SECRET", _SECRET)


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
        item = items_repo.create_item(
            setup_session,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="app",
            title="Item 1",
        )
        setup_session.commit()
        item_id = item.id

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
    test_client.item_id = item_id  # type: ignore[attr-defined]
    yield test_client
    engine.dispose()


def test_create_share_link_requires_write_access(client):
    response = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    assert response.status_code == 201
    body = response.json()
    assert "/embed/" in body["url"]
    assert "expiresAt" in body


def test_create_share_link_refuses_a_ttl_above_the_server_cap(client):
    response = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 31})
    assert response.status_code == 422


def test_create_share_link_on_unreadable_item_returns_404(client):
    response = client.post("/v1/items/does-not-exist/share-links", json={"ttlDays": 7})
    assert response.status_code == 404


def test_create_share_link_by_non_sharer_returns_403(client):
    with client.session_factory() as session:
        stranger = get_or_create_user(
            session,
            tenant_id=client.tenant.id,
            oidc_sub="sub-stranger",
            username="stranger",
            email=None,
            first_name="",
            last_name="",
        )
        session.commit()

    client.app.dependency_overrides[get_current_user] = lambda: stranger
    try:
        response = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 404  # item invisible au stranger (pas partagé)


def test_list_share_links_shows_status(client):
    client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    listed = client.get(f"/v1/items/{client.item_id}/share-links")
    assert listed.status_code == 200
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["revoked"] is False
    assert "id" in rows[0]
    assert "expiresAt" in rows[0]


def test_revoke_share_link(client):
    client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    link_id = client.get(f"/v1/items/{client.item_id}/share-links").json()[0]["id"]
    response = client.delete(f"/v1/items/{client.item_id}/share-links/{link_id}")
    assert response.status_code == 204
    rows = client.get(f"/v1/items/{client.item_id}/share-links").json()
    assert rows[0]["revoked"] is True


def test_revoke_unknown_share_link_returns_404(client):
    response = client.delete(f"/v1/items/{client.item_id}/share-links/nope")
    assert response.status_code == 404


def test_resolve_share_link_by_token(client):
    created = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7}).json()
    token = created["url"].rsplit("/", 1)[-1]
    # Résolution publique : PAS de get_current_user overridé pour cet appel
    # (le token porte à lui seul le droit d'accès) — mais l'override reste
    # posé globalement par ce client de test ; la route elle-même ne doit
    # jamais dépendre de get_current_user (vérifié en lisant la route, pas
    # seulement en observant que ce test passe avec l'override actif).
    response = client.get(f"/v1/share-links/{token}")
    assert response.status_code == 200
    body = response.json()
    assert body["itemId"] == client.item_id
    assert body["title"] == "Item 1"


def test_resolve_unknown_token_returns_401(client):
    response = client.get("/v1/share-links/not-a-real-token")
    assert response.status_code == 401


def test_resolve_revoked_link_returns_401_even_before_expiry(client):
    created = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7}).json()
    token = created["url"].rsplit("/", 1)[-1]
    link_id = client.get(f"/v1/items/{client.item_id}/share-links").json()[0]["id"]
    client.delete(f"/v1/items/{client.item_id}/share-links/{link_id}")

    response = client.get(f"/v1/share-links/{token}")
    assert response.status_code == 401


def test_create_share_link_response_includes_the_raw_token(client):
    response = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    body = response.json()
    assert body["token"]
    assert body["url"].endswith(f"/embed/{body['token']}")


def test_create_share_link_returns_503_when_the_secret_is_empty(client, monkeypatch):
    # P08.06 : défaut compose `${…:-}` = chaîne vide, pas absence.
    monkeypatch.setenv("CORE_SHARE_LINK_TOKEN_SECRET", "")
    response = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 7})
    assert response.status_code == 503
    assert "CORE_SHARE_LINK_TOKEN_SECRET" in response.json()["detail"]


# ─── SEC-17 / P10 : origines autorisées à encadrer /embed/:token ─────────────

ORIGINS = ["https://Mairie.example.fr:443", "http://intra.local:8080"]
NORMALIZED = ["https://mairie.example.fr", "http://intra.local:8080"]


def test_author_sees_allowed_origins_but_anonymous_resolution_does_not(client):
    resp = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    listed = client.get(f"/v1/items/{client.item_id}/share-links").json()
    assert listed[0]["allowedOrigins"] == NORMALIZED
    resolved = client.get(f"/v1/share-links/{token}").json()
    assert "allowedOrigins" not in resolved  # P10 : jamais exposé en anonyme


def test_frame_policy_carries_frame_ancestors(client):
    token = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    ).json()["token"]
    resp = client.get(f"/v1/share-links/{token}/frame-policy")
    assert resp.status_code == 204
    assert (
        resp.headers["X-Embed-Frame-Ancestors"]
        == "frame-ancestors https://mairie.example.fr http://intra.local:8080"
    )
    csp = resp.headers["X-Embed-Csp"]
    assert "default-src 'self'" in csp and "frame-ancestors" not in csp
    assert resp.headers["X-Embed-Csp-Mode"] in {"enforce", "report-only"}


def test_frame_policy_without_origins_has_no_frame_ancestors(client):
    token = client.post(f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1}).json()[
        "token"
    ]
    headers = client.get(f"/v1/share-links/{token}/frame-policy").headers
    # comportement actuel : intégrable partout
    assert "X-Embed-Frame-Ancestors" not in headers
    assert "frame-ancestors" not in headers["X-Embed-Csp"]


def test_frame_policy_of_an_unknown_token_forbids_framing(client):
    resp = client.get("/v1/share-links/not-a-token/frame-policy")
    assert resp.status_code == 204
    assert resp.headers["X-Embed-Frame-Ancestors"] == "frame-ancestors 'none'"


def test_embed_csp_never_carries_sandboxed_extension_origins(client, monkeypatch):
    """Fusion K×H (I2) : `X-Embed-Csp` est la jumelle de l'ancien middleware `csp-dynamic-embed`.
    Une origine d'extension en sandbox (D6) n'a rien à faire dans le script-src de /embed/ ;
    seules les `trusted` y figurent."""
    from app.security import routes as security_routes
    from app.security.service import CspAllowlist

    allowlist = CspAllowlist(
        script_hosts={"https://trusted.example.org"},
        sandbox_script_hosts={"https://ext.example.org"},
        sandbox_connect_hosts={"https://api.example.org"},
        sandbox_img_hosts={"https://img.example.org"},
    )
    monkeypatch.setattr(security_routes, "compute_csp_allowlist", lambda session: allowlist)
    monkeypatch.setattr(security_routes, "_EMBED_CSP_CACHE", None)
    csp = client.get("/v1/share-links/not-a-token/frame-policy").headers["X-Embed-Csp"]
    directives = {part.split()[0]: part.split()[1:] for part in csp.split(";") if part.strip()}
    assert directives["script-src"] == ["'self'", "https://trusted.example.org"]
    assert "https://ext.example.org" not in csp
    assert "https://api.example.org" not in csp
    assert "https://img.example.org" not in csp


def test_frame_policy_of_a_revoked_link_forbids_framing(client):
    created = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    ).json()
    link_id = client.get(f"/v1/items/{client.item_id}/share-links").json()[0]["id"]
    client.delete(f"/v1/items/{client.item_id}/share-links/{link_id}")
    headers = client.get(f"/v1/share-links/{created['token']}/frame-policy").headers
    assert headers["X-Embed-Frame-Ancestors"] == "frame-ancestors 'none'"


def test_frame_policy_when_the_creator_lost_sharing_rights_forbids_framing(client):
    """Suivi revue t15 : même recoupement que la résolution du lien (c01-005, SEC-05)."""
    from datetime import UTC, datetime

    from app.users.models import User

    token = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    ).json()["token"]
    with client.session_factory() as s:
        creator = s.get(User, client.user.id)
        creator.disabled_at, creator.disabled_source = datetime.now(UTC), "admin"
        s.commit()
    headers = client.get(f"/v1/share-links/{token}/frame-policy").headers
    assert headers["X-Embed-Frame-Ancestors"] == "frame-ancestors 'none'"


def test_frame_policy_of_a_token_for_another_item_forbids_framing(client):
    """Suivi revue t16 : jeton signé dont l'item ne correspond pas au lien → 'none'."""
    from app.sharing.share_links import mint_share_link_token

    client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    )
    link_id = client.get(f"/v1/items/{client.item_id}/share-links").json()[0]["id"]
    with client.session_factory() as s:
        other = items_repo.create_item(
            s, tenant_id=client.tenant.id, owner_id=client.user.id, resource_type="app", title="B"
        )
        s.commit()
        other_id = other.id
    forged = mint_share_link_token(
        share_link_id=link_id, tenant_id=client.tenant.id, item_id=other_id, ttl_seconds=3600
    )
    headers = client.get(f"/v1/share-links/{forged}/frame-policy").headers
    assert headers["X-Embed-Frame-Ancestors"] == "frame-ancestors 'none'"


def test_frame_policy_without_access_facts_forbids_framing(client, monkeypatch):
    """Suivi revue t16 : item introuvable pour le tenant du jeton (facts None) → 'none'."""
    from app.security import routes as security_routes

    token = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": ORIGINS}
    ).json()["token"]
    monkeypatch.setattr(security_routes.items_repo, "get_access_facts", lambda *a, **k: None)
    headers = client.get(f"/v1/share-links/{token}/frame-policy").headers
    assert headers["X-Embed-Frame-Ancestors"] == "frame-ancestors 'none'"


@pytest.mark.parametrize(
    "bad",
    [
        "javascript:alert(1)",
        "https://a.fr/path",
        "https://*.fr",
        "ftp://a.fr",
        "https://a.fr; frame-ancestors *",
        "https://a.fr:99999",
        # suivi revue t15 : labels vides, tiret en tête, chiffres non ASCII
        "https://..",
        "https://-",
        "https://-a.fr",
        "https://a..fr",
        "https://.a.fr",
        "https://a.fr:\u0668\u0660",
    ],
)
def test_malformed_origin_is_refused(client, bad):
    resp = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": [bad]}
    )
    assert resp.status_code == 422


def test_more_than_ten_origins_are_refused(client):
    origins = [f"https://s{i}.fr" for i in range(11)]
    resp = client.post(
        f"/v1/items/{client.item_id}/share-links", json={"ttlDays": 1, "allowedOrigins": origins}
    )
    assert resp.status_code == 422


def test_create_share_link_replays_the_same_link_for_the_same_idempotency_key(client):
    """Z04 : rejeu avec la même clé = même lien (pas de second lien actif à révoquer). Le jeton
    n'est jamais stocké : il est re-signé pour le même lien, à la même échéance."""
    from app.sharing.models import ShareLink
    from app.sharing.share_links import decode_share_link_token

    url = f"/v1/items/{client.item_id}/share-links"
    h = {"Idempotency-Key": "share-key-0001"}
    first = client.post(url, json={"ttlDays": 7}, headers=h)
    again = client.post(url, json={"ttlDays": 7}, headers=h)
    assert first.status_code == again.status_code == 201
    assert again.headers["Idempotent-Replay"] == "true"
    assert again.json()["expiresAt"] == first.json()["expiresAt"]
    a = decode_share_link_token(first.json()["token"])
    b = decode_share_link_token(again.json()["token"])
    assert a.share_link_id == b.share_link_id
    with client.session_factory() as s:
        assert s.query(ShareLink).count() == 1
    link_id = a.share_link_id
    assert client.delete(f"{url}/{link_id}").status_code == 204
    gone = client.post(url, json={"ttlDays": 7}, headers=h)
    assert gone.status_code == 404  # lien révoqué : jamais ressuscité par un rejeu
