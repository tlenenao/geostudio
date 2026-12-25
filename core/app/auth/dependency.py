# SPDX-License-Identifier: Apache-2.0
from collections.abc import Callable
from datetime import UTC
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app import observability
from app.apikeys import service as api_key_service
from app.auth.export_tokens import ExportTokenError, decode_export_token, is_export_token
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.jwks import make_jwks_client
from app.ratelimit.limiter import remember_verified_caller
from app.roles.privileges import Privilege
from app.roles.repository import get_role
from app.settings import get_settings
from app.sharing.claim_sync import apply_from_token_claims
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user


def _mock_mode() -> bool:
    return get_settings().core_auth_mode == "mock"


def reject_mock_outside_development() -> None:
    """Appelée une fois au démarrage (create_app()), pas par requête —
    contrairement à _mock_mode() ci-dessus. C6 (revue de projet 2026-08-20) :
    CORE_AUTH_MODE=mock donne bootstrap_admin=True à quiconque présente un
    Bearer non vide (cf. get_current_user plus bas), sans aucune vérification
    d'environnement jusqu'ici. CORE_ENV=development est un marqueur explicite,
    pas une valeur par défaut sûre — un déploiement qui omet CORE_ENV ET met
    CORE_AUTH_MODE=mock est traité comme une erreur de configuration,
    jamais comme "sans doute du dev"."""
    if _mock_mode() and get_settings().core_env != "development":
        raise RuntimeError("CORE_AUTH_MODE=mock requires CORE_ENV=development")


def is_read_only_mode() -> bool:
    """CORE_READ_ONLY_MODE (mode démo, SP-9) — lu à chaque appel, sans cache,
    même convention que _mock_mode() ci-dessus : les tests basculent le mode
    via monkeypatch sans recréer l'app."""
    return get_settings().core_read_only_mode


def is_etl_enabled() -> bool:
    """CORE_ETL_ENABLED (SP-15a) — capacité instance-wide optionnelle, même
    convention que is_read_only_mode : lue à chaque appel, sans cache, pour
    que les tests basculent via monkeypatch sans recréer l'app. Défaut
    false : une instance qui monte en version ne voit rien de nouveau tant
    qu'elle n'a pas explicitement activé la capacité (cf. design SP-15a §3)."""
    return get_settings().core_etl_enabled


def is_pipeline_file_io_enabled() -> bool:
    """CORE_PIPELINE_FILE_IO_ENABLED (design desktop-etl §3) — capacité
    instance-wide optionnelle, même convention que is_etl_enabled : lue à
    chaque appel, sans cache. Défaut false : reader.file/writer.file font de
    l'accès disque arbitraire (chemin choisi par l'auteur du pipeline), un
    risque de traversée de chemin inacceptable sur un cœur hébergé
    multi-tenant — le futur sidecar desktop (poste mono-utilisateur, design
    §1) l'activera dans son propre environnement, jamais par défaut ici."""
    return get_settings().core_pipeline_file_io_enabled


def is_pipeline_experimental_ops_enabled() -> bool:
    """CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED (lot 9, release v0.2.0) — capacité
    instance-wide optionnelle, même convention que is_etl_enabled : lue à chaque
    appel, sans cache. Défaut false : les op de pipeline qui parlent à un service
    tiers sans jamais avoir été rejouées contre le vrai service (cf.
    docs/revue/2026-10-16-ops-experimentales.md) sont masquées du catalogue et
    refusées à l'écriture comme à l'exécution."""
    return get_settings().core_pipeline_experimental_ops_enabled


def is_export_enabled() -> bool:
    """CORE_EXPORT_ENABLED (SP-17a) — capacité instance-wide optionnelle,
    même convention que is_etl_enabled : lue à chaque appel, sans cache.
    Défaut false : le worker Playwright/export-worker n'est jamais requis
    pour faire tourner le reste de la plateforme."""
    return get_settings().core_export_enabled


def is_appexport_enabled() -> bool:
    """CORE_APPEXPORT_ENABLED (SP-18a) — capacité instance-wide optionnelle,
    même convention que is_export_enabled : lue à chaque appel, sans cache.
    Défaut false : construire un bundle statique d'app exige le runtime
    export prébâti (deploy/appexport-runtime-builder), jamais requis pour le
    reste de la plateforme."""
    return get_settings().core_appexport_enabled


def is_tileset3d_enabled() -> bool:
    """CORE_TILESET3D_ENABLED — capacité instance-wide optionnelle, même
    convention que is_export_enabled : lue à chaque appel, sans cache.
    Défaut false : une instance qui monte en version ne provisionne rien de
    nouveau (bucket S3 dédié, route proxy) tant qu'elle n'a pas explicitement
    activé la capacité (design hébergement tileset3d §6)."""
    return get_settings().core_tileset3d_enabled


def is_raster_enabled() -> bool:
    """CORE_RASTER_ENABLED (ARC-33, ADR 0024) — capacité instance-wide optionnelle :
    bucket raster, file `raster`, proxy de tuiles TiTiler. Défaut false."""
    return get_settings().core_raster_enabled


def is_routing_enabled() -> bool:
    """Routage Valhalla (ARC-34, ADR 0025) configuré : CORE_ROUTING_URL non vide. Sinon les
    routes /v1/routing/* répondent 503 ; le shell masque les surfaces qui en dépendent."""
    return bool(get_settings().core_routing_url.strip())


def is_external_basemaps_enabled() -> bool:
    """AUD-122 : fonds de carte tiers (MapLibre démo, Carto, IGN Géoplateforme) proposés.
    `false` = déploiement souverain/air-gapped : fond vierge local par défaut, fonds tiers
    masqués dans le shell. Défaut `true` (comportement historique)."""
    return get_settings().core_external_basemaps_enabled


def is_terrain3d_enabled() -> bool:
    """CORE_TERRAIN3D_ENABLED — capacité instance-wide optionnelle, même
    convention que is_tileset3d_enabled : lue à chaque appel, sans cache.
    Défaut false : une instance qui monte en version ne provisionne rien de
    nouveau (bucket S3 dédié, dépendances rasterio/rio-cogeo côté worker,
    route proxy) tant qu'elle n'a pas explicitement activé la capacité
    (design terrain hébergé §6)."""
    return get_settings().core_terrain3d_enabled


def is_copilot_enabled() -> bool:
    """CORE_LLM_PROVIDER (SP-20) — contrairement aux autres capacités
    instance-wide ci-dessus (is_etl_enabled et consorts), ce n'est pas un
    booléen dédié : le copilote est actif dès qu'un fournisseur LLM est
    configuré, quelle que soit sa valeur (CORE_LLM_PROVIDER=openai, ou
    toute chaîne non vide). Lue à chaque appel, sans cache, même
    convention que is_read_only_mode ci-dessus.

    Éteint en mode démo lecture-seule (I6 de la revue de projet
    2026-08-20) : les écritures y sont déjà bloquées par les outils MCP,
    mais chaque tour consomme jusqu'à 6 appels LLM payés par l'opérateur —
    un visiteur anonyme pouvait donc brûler son budget d'API. Renvoyer
    False ici coupe d'un coup le montage du routeur (main.py) et le
    panneau côté shell (copilotEnabled sur GET /instance)."""
    return bool(get_settings().core_llm_provider) and not is_read_only_mode()


def is_admin_tools_enabled() -> bool:
    """CORE_ADMIN_TOOLS_ENABLED — capacité instance-wide optionnelle, même
    convention que is_tileset3d_enabled : lue à chaque appel, sans cache.
    Défaut false : les trois routes /admin-tools/* ne sont montées que si
    l'opérateur a explicitement activé la capacité (design URLs admin §3)."""
    return get_settings().core_admin_tools_enabled


def is_quotas_enabled() -> bool:
    """CORE_QUOTAS_ENABLED (SP-58) — capacité instance-wide optionnelle,
    même convention que is_admin_tools_enabled : lue à chaque appel, sans
    cache. Défaut false : une instance qui monte en version n'applique
    aucune limite tant qu'elle n'a pas explicitement activé la capacité
    (design SP-58 §3.1)."""
    return get_settings().core_quotas_enabled


def reject_admin_tools_without_secret() -> None:
    """Appelée une fois au démarrage (create_app()), même patron que
    reject_mock_outside_development() ci-dessus : échec rapide et lisible
    plutôt qu'un 500 opaque au premier appel. jwt.encode(claims, "") lève
    InvalidKeyError("HMAC key must not be empty.") — non attrapé par
    app.admin_tools.routes, ce qui ferait déjà échouer POST
    /admin-tools/launch/{tool} en pratique (fail-closed, pas exploitable),
    mais sans rien dire à l'opérateur sur la cause. CORE_ADMIN_TOOLS_ENABLED
    activé sans secret réglé est exactement l'état que .env.example invite
    par défaut (CORE_ADMIN_TOOLS_TOKEN_SECRET vide)."""
    if is_admin_tools_enabled() and not get_settings().core_admin_tools_token_secret:
        raise RuntimeError(
            "CORE_ADMIN_TOOLS_ENABLED=true requires a non-empty CORE_ADMIN_TOOLS_TOKEN_SECRET"
        )


def admin_subs() -> set[str]:
    """OIDC subs à promouvoir admin au prochain get_or_create_user (source de
    vérité de CORE_ADMIN_SUBS — utilisée par le chemin REST ci-dessous ET par
    le chemin MCP, app.mcp.tools._resolve_actor)."""
    raw = get_settings().core_admin_subs
    return {s.strip() for s in raw.split(",") if s.strip()}


def analyst_subs() -> set[str]:
    """OIDC subs à promouvoir analyste au prochain get_or_create_user
    (source de vérité de CORE_ANALYST_SUBS) — miroir de admin_subs()."""
    raw = get_settings().core_analyst_subs
    return {s.strip() for s in raw.split(",") if s.strip()}


# S05/REV-419 : valeurs RFC 8176 d'un second facteur. `acr` n'est pas retenu : Keycloak le fixe à
# 1, ou 0 sur reprise de session SSO, quel que soit l'OTP (vérifié sur 26.8.2). `amr` (mappeur du
# scope `acr`, référence posée sur les formulaires OTP du realm) nomme l'OTP saisi, pendant
# `default.reference.maxAge` secondes (0 par défaut ; 36000 posé par le realm et common.sh).
_SECOND_FACTOR_AMR = frozenset({"otp", "mfa"})


# Privilèges d'administration hors préfixe `admin.` : réglages d'instance, purge de tenant.
_ADMIN_TIER_PRIVILEGES = frozenset(
    {Privilege.SETTINGS_INSTANCE_MANAGE.value, Privilege.COMPLIANCE_MANAGE.value}
)


def _administers(session: Session, user: User) -> bool:
    """`is_admin` OU un rôle (sur mesure compris) portant un privilège d'administration :
    set_user_role ne pose `is_admin` que pour le slug `admin` (revue S05)."""
    if user.is_admin:
        return True
    role = get_role(session, tenant_id=user.tenant_id, role_id=user.role_id)
    return role is not None and any(
        p.startswith("admin.") or p in _ADMIN_TIER_PRIVILEGES for p in role.privileges
    )


def require_second_factor_for_admin(session: Session, user: User, claims: dict[str, Any]) -> None:
    """Un administrateur n'agit que par un jeton qui prouve un second facteur (ASVS V6.3.3)."""
    amr = claims.get("amr")
    proven = isinstance(amr, list) and any(
        isinstance(m, str) and m in _SECOND_FACTOR_AMR for m in amr
    )
    if not proven and _administers(session, user):
        raise ApiError(
            403,
            ErrorCode.SECOND_FACTOR_REQUIRED,
            "second factor required for administrators: set up a one-time code in your account,"
            " then sign in again",
        )


def reject_token_issued_before_sign_out(user: User, claims: dict[str, Any]) -> None:
    """REV-423 (ASVS V7.4.1) : un jeton émis avant la dernière déconnexion ne vaut plus,
    même s'il n'a pas expiré. Sans `iat`, l'antériorité ne peut être exclue : refusé."""
    cutoff = user.tokens_valid_after
    if cutoff is None:
        return
    iat = claims.get("iat")
    if not isinstance(iat, int | float) or iat < cutoff.replace(tzinfo=UTC).timestamp():
        raise ApiError(401, ErrorCode.INVALID_TOKEN, "invalid token")


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    s = get_settings()
    issuer = s.required("core_oidc_issuer")
    jwks_url = s.core_oidc_jwks_url or f"{issuer}/protocol/openid-connect/certs"
    return make_jwks_client(jwks_url)


_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_READ_POST_MARK = "__gs_read_post__"


def read_post[F: Callable[..., Any]](endpoint: F) -> F:
    """Route POST qui ne fait que LIRE (corps de requête trop riche pour un GET :
    agrégat, recherche). Autorisation explicite, route par route : le jeton
    d'export (rendu PDF des widgets) et la clé d'API en lecture seule peuvent
    l'appeler ; toute autre écriture leur reste refusée (C1 revue SP-L2)."""
    setattr(endpoint, _READ_POST_MARK, True)
    return endpoint


def _is_read(request: Request | None) -> bool:
    if request is None:  # appel direct sans requête (tests) = lecture
        return True
    if request.method in _READ_METHODS:
        return True
    endpoint = request.scope.get("endpoint")
    return request.method == "POST" and bool(getattr(endpoint, _READ_POST_MARK, False))


def forbid_api_key(authorization: str = Header(default="", include_in_schema=False)) -> None:
    """Route réservée à une session interactive : une clé ne gère ni clés (elle
    survivrait à sa propre révocation), ni effacement, liens de partage, jetons
    webhook ou rôles (AUD-094)."""
    if api_key_service.is_api_key(authorization.removeprefix("Bearer ")):
        raise ApiError(403, ErrorCode.NOT_ALLOWED_WITH_AN_API_KEY, "not allowed with an api key")


def get_current_user(
    request: Request = None,  # type: ignore[assignment]  # injecté par FastAPI
    authorization: str = Header(default="", include_in_schema=False),
    session: Session = Depends(get_session, scope="function"),
) -> User:
    # Appel direct sans requête (tests) = lecture ; FastAPI injecte toujours la requête.
    user = _resolve_current_user(authorization, session, is_read=_is_read(request))
    observability.tag_current_span_with_user(user)  # AUD-040
    # SEC-07 : le limiteur comptera désormais ce jeton sur son utilisateur — Z06 : une clé d'API
    # sur elle-même ET sur son créateur, et tout appelant vérifié sur le plafond de son tenant.
    # Pas en mode mock (tout jeton y vaut mockuser : un seul budget pour tous les tests), sauf
    # une vraie clé.
    if user.api_key_id is not None:
        remember_verified_caller(
            authorization, f"apikey:{user.api_key_id}", user.tenant_id, owner=user.id
        )
    elif not _mock_mode():
        remember_verified_caller(authorization, user.id, user.tenant_id)
    return user


def _resolve_current_user(authorization: str, session: Session, *, is_read: bool) -> User:
    # REV-012 : la résolution du tenant (get_or_create_default_tenant peut
    # INSÉRER une ligne) ne doit se produire qu'après ce contrôle — sinon
    # toute requête non authentifiée sur une route protégée déclenche un
    # accès base avant même son 401. Les trois branches ci-dessous
    # (mock/jeton d'export/OIDC) sont toutes en aval de ce contrôle.
    if not authorization.startswith("Bearer "):
        raise ApiError(401, ErrorCode.MISSING_BEARER_TOKEN, "missing bearer token")
    token = authorization.removeprefix("Bearer ")

    tenant = get_or_create_default_tenant(session)

    # ARC-06 (ADR 0016) : clé d'API de service. Résout vers son créateur — mêmes
    # rôle/partages que lui, donc même porte can()/require_privilege en aval.
    # Avant la branche mock : en mock tout Bearer est accepté, la clé serait
    # sinon intestable ; un jeton "gsk_" invalide reste un 401 dans tous les modes.
    if api_key_service.is_api_key(token):
        api_user = api_key_service.authenticate(session, token=token, tenant_id=tenant.id)
        if api_user is None:
            raise ApiError(401, ErrorCode.INVALID_API_KEY, "invalid api key")
        if api_user.api_key_read_only and not is_read:  # AUD-091
            raise ApiError(403, ErrorCode.READ_ONLY_API_KEY, "read-only api key")
        return api_user

    if _mock_mode():
        return get_or_create_user(
            session,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
            bootstrap_admin=True,
            bootstrap_analyst=True,
        )

    if is_export_token(token):
        try:
            claims = decode_export_token(token)
        except ExportTokenError as exc:
            raise ApiError(401, ErrorCode.INVALID_EXPORT_TOKEN, "invalid export token") from exc
        if claims.tenant_id != tenant.id:
            raise ApiError(401, ErrorCode.INVALID_EXPORT_TOKEN, "invalid export token")
        # AUD-024 : un jeton d'export ne fait que lire (GET, ou POST marqué @read_post).
        if not is_read:
            raise ApiError(403, ErrorCode.EXPORT_TOKEN_IS_READ_ONLY, "export token is read-only")
        user = session.get(User, claims.user_id)
        if user is None or not user.is_active:  # AUD-094, SEC-05
            raise ApiError(401, ErrorCode.INVALID_EXPORT_TOKEN, "invalid export token")
        return user

    try:
        signing_key = _jwks_client().get_signing_key_from_jwt(token)
        # Nommée séparément de `claims` (ExportTokenClaims, branche ci-dessus)
        # : type distinct (dict brut du JWT OIDC), les deux branches sont
        # mutuellement exclusives mais réutiliser le même nom forçait un seul
        # type sur toute la fonction.
        oidc_claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=get_settings().required("core_oidc_audience"),
            issuer=get_settings().required("core_oidc_issuer"),
            # REV-457 : jeton signé sans `sub` (client sans scope `basic`) = 401, pas KeyError.
            options={"require": ["sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise ApiError(
            503, ErrorCode.IDENTITY_PROVIDER_UNREACHABLE, "identity provider unreachable"
        ) from exc
    except jwt.PyJWKClientError as exc:
        raise ApiError(401, ErrorCode.INVALID_TOKEN, "invalid token") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(401, ErrorCode.INVALID_TOKEN, "invalid token") from exc

    user = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub=oidc_claims["sub"],
        username=oidc_claims.get("preferred_username", oidc_claims["sub"]),
        email=oidc_claims.get("email"),
        first_name=oidc_claims.get("given_name", ""),
        last_name=oidc_claims.get("family_name", ""),
        bootstrap_admin=oidc_claims["sub"] in admin_subs(),
        bootstrap_analyst=oidc_claims["sub"] in analyst_subs(),
        locale=oidc_claims.get("locale"),
    )
    reject_token_issued_before_sign_out(user, oidc_claims)
    require_second_factor_for_admin(session, user, oidc_claims)
    # ARC-24 (ADR 0022) : appartenances alimentées par les claims, additif, jamais bloquant.
    apply_from_token_claims(session, tenant_id=tenant.id, user_id=user.id, claims=oidc_claims)
    return user


def get_current_user_optional(
    request: Request = None,  # type: ignore[assignment]  # injecté par FastAPI
    authorization: str = Header(default="", include_in_schema=False),
    session: Session = Depends(get_session, scope="function"),
) -> User | None:
    """Comme get_current_user, mais renvoie None sans header (accès anonyme
    aux collections publiques — URLs OGC stables, spec SP-3 §2)."""
    if not authorization.startswith("Bearer "):
        return None
    return get_current_user(request, authorization=authorization, session=session)
