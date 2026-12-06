# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : catalogue énuméré des codes d'erreur (membre `code` des réponses RFC 7807).

Contrat client : un code ne change jamais quand le texte `detail` est reformulé ou traduit.
Toute modification met à jour tests/fixtures/error_codes.txt et le CHANGELOG. Les valeurs issues
de la migration (2026-12) reprennent le slug que le cœur émettait déjà, y compris quand il est
disgracieux : la normalisation éventuelle est une décision du gel de contrat (v0.6)."""

from enum import StrEnum


class ErrorCode(StrEnum):
    # Génériques (repli par statut HTTP et réponses construites par le cœur lui-même).
    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_ACCEPTABLE = "not_acceptable"
    CONFLICT = "conflict"
    GONE = "gone"
    LENGTH_REQUIRED = "length_required"
    PRECONDITION_FAILED = "precondition_failed"
    CONTENT_TOO_LARGE = "content_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    UNPROCESSABLE_CONTENT = "unprocessable_content"
    PRECONDITION_REQUIRED = "precondition_required"
    TOO_MANY_REQUESTS = "too_many_requests"
    INTERNAL_SERVER_ERROR = "internal_server_error"
    NOT_IMPLEMENTED = "not_implemented"
    BAD_GATEWAY = "bad_gateway"
    SERVICE_UNAVAILABLE = "service_unavailable"
    GATEWAY_TIMEOUT = "gateway_timeout"
    HTTP_ERROR = "http_error"
    VALIDATION_FAILED = "validation_failed"
    # BEGIN CODES (zone réécrite par le codemod de migration, triée)
    # END CODES
