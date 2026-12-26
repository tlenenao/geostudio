# SPDX-License-Identifier: Apache-2.0
"""REV-423 : OIDC Back-Channel Logout 1.0. Keycloak POSTe un `logout_token` quand une session
prend fin hors du shell (console, autre client) ; le cœur applique la même révocation que
`POST /me/sign-out` : `users.tokens_valid_after`, lu par `reject_token_issued_before_sign_out`
(REST et /mcp). Les clés d'API et jetons d'export ne sont pas concernés (comme à la déconnexion)."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth import dependency
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.observability import security_event
from app.settings import get_settings
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User

EVENT = "http://schemas.openid.net/event/backchannel-logout"
# Un logout token vit quelques secondes ; sans `exp` imposé par l'IdP, `iat` borne le rejeu.
MAX_AGE_SECONDS = 300
_HEADERS = {"Cache-Control": "no-store"}  # exigé par la spécification


def refuse(reason: str) -> ApiError:
    security_event("auth.backchannel_logoutrefused", reason=reason)
    return ApiError(400, ErrorCode.INVALID_TOKEN, "invalid logout token", headers=_HEADERS)


def validate_logout_token(token: str) -> dict[str, Any]:
    """Claims d'un logout token valide (§2.4 et §2.6 de la spécification), sinon ApiError 400."""
    s = get_settings()
    audiences = [a.strip() for a in s.core_oidc_backchannel_audiences.split(",") if a.strip()]
    try:
        key = dependency._jwks_client().get_signing_key_from_jwt(token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=audiences,
            issuer=s.required("core_oidc_issuer"),
            options={"require": ["iss", "aud", "iat", "jti", "events"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise ApiError(
            503,
            ErrorCode.IDENTITY_PROVIDER_UNREACHABLE,
            "identity provider unreachable",
            headers=_HEADERS,
        ) from exc
    except jwt.PyJWTError as exc:  # inclut PyJWKClientError (clé inconnue)
        raise refuse(type(exc).__name__) from exc
    events = claims["events"]
    if not isinstance(events, dict) or EVENT not in events:
        raise refuse("events")
    if "nonce" in claims:  # interdit : un ID Token ne doit pas passer pour un logout token
        raise refuse("nonce")
    if not isinstance(claims["iat"], int | float) or time.time() - claims["iat"] > MAX_AGE_SECONDS:
        raise refuse("iat")
    # `sid` seul ne suffit pas : le cœur ne tient pas de table de sessions Keycloak, il ne
    # saurait pas à quel utilisateur appliquer la révocation (Keycloak joint toujours `sub`).
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise refuse("sub")
    return claims


def revoke_subject(session: Session, claims: dict[str, Any]) -> bool:
    """Pose la date « jetons émis avant » du sujet. False si rien n'est à révoquer (sujet inconnu,
    jeton rejoué, déconnexion plus récente déjà posée) : 200 selon la spécification."""
    tenant = get_or_create_default_tenant(session)
    user = session.scalar(
        select(User).where(User.tenant_id == tenant.id, User.oidc_sub == claims["sub"])
    )
    if user is None:
        return False
    # Heure d'émission, pas de réception : une session rouverte entre les deux survit (#356).
    # +1 s : `iat` est à la seconde, un jeton émis la même seconde est révoqué aussi.
    cutoff = datetime.fromtimestamp(int(claims["iat"]), UTC).replace(tzinfo=None)
    cutoff += timedelta(seconds=1)
    if user.tokens_valid_after is not None and user.tokens_valid_after >= cutoff:
        return False
    user.tokens_valid_after = cutoff
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=None,
        actor_kind="system",
        action="user.backchannel_logout",
        object_type="user",
        object_id=user.id,
    )
    return True
