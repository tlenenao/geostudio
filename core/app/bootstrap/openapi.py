# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : construction du document OpenAPI, déplacée à l'identique de create_app."""

import re
from collections.abc import Callable, Iterator
from typing import Any

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute, iter_route_contexts

from app.admin_tools.routes import verify_admin_tool_session
from app.api_contract import annotate_contract
from app.auth.dependency import get_current_user, get_current_user_optional
from app.configs.guest_access import get_share_link_actor
from app.configs.widget_props import widget_props_openapi_components
from app.errors import PROBLEM_MEDIA_TYPE
from app.pipelines.routes import trigger_pipeline_webhook_route
from app.roles.guards import PRIVILEGE_DEPENDENCIES

API_DESCRIPTION = """\
API du cœur GeoStudio (Apache-2.0).

## Authentification
Jeton `Authorization: Bearer <jeton>` : un jeton OIDC émis par Keycloak, ou une clé
d'API de service `gsk_…` (ADR 0016). Les routes de lecture publiques (catalogue public,
OGC API, STAC, DCAT, Records) acceptent aussi un appel anonyme ; elles ne servent alors
que le contenu public.

## Conventions
- Toutes les routes métier sont sous `/v1` ; `/health` et `/mcp` sont hors version.
- Pagination : `limit`/`offset` (ou `page`/`pageSize` sur le catalogue), liens `next`/`prev`.
- Erreurs au format RFC 7807 (`application/problem+json`).
- Concurrence optimiste : `If-Match` sur les écritures de configuration et d'entités.

## Standards ouverts
OGC API Features (Parts 1-4) sous `/v1/collections`, OGC API Records sous `/v1/records`,
STAC sous `/v1/stac`, DCAT-AP sous `/v1/dcat`, WFS/WMS/WMTS et OGC API Tiles sous `/v1/ows`
quand l'instance les active.
"""


def _tag_for(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    if parts and parts[0] == "v1":
        parts = parts[1:]
    return parts[0] if parts and not parts[0].startswith("{") else "racine"


SECURITY_SCHEMES: dict[str, dict[str, str]] = {
    "bearerAuth": {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT OIDC ou clé d'API gsk_",
    },
    "shareLinkToken": {"type": "apiKey", "in": "header", "name": "X-Share-Link-Token"},
    "adminSession": {"type": "apiKey", "in": "cookie", "name": "__Host-gs_admin_session"},
    "pipelineTriggerToken": {
        "type": "http",
        "scheme": "bearer",
        "description": "Jeton de webhook du pipeline (POST /v1/pipelines/{item_id}/trigger)",
    },
}

# ADR 0044 § 1 : table dépendance (ou handler) → schéma, tenue ici seulement. `True` = le
# mécanisme suffit seul et exclut l'anonyme ; `False` = facultatif (l'anonyme reste admis).
_REQUIREMENTS: tuple[tuple[Callable[..., Any], str, bool], ...] = (
    (trigger_pipeline_webhook_route, "pipelineTriggerToken", True),
    (verify_admin_tool_session, "adminSession", True),
    (get_current_user, "bearerAuth", True),
    (get_current_user_optional, "bearerAuth", False),
    (get_share_link_actor, "shareLinkToken", False),
)


def _calls(dependant: Dependant) -> Iterator[Callable[..., Any] | None]:
    yield dependant.call
    for sub in dependant.dependencies:
        yield from _calls(sub)


def _security_for(dependant: Dependant) -> list[dict[str, list[str]]]:
    calls = set(_calls(dependant))
    matched = [(name, required) for call, name, required in _REQUIREMENTS if call in calls]
    required = [name for name, req in matched if req]
    if required:  # exigences strictes cumulées (ET) ; les facultatives n'y suffisent pas seules
        return [{name: [] for name in required}]
    if not matched:
        return []  # aucune authentification : route publique
    security: list[dict[str, list[str]]] = [{name: []} for name, _ in matched]
    return [*security, {}]  # {} = appel anonyme admis


def _required_privilege(dependant: Dependant) -> Any:
    """ADR 0044 § 3 bis : `x-required-privilege` lu sur les dépendances déclaratives ; plusieurs
    (cumulées, ET) → `{"allOf": [...]}`. Aucune table écrite à la main."""
    found: list[Any] = []
    for call in _calls(dependant):
        if isinstance(call, PRIVILEGE_DEPENDENCIES) and call.x_required_privilege not in found:
            found.append(call.x_required_privilege)
    return found[0] if len(found) == 1 else ({"allOf": found} if found else None)


def _derive_security(app: FastAPI, schema: dict) -> None:
    paths = schema.get("paths", {})
    # Contextes effectifs (préfixes et dépendances des routeurs inclus), comme get_openapi.
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute) or not route.include_in_schema:
            continue
        security = _security_for(route.dependant)
        privilege = _required_privilege(route.dependant)
        for method in route.methods or ():
            op = paths.get(route.path_format or "", {}).get(method.lower())
            if isinstance(op, dict):
                op["security"] = security
                if privilege is not None:
                    op["x-required-privilege"] = privilege


PROBLEM_DETAILS: dict[str, Any] = {
    "title": "ProblemDetails",
    "type": "object",
    "description": "Erreur RFC 7807 servie par le cœur (`application/problem+json`, `problem()`).",
    "required": ["type", "title", "status", "detail", "code"],
    "properties": {
        "type": {"type": "string"},
        "title": {"type": "string"},
        "status": {"type": "integer"},
        "detail": {"type": "string"},
        "code": {"$ref": "#/components/schemas/ErrorCode"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "code", "message"],
                "properties": {
                    "field": {"type": "string"},
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                },
            },
        },
    },
    "additionalProperties": True,  # quota, current, limit, requestId…
}


def _document_errors(schema: dict) -> None:
    """ADR 0044 § 2 (#310) : erreurs en `ProblemDetails` ; `default` global, 401/403 dérivés
    de `security` (déjà posé), le reste déclaré par route (`responses=`)."""
    for ops in schema.get("paths", {}).values():
        for op in ops.values():
            if not isinstance(op, dict) or "responses" not in op:
                continue
            responses, security = op["responses"], op.get("security", [])
            if security:
                responses.setdefault("401", {"description": "Authentication required"})
                if {} not in security:
                    responses.setdefault("403", {"description": "Forbidden"})
            responses.setdefault("default", {"description": "Any other error"})
            for status, resp in responses.items():
                if status.startswith("4") or status == "default":
                    resp["content"] = {
                        PROBLEM_MEDIA_TYPE: {
                            "schema": {"$ref": "#/components/schemas/ProblemDetails"}
                        }
                    }
    schemas = schema["components"]["schemas"]
    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    schemas["ProblemDetails"] = PROBLEM_DETAILS


def install_openapi(app: FastAPI, version: str) -> None:
    """Pose sur `app` le générateur de schéma (version, Bearer, tags, 400 OGC, props)."""

    def _openapi() -> dict:
        """AUD-046 : contrat versionné (tag déployé, sinon pyproject.toml — jamais « dev »),
        schéma Bearer déclaré, un tag par opération."""
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=version,
            description=app.description,
            routes=app.routes,
            openapi_version=app.openapi_version,
            tags=app.openapi_tags,
            servers=app.servers,
            webhooks=app.webhooks.routes,
            separate_input_output_schemas=app.separate_input_output_schemas,
        )
        schema.setdefault("components", {}).setdefault("securitySchemes", {}).update(
            SECURITY_SCHEMES
        )
        _derive_security(app, schema)  # ADR 0044 § 1 (#312) : plus de `security` global
        for path, ops in schema.get("paths", {}).items():
            for op in ops.values():
                if isinstance(op, dict) and not op.get("tags"):
                    op["tags"] = [_tag_for(path)]
            # OGC Features : une requête d'entités invalide répond 400 (ETS), jamais 422.
            get = ops.get("get")
            if (
                isinstance(get, dict)
                and re.search(r"/collections/\{collection_id\}/items(/\{fid\})?$", path)
                and "422" in get.get("responses", {})
            ):
                get["responses"]["400"] = get["responses"].pop("422")
                get["responses"]["400"]["description"] = "Invalid request parameters"
        # SHELL-10 : props des widgets publiées comme composants (types TS du shell).
        schema["components"].setdefault("schemas", {}).update(widget_props_openapi_components())
        _document_errors(schema)
        app.openapi_schema = annotate_contract(schema)  # GEO-03 : stabilité + catalogue d'erreurs
        return app.openapi_schema

    app.openapi = _openapi  # type: ignore[method-assign]
