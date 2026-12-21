# SPDX-License-Identifier: Apache-2.0
"""Enveloppe commune de tous les tools MCP (audit P23).

`instrument(server, session_factory)` renvoie un proxy dont `.tool()` enregistre
chaque tool derrière une enveloppe unique qui :
- l'exécute hors de la boucle asyncio (thread + boucle dédiée) : les corps de
  tools font des I/O synchrones (SQLAlchemy, DuckDB, httpx.Client) et gelaient
  tout le process, /health compris (c02-009) ;
- remplace une erreur SQL brute par un message générique, sans requête ni nom
  de table physique (j11-002) ;
- laisse une ligne `audit_log` `mcp.tool_call` par appel (acteur, outil, cibles,
  issue, origine copilote/agent externe) — c01-009, j11-011."""

import asyncio
import functools
import logging
from typing import Any

import anyio
from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import FastMCP
from mcp.server.lowlevel.server import request_ctx
from sqlalchemy.exc import SQLAlchemyError

from app.audit.context import args_sha256, audit_extra
from app.audit.writer import write_audit
from app.db import request_scoped_session
from app.mcp.tools.identity import McpToolError, resolve_actor
from app.mcp.tools.write_tools import WRITE_TOOL_NAMES, tool_annotations

logger = logging.getLogger(__name__)

ORIGIN_HEADER = "x-geostudio-origin"
TURN_HEADER = "x-geostudio-turn"


def _origin() -> str:
    """`copilot` quand l'appel vient du loopback du copilote, sinon `agent`.
    Simple étiquette d'audit (le jeton MCP reste celui de l'utilisateur) :
    un client externe peut s'en réclamer, ce n'est pas une frontière de sécurité."""
    try:
        request = request_ctx.get().request
        if request is not None and request.headers.get(ORIGIN_HEADER) == "copilot":
            return "copilot"
    except LookupError:
        pass
    return "agent"


def _turn_id() -> str | None:
    """Identifiant du tour copilote (étiquette d'audit, comme `_origin` : pas
    une frontière de sécurité)."""
    try:
        request = request_ctx.get().request
        if request is not None:
            value = request.headers.get(TURN_HEADER)
            return value[:64] if value else None
    except LookupError:
        pass
    return None


def _targets(kwargs: dict[str, Any]) -> dict[str, str]:
    return {k: v[:64] for k, v in kwargs.items() if k.lower().endswith("id") and isinstance(v, str)}


WRITE_SCOPE = "mcp:write"


def _require_write_scope(name: str) -> None:
    """GEO-05 : un outil d'écriture exige le scope OAuth `mcp:write`, consenti par
    l'utilisateur à l'enregistrement du client (écran Keycloak). Le copilote le demande
    d'office (shell, useMcpToken.ts) ; un agent externe qui ne le demande pas ne fait
    que lire. Vérifié à l'appel : WRITE_TOOL_NAMES est rempli à l'enregistrement."""
    if name not in WRITE_TOOL_NAMES:
        return
    token = get_access_token()
    if token is None or WRITE_SCOPE not in (token.scopes or []):
        raise McpToolError(403, f"scope OAuth « {WRITE_SCOPE} » requis pour l'outil {name}")


def _audit(
    session_factory, name: str, kwargs: dict[str, Any], outcome: str, turn_id: str | None = None
) -> None:
    token = get_access_token()
    if token is None:
        return
    try:
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, token)
            write_audit(
                session,
                tenant_id=user.tenant_id,
                actor_id=user.id,
                actor_kind="agent",
                action="mcp.tool_call",
                object_type="mcp_tool",
                object_id=name,
                payload={
                    "origin": _origin(),
                    "outcome": outcome,
                    "targets": _targets(kwargs),
                    "argsSha256": args_sha256({k: v for k, v in kwargs.items() if k != "ctx"}),
                    **({"turnId": turn_id} if turn_id else {}),
                },
            )
    except Exception:  # best-effort : une trace manquée ne casse jamais l'outil
        logger.exception("mcp audit failed for %s", name)


class _InstrumentedServer:
    def __init__(self, server: FastMCP, session_factory) -> None:
        self._server = server
        self._session_factory = session_factory

    def __getattr__(self, attr: str):
        return getattr(self._server, attr)

    def tool(self, *args, **kwargs):
        def decorator(fn):
            @functools.wraps(fn)
            async def run(*a, **kw):
                turn_id = _turn_id()
                origin = _origin()

                def in_thread():
                    try:
                        _require_write_scope(fn.__name__)
                    except McpToolError:
                        _audit(self._session_factory, fn.__name__, kw, "denied", turn_id)
                        raise
                    # SEC-05 : une seule résolution d'identité pour tous les outils (geocode n'en
                    # fait aucune) ; un compte désactivé ou effacé n'agit plus par un jeton valide.
                    token = get_access_token()
                    if token is not None and self._session_factory is not None:
                        try:
                            with request_scoped_session(self._session_factory) as session:
                                resolve_actor(session, token)
                        except HTTPException as exc:
                            # Pas d'audit : _audit résoudrait la même identité et échouerait.
                            raise McpToolError(exc.status_code, str(exc.detail)) from None
                    # AUD-103 : toute ligne d'audit écrite par l'outil (item.create,
                    # config.update…) porte l'origine et le tour copilote.
                    audit_extra.set({"origin": origin, **({"turnId": turn_id} if turn_id else {})})
                    try:
                        result = asyncio.run(fn(*a, **kw))
                    except SQLAlchemyError as exc:
                        logger.warning("mcp tool %s: %s", fn.__name__, exc)
                        _audit(self._session_factory, fn.__name__, kw, "error", turn_id)
                        raise McpToolError(
                            500, "erreur de base de données (détail masqué)"
                        ) from None
                    except Exception:
                        _audit(self._session_factory, fn.__name__, kw, "error", turn_id)
                        raise
                    _audit(self._session_factory, fn.__name__, kw, "ok", turn_id)
                    return result

                return await anyio.to_thread.run_sync(in_thread)

            # AUD-105 : annotations dérivées du registre `@write_tool` (posé avant ce
            # décorateur, donc déjà à jour ici) — un client agent peut demander
            # confirmation avant tout outil non en lecture seule.
            kwargs.setdefault("annotations", tool_annotations(fn.__name__))
            self._server.tool(*args, **kwargs)(run)
            return fn

        return decorator


def instrument(server: FastMCP, session_factory) -> Any:
    return _InstrumentedServer(server, session_factory)
