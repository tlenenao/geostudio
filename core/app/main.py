# SPDX-License-Identifier: Apache-2.0
import contextlib
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db, observability
from app.auth.dependency import (
    reject_admin_tools_without_secret,
    reject_mock_outside_development,
)
from app.bootstrap.errors import register_exception_handlers
from app.bootstrap.middleware import (  # noqa: F401 — réexportés (importés par des tests)
    _EXPORT_PATH_RE,
    register_inner_middlewares,
    register_outer_middlewares,
    trusted_proxy_hosts,
)
from app.bootstrap.openapi import API_DESCRIPTION, install_openapi
from app.bootstrap.wiring import include_routers, override_dependencies
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.ingestion.routes import sweep_orphan_inspect_dirs
from app.ingestion.storage import require_public_s3_endpoint
from app.jobs import open_sync_defer
from app.jobs.engine import database_reachable, jobs_backlog
from app.mcp.server import create_mcp_server
from app.ratelimit.limiter import make_rate_limiter
from app.secrets import crypto as secrets_crypto
from app.settings import get_settings, reject_example_values
from app.users.repository import default_role_slug


def _core_version() -> str:
    """Version unique = pyproject.toml (copié en /app dans l'image). importlib.metadata
    ne marche pas : le projet n'est pas installé comme paquet (uv --no-emit-project)."""
    try:
        path = Path(__file__).resolve().parent.parent / "pyproject.toml"
        return tomllib.loads(path.read_text())["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "0.0.0"


def create_app() -> FastAPI:
    observability.setup()
    settings = get_settings()  # CORE-06 : lit et valide toute la configuration (échec rapide)
    reject_example_values(settings)
    secrets_crypto.load_master_key()  # échec rapide si absente/mal formée (design SP-15e §4/§8)
    reject_mock_outside_development()  # échec rapide si mock hors dev (design SP-26 §3.1)
    require_public_s3_endpoint()  # REV-315 : liens présignés injoignables sinon
    reject_admin_tools_without_secret()  # échec rapide si gate admin sans secret
    default_role_slug()  # SEC-06 : échec rapide si CORE_DEFAULT_ROLE invalide
    database_url = settings.database_url or ""
    if not database_url:
        # CORE-04 : échec rapide, comme la clé maîtresse ou le mode mock. L'ancien repli
        # en mémoire démarrait une API vide, perdue au redémarrage, sans aucun signal.
        raise RuntimeError(
            "DATABASE_URL est requise (postgresql+psycopg://…) : refus de démarrer sans base"
        )
    # CORE-14 : transactions de l'API bornées (le worker garde ses jobs longs).
    engine = make_engine(
        database_url,
        statement_timeout_ms=settings.core_db_api_statement_timeout_ms,
        idle_in_transaction_timeout_ms=settings.core_db_api_idle_tx_timeout_ms,
    )
    observability.instrument_engine(engine)
    observability.register_jobs_backlog_gauge(engine)
    init_db(engine)
    session_factory = make_session_factory(engine)

    base_url = settings.core_base_url
    # Deliberately not memoized process-wide: create_app() is called exactly
    # once in production (module import below), but the test suite calls it
    # repeatedly with different CORE_AUTH_MODE/CORE_OIDC_ISSUER per test —
    # a cached singleton would freeze the FIRST call's TokenVerifier/issuer
    # for the rest of the process and silently ignore later env changes.
    mcp_server = create_mcp_server(base_url, session_factory)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        sweep_orphan_inspect_dirs()  # laissés par un process tué en pleine inspection
        # RC-1 : les `.defer()` synchrones des routes exigent un connecteur ouvert.
        with open_sync_defer():
            async with mcp_server.session_manager.run():
                yield

    # AUD-132/SHELL-19 : tag déployé, sinon pyproject.toml (source unique, jamais « dev »).
    version = (settings.geostudio_version or "").removeprefix("v") or _core_version()
    app = FastAPI(
        title="GeoStudio API",  # QDC-24 : nom du produit, plus « Builder Service »
        version=version,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url=None,
    )

    install_openapi(app, version)

    # AUD-135 : schéma chargé en relatif — derrière Traefik (`/api` retiré),
    # l'URL absolue `/openapi.json` tombait sur le shell.
    @app.get("/docs", include_in_schema=False)
    def _swagger_ui() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="openapi.json", title=app.title)

    observability.instrument_app(app)

    _http_exception_handler = register_exception_handlers(app)

    # Deliberately created here, not at module level: create_app() is called
    # repeatedly by the test suite (same reasoning as mcp_server above) — a
    # module-level RateLimiter singleton would leak rate-limit state across
    # unrelated tests.
    rate_limiter = make_rate_limiter(database_url)
    register_inner_middlewares(app, rate_limiter=rate_limiter)

    def get_session() -> Iterator[Session]:
        with request_scoped_session(session_factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = get_session

    include_routers(app)
    override_dependencies(app)

    health_cache: dict = {"at": float("-inf"), "value": None}

    @app.get("/health")
    def health() -> dict:
        # `status` reste la liveness (healthcheck compose) ; `jobsBacklog` rend
        # un worker arrêté visible (t02-013/j09-014) sans jamais faire échouer la sonde.
        # Route non authentifiée : le COUNT SQL est mis en cache 5 s (par app) pour
        # qu'un appelant anonyme ne puisse pas le déclencher à chaque requête.
        now = time.monotonic()
        if now - health_cache["at"] > 5.0:
            health_cache["value"] = jobs_backlog()
            health_cache["database"] = "ok" if database_reachable() else "unreachable"
            health_cache["at"] = now
        # `status` reste « ok » (liveness : un redémarrage ne réparerait pas la base) ;
        # `database` rend une base injoignable lisible (REV-364 g).
        return {
            "status": "ok",
            "database": health_cache["database"],
            "jobsBacklog": health_cache["value"],
        }

    # Mounted last: streamable_http_app() already bakes in its own full
    # paths ("/mcp", "/.well-known/oauth-protected-resource/mcp") rather
    # than paths relative to a mount prefix, so it must be mounted at "/"
    # (not "/mcp", which would double the segment to "/mcp/mcp"). Starlette
    # matches routes in registration order and a root Mount matches any
    # path as a prefix, so it must come after every app-specific route
    # above or it would shadow them (e.g. swallow "/health").
    mcp_app = mcp_server.streamable_http_app()
    # Le montage racine attrape aussi toute route inconnue : sans handler propre,
    # son 404 sort en text/plain hors RFC 7807 (P21.02).
    mcp_app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.mount("/", mcp_app)

    register_outer_middlewares(app)

    return app


app = create_app()
