# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : écriture d'entités par un agent — jumeaux de POST/PUT /collections/{id}/items
(OGC API Features Part 4) : mêmes fonctions (`insert_feature_core`, `replace_feature_core`),
donc mêmes droits, RLS, validation, règles de relation, masquage, journal (webhook
`feature.changed`) et audit. Pas de suppression en 1.0 (outil destructif sans annulation
simple pour un agent). Aucun budget du limiteur : la route REST n'en a pas non plus (P6)."""

import functools

from fastapi import HTTPException, Response
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import Context, FastMCP

from app.auth.dependency import is_read_only_mode
from app.collections.deps import get_introspector
from app.collections.sensitive import has_sensitive_privilege
from app.db import request_scoped_session
from app.features.deps import get_features_repo
from app.features.rls import rls_scope
from app.features.writes import _get_writable, insert_feature_core, replace_feature_core
from app.mcp.tools.identity import http_exception_to_value_error, resolve_actor, user_geo_limits
from app.mcp.tools.write_tools import write_tool
from app.relations.service import RelationHooks

_READ_ONLY = "Mode démo : lecture seule, écritures désactivées."


def _deps(session, user) -> dict:
    return {
        "introspect": get_introspector(),
        "repo": get_features_repo(),
        "rls": functools.partial(rls_scope, geo_limits=user_geo_limits(session, user)),
        "relations": RelationHooks(),
    }


def register(server: FastMCP, session_factory) -> None:
    @server.tool()
    @write_tool
    async def create_feature(ctx: Context, collectionId: str, feature: dict) -> dict:
        """Create one feature (GeoJSON Feature: properties + geometry in WGS84) — mirrors
        POST /collections/{id}/items: same permissions, validation, relations and audit.
        Returns {"id", "etag"}; pass the etag to update_feature. Read the schema with
        search_collections first."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            response = Response()
            try:
                col = _get_writable(session, user, collectionId)
                fid = insert_feature_core(
                    session, user, col, feature, response=response, **_deps(session, user)
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": fid, "etag": response.headers.get("ETag")}

    @server.tool()
    @write_tool
    async def update_feature(
        ctx: Context, collectionId: str, fid: str, feature: dict, expectedEtag: str
    ) -> dict:
        """Replace one feature (full replacement, like PUT /collections/{id}/items/{fid}
        with If-Match): properties absent from `feature` are set to NULL, except sensitive
        ones. `expectedEtag` is required: the etag returned by create_feature/update_feature,
        or "*" to overwrite explicitly; a stale etag is refused (412). Returns {"id", "etag"}."""
        if is_read_only_mode():
            raise ValueError(_READ_ONLY)
        with request_scoped_session(session_factory) as session:
            user = resolve_actor(session, get_access_token())
            response = Response()
            try:
                col = _get_writable(session, user, collectionId)
                deps = _deps(session, user)
                replace_feature_core(
                    col,
                    fid,
                    feature,
                    response,
                    expectedEtag,
                    user,
                    session,
                    deps["introspect"],
                    deps["repo"],
                    deps["rls"],
                    not has_sensitive_privilege(session, user),  # = get_masked_for_user
                    "update",
                    deps["relations"],
                )
            except HTTPException as exc:
                raise http_exception_to_value_error(exc) from exc
            return {"id": fid, "etag": response.headers.get("ETag")}
