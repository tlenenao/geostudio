# SPDX-License-Identifier: Apache-2.0
"""C0 / B05 (ADR 0042, spec C0 § 4-5) : catalogue unique natifs + extensions (v1 adaptées en v2),
publié par `GET /v1/schemas/widgets` (`manifests`, alpha) et `schema://widgets`."""

import asyncio
import json

import pytest

from app.auth.dependency import get_current_user_optional
from app.configs.component_manifests import native_manifests
from app.configs.schemas import BuilderConfig
from app.configs.widget_props import widget_json_schemas
from app.configs.widget_registry import (
    EXAMPLE_WIDGET_TYPES,
    widget_catalog,
    widget_type_errors,
)
from app.extensions.models import Extension
from app.settings import reset_settings
from app.tenants.models import Tenant
from app.users.repository import get_or_create_user
from tests.test_extensions_routes import _as, env  # noqa: F401  (fixture réexportée)


@pytest.fixture(autouse=True)
def _fresh_settings():
    yield
    reset_settings()  # après le retour des variables d'environnement par monkeypatch


PROPS = [{"name": "initial", "type": "number", "label": "Valeur initiale", "default": 0}]


def _insert(Session, user, **overrides) -> None:
    """Ligne insérée directement (sans `ExtensionCreate`) : simule une ligne héritée."""
    row = {
        "id": "acme.gauge",
        "tenant_id": user.tenant_id,
        "owner_id": user.id,
        "tag": "acme-gauge",
        "label": "Jauge",
        "module_url": "https://example.com/gauge.js",
        "props": PROPS,
        "events": ["changed"],
        "actions": None,
        "default_size": {"w": 2, "h": 2},
        "permissions": {},
        "integrity": "sha384-" + "A" * 64,
        "enabled": True,
        **overrides,
    }
    with Session() as s:
        s.add(Extension(**row))
        s.commit()


def _cfg(widget: str, props: dict) -> BuilderConfig:
    item = {"id": "g", "widget": widget, "x": 0, "y": 0, "w": 2, "h": 2, "props": props}
    return BuilderConfig.model_validate(
        {"kind": "app", "layout": {"type": "grid", "items": [item]}}
    )


def _errors(Session, user, widget: str, props: dict) -> list[str]:
    with Session() as s:
        return widget_type_errors(s, _cfg(widget, props), tenant_id=user.tenant_id)


# --- widget_catalog ---------------------------------------------------------------------------


def test_catalog_has_natives_and_enabled_extensions_only(env, monkeypatch):  # noqa: F811
    _app, _client, Session, admin, _ = env
    _insert(Session, admin)
    _insert(Session, admin, id="acme.off", tag="acme-off", enabled=False)
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    reset_settings()
    with Session() as s:
        catalog = widget_catalog(s, admin.tenant_id)
    assert set(native_manifests()) <= set(catalog)
    assert catalog["map"][1] == native_manifests()["map"]
    assert catalog["acme.gauge"][1].runtime.kind == "webComponent"
    assert "acme.off" not in catalog
    assert not EXAMPLE_WIDGET_TYPES & set(catalog)


def test_catalog_has_sdk_examples_in_mock_mode(env, monkeypatch):  # noqa: F811
    _app, _client, Session, admin, _ = env
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    reset_settings()
    with Session() as s:
        assert EXAMPLE_WIDGET_TYPES <= set(widget_catalog(s, admin.tenant_id))


def test_catalog_ignores_another_tenants_extension(env):  # noqa: F811
    _app, _client, Session, admin, _ = env
    with Session() as s:
        s.add(Tenant(id="other-tenant", name="Autre", slug="autre"))
        s.flush()
        other = get_or_create_user(
            s, tenant_id="other-tenant", oidc_sub="o", username="o", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        s.commit()
    _insert(Session, other, id="other.gauge", tag="other-gauge")
    with Session() as s:
        assert "other.gauge" not in widget_catalog(s, admin.tenant_id)
        assert "other.gauge" in widget_catalog(s, "other-tenant")


# --- lignes héritées : la validation ne dépend pas de l'adaptation ----------------------------


def test_legacy_null_integrity_stays_valid_and_is_published_null(env):  # noqa: F811
    app, client, Session, admin, _ = env
    _insert(Session, admin, integrity=None)
    assert _errors(Session, admin, "acme.gauge", {"initial": 3}) == []
    assert _errors(Session, admin, "acme.gauge", {"initial": "x"}) == [
        "widget 'g' props.initial.float: Input should be a valid number, "
        "unable to parse string as a number",
        "widget 'g' props.initial.ExprBinding: Input should be a valid dictionary or instance of "
        "ExprBinding",
    ]
    _as(app, admin)
    body = client.get("/v1/schemas/widgets").json()
    assert body["manifests"]["acme.gauge"]["runtime"]["integrity"] is None


def test_adaptation_failure_omits_manifest_but_keeps_validation(env):  # noqa: F811
    app, client, Session, admin, _ = env
    _insert(Session, admin, tag="NoHyphen")  # tag devenu invalide après durcissement
    with Session() as s:
        model, manifest = widget_catalog(s, admin.tenant_id)["acme.gauge"]
    assert manifest is None and model is not None
    assert _errors(Session, admin, "acme.gauge", {"initial": 3}) == []
    assert _errors(Session, admin, "acme.gauge", {"nope": 1}) == [
        "widget 'g' props.nope: Extra inputs are not permitted"
    ]
    _as(app, admin)
    response = client.get("/v1/schemas/widgets")
    assert response.status_code == 200
    assert "acme.gauge" not in response.json()["manifests"]
    assert "acme.gauge" in response.json()["widgets"]


def test_withdrawn_trust_publishes_sandbox_like_extensions_route(env, monkeypatch):  # noqa: F811
    app, client, Session, admin, _ = env
    _insert(Session, admin, isolation="trusted")
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", "")
    reset_settings()
    _as(app, admin)
    published = client.get("/v1/schemas/widgets").json()["manifests"]["acme.gauge"]
    listed = client.get("/v1/extensions").json()["extensions"][0]
    assert published["runtime"]["isolation"] == "sandbox" == listed["isolation"]


# --- publication ------------------------------------------------------------------------------


def test_anonymous_sees_30_native_manifests_and_unchanged_widgets(env):  # noqa: F811
    app, client, Session, admin, _ = env
    _insert(Session, admin)
    app.dependency_overrides[get_current_user_optional] = lambda: None
    body = client.get("/v1/schemas/widgets").json()
    assert body["widgets"] == widget_json_schemas()
    assert len(body["manifests"]) == 30
    assert body["manifests"]["map"] == native_manifests()["map"].model_dump(mode="json")


def test_authenticated_sees_its_tenant_extension_manifest(env):  # noqa: F811
    app, client, Session, admin, _ = env
    _insert(Session, admin)
    _as(app, admin)
    body = client.get("/v1/schemas/widgets").json()
    assert set(body["manifests"]) == set(native_manifests()) | {"acme.gauge"}
    assert body["widgets"] == widget_json_schemas({"acme.gauge": PROPS})


def test_openapi_carries_component_manifest_marked_alpha():
    from app.main import create_app

    spec = create_app().openapi()
    schemas = spec["components"]["schemas"]
    assert "ComponentManifest" in schemas
    manifests = schemas["WidgetSchemasRead"]["properties"]["manifests"]
    assert manifests["x-experimental"] is True
    assert manifests["x-stability-level"] == "alpha"


def test_mcp_resource_publishes_native_manifests(core_db):
    from app.db import make_engine, make_session_factory
    from app.mcp.server import create_mcp_server

    server = create_mcp_server("http://test", make_session_factory(make_engine(core_db)))
    contents = list(asyncio.run(server.read_resource("schema://widgets")))
    body = json.loads(contents[0].content)
    assert body["widgets"] == widget_json_schemas()
    assert body["manifests"] == {
        t: m.model_dump(mode="json") for t, m in native_manifests().items()
    }
