# SPDX-License-Identifier: Apache-2.0
from functools import lru_cache

import anyio
import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.jwks import make_jwks_client
from app.ratelimit.limiter import remember_verified_caller
from app.settings import get_settings
from app.tenants.repository import DEFAULT_TENANT_SLUG


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    # Même client borné que app.auth.dependency (app.jwks, SEC-07) ; URL et cache locaux.
    s = get_settings()
    issuer = s.required("core_oidc_issuer")
    jwks_url = s.core_oidc_jwks_url or f"{issuer}/protocol/openid-connect/certs"
    return make_jwks_client(jwks_url)


class KeycloakTokenVerifier(TokenVerifier):
    """Validates MCP bearer tokens against CORE_MCP_AUDIENCE — a distinct
    audience from CORE_OIDC_AUDIENCE, so a token valid for the shell's REST
    API is never valid here, and vice versa."""

    async def verify_token(self, token: str) -> AccessToken | None:
        s = get_settings()
        issuer = s.required("core_oidc_issuer")
        audience = s.core_mcp_audience
        try:
            # PyJWKClient fait une requête HTTP synchrone (rafraîchissement JWKS) : hors boucle.
            signing_key = await anyio.to_thread.run_sync(
                _jwks_client().get_signing_key_from_jwt, token
            )
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=audience,
                issuer=issuer,
                # REV-457 : jeton signé sans `sub` (client sans scope `basic`) = 401, pas KeyError.
                options={"require": ["sub"]},
            )
        except jwt.PyJWTError:
            return None

        # /mcp ne passe pas par get_current_user : sans cela, tout le loopback du copilote
        # (et les agents MCP derrière un NAT) partagerait un seul seau d'IP (SEC-07).
        # Z06 : tenant unique de l'instance (get_current_user le résout de même), pour le plafond
        # agrégé du tenant. REV-404 : écriture Postgres possible (registre partagé) -> hors boucle.
        await anyio.to_thread.run_sync(
            remember_verified_caller,
            f"Bearer {token}",
            f"mcp:{claims['sub']}",
            DEFAULT_TENANT_SLUG,
        )
        return AccessToken(
            token=token,
            client_id=claims.get("azp", "unknown"),
            scopes=claims.get("scope", "").split() if claims.get("scope") else [],
            expires_at=claims.get("exp"),
            resource=audience,
            subject=claims["sub"],
            claims=claims,
        )


class MockTokenVerifier(TokenVerifier):
    """Dev/CI verifier: never contacts Keycloak, always resolves the same
    fixed identity — mirrors get_current_user's CORE_AUTH_MODE=mock branch
    (same mock-sub/mockuser convention)."""

    async def verify_token(self, token: str) -> AccessToken | None:
        return AccessToken(
            token=token,
            client_id="mock-client",
            # même portée que le copilote réel (GEO-05) : le dev et l'E2E mock écrivent
            scopes=["mcp:write"],
            expires_at=None,
            resource=get_settings().core_mcp_audience,
            subject="mock-sub",
            claims={
                "sub": "mock-sub",
                "preferred_username": "mockuser",
                "given_name": "Mock",
                "family_name": "User",
                "amr": ["otp"],  # mock-sub est admin : même second facteur qu'un vrai jeton (S05)
            },
        )


def get_token_verifier() -> TokenVerifier:
    if get_settings().core_auth_mode == "mock":
        return MockTokenVerifier()
    return KeycloakTokenVerifier()
