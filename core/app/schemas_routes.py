# SPDX-License-Identifier: Apache-2.0
"""Schémas JSON publics des documents déclaratifs (GEO-14, ADR 0030) : REST, jumeau des
resources MCP schema://config/{kind}. L'ordre des routes compte : les chemins littéraux
précèdent /schemas/{kind}."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional
from app.configs.component_manifests import native_manifests
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, app_config_json_schema, kind_json_schema
from app.configs.widget_props import WIDGET_PROPS, widget_json_schemas
from app.configs.widget_registry import widget_catalog
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions.manifest import ComponentManifest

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


class WidgetSchemasRead(BaseModel):
    widgets: dict[str, dict]
    # Spec C0 § 5 : marquage alpha du champ, pas du routeur (les autres opérations sont gelées).
    manifests: dict[str, ComponentManifest] = Field(
        json_schema_extra={"x-experimental": True, "x-stability-level": "alpha"}
    )


@router.get("/schemas/widgets", response_model=WidgetSchemasRead)
def get_widget_schemas(
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> WidgetSchemasRead:
    """SHELL-10 : schémas des props des widgets natifs, plus ceux des extensions activées du
    tenant de l'appelant authentifié (un appel anonyme ne voit que les natifs). ADR 0042 :
    `manifests` publie leurs manifestes v2 (extension héritée non adaptable : omise)."""
    if user is None:
        return WidgetSchemasRead(widgets=widget_json_schemas(), manifests=native_manifests())
    catalog = widget_catalog(session, user.tenant_id)
    extensions = {
        t: model.model_json_schema(by_alias=True)
        for t, (model, _) in sorted(catalog.items())
        if model is not None and t not in WIDGET_PROPS
    }
    return WidgetSchemasRead(
        widgets=widget_json_schemas() | extensions,
        manifests={t: m for t, (_, m) in catalog.items() if m is not None},
    )


@router.get("/schemas/{kind}")
def get_document_schema(kind: str) -> dict:
    try:
        return kind_json_schema(kind)
    except KeyError:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"unknown document kind: {kind}") from None
