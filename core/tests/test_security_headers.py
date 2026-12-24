# SPDX-License-Identifier: Apache-2.0
"""REV-432/REV-441 : en-têtes posés par le cœur lui-même (Helm : l'Ingress du cœur n'a pas de
Traefik devant lui) et `Cache-Control: no-store` par défaut sur les réponses authentifiées."""

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from app.bootstrap.security_headers import SecurityHeadersMiddleware


def _client(base_url: str = "http://testserver") -> TestClient:
    app = FastAPI()

    @app.get("/v1/plain")
    def plain() -> dict:
        return {}

    @app.get("/v1/cached")
    def cached() -> Response:
        return Response(b"x", headers={"Cache-Control": "private, max-age=3600"})

    app.add_middleware(SecurityHeadersMiddleware)
    return TestClient(app, base_url=base_url)


def test_authenticated_response_without_cache_header_is_no_store():
    for headers in ({"Authorization": "Bearer t"}, {"X-Share-Link-Token": "s"}):
        r = _client().get("/v1/plain", headers=headers)
        assert r.headers["cache-control"] == "no-store", headers


def test_explicit_cache_header_and_anonymous_responses_are_untouched():
    c = _client()
    assert c.get("/v1/cached", headers={"Authorization": "Bearer t"}).headers["cache-control"] == (
        "private, max-age=3600"
    )
    assert "cache-control" not in c.get("/v1/plain").headers


def test_baseline_headers_on_every_response_and_hsts_only_over_https():
    r = _client().get("/v1/plain")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "strict-transport-security" not in r.headers
    r = _client("https://testserver").get("/v1/plain")
    assert r.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
