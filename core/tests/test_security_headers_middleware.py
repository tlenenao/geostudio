# SPDX-License-Identifier: Apache-2.0
"""REV-432/REV-441 : en-têtes de sécurité posés par le cœur lui-même (Helm n'a pas de Traefik
devant le cœur) et `Cache-Control: no-store` par défaut sur les réponses /v1 authentifiées."""

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.bootstrap.middleware import SecurityHeadersMiddleware


def _plain(request):
    return PlainTextResponse("ok")


def _cached(request):
    return PlainTextResponse("ok", headers={"Cache-Control": "public, max-age=300"})


def _framed(request):
    return PlainTextResponse("ok", headers={"X-Frame-Options": "SAMEORIGIN"})


_routes = [
    Route("/v1/plain", _plain),
    Route("/v1/cached", _cached),
    Route("/v1/framed", _framed),
    Route("/health", _plain),
]


def _client(base_url: str = "http://testserver") -> TestClient:
    return TestClient(SecurityHeadersMiddleware(Starlette(routes=_routes)), base_url=base_url)


def test_baseline_headers_on_every_response():
    r = _client().get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "strict-transport-security" not in r.headers  # HTTP en clair : jamais de HSTS


def test_hsts_with_subdomains_over_https():
    r = _client("https://testserver").get("/health")
    assert r.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_explicit_route_headers_win():
    r = _client().get("/v1/framed")
    assert r.headers.get_list("x-frame-options") == ["SAMEORIGIN"]


def test_authenticated_v1_response_defaults_to_no_store():
    for header in ("Authorization", "X-Share-Link-Token"):
        r = _client().get("/v1/plain", headers={header: "t"})
        assert r.headers["cache-control"] == "no-store", header


def test_explicit_cache_control_and_anonymous_requests_are_untouched():
    c = _client()
    cached = c.get("/v1/cached", headers={"Authorization": "Bearer t"})
    assert cached.headers.get_list("cache-control") == ["public, max-age=300"]
    assert "cache-control" not in c.get("/v1/plain").headers
    assert "cache-control" not in c.get("/health", headers={"Authorization": "Bearer t"}).headers
