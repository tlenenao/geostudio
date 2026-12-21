# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : construction du document OpenAPI, déplacée à l'identique de create_app."""

import re

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.api_contract import annotate_contract
from app.configs.widget_props import widget_props_openapi_components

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
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["bearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT OIDC ou clé d'API gsk_",
        }
        schema["security"] = [{"bearerAuth": []}, {}]  # {} = appel anonyme admis (routes publiques)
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
        app.openapi_schema = annotate_contract(schema)  # GEO-03 : stabilité + catalogue d'erreurs
        return app.openapi_schema

    app.openapi = _openapi  # type: ignore[method-assign]
