# SPDX-License-Identifier: Apache-2.0
"""Schémas JSON publics des documents déclaratifs (GEO-14, ADR 0030) : REST, jumeau des
resources MCP schema://config/{kind}. L'ordre des routes compte : les chemins littéraux
précèdent /schemas/{kind}."""

from fastapi import APIRouter

from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, app_config_json_schema, kind_json_schema
from app.error_codes import ErrorCode
from app.errors import ApiError

router = APIRouter()


@router.get("/schemas")
def list_document_schemas() -> dict:
    return {
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "kinds": [
            {"kind": k, "href": f"/v1/schemas/{k}", "mcp": f"schema://config/{k}"}
            for k in CONFIG_KINDS
        ],
    }


@router.get("/schemas/app-config")
def get_app_config_schema() -> dict:
    return app_config_json_schema()


@router.get("/schemas/{kind}")
def get_document_schema(kind: str) -> dict:
    try:
        return kind_json_schema(kind)
    except KeyError:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"unknown document kind: {kind}") from None
