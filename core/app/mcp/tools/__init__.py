# SPDX-License-Identifier: Apache-2.0
"""Compose tous les tools MCP par domaine (SP-43 Étape 8) — remplace le
fichier plat app/mcp/tools.py (1135 lignes, 21 tools) par un paquet d'un
module par domaine, chacun exportant `register(server, session_factory)`.
`from app.mcp.tools import register_tools` (le seul symbole consommé par
app/mcp/server.py) continue de fonctionner sans changement côté appelant —
package au lieu de module, même point d'entrée."""

from mcp.server.fastmcp import FastMCP

from app.configs.component_manifests import native_manifests
from app.configs.document_migrations import CURRENT_SCHEMA_VERSION
from app.configs.schemas import CONFIG_KINDS, app_config_json_schema, kind_json_schema
from app.configs.widget_props import widget_json_schemas
from app.mcp.tools import (
    alerts,
    analytics,
    attachments,
    bookmark,
    catalog,
    configs,
    data_tools,
    dataset,
    discovery,
    features_write,
    geocode,
    identity,
    lineage,
    pipelines,
    query_generation,
    raster,
    render_map,
    reports,
    routing,
    secrets,
    sharing,
    ui,
)
from app.mcp.tools.harness import instrument
from app.mcp.tools.write_tools import WRITE_TOOL_NAMES

# REV-008 : READ_ONLY_TOOLS n'est plus un ensemble littéral écrit à la main
# (qui pouvait dériver du code réel, cf. app/mcp/tools/write_tools.py) — même
# objet mutable que WRITE_TOOL_NAMES, peuplé par le décorateur `@write_tool`
# posé sur chaque tool d'écriture, à son point de définition.
READ_ONLY_TOOLS = WRITE_TOOL_NAMES


def register_tools(server: FastMCP, session_factory) -> None:
    tools_server = instrument(server, session_factory)
    for module in (
        identity,
        catalog,
        data_tools,
        features_write,
        configs,
        dataset,
        discovery,
        geocode,
        bookmark,
        analytics,
        query_generation,
        pipelines,
        alerts,
        reports,
        sharing,
        attachments,
        lineage,
        routing,
        secrets,
        raster,
        render_map,
        ui,
    ):
        module.register(tools_server, session_factory)

    @server.resource("schema://app-config")
    def app_config_schema() -> dict:
        """JSON Schema for AppConfig/DashboardConfig — validate before
        calling create_item or save_app_config."""
        return app_config_json_schema()

    @server.resource(
        "schema://config",
        name="config-schemas",
        description="Index of declarative document kinds and their JSON Schema resources.",
        mime_type="application/json",
    )
    def config_schema_index() -> dict:
        return {
            "schemaVersion": CURRENT_SCHEMA_VERSION,
            "kinds": [f"schema://config/{k}" for k in CONFIG_KINDS],
        }

    @server.resource(
        "schema://widgets",
        name="widget-prop-schemas",
        description=(
            "JSON Schema of the props and v2 component manifest (alpha) of every built-in "
            "widget type (extensions: GET /v1/schemas/widgets)."
        ),
        mime_type="application/schema+json",
    )
    def widget_schemas() -> dict:
        return {
            "widgets": widget_json_schemas(),
            "manifests": {t: m.model_dump(mode="json") for t, m in native_manifests().items()},
        }

    def _schema_reader(kind: str):
        def read() -> dict:
            return kind_json_schema(kind)

        return read

    for kind in CONFIG_KINDS:
        server.resource(
            f"schema://config/{kind}",
            name=f"config-schema-{kind}",
            description=(
                f"JSON Schema of a '{kind}' document (schemaVersion {CURRENT_SCHEMA_VERSION}). "
                "Validate before create_item or save_app_config."
            ),
            mime_type="application/schema+json",
        )(_schema_reader(kind))
