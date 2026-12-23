# SPDX-License-Identifier: Apache-2.0
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.extensions.models import Extension
from app.main import create_app
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

GAUGE_BODY = {
    "id": "acme.gauge",
    "tag": "gauge-extension-widget",
    "label": "Jauge (extension)",
    "moduleUrl": "https://example.com/gauge.js",
    "props": [{"name": "initial", "type": "number", "label": "Valeur initiale", "default": 0}],
    "events": ["changed"],
    "actions": ["reset"],
    "defaultSize": {"w": 2, "h": 2},
    "permissions": {"collections": "all"},
    "integrity": "sha384-" + "A" * 64,
}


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
    client = TestClient(app)
    return app, client, Session, admin, regular


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def test_register_requires_admin(env):
    app, client, _, _admin, regular = env
    _as(app, regular)
    assert client.post("/v1/extensions", json=GAUGE_BODY).status_code == 403


def test_register_and_list(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    r = client.post("/v1/extensions", json=GAUGE_BODY)
    assert r.status_code == 201
    assert r.json()["id"] == "acme.gauge"
    listed = client.get("/v1/extensions").json()["extensions"]
    assert [e["id"] for e in listed] == ["acme.gauge"]


def test_register_duplicate_same_tenant_is_409(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    assert client.post("/v1/extensions", json=GAUGE_BODY).status_code == 409


def test_patch_requires_admin_and_toggles_enabled(env):
    app, client, _, admin, regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    _as(app, regular)
    assert client.patch("/v1/extensions/acme.gauge", json={"enabled": False}).status_code == 403
    _as(app, admin)
    assert client.patch("/v1/extensions/acme.gauge", json={"enabled": False}).status_code == 200
    assert client.get("/v1/extensions").json()["extensions"] == []


def test_get_extensions_is_anonymous_and_scoped_to_default_tenant(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    del app.dependency_overrides[get_current_user_optional]
    listed = client.get("/v1/extensions").json()["extensions"]
    assert [e["id"] for e in listed] == ["acme.gauge"]


def test_get_extensions_never_leaks_across_tenants(env):
    app, client, Session, admin, _regular = env
    with Session() as s:
        other_tenant = Tenant(id=uuid.uuid4().hex, slug="other", name="Other")
        s.add(other_tenant)
        s.flush()
        other_admin = get_or_create_user(
            s,
            tenant_id=other_tenant.id,
            oidc_sub="oa",
            username="other-admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    _as(app, other_admin)
    assert client.get("/v1/extensions").json()["extensions"] == []


def test_patch_extension_cross_tenant_returns_404(env):
    # repo.get_extension filters by (tenant_id, id) — an admin of a DIFFERENT
    # tenant must not be able to disable/alter an extension registered under
    # another tenant just by guessing its id. test_get_extensions_never_leaks_
    # across_tenants already covers GET; PATCH had no equivalent before this
    # review (brief explicitly calls out extensions as a module requiring
    # cross-tenant coverage, SP-8c).
    app, client, Session, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)

    with Session() as s:
        other_tenant = Tenant(id=uuid.uuid4().hex, slug="other-patch", name="Other")
        s.add(other_tenant)
        s.flush()
        other_admin = get_or_create_user(
            s,
            tenant_id=other_tenant.id,
            oidc_sub="oa-patch",
            username="other-admin-patch",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()

    _as(app, other_admin)
    assert client.patch("/v1/extensions/acme.gauge", json={"enabled": False}).status_code == 404

    _as(app, admin)
    assert client.get("/v1/extensions").json()["extensions"][0]["enabled"] is True


def test_mutations_are_audited(env):
    app, client, Session, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    client.patch("/v1/extensions/acme.gauge", json={"enabled": False})
    from sqlalchemy import select

    from app.audit.models import AuditLog

    with Session() as s:
        actions = list(s.scalars(select(AuditLog.action)))
    assert "extension.create" in actions
    assert "extension.update" in actions


def test_get_extensions_all_true_shows_disabled_to_admin(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    client.patch("/v1/extensions/acme.gauge", json={"enabled": False})
    default_listed = client.get("/v1/extensions").json()["extensions"]
    assert default_listed == []
    all_listed = client.get("/v1/extensions?all=true").json()["extensions"]
    assert [e["id"] for e in all_listed] == ["acme.gauge"]


def test_get_extensions_all_true_ignored_for_non_admin(env):
    app, client, _, admin, regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    client.patch("/v1/extensions/acme.gauge", json={"enabled": False})
    _as(app, regular)
    listed = client.get("/v1/extensions?all=true").json()["extensions"]
    assert listed == []


def test_get_extensions_all_true_ignored_for_anonymous(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    client.patch("/v1/extensions/acme.gauge", json={"enabled": False})
    del app.dependency_overrides[get_current_user_optional]
    listed = client.get("/v1/extensions?all=true").json()["extensions"]
    assert listed == []


def test_get_extensions_all_true_shown_to_custom_role_with_extensions_manage(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, Session, admin, regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    client.patch("/v1/extensions/acme.gauge", json={"enabled": False})

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire d'extensions",
            privileges=[Privilege.ADMIN_EXTENSIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)
        all_listed = client.get("/v1/extensions?all=true").json()["extensions"]
        assert [e["id"] for e in all_listed] == ["acme.gauge"]


def test_delete_extension_requires_privilege_is_audited_and_404s_when_unknown_j08_009(env):
    from sqlalchemy import select

    from app.audit.models import AuditLog

    app, client, Session, admin, regular = env
    _as(app, admin)
    assert client.post("/v1/extensions", json=GAUGE_BODY).status_code == 201

    _as(app, regular)
    assert client.delete("/v1/extensions/acme.gauge").status_code == 403

    _as(app, admin)
    assert client.delete("/v1/extensions/nope").status_code == 404
    assert client.delete("/v1/extensions/acme.gauge").status_code == 204
    assert client.get("/v1/extensions?all=true").json() == {"extensions": []}
    with Session() as s:
        actions = s.scalars(select(AuditLog.action).where(AuditLog.object_id == "acme.gauge")).all()
    assert "extension.delete" in actions


SRI = "sha384-" + "A" * 64


def test_manifest_v1_defaults_and_round_trip_aud_109_110(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    created = client.post("/v1/extensions", json=GAUGE_BODY).json()
    assert created["sdkVersion"] == 1
    assert created["integrity"] == SRI
    assert created["connectHosts"] == [] and created["imgHosts"] == []

    body = {
        **GAUGE_BODY,
        "id": "acme.full",
        "integrity": SRI,
        "connectHosts": ["https://api.example.org"],
        "imgHosts": ["https://cdn.example.org:8443"],
    }
    full = client.post("/v1/extensions", json=body).json()
    assert full["integrity"] == SRI
    assert full["connectHosts"] == ["https://api.example.org"]
    listed = {e["id"]: e for e in client.get("/v1/extensions").json()["extensions"]}
    assert listed["acme.full"]["imgHosts"] == ["https://cdn.example.org:8443"]


@pytest.mark.parametrize(
    "extra",
    [
        {"sdkVersion": 3},
        {"integrity": "md5-abc"},
        {"connectHosts": ["http://insecure.example.org"]},
        {"connectHosts": ["https://api.example.org/path"]},
        {"imgHosts": ["https://*.example.org"]},
        {"imgHosts": ["https://x.example.org; script-src *"]},
    ],
)
def test_manifest_v1_rejects_bad_values(env, extra):
    app, client, _, admin, _regular = env
    _as(app, admin)
    assert client.post("/v1/extensions", json={**GAUGE_BODY, **extra}).status_code == 422


def test_patch_updates_v1_fields_and_null_resets_defaults(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    patched = client.patch(
        "/v1/extensions/acme.gauge",
        json={"integrity": SRI, "connectHosts": ["https://api.example.org"], "sdkVersion": 1},
    ).json()
    assert patched["integrity"] == SRI and patched["connectHosts"] == ["https://api.example.org"]
    cleared = client.patch("/v1/extensions/acme.gauge", json={"connectHosts": None}).json()
    assert cleared["connectHosts"] == []
    assert client.patch("/v1/extensions/acme.gauge", json={"sdkVersion": 3}).status_code == 422


def test_register_without_integrity_is_refused_sec_09(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    body = {k: v for k, v in GAUGE_BODY.items() if k != "integrity"}
    response = client.post("/v1/extensions", json=body)
    assert response.status_code == 422
    assert "integrity" in response.text


def test_patch_cannot_clear_integrity_sec_09(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    response = client.patch("/v1/extensions/acme.gauge", json={"integrity": None})
    assert response.status_code == 422


def test_legacy_extension_without_integrity_cannot_be_reenabled_sec_09(env):
    app, client, Session, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    with Session() as s:  # extension héritée de la v0.3
        ext = s.scalars(select(Extension).where(Extension.id == "acme.gauge")).one()
        ext.integrity = None
        ext.enabled = False
        s.commit()
    response = client.patch("/v1/extensions/acme.gauge", json={"enabled": True})
    assert response.status_code == 422
    assert response.json()["code"] == "extension_integrity_required"
    ok = client.patch("/v1/extensions/acme.gauge", json={"enabled": True, "integrity": SRI})
    assert ok.status_code == 200


def test_legacy_active_extension_module_url_cannot_change_without_integrity(env):
    """Revue finale sec (Minor 1) : jumelle de la réactivation — sur une extension héritée
    encore active et sans SRI, changer moduleUrl chargerait un code jamais vérifié."""
    app, client, Session, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    with Session() as s:
        ext = s.scalars(select(Extension).where(Extension.id == "acme.gauge")).one()
        ext.integrity = None
        s.commit()
    url = "https://cdn.example.com/other.js"
    response = client.patch("/v1/extensions/acme.gauge", json={"moduleUrl": url})
    assert response.status_code == 422
    assert response.json()["code"] == "extension_integrity_required"
    ok = client.patch("/v1/extensions/acme.gauge", json={"moduleUrl": url, "integrity": SRI})
    assert ok.status_code == 200


@pytest.mark.parametrize(
    "field", ["enabled", "tag", "label", "moduleUrl", "props", "defaultSize", "permissions"]
)
def test_patch_null_on_required_field_is_422_not_500_sec_12(env, field):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    response = client.patch("/v1/extensions/acme.gauge", json={field: None})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "integrity",
    [
        "sha384-abc",  # base64 valide, 2 octets : le navigateur ignorerait l'empreinte
        "sha384-A",
        "sha256-" + "A" * 64,  # longueur d'un sha384 sous l'algo sha256
        "sha512-" + "A" * 64,
        "sha384-" + "A" * 63 + "!",
    ],
)
def test_integrity_digest_length_must_match_its_algorithm_t13(env, integrity):
    """Revue T13 : un SRI de longueur invalide est ignoré par le navigateur (module chargé sans
    vérification) ; l'obligation serait contournable par une valeur bidon."""
    app, client, _, admin, _regular = env
    _as(app, admin)
    assert (
        client.post("/v1/extensions", json={**GAUGE_BODY, "integrity": integrity}).status_code
        == 422
    )
    client.post("/v1/extensions", json=GAUGE_BODY)
    patched = client.patch("/v1/extensions/acme.gauge", json={"integrity": integrity})
    assert patched.status_code == 422


@pytest.mark.parametrize(
    "integrity",
    ["sha256-" + "A" * 43 + "=", "sha384-" + "A" * 64, "sha512-" + "A" * 86 + "=="],
)
def test_integrity_of_the_right_length_is_accepted_t13(env, integrity):
    app, client, _, admin, _regular = env
    _as(app, admin)
    assert (
        client.post("/v1/extensions", json={**GAUGE_BODY, "integrity": integrity}).status_code
        == 201
    )


@pytest.mark.parametrize("legacy", ["sha384-abc", "sha256-" + "A" * 64])
def test_legacy_extension_with_invalid_integrity_cannot_be_reenabled_t14_m5(env, legacy):
    """Revue T14 m5 : un SRI hérité de longueur invalide est ignoré par le navigateur ; la
    réactivation est refusée comme pour un SRI absent."""
    app, client, Session, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    with Session() as s:  # SRI enregistré avant la vérification de longueur (motif seul)
        ext = s.scalars(select(Extension).where(Extension.id == "acme.gauge")).one()
        ext.integrity = legacy
        ext.enabled = False
        s.commit()
    response = client.patch("/v1/extensions/acme.gauge", json={"enabled": True})
    assert response.status_code == 422
    assert response.json()["code"] == "extension_integrity_required"
    ok = client.patch("/v1/extensions/acme.gauge", json={"enabled": True, "integrity": SRI})
    assert ok.status_code == 200


@pytest.mark.parametrize("integrity", ["sha256-" + "A" * 43, "sha512-" + "A" * 86])
def test_unpadded_integrity_is_refused_with_an_exact_message_t14_m6(env, integrity):
    app, client, _, admin, _regular = env
    _as(app, admin)
    response = client.post("/v1/extensions", json={**GAUGE_BODY, "integrity": integrity})
    assert response.status_code == 422
    assert "padding" in response.text


def test_config_write_rejects_mistyped_extension_props(env):
    """SHELL-10 / D6 : les props d'un widget d'extension sont typées par son manifeste."""
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)

    def write(props):
        node = {"id": "g1", "widget": "acme.gauge", "x": 0, "y": 0, "w": 2, "h": 2, "props": props}
        body = {"kind": "app", "layout": {"type": "grid", "items": [node]}}
        return client.post("/v1/configs", json={"title": "App", "config": body})

    bad = write({"initial": "beaucoup"})
    assert bad.status_code == 422
    assert "g1" in bad.text and "initial" in bad.text
    assert write({"initial": 3}).status_code == 201


@pytest.mark.parametrize(
    "prop",
    [
        {"name": "a", "type": "string", "label": "A", "default": 0},
        {"name": "a", "type": "number", "label": "A", "default": "0"},
        {"name": "a", "type": "number", "label": "A", "default": True},
        {"name": "a", "type": "boolean", "label": "A", "default": 1},
        {"name": "a", "type": "dataSource", "label": "A", "default": 3},
    ],
)
def test_mistyped_prop_default_is_refused_t10_m1(env, prop):
    app, client, _, admin, _regular = env
    _as(app, admin)
    assert client.post("/v1/extensions", json={**GAUGE_BODY, "props": [prop]}).status_code == 422
    client.post("/v1/extensions", json=GAUGE_BODY)
    r = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"props": [prop]})
    assert r.status_code == 422


def test_well_typed_prop_defaults_are_accepted_t10_m1(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    props = [
        {"name": "s", "type": "string", "label": "S", "default": "x"},
        {"name": "n", "type": "number", "label": "N", "default": 1.5},
        {"name": "b", "type": "boolean", "label": "B", "default": False},
        {"name": "d", "type": "dataSource", "label": "D", "default": None},
    ]
    assert client.post("/v1/extensions", json={**GAUGE_BODY, "props": props}).status_code == 201


def test_duplicate_prop_names_are_refused_t10_m2(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    props = [
        {"name": "a", "type": "string", "label": "A"},
        {"name": "a", "type": "number", "label": "A bis"},
    ]
    r = client.post("/v1/extensions", json={**GAUGE_BODY, "props": props})
    assert r.status_code == 422
    assert "duplicate prop names: a" in r.text
    client.post("/v1/extensions", json=GAUGE_BODY)
    assert (
        client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"props": props}).status_code == 422
    )


def test_compose_ui_allowlist_is_admin_managed_and_closed_by_default_b12(env):
    # ADR 0043 § 2 : liste blanche du tenant, vide par défaut, gérée par l'admin des extensions.
    app, client, _, admin, regular = env
    _as(app, admin)
    created = client.post("/v1/extensions", json=GAUGE_BODY).json()
    assert created["composable"] is False
    _as(app, regular)
    assert client.patch("/v1/extensions/acme.gauge", json={"composable": True}).status_code == 403
    _as(app, admin)
    patched = client.patch("/v1/extensions/acme.gauge", json={"composable": True})
    assert patched.status_code == 200 and patched.json()["composable"] is True
    assert client.patch("/v1/extensions/acme.gauge", json={"composable": None}).status_code == 422


# P08 : contrat DOM v2 (sélection, payloads typés), réservé à sdkVersion 2.
PAYLOAD = {
    "type": "object",
    "properties": {"value": {"type": "number"}},
    "required": ["value"],
    "additionalProperties": False,
}
V2_CAPS = {
    "selection": {"emits": True, "consumes": False},
    "eventPayloads": {"changed": PAYLOAD},
    "actionPayloads": {"reset": PAYLOAD},
}


def test_v2_capabilities_round_trip_p08(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    res = client.post(
        "/v1/extensions", json={**GAUGE_BODY, "sdkVersion": 2, "capabilities": V2_CAPS}
    )
    assert res.status_code == 201, res.text
    assert res.json()["sdkVersion"] == 2 and res.json()["capabilities"] == V2_CAPS
    listed = {e["id"]: e for e in client.get("/v1/extensions").json()["extensions"]}
    assert listed["acme.gauge"]["capabilities"] == V2_CAPS
    manifest = client.get("/v1/schemas/widgets").json()["manifests"]["acme.gauge"]
    assert manifest["runtime"]["domContract"] == 2
    assert manifest["capabilities"]["selection"] == {"emits": True, "consumes": False}
    assert manifest["capabilities"]["events"] == [{"name": "changed", "payload": PAYLOAD}]


@pytest.mark.parametrize(
    "body",
    [
        # Capacités v2 sur un contrat v1 gelé.
        {"capabilities": V2_CAPS},
        {"sdkVersion": 1, "capabilities": {"selection": {"emits": True, "consumes": True}}},
        # Payload d'un événement ou d'une action non déclarés.
        {"sdkVersion": 2, "capabilities": {"eventPayloads": {"other": PAYLOAD}}},
        {"sdkVersion": 2, "capabilities": {"actionPayloads": {"other": PAYLOAD}}},
        # Schéma hors sous-ensemble plat (spec C0 § 1.3).
        {
            "sdkVersion": 2,
            "capabilities": {
                "eventPayloads": {
                    "changed": {**PAYLOAD, "properties": {"value": {"type": "object"}}}
                }
            },
        },
        {"sdkVersion": 2, "capabilities": {"unknown": True}},
    ],
)
def test_v2_capabilities_rejected_p08(env, body):
    app, client, _, admin, _regular = env
    _as(app, admin)
    assert client.post("/v1/extensions", json={**GAUGE_BODY, **body}).status_code == 422


def test_patch_keeps_v2_capabilities_coherent_p08(env):
    app, client, _, admin, _regular = env
    _as(app, admin)
    client.post("/v1/extensions", json={**GAUGE_BODY, "sdkVersion": 2, "capabilities": V2_CAPS})
    url = "/v1/extensions/acme.gauge"
    # Retour au contrat v1 avec des capacités v2 : refusé ; avec leur retrait : accepté.
    assert client.patch(url, json={"sdkVersion": 1}).status_code == 422
    assert client.patch(url, json={"sdkVersion": None}).status_code == 422
    # Événement retiré alors que son payload reste déclaré : refusé.
    assert client.patch(url, json={"events": []}).status_code == 422
    ok = client.patch(url, json={"sdkVersion": 1, "capabilities": None})
    assert ok.status_code == 200, ok.text
    assert ok.json()["capabilities"] is None and ok.json()["sdkVersion"] == 1
    assert client.patch(url, json={"capabilities": V2_CAPS}).status_code == 422
