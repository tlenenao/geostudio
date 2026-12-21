# SPDX-License-Identifier: Apache-2.0
"""Tools MCP de dépendances — jumeaux des routes REST : `get_item_impact` (ARC4-F15,
GET …/impact), `get_item_dependencies` et `fix_item_dependencies` (DEPS, GET …/dependencies et
POST …/dependencies/fixes). Mêmes services (`app.lineage`), mêmes règles de visibilité, écritures
sous les droits de l'utilisateur, auditées (`actor_kind="agent"`)."""

import json

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.auth.dependency import is_read_only_mode
from app.db import request_scoped_session
from app.lineage import dependencies, service
from app.mcp.tools.identity import resolve_actor
from app.mcp.tools.write_tools import write_tool


def _readable_graph(session, user, key) -> service.Graph:
    graph = service.build_graph(session, tenant_id=user.tenant_id)
    if key not in graph.titles or key not in service.visible_nodes(session, user, {key}):
        raise ValueError(f"{key[0]} '{key[1]}' not found")
    return graph


def register(server: FastMCP, session_factory) -> None:
    @server.tool(structured_output=False)
    async def get_item_impact(ctx: Context, id: str, type: str = "item") -> str:
        """List what depends on an item (type="item", default) or a collection
        (type="collection") — i.e. what would break if it were deleted: visible
        dependents (transitive, with depth) plus the count of dependents the caller
        cannot read (never named). Returns a JSON object. Read-only."""
        if type not in ("item", "collection"):
            raise ValueError("type must be 'item' or 'collection'")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            key = (type, id)
            graph = _readable_graph(session, user, key)
            return json.dumps(service.impact(session, user, key, graph=graph))

    @server.tool(structured_output=False)
    async def get_item_dependencies(ctx: Context, itemId: str) -> str:
        """Analyse an item's dependencies — what it uses and what uses it (depth 5) — and list
        inconsistencies: `missing_access` (a dependency that the item's audience — one of its
        sharing groups, the whole tenant or anonymous visitors — cannot read; only computed when
        the caller can manage the item's sharing, see `sharingChecked`) and
        `unavailable_reference` (a reference to something missing OR not readable by the caller:
        both look the same on purpose). An issue may carry a `fix` (`fix.id`, `fix.allowed`,
        `fix.reason`, `fix.broader`); apply it with fix_item_dependencies after the user agrees.
        Returns a JSON object. Read-only."""
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            key = ("item", itemId)
            graph = _readable_graph(session, user, key)
            return json.dumps(dependencies.dependency_report(session, user, key, graph=graph))

    @server.tool(structured_output=False)
    @write_tool
    async def fix_item_dependencies(
        ctx: Context, itemId: str, fixIds: list[str], allowBroader: bool = False
    ) -> str:
        """Apply fixes proposed by get_item_dependencies (by `fix.id`, 1 to 100), under the
        caller's own rights: grant read access to a dependency (viewer share to a group, make it
        public, publish it) or remove an unavailable reference from a map layer or a map widget.
        Never removes a share. The analysis is recomputed first: an id no longer proposed is
        skipped with reason `not_offered`. Confirm with the user before calling. A `broader` fix
        (it opens a collection to anonymous visitors) is skipped with reason
        `broader_not_allowed` unless allowBroader=true, which you may only pass after the user
        explicitly accepted that exposure. Returns {applied, skipped}."""
        if is_read_only_mode():
            raise ValueError("Mode démo : lecture seule, écritures désactivées.")
        if not 1 <= len(fixIds) <= 100:
            raise ValueError("fixIds must hold 1 to 100 ids")
        access_token = get_access_token()
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, access_token)
            graph = _readable_graph(session, user, ("item", itemId))
            return json.dumps(
                dependencies.apply_fixes(
                    session,
                    user,
                    itemId,
                    fixIds,
                    actor_kind="agent",
                    graph=graph,
                    allow_broader=allowBroader,
                )
            )
