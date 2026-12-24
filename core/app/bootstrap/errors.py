# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : handlers d'exception du cœur (RFC 7807), déplacés à l'identique de create_app."""

import re
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

import sqlalchemy.exc
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import observability
from app.analytics.aggregate import AggregateBusy
from app.collections.introspection import TableNotFound, UnsupportedTable
from app.configs.document_migrations import UnsupportedSchemaVersion
from app.error_codes import ErrorCode
from app.errors import ApiError, ValidationHTTPException, code_for_status, problem
from app.i18n_core import negotiate_locale, translate_detail, translate_title
from app.quotas.service import QuotaExceededError

_OGC_ITEMS_PATH = re.compile(r"^/v1/collections/[^/]+/items(/[^/]+)?$")

# SQLSTATE de classe 22 produits par une valeur d'entrée : chaîne trop longue, nombre hors
# plage, date mal formée ou hors plage, caractère invalide, texte non convertible.
_INPUT_DATA_SQLSTATES = {None, "22001", "22003", "22007", "22008", "22021", "22P02", "22P05"}


def register_exception_handlers(app: FastAPI) -> Callable[..., Any]:
    """Déclare les handlers sur `app` ; renvoie le handler HTTP (montage MCP)."""

    @app.exception_handler(ValidationHTTPException)
    async def _validation_exception_handler(request: Request, exc: ValidationHTTPException):
        return problem(
            exc.status_code, ErrorCode.VALIDATION_FAILED, str(exc.detail), errors=exc.errors
        )

    @app.exception_handler(RequestValidationError)
    async def _request_validation_handler(request: Request, exc: RequestValidationError):
        # P21.02/05 : 422 en RFC 7807, `errors[] {field, code, message}` comme
        # ValidationHTTPException. Jamais `input`/`ctx` (P16.06 : un secret
        # soumis ne doit pas être renvoyé) : on ne recopie que loc/type/msg.
        errors = [
            {
                "field": ".".join(str(p) for p in e.get("loc", ()) if p != "body"),
                "code": e.get("type", "invalid"),
                "message": e.get("msg", ""),
            }
            for e in exc.errors()
        ]
        detail = "; ".join(
            f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors
        )
        # OGC /req/core/query-param-invalid : paramètre de requête invalide sur la lecture
        # des entités = 400 (vérifié par l'ETS Features), 422 partout ailleurs.
        ogc_query = (
            request.method == "GET"
            and _OGC_ITEMS_PATH.match(request.url.path) is not None
            and all(e.get("loc", ("",))[0] == "query" for e in exc.errors())
        )
        newer = any(
            isinstance((e.get("ctx") or {}).get("error"), UnsupportedSchemaVersion)
            for e in exc.errors()
        )
        return problem(
            400 if ogc_query else 422,
            ErrorCode.UNSUPPORTED_SCHEMA_VERSION if newer else ErrorCode.VALIDATION_FAILED,
            detail or "validation failed",
            errors=jsonable_encoder(errors),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
        # CORE-03 : code catalogué ; title/detail traduits seulement si Accept-Language le demande.
        source = exc.detail if isinstance(exc.detail, str) else "request failed"
        locale = negotiate_locale(request.headers.get("accept-language"))
        code = exc.code if isinstance(exc, ApiError) else code_for_status(exc.status_code)
        return problem(
            exc.status_code,
            code,
            translate_detail(source, locale),
            title=translate_title(exc.status_code, HTTPStatus(exc.status_code).phrase, locale),
            # AUD-084 : les en-têtes de l'exception (Retry-After, WWW-Authenticate…) survivent.
            headers=getattr(exc, "headers", None),
            # I01 : type imposé par un standard (OGC API Processes), about:blank sinon.
            **({"type_": exc.type_} if isinstance(exc, ApiError) and exc.type_ else {}),
        )

    @app.exception_handler(sqlalchemy.exc.DataError)
    async def _data_error_handler(request: Request, exc: sqlalchemy.exc.DataError):
        # SEC-12 (DAST) : classe SQLSTATE 22 (entier hors bigint, octet NUL, texte non
        # convertible) = valeur d'entrée que Postgres refuse -> 422, jamais 500. Seulement les
        # SQLSTATE d'entrée (revue finale sec) : division par zéro, débordement interne d'un
        # calcul… restent des bogues (500). sqlstate None = refus d'adaptation côté psycopg
        # (octet NUL dans un paramètre), toujours une entrée.
        import logging

        if getattr(exc.orig, "sqlstate", None) not in _INPUT_DATA_SQLSTATES:
            return await _unhandled_exception_handler(request, exc)
        logging.getLogger("app.errors").warning(
            "data error on %s: %s", request.url.path, type(exc.orig).__name__
        )
        return problem(422, ErrorCode.VALIDATION_FAILED, "invalid input value")

    # Z08 (REV-405) : sous charge, pas de connexion libre dans le pool à temps, ou requête
    # annulée par sa borne (statement_timeout 57014, lock_timeout 55P03) -> 503 réessayable.
    # Toute autre erreur opérationnelle (base injoignable, connexion coupée) reste un 500.
    def _database_busy() -> Any:
        return problem(
            503,
            ErrorCode.DATABASE_BUSY,
            "database busy, retry shortly",
            headers={"Retry-After": "5"},
        )

    @app.exception_handler(sqlalchemy.exc.TimeoutError)
    async def _pool_timeout_handler(request: Request, exc: sqlalchemy.exc.TimeoutError):
        return _database_busy()

    @app.exception_handler(sqlalchemy.exc.OperationalError)
    async def _operational_error_handler(request: Request, exc: sqlalchemy.exc.OperationalError):
        if getattr(exc.orig, "sqlstate", None) in {"57014", "55P03"}:
            return _database_busy()
        return await _unhandled_exception_handler(request, exc)

    @app.exception_handler(AggregateBusy)
    async def _aggregate_busy_handler(request: Request, exc: AggregateBusy):
        # AUD-099 : file d'agrégats du tenant saturée -> 429 réessayable, jamais 500.
        return problem(
            429,
            ErrorCode.TOO_MANY_CONCURRENT_AGGREGATES,
            "too many concurrent aggregates, retry shortly",
            headers={"Retry-After": "5"},
        )

    @app.exception_handler(QuotaExceededError)
    async def _quota_exceeded_handler(request: Request, exc: QuotaExceededError):
        # P26.09 : type dédié que le shell traite (message i18n + lien d'usage).
        return problem(
            exc.status_code,
            ErrorCode.QUOTA_EXCEEDED,
            str(exc.detail),
            type_="quota-exceeded",
            quota=exc.quota,
            current=exc.current,
            limit=exc.limit,
        )

    @app.exception_handler(TableNotFound)
    async def _table_not_found_handler(request: Request, exc: TableNotFound):
        # j07-009 : table d'une collection disparue -> 404 stable, jamais 500.
        return await _http_exception_handler(
            request, ApiError(404, ErrorCode.BACKING_TABLE_NOT_FOUND, "backing table not found")
        )

    @app.exception_handler(UnsupportedTable)
    async def _unsupported_table_handler(request: Request, exc: UnsupportedTable):
        return await _http_exception_handler(
            request, ApiError(409, ErrorCode.UNSUPPORTED_TABLE, exc.reason)
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        import logging

        logging.getLogger("app.errors").exception("unhandled exception on %s", request.url.path)
        # Rendu par ServerErrorMiddleware, hors de RequestIdMiddleware : l'en-tête
        # est reposé ici, et l'identifiant donné dans le corps pour le support.
        request_id = observability.current_request_id()
        return problem(
            500,
            ErrorCode.INTERNAL_SERVER_ERROR,
            "internal server error",
            headers={"X-Request-ID": request_id} if request_id else None,
            requestId=request_id,
        )

    return _http_exception_handler
