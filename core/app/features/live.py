# SPDX-License-Identifier: Apache-2.0
"""Z07 / ADR 0026 : collections en direct, sur la voie unique `app.sse`.

Le flux ne pousse que la **version** de chaque collection (journal GEO-06, `data_version`) :
aucune donnée. Le shell relit ses requêtes habituelles (RLS, masquage, filtres) quand une
version change. Droits vérifiés à l'ouverture ; le flux se ferme après `STREAM_LIFETIME_S` et la
reconnexion les revérifie."""

import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app import sse
from app.auth.dependency import get_current_user
from app.collections.routes import get_collection_for_read
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import problem
from app.features.tile_cache import data_version
from app.users.models import User

router = APIRouter()

POLL_INTERVAL_S = 2.0  # ARC-35 : latence visée < 2 s ; une requête indexée par collection et tick
STREAM_LIFETIME_S = 55.0
MAX_COLLECTIONS = 20
MAX_STREAMS_PER_USER = 3  # un onglet d'app = un flux, toutes collections confondues
MAX_STREAMS_PER_TENANT = 200

_leases = sse.Leases()


def try_acquire(tenant_id: str, user_id: str) -> bool:
    return _leases.try_acquire(
        tenant_id,
        user_id,
        per_user=MAX_STREAMS_PER_USER,
        per_tenant=MAX_STREAMS_PER_TENANT,
        lifetime_s=STREAM_LIFETIME_S,
    )


def _render(versions: dict[str, str | None]) -> str:
    return f"event: changes\ndata: {json.dumps({'versions': versions})}\n\n"


@router.get("/live/collections")
def stream_collection_versions(
    request: Request,
    ids: list[str] = Query(..., min_length=1, max_length=MAX_COLLECTIONS),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    """SSE : version de chaque collection demandée, à l'ouverture puis à chaque changement."""
    tables = {cid: get_collection_for_read(session, user, cid).table_name for cid in ids}
    if not try_acquire(user.tenant_id, user.id):
        return problem(
            429,
            ErrorCode.TOO_MANY_LIVE_STREAMS,
            "Trop de flux de collections en direct ouverts.",
            headers={"Retry-After": "10"},
        )

    def read(s: Session) -> dict[str, str | None]:
        # Chaîne : la version dépasse 2^53 (époque << 40), illisible exactement en JS.
        return {
            cid: (None if (v := data_version(s, table)) is None else str(v))
            for cid, table in tables.items()
        }

    return StreamingResponse(
        sse.poll_stream(
            request, read, _render, interval_s=POLL_INTERVAL_S, lifetime_s=STREAM_LIFETIME_S
        ),
        media_type="text/event-stream",
        headers=sse.SSE_HEADERS,
    )
