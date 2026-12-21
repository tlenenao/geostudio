# SPDX-License-Identifier: Apache-2.0
"""SEC-07 : un jeton forgé (kid inconnu) ou un Keycloak en panne ne transforme pas chaque
requête en appel réseau vers l'IdP."""

import json
import urllib.error

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import jwks_client as jwks_module

from app import jwks


class _Response:
    def __init__(self, body: dict):
        self._body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, *args):
        return self._body


def _jwks_payload() -> dict:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update(kid="k1", use="sig", alg="RS256")
    return {"keys": [jwk]}


def _patch_opener(monkeypatch, handler):
    # PyJWT 2.15.1 passe par build_opener().open(req, timeout=...), pas urlopen.
    class _Opener:
        def open(self, req, timeout=None):
            return handler(timeout)

    monkeypatch.setattr(jwks_module.urllib.request, "build_opener", lambda *a, **k: _Opener())


def test_unknown_kids_trigger_no_refetch_inside_the_cooldown(monkeypatch):
    calls = []
    payload = _jwks_payload()

    def ok(timeout):
        calls.append(timeout)
        return _Response(payload)

    _patch_opener(monkeypatch, ok)
    client = jwks.make_jwks_client("https://idp.example/certs")
    assert client.get_signing_key("k1").key_id == "k1"
    for i in range(20):
        with pytest.raises(jwt.PyJWKClientError):
            client.get_signing_key(f"forged-{i}")
    assert calls == [jwks.JWKS_TIMEOUT_S]


def test_a_down_idp_is_retried_at_most_once_per_backoff(monkeypatch):
    calls = []

    def failing(timeout):
        calls.append(1)
        raise urllib.error.URLError("down")

    _patch_opener(monkeypatch, failing)
    client = jwks.make_jwks_client("https://idp.example/certs")
    for _ in range(10):
        with pytest.raises(jwt.PyJWKClientConnectionError):
            client.get_signing_key("k1")
    assert len(calls) == 1


def test_the_three_oidc_surfaces_share_the_bounded_client(monkeypatch):
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://idp.example/realms/geostudio")
    from app.auth import dependency
    from app.copilot import mcp_token
    from app.mcp import auth as mcp_auth

    for module in (dependency, mcp_auth, mcp_token):
        module._jwks_client.cache_clear()
        assert isinstance(module._jwks_client(), jwks.BoundedJWKClient), module.__name__
        module._jwks_client.cache_clear()
