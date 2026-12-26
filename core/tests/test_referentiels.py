# SPDX-License-Identifier: Apache-2.0
"""UX-16 : chargement des communes ADMIN EXPRESS d'un département (Géoplateforme)."""

import json

import pytest
from sqlalchemy import text

from app.db import make_engine, make_session_factory, request_scoped_session
from app.errors import ApiError
from app.geocoding.egress import EgressBlockedError
from app.referentiels.service import communes_url, load_communes
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis

# Propriétés réelles du service (DescribeFeatureType du 2026-12-08).
FIXTURE = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "code_insee": "69123",
                    "nom_officiel": "Lyon",
                    "code_insee_du_departement": "69",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[4.8, 45.7], [4.9, 45.7], [4.9, 45.8], [4.8, 45.7]]],
                },
            }
        ],
    }
).encode()


def test_communes_url_filters_on_the_departement():
    url = communes_url("2A")
    assert url.startswith("https://data.geopf.fr/wfs/ows?")
    assert "code_insee_du_departement%3D%272A%27" in url
    assert "ADMINEXPRESS-COG-CARTO.LATEST%3Acommune" in url


@pytest.mark.parametrize("bad", ["", "6", "999", "69' OR 1=1", "2C"])
def test_invalid_departement_is_refused_before_any_request(bad):
    called = []
    with pytest.raises(ApiError) as exc:
        load_communes(None, tenant_id="t", user_id="u", departement=bad, fetch=called.append)
    assert exc.value.status_code == 422
    assert called == []


def _user(factory, sub, role):
    from app.roles.repository import ensure_built_in_roles

    with request_scoped_session(factory) as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub=sub,
            username=sub,
            email=None,
            first_name="",
            last_name="",
        )
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        user.role_id, user.is_admin = roles[role].id, False
    return user


def test_load_communes_creates_a_collection(core_db):
    factory = make_session_factory(make_engine(core_db))
    user = _user(factory, "s1", "creator")
    with request_scoped_session(factory) as s:
        result = load_communes(
            s,
            tenant_id=user.tenant_id,
            user_id=user.id,
            departement="69",
            fetch=lambda url: FIXTURE,
        )
        col_id = result.collection_id
    with factory() as s:
        title = s.execute(
            text("SELECT title FROM collections WHERE id = :i"), {"i": col_id}
        ).scalar_one()
        assert "69" in title and "IGN" in title
        action = s.execute(
            text("SELECT action FROM audit_log WHERE action = 'referentiel.load'")
        ).scalar_one()
        assert action == "referentiel.load"


def test_empty_answer_is_a_clear_error(core_db):
    empty = json.dumps({"type": "FeatureCollection", "features": []}).encode()
    factory = make_session_factory(make_engine(core_db))
    with factory() as s, pytest.raises(ApiError) as exc:
        load_communes(s, tenant_id="t", user_id="u", departement="69", fetch=lambda url: empty)
    assert exc.value.status_code == 404


def _post(core_db, sub, role, fetcher):
    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user
    from app.main import create_app
    from app.referentiels.routes import get_communes_fetcher

    factory = make_session_factory(make_engine(core_db))
    user = _user(factory, sub, role)
    app = create_app()

    def session_override():
        with request_scoped_session(factory) as s:
            yield s

    app.dependency_overrides[db.get_session] = session_override
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_communes_fetcher] = lambda: fetcher
    return TestClient(app).post("/v1/referentiels/communes", json={"departement": "69"})


def test_route_requires_data_manage(core_db):
    assert _post(core_db, "s2", "reader", lambda url: FIXTURE).status_code == 403


def test_route_creates_for_a_creator(core_db):
    resp = _post(core_db, "s3", "creator", lambda url: FIXTURE)
    assert resp.status_code == 201
    assert resp.json()["collectionId"]


def test_egress_block_is_a_502_not_a_500(core_db):
    """Un hôte hors allowlist lève EgressBlockedError (pas un httpx.HTTPError)."""

    def blocked(url):
        raise EgressBlockedError("x")

    resp = _post(core_db, "s4", "creator", blocked)
    assert resp.status_code == 502
    assert resp.json()["code"] == "bad_gateway"


def test_route_refused_without_any_egress_when_external_disabled(core_db, monkeypatch):
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    calls = []

    def fetcher(url):
        calls.append(url)
        return FIXTURE

    resp = _post(core_db, "s5", "creator", fetcher)
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"
    assert calls == []


def test_the_shell_waits_longer_than_the_server_can_take():
    """#363 : coupé avant le cœur, le shell annonce un échec et le réessai crée un doublon."""
    import re
    from pathlib import Path

    from app.referentiels.service import READ_TIMEOUT_SECONDS, TOTAL_TIMEOUT_SECONDS

    source = Path(__file__).resolve().parents[2] / "shell/src/api/timeouts.ts"
    match = re.search(r"REFERENTIEL_TIMEOUT_MS = ([\d_]+);", source.read_text(encoding="utf-8"))
    assert match
    # Le délai total n'est contrôlé qu'entre deux lectures ; l'import suit dans la requête.
    assert int(match[1]) / 1000 >= TOTAL_TIMEOUT_SECONDS + READ_TIMEOUT_SECONDS + 15
