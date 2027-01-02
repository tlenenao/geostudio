# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : create_app découpé sans changer une seule route ni l'ordre des middlewares ;
plafond de corps par défaut ; QDC-24 : titre du contrat."""

import inspect
import json
import os
import pathlib

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

DATA = pathlib.Path(__file__).parent / "data/route_table.json"

# Toutes les gardes de montage allumées + S3 configuré : chaque branche conditionnelle de
# `include_routers`/`override_dependencies` laisse une trace dans l'instantané.
ALL_ON_ENV = {
    "S3_ENDPOINT_URL": "http://localhost:9000",
    "S3_ACCESS_KEY": "snapshot",
    "S3_SECRET_KEY": "snapshot",
    "CORE_CORS_ALLOWED_ORIGINS": "http://localhost:8300",
}


def _name(obj) -> str:
    return f"{getattr(obj, '__module__', '')}.{getattr(obj, '__qualname__', repr(obj))}"


def snapshot(app) -> dict:
    """Routes effectives (FastAPI >= 0.130 n'aplatit plus les routeurs inclus dans
    `app.routes`), middlewares du plus externe au plus interne, handlers d'exception et
    surcharges de dépendances."""
    routes = sorted(
        {
            (ctx.path or "", ",".join(sorted(ctx.methods or [])), ctx.name or "")
            for ctx in iter_route_contexts(app.routes)
        }
    )
    middleware = []
    for m in app.user_middleware:
        dispatch = m.kwargs.get("dispatch")
        middleware.append(m.cls.__name__ + (f":{dispatch.__name__}" if dispatch else ""))
    return {
        "routes": [list(r) for r in routes],
        "middleware": middleware,
        "exception_handlers": sorted(_name(k) for k in app.exception_handlers),
        "dependency_overrides": sorted(_name(k) for k in app.dependency_overrides),
    }


def build_snapshots() -> dict:
    """Appelé AVANT le découpage pour figer `tests/data/route_table.json`."""
    from app.main import create_app
    from app.settings import reset_settings
    from scripts.export_openapi import contract_env

    default = snapshot(create_app())
    saved = {k: os.environ.get(k) for k in ALL_ON_ENV}
    os.environ.update(ALL_ON_ENV)
    try:
        with contract_env():
            all_on = snapshot(create_app())
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        reset_settings()
    return {"default": default, "all_on": all_on}


def _app():
    from app.main import create_app

    return create_app()


@pytest.mark.postgis
def test_routes_middleware_and_wiring_are_unchanged(core_db, monkeypatch):
    expected = json.loads(DATA.read_text())
    assert snapshot(_app()) == expected["default"]
    for k, v in ALL_ON_ENV.items():
        monkeypatch.setenv(k, v)
    from scripts.export_openapi import contract_env

    with contract_env():
        assert snapshot(_app()) == expected["all_on"]


def test_create_app_is_short():
    from app import main

    assert len(inspect.getsource(main.create_app).splitlines()) <= 120


@pytest.mark.postgis
def test_default_body_cap_applies_to_any_v1_write(core_db):
    client = TestClient(_app())
    for method in ("POST", "PUT", "PATCH"):
        r = client.request(
            method,
            "/v1/items",
            content=b"{}",
            headers={"Content-Length": str(40 * 1024 * 1024), "Authorization": "Bearer t"},
        )
        assert r.status_code == 413, method
        assert r.headers["content-type"].startswith("application/problem+json")
        assert r.json()["code"] == "body_too_large"


@pytest.mark.postgis
def test_outermost_middleware_wraps_the_inner_guards(core_db):
    """Starlette : le dernier `add_middleware` est le plus externe. RequestId est ajouté après
    les gardes `@app.middleware` : leur 413 porte donc X-Request-ID (AUD-040)."""
    client = TestClient(_app())
    r = client.post("/v1/items", content=b"{}", headers={"Content-Length": str(40 * 1024 * 1024)})
    assert r.status_code == 413
    assert r.headers.get("x-request-id")
    # REV-432 : en-têtes de sécurité du cœur posés aussi sur les refus des gardes.
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.postgis
def test_default_body_cap_spares_small_and_chunked_writes(core_db):
    """Pas de 411 pour le défaut (clients chunked) ; une écriture sous le plafond passe le
    middleware (la route répond, quoi qu'elle réponde)."""
    client = TestClient(_app())
    small = client.patch(
        "/v1/items/nope", content=b"{}", headers={"Content-Type": "application/json"}
    )
    chunked = client.patch("/v1/items/nope", content=iter([b"{}"]))
    assert "content-length" not in chunked.request.headers
    for r in (small, chunked):
        assert r.status_code not in (411, 413)


@pytest.mark.postgis
def test_dedicated_caps_still_win_over_the_default(core_db):
    client = TestClient(_app())
    r = client.put("/v1/configs/x", content=b"{}", headers={"Content-Length": str(6 * 1024 * 1024)})
    assert r.status_code == 413
    assert "config too large" in r.json()["detail"]


@pytest.mark.postgis
def test_openapi_title_is_the_product_name(core_db):
    assert _app().openapi()["info"]["title"] == "GeoStudio API"


@pytest.mark.postgis
def test_default_body_cap_applies_to_mcp(core_db):
    """REV-589 t24 : /mcp n'avait aucun plafond de corps."""
    r = TestClient(_app()).post("/mcp", content=b"{}", headers={"Content-Length": "41943040"})
    assert r.status_code == 413 and r.json()["code"] == "body_too_large"


def test_unicode_digit_content_length_is_ignored_not_a_crash():
    """REV-589 t24 : `isdigit()` accepte « ² », `int()` la refuse (ValueError avant correctif)."""
    from starlette.requests import Request

    from app.bootstrap.middleware import _default_cap_exceeded

    scope = {"type": "http", "method": "POST", "path": "/v1/items", "query_string": b""}
    bad = Request({**scope, "headers": [(b"content-length", "²".encode("latin-1"))]})
    assert _default_cap_exceeded(bad) is False


@pytest.mark.postgis
@pytest.mark.parametrize("method,path", [("POST", "/v1/collections"), ("PATCH", "/v1/items/nope")])
def test_body_cap_holds_without_content_length(core_db, monkeypatch, method, path):
    """#396 : le plafond se mesure sur les octets reçus, pas sur la longueur annoncée."""
    monkeypatch.setattr("app.bootstrap.middleware.DEFAULT_MAX_BODY_BYTES", 1024)
    client = TestClient(_app())
    r = client.request(
        method,
        path,
        content=iter([b'{"a":"', b"x" * 4096, b'"}']),
        headers={"Content-Type": "application/json"},
    )
    assert "content-length" not in r.request.headers
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "body_too_large"
