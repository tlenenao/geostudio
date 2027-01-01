# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : middlewares du cœur, déplacés à l'identique de create_app.

Starlette : le dernier middleware ajouté est le plus externe. `create_app` appelle
`register_inner_middlewares` (gardes) puis, en tout dernier, `register_outer_middlewares`
(ProxyHeaders, RequestId, CORS de dev) : l'ordre est figé par tests/test_bootstrap_split.py."""

import re

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import observability
from app.auth.dependency import is_appexport_enabled, is_read_only_mode
from app.bootstrap.security_headers import SecurityHeadersMiddleware
from app.error_codes import ErrorCode
from app.errors import ApiError, problem
from app.public_submit import service as submit_service
from app.ratelimit.limiter import (
    PgRateLimiter,
    RateLimiter,
    caller_key,
    limit_request,
    route_group,
)
from app.settings import get_settings

MAX_CONFIG_BODY_BYTES = 5 * 1024 * 1024
_CONFIG_WRITE_PATH_RE = re.compile(r"^/v1/configs(/[^/]+){0,2}$")
_PUBLIC_SUBMIT_PATH_RE = re.compile(r"^/v1/public/submit/[^/]+$")
# AUD-153 : pièce jointe (25 Mo) + charge GeoJSON (64 Ko) + enveloppe multipart.
MAX_PUBLIC_SUBMIT_BODY_BYTES = 26 * 1024 * 1024
_BODY_LIMITS: list[tuple[re.Pattern[str], int, str]] = [
    (_CONFIG_WRITE_PATH_RE, MAX_CONFIG_BODY_BYTES, "config"),
    (_PUBLIC_SUBMIT_PATH_RE, MAX_PUBLIC_SUBMIT_BODY_BYTES, "submission"),
]
_AGGREGATE_PATH_RE = re.compile(r"^/v1/collections/[^/]+/aggregate$")
_EXPORT_PATH_RE = re.compile(
    r"^/v1/(collections/[^/]+|datasets/[^/]+/arcgis)/export(/items)?$"
    r"|^/v1/export$|^/v1/app-exports$"
    r"|^/v1/maps/[^/]+/export/gpkg$"  # E07
)
# Mode démo (REV-358) : seuls les exports d'agrégat synchrones sont des lectures ; `/v1/export`
# et `/v1/app-exports` créent un job (ligne en base) et restent refusés en lecture seule.
_EXPORT_READ_PATH_RE = re.compile(r"^/v1/(collections/[^/]+|datasets/[^/]+/arcgis)/export$")
# CORS narrow allowlist (SP-18b) : uniquement les endpoints déjà
# anonymes-capables (get_current_user_optional) qu'un bundle d'export
# Connecté appelle en direct depuis un domaine tiers arbitraire — jamais
# toute l'API. Wildcard origin sûr ici précisément parce qu'aucune
# credential/cookie ne traverse cette frontière (Bearer-ou-rien).
#
# Path-only : sert uniquement à décider si une requête OPTIONS de preflight
# doit recevoir un 204 CORS. Un navigateur envoie toujours OPTIONS pour
# précéder une requête réelle qu'il ne connaît pas encore (méthode incluse) :
# le preflight ne doit donc être gated que par chemin, jamais par méthode —
# c'est la requête réelle qui, elle, est gated par méthode+chemin ci-dessous
# (_APPEXPORT_CORS_RULES) pour ne jamais exposer les endpoints d'écriture ou
# admin-only qui partagent le même préfixe de chemin (ex. POST /collections,
# GET /collections/candidates, PATCH/DELETE /collections/{id}).
_APPEXPORT_CORS_PATH_RE = re.compile(
    r"^/v1/collections(/[^/]+)?$"
    r"|^/v1/collections/[^/]+/schema$"
    r"|^/v1/collections/[^/]+/items(/[^/]+)?$"
    r"|^/v1/collections/[^/]+/aggregate$"
    r"|^/v1/extensions$"
    r"|^/v1/public/items$"
)

# Méthode+chemin exacts pour les requêtes réelles (non-preflight) : c'est ce
# qui empêche effectivement POST /collections, GET /collections/candidates,
# PATCH/DELETE /collections/{id} et les écritures sous .../items de recevoir
# Access-Control-Allow-Origin, même si leur chemin matche le regex path-only
# ci-dessus. "candidates" est explicitement exclu de la branche {id} : c'est
# un chemin statique admin-only (GET /collections/candidates,
# app/collections/routes.py) qui partage la même forme /collections/<segment>
# qu'un id de collection réel.
_APPEXPORT_CORS_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^/v1/collections$"), "GET"),
    (re.compile(r"^/v1/collections/(?!candidates$)[^/]+$"), "GET"),
    (re.compile(r"^/v1/collections/[^/]+/schema$"), "GET"),
    (re.compile(r"^/v1/collections/[^/]+/items$"), "GET"),
    (re.compile(r"^/v1/collections/[^/]+/items/[^/]+$"), "GET"),
    (re.compile(r"^/v1/collections/[^/]+/aggregate$"), "POST"),
    (re.compile(r"^/v1/extensions$"), "GET"),
    (re.compile(r"^/v1/public/items$"), "GET"),
)


def trusted_proxy_hosts() -> str:
    return get_settings().core_trusted_proxies


class _ListedOriginsCORS:
    """CORS complet pour les seules origines listées ; toute autre requête
    traverse intacte (CORSMiddleware répondrait 400 au préflight d'une app
    exportée, servi par `appexport_cors` avec `*`)."""

    def __init__(self, app: ASGIApp, origins: list[str]) -> None:
        self.app = app
        self.origins = {o.encode() for o in origins}
        self.cors = CORSMiddleware(
            app,
            allow_origins=origins,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=[
                "ETag",
                "Retry-After",
                "Content-Disposition",
                "X-Tile-Aggregated",
                "X-Tile-Truncated",
                "X-Request-ID",
            ],
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        origin = (
            dict(scope.get("headers") or []).get(b"origin") if scope["type"] == "http" else None
        )
        target = self.cors if origin in self.origins else self.app
        await target(scope, receive, send)


DEFAULT_MAX_BODY_BYTES = 32 * 1024 * 1024  # CORE-10 : toute écriture /v1, sauf règle dédiée


def _declared_length(request: Request) -> int | None:
    """Content-Length décimal ASCII, sinon None (`isdigit()` seul accepte « ² », `int()` plante)."""
    length = request.headers.get("content-length")
    return int(length) if length is not None and length.isascii() and length.isdigit() else None


def _default_cap_exceeded(request: Request) -> bool:
    length = _declared_length(request)
    path = request.url.path
    # /mcp (REV-589 t24) : hors /v1 mais même exposition d'écriture.
    return (
        (path.startswith("/v1/") or path == "/mcp")
        and length is not None
        and length > DEFAULT_MAX_BODY_BYTES
    )


class _StreamedBodyCap:
    """#396 : `body_limit` refuse sur la longueur ANNONCÉE ; ceci compte les octets REÇUS, donc
    tient aussi sans Content-Length (chunked). ASGI pur : le corps est coupé pendant sa lecture."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        path = scope["path"]
        if not (path.startswith("/v1/") or path == "/mcp"):
            return await self.app(scope, receive, send)
        limit = next(
            (
                max_bytes
                for pattern, max_bytes, _label in _BODY_LIMITS
                if scope["method"] != "PATCH" and pattern.match(path)
            ),
            DEFAULT_MAX_BODY_BYTES,
        )
        received = 0

        async def capped() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise ApiError(
                    413, ErrorCode.BODY_TOO_LARGE, f"request too large (max {limit} bytes)"
                )
            return message

        await self.app(scope, capped, send)


def register_inner_middlewares(app: FastAPI, *, rate_limiter: RateLimiter) -> None:
    # REV-396 : compteurs horaires de la soumission publique partagés entre réplicas
    # (singletons de module : jamais liés hors backend Postgres, pas de fuite entre tests).
    _submit_engine = rate_limiter.engine if isinstance(rate_limiter, PgRateLimiter) else None
    submit_service.ip_limiter.bind(_submit_engine)
    submit_service.token_limiter.bind(_submit_engine)
    app.add_middleware(_StreamedBodyCap)  # en premier : le plus interne

    @app.middleware("http")
    async def read_only_guard(request: Request, call_next):
        if (
            is_read_only_mode()
            and request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.url.path != "/mcp"
            and request.url.path != "/v1/analytics/sql"
            and not _AGGREGATE_PATH_RE.match(request.url.path)
            and not _EXPORT_READ_PATH_RE.match(request.url.path)
        ):
            return problem(
                403, ErrorCode.READ_ONLY_MODE, "Mode démo : lecture seule, écritures désactivées."
            )
        return await call_next(request)

    @app.middleware("http")
    async def body_limit(request: Request, call_next):
        # P09.07 (t02-001) : une config JSON n'a aucune raison de dépasser
        # quelques Mo ; sans plafond, un créateur sature la base (une révision
        # par écriture), la mémoire d'uvicorn et l'historique. AUD-153 : même
        # garde sur la soumission publique anonyme (multipart). Rejet AVANT
        # lecture du corps, sur Content-Length (411 si absent : un corps
        # chunked contournerait le plafond). CORE-10 : hors règle dédiée, plafond par
        # défaut sur toute écriture /v1 (PATCH compris) qui déclare un Content-Length,
        # sans 411 (un client chunked légitime ne doit pas casser).
        if request.method not in {"POST", "PUT", "PATCH"}:
            return await call_next(request)
        for pattern, max_bytes, label in _BODY_LIMITS:
            if request.method == "PATCH" or not pattern.match(request.url.path):
                continue
            length = _declared_length(request)
            if length is None:
                return problem(411, ErrorCode.LENGTH_REQUIRED, "Content-Length required")
            if length > max_bytes:
                return problem(
                    413, ErrorCode.BODY_TOO_LARGE, f"{label} too large (max {max_bytes} bytes)"
                )
            break
        else:
            if _default_cap_exceeded(request):
                return problem(
                    413,
                    ErrorCode.BODY_TOO_LARGE,
                    f"request too large (max {DEFAULT_MAX_BODY_BYTES} bytes)",
                )
        return await call_next(request)

    shared_limiter = isinstance(rate_limiter, PgRateLimiter)

    @app.middleware("http")
    async def rate_limit_guard(request: Request, call_next):
        group = route_group(
            request.url.path,
            request.method,
            _EXPORT_PATH_RE,
            has_share_token="x-share-link-token" in request.headers,
        )
        if group is not None:
            auth_header = request.headers.get("authorization")
            key_args = (
                auth_header,
                request.client.host if request.client else None,
                group,
                request.url.path,
            )

            # Backend Postgres : I/O bloquante (compteurs, et registre partagé des jetons lu par
            # caller_key et limit_request, REV-404) -> thread ; backend mémoire : appel direct
            # (non thread-safe, et sans I/O).
            def _limit() -> bool:
                return limit_request(rate_limiter, auth_header, caller_key(*key_args), group)

            if shared_limiter:
                allowed = await run_in_threadpool(_limit)
            else:
                allowed = _limit()
            if not allowed:
                return problem(
                    429,
                    ErrorCode.RATE_LIMITED,
                    f"rate limit exceeded for {group}",
                    headers={"Retry-After": "60"},
                )
        return await call_next(request)

    if is_appexport_enabled():

        @app.middleware("http")
        async def appexport_cors(request: Request, call_next):
            path = request.url.path
            if request.method == "OPTIONS":
                if not _APPEXPORT_CORS_PATH_RE.match(path):
                    return await call_next(request)
                return Response(
                    status_code=204,
                    headers={
                        "Access-Control-Allow-Origin": "*",
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type",
                    },
                )
            if not any(
                method == request.method and regex.match(path)
                for regex, method in _APPEXPORT_CORS_RULES
            ):
                return await call_next(request)
            response = await call_next(request)
            response.headers["Access-Control-Allow-Origin"] = "*"
            return response


def register_outer_middlewares(app: FastAPI) -> None:
    # REV-432/REV-441 : plus interne que ProxyHeaders (voit le schéma https réel), plus externe
    # que les gardes (leurs 403/413/429 portent aussi les en-têtes).
    app.add_middleware(SecurityHeadersMiddleware)
    # GAP-61.a : sans cette couche, request.client reflète l'IP du conteneur
    # Traefik, identique pour tous les visiteurs, ce qui viderait caller_key()
    # de son utilité pour les appelants anonymes. REV-299a : X-Forwarded-For
    # n'est honoré QUE depuis les proxys de confiance (CORE_TRUSTED_PROXIES,
    # défaut : loopback + RFC 1918, soit le sous-réseau Docker de Traefik) —
    # « * » le laissait forger par tout pair atteignant core:8200, donc
    # contourner les budgets par IP (/share-links, /embed, anonymes).
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=trusted_proxy_hosts())
    # Ajouté en dernier = le plus externe : les 403/411/413/429 des middlewares
    # ci-dessus portent aussi X-Request-ID (AUD-040).
    app.add_middleware(observability.RequestIdMiddleware)
    # AUD-132 : démarrage rapide (shell :8300 → cœur :8200 cross-origin).
    # Le plus externe : les erreurs portent aussi les en-têtes CORS.
    dev_origins = [
        o.strip() for o in get_settings().core_cors_allowed_origins.split(",") if o.strip()
    ]
    if dev_origins:
        app.add_middleware(_ListedOriginsCORS, origins=dev_origins)
