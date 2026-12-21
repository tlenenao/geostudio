# SPDX-License-Identifier: Apache-2.0
"""Schémas JSON publics des documents déclaratifs (GEO-14, ADR 0030) : REST, jumeau des
resources MCP schema://config/{kind}. L'ordre des routes compte : les chemins littéraux
précèdent /schemas/{kind}."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, app_config_json_schema, kind_json_schema
from app.configs.widget_props import widget_json_schemas
from app.configs.widget_registry import enabled_extension_props
from app.db import get_session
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


@router.get("/schemas/widgets")
def get_widget_schemas(
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> dict:
    """SHELL-10 : schémas des props des widgets natifs, plus ceux des extensions activées du
    tenant de l'appelant authentifié (un appel anonyme ne voit que les natifs)."""
    extensions = enabled_extension_props(session, user.tenant_id) if user is not None else {}
    return {"widgets": widget_json_schemas(extensions)}


@router.get("/schemas/{kind}")
def get_document_schema(kind: str) -> dict:
    try:
        return kind_json_schema(kind)
    except KeyError:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"unknown document kind: {kind}") from None
