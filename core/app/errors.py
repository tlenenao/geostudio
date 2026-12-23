# SPDX-License-Identifier: Apache-2.0
"""Module bas de la pile (hors du contrat de couches import-linter, même
précédent que app.db/app.observability) : ValidationHTTPException est
importée à la fois par app.features et app.harvest, deux couches non
adjacentes du contrat — un module de contrat aurait dû se placer entre les
deux sans raison métier, donc il reste en dehors, comme app.db.

CORE-03 : porte aussi ApiError (HTTPException à code catalogué), problem()
(unique constructeur d'une réponse RFC 7807) et code_for_status() (repli par
statut). N'importe, côté application, que app.error_codes, module racine sans
import applicatif : il reste une feuille importable de partout."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from app.error_codes import ErrorCode

PROBLEM_MEDIA_TYPE = "application/problem+json"


class ValidationHTTPException(HTTPException):
    """HTTPException porteuse d'erreurs de validation structurées. Le corps
    RFC 7807 (main.py) les expose sous un membre d'extension `errors` au
    premier niveau — jamais imbriqué sous `detail`, qui reste une chaîne
    (design SP-26 §3.5a/§4.4, changement cassant assumé vis-à-vis de la
    forme précédente {"errors": [...]} nichée sous detail)."""

    def __init__(self, errors: list[dict[str, Any]], status_code: int = 400) -> None:
        super().__init__(status_code=status_code, detail="validation failed")
        self.errors = errors


class ApiError(HTTPException):
    """CORE-03 : HTTPException à code catalogué. Le `code` du RFC 7807 vient d'ici, jamais du
    texte : `detail` peut être reformulé ou traduit sans casser un client."""

    def __init__(
        self,
        status_code: int,
        code: ErrorCode,
        detail: str,
        headers: Mapping[str, str] | None = None,
        type_: str | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code, detail=detail, headers=dict(headers) if headers else None
        )
        self.code = code
        # I01 : URI de type RFC 7807 imposée par un standard (exceptions OGC API Processes).
        self.type_ = type_


_STATUS_CODES: dict[int, ErrorCode] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    406: ErrorCode.NOT_ACCEPTABLE,
    409: ErrorCode.CONFLICT,
    410: ErrorCode.GONE,
    411: ErrorCode.LENGTH_REQUIRED,
    412: ErrorCode.PRECONDITION_FAILED,
    413: ErrorCode.CONTENT_TOO_LARGE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    422: ErrorCode.UNPROCESSABLE_CONTENT,
    428: ErrorCode.PRECONDITION_REQUIRED,
    429: ErrorCode.TOO_MANY_REQUESTS,
    500: ErrorCode.INTERNAL_SERVER_ERROR,
    501: ErrorCode.NOT_IMPLEMENTED,
    502: ErrorCode.BAD_GATEWAY,
    503: ErrorCode.SERVICE_UNAVAILABLE,
    504: ErrorCode.GATEWAY_TIMEOUT,
}


def code_for_status(status: int) -> ErrorCode:
    """Repli pour une HTTPException non cataloguée (Starlette, FastAPI) : 404 -> `not_found`,
    405 -> `method_not_allowed`, comme le slug de leur texte le donnait déjà."""
    return _STATUS_CODES.get(status, ErrorCode.HTTP_ERROR)


def problem(
    status: int,
    code: ErrorCode,
    detail: str,
    *,
    title: str | None = None,
    headers: Mapping[str, str] | None = None,
    type_: str = "about:blank",
    **extra: Any,
) -> JSONResponse:
    """Unique constructeur d'une réponse RFC 7807 du cœur (garde : tests/test_error_codes.py)."""
    return JSONResponse(
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=dict(headers) if headers else None,
        content={
            "type": type_,
            "title": title or HTTPStatus(status).phrase,
            "status": status,
            "detail": detail,
            "code": code.value,
            **extra,
        },
    )
