# SPDX-License-Identifier: Apache-2.0
"""Outil MCP `compose_ui` (ADR 0043 § 2) : en LECTURE (pas de `@write_tool`), enregistré par
`instrument()` — donc audité (`mcp.tool_call`, empreinte des arguments), soumis au débit `llm`
de `/mcp` et exécuté sous l'identité de l'utilisateur. Il ne fait que valider et normaliser un
document `EphemeralUi` ; le relais en opération client `renderEphemeralUi` est fait par le
copilote (`app.copilot.routes`)."""

import json

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.audit.context import args_sha256
from app.configs import repository as configs_repo
from app.configs.component_manifests import native_manifests
from app.configs.document_validation import widget_nodes
from app.configs.ephemeral_ui import ephemeral_ui_errors
from app.configs.schemas import BuilderConfig
from app.configs.widget_registry import widget_catalog
from app.db import request_scoped_session
from app.extensions.manifest import WebComponentRuntime
from app.extensions.repository import composable_extension_ids
from app.genui.adapter import Refusal, translate
from app.mcp.tools.identity import require_access, require_collection_read, resolve_actor
from app.users.models import User


def _source_errors(session, config: BuilderConfig, *, user: User) -> list[str]:
    """Chaque source référence une collection ou un dataset existant et lisible (`can()`)."""
    errors: list[str] = []
    for ds in config.dataSources:
        try:
            if ds.datasetId:
                require_access(session, user=user, item_id=ds.datasetId, action="read")
                read = configs_repo.get_config_by_item(session, ds.datasetId)
                if read is None or read.kind != "dataset":
                    raise ValueError("dataset not found")
            if ds.layer:
                require_collection_read(session, user=user, collection_id=ds.layer)
        except ValueError:
            # Même message qu'une ressource absente : pas de fuite d'existence.
            errors.append(f"data source '{ds.id}': collection or dataset not found")
    return errors


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    async def compose_ui(
        ctx: Context,
        document: dict | None = None,
        format: str | None = None,
        source: str | list | dict | None = None,
    ) -> dict:
        """Validate an ephemeral UI answer (a restricted dashboard AppConfig) shown in the chat.
        Rules: kind "dashboard", schemaVersion of `schema://config/dashboard`, one `layout` (no
        `pages`, no `itemId`), at most 12 widgets (effect-free built-in types only: no form,
        analysis, button, hero, map, swipe; extensions only if the tenant admin made them
        composable, see `manifests` of `schema://widgets`), at most 4 data sources (type
        "features" or "statistics", service "core", `layer` = a collection id or `datasetId` =
        a dataset item you can read), at most 8 variables, 32000 JSON characters. Instead of
        `document`, you may pass `format` ("openui", "a2ui" or "jsonforms": a JSON Forms
        `{uischema}` object) with `source`, a foreign UI description translated to this
        format (unsupported nodes are refused and listed).
        Returns the normalized document and its `uiSha256`, or the list of errors to fix."""
        if (document is None) == (format is None) or (format is None) != (source is None):
            raise ValueError("compose_ui: pass either `document`, or `format` with `source`")
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            # Liste blanche du tenant (ADR 0043 § 2) : activée ne suffit pas.
            allowed = composable_extension_ids(session, tenant_id=user.tenant_id)
            catalog = widget_catalog(session, user.tenant_id, allowed) if allowed else {}
            extensions = {t: e for t, e in catalog.items() if t in allowed}
            if format is not None:
                # § 7 : traduction toujours revalidée par le même validateur EphemeralUi.
                # FastMCP décode une chaîne JSON en objet (A2UI) : on la resérialise.
                text = source if isinstance(source, str) else json.dumps(source)
                translated = translate(
                    format,
                    text,
                    validate=lambda d: ephemeral_ui_errors(d, extensions=extensions),
                )
                if isinstance(translated, Refusal):
                    raise ValueError(
                        "compose_ui: refused: "
                        + "; ".join(
                            f"{n.path} {n.type} ({n.reason}{': ' + n.detail if n.detail else ''})"
                            for n in translated.nodes
                        )
                    )
                document = translated
            errors = ephemeral_ui_errors(document, extensions=extensions)
            if not errors:
                config = BuilderConfig.model_validate(document)
                errors = _source_errors(session, config, user=user)
        if errors:
            raise ValueError("compose_ui: invalid document: " + "; ".join(errors))
        normalized = config.model_dump(mode="json", by_alias=True)
        nodes = widget_nodes(normalized["layout"] or [])
        extension_ids = sorted({n["widget"] for n in nodes} - native_manifests().keys())
        mounts = []  # § 4 : montage confirmé par l'utilisateur (hôtes contactés ou effets)
        for ext_id in extension_ids:
            manifest = extensions[ext_id][1]
            assert manifest is not None and isinstance(manifest.runtime, WebComponentRuntime)
            effects = list(manifest.capabilities.effects)
            if manifest.runtime.connectHosts or effects:
                mounts.append(
                    {
                        "extensionId": ext_id,
                        "connectHosts": list(manifest.runtime.connectHosts),
                        "effects": effects,
                    }
                )
        return {
            "document": normalized,
            "uiSha256": args_sha256(normalized),
            "extensionIds": extension_ids,
            "mounts": mounts,
        }
