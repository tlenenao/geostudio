# SPDX-License-Identifier: Apache-2.0
"""Job d'embedding d'une collection (SP-7) — même patron que
app.items.jobs.embed_item_task."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.collections.ddl import compact_tile_versions
from app.collections.models import Collection
from app.db import request_scoped_session
from app.jobs import app
from app.jobs.engine import session_factory as common_session_factory
from app.search.providers import get_embedding_provider

logger = logging.getLogger(__name__)


def _embed_text(col: Collection) -> str:
    return f"{col.title}\n{col.description}"


@app.task(queue="search")
def embed_collection_task(collection_id: str, tenant_id: str) -> None:
    session_factory = common_session_factory()
    try:
        with request_scoped_session(session_factory) as session:
            col = session.scalar(
                select(Collection).where(
                    Collection.id == collection_id, Collection.tenant_id == tenant_id
                )
            )
            if col is None:
                logger.warning(
                    "embed_collection_task: collection %s introuvable (tenant %s)",
                    collection_id,
                    tenant_id,
                )
                return
            provider = get_embedding_provider()
            col.embedding = provider.embed(_embed_text(col))
    except Exception:
        logger.exception(
            "embed_collection_task: échec du calcul d'embedding pour %s", collection_id
        )


_SWEEP_BATCH = 100
_SWEEP_GRACE = timedelta(minutes=10)


@app.periodic(cron="*/15 * * * *")
@app.task(queue="search", queueing_lock="sweep_missing_collection_embeddings_task")
def sweep_missing_collection_embeddings_task(timestamp: int) -> None:
    """REV-346 : même balayage que `sweep_missing_embeddings_task` pour les collections."""
    factory = common_session_factory()
    cutoff = datetime.now(UTC).replace(tzinfo=None) - _SWEEP_GRACE
    with request_scoped_session(factory) as session:
        rows = session.execute(
            select(Collection.id, Collection.tenant_id)
            .where(Collection.embedding.is_(None), Collection.updated_at < cutoff)
            .order_by(Collection.updated_at.desc())
            .limit(_SWEEP_BATCH)
        ).all()
    for collection_id, tenant_id in rows:
        embed_collection_task.defer(collection_id=collection_id, tenant_id=tenant_id)


@app.periodic(cron="*/5 * * * *")
@app.task(queue="maintenance", queueing_lock="compact_tile_versions_task")
def compact_tile_versions_task(timestamp: int) -> None:
    """GEO-06 : replie le journal des versions de tuiles (une ligne par écriture) en une ligne de
    cumul par (table, tenant). Balayage : tout le journal à chaque passe, borné en groupes."""
    with request_scoped_session(common_session_factory()) as session:
        compact_tile_versions(session)
