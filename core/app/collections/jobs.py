# SPDX-License-Identifier: Apache-2.0
"""Job d'embedding d'une collection (SP-7) — même patron que
app.items.jobs.embed_item_task."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import Connection, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.collections.ddl import compact_tile_versions
from app.collections.models import Collection, CollectionIndex
from app.db import request_scoped_session
from app.jobs import app
from app.jobs.engine import session_factory as common_session_factory
from app.jobs.enqueue import enqueue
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
        if not enqueue(
            embed_collection_task,
            best_effort=True,
            attempts=1,
            collection_id=collection_id,
            tenant_id=tenant_id,
        ):
            break  # file indisponible : les lignes restantes attendent le tick suivant


@app.periodic(cron="*/5 * * * *")
@app.task(queue="maintenance", queueing_lock="compact_tile_versions_task")
def compact_tile_versions_task(timestamp: int) -> None:
    """GEO-06 : replie le journal des versions de tuiles (une ligne par écriture) en une ligne de
    cumul par (table, tenant). Balayage : tout le journal à chaque passe, borné en groupes."""
    with request_scoped_session(common_session_factory()) as session:
        compact_tile_versions(session)


# --- spec 0181 : index d'attribut déclaratifs -----------------------------------------------

_INDEX_PENDING_GRACE = timedelta(minutes=10)
_INDEX_BUILD_TIMEOUT = timedelta(minutes=60)
_INDEX_FAILED = "construction de l'index impossible (voir les journaux du worker)"


def create_index_sql(
    quote: Callable[[str], str], table: str, field: str, kind: str, name: str
) -> str:
    using = f"gin ({quote(field)} gin_trgm_ops)" if kind == "trgm" else f"btree ({quote(field)})"
    return (
        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {quote(name)} "
        f"ON public.{quote(table)} USING {using}"
    )


def _autocommit(factory: sessionmaker[Session]) -> Connection:
    """Connexion hors transaction : CONCURRENTLY refuse un bloc de transaction."""
    with factory() as s:
        engine = s.get_bind().engine
    return engine.connect().execution_options(isolation_level="AUTOCOMMIT")


def _drop_index(factory: sessionmaker[Session], name: str) -> None:
    with _autocommit(factory) as conn:
        quote = conn.dialect.identifier_preparer.quote
        conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{quote(name)}"))


def _build_state(factory: sessionmaker[Session], name: str) -> str:
    """État réel d'un CREATE INDEX CONCURRENTLY : valid | running | invalid | absent."""
    with factory() as s:
        engine = s.get_bind().engine
    with engine.connect() as conn:
        qname = f"public.{conn.dialect.identifier_preparer.quote(name)}"
        row = conn.execute(
            text(
                "SELECT i.indisvalid, EXISTS (SELECT 1 FROM pg_stat_progress_create_index p "
                "WHERE p.index_relid = i.indexrelid) FROM pg_index i "
                "WHERE i.indexrelid = to_regclass(:n)"
            ),
            {"n": qname},
        ).first()
    if row is None:
        return "absent"
    if row[0]:
        return "valid"
    return "running" if row[1] else "invalid"


def _set_status(
    factory: sessionmaker[Session], index_id: str, expected: str, status: str, error: str | None
) -> None:
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is not None and row.status == expected:
            row.status, row.error = status, error


@app.task(queue="maintenance")
def build_collection_index_task(index_id: str, tenant_id: str) -> None:
    factory = common_session_factory()
    # Prise atomique pending -> building : un re-defer du balayage ne lance pas un 2e build
    # (dont le DROP ... IF EXISTS détruirait l'index du gagnant).
    with request_scoped_session(factory) as session:
        claimed = session.execute(
            update(CollectionIndex)
            .where(
                CollectionIndex.id == index_id,
                CollectionIndex.tenant_id == tenant_id,
                CollectionIndex.status == "pending",
            )
            .values(status="building", updated_at=datetime.now(UTC).replace(tzinfo=None))
            .returning(
                CollectionIndex.collection_id,
                CollectionIndex.field,
                CollectionIndex.kind,
                CollectionIndex.index_name,
            )
        ).first()
        if claimed is None:
            return
        col = session.get(Collection, claimed.collection_id)
        if col is None:
            row = session.get(CollectionIndex, index_id)
            if row is not None:
                row.status, row.error = "failed", _INDEX_FAILED
            return
        table, field, kind, name = col.table_name, claimed.field, claimed.kind, claimed.index_name
    try:
        with _autocommit(factory) as conn:
            sql = create_index_sql(conn.dialect.identifier_preparer.quote, table, field, kind, name)
            conn.execute(text(sql))
        _set_status(factory, index_id, "building", "ready", None)
    except Exception:
        logger.exception(
            "build_collection_index_task: échec pour %s (%s.%s)", index_id, table, field
        )
        _drop_index(factory, name)  # un CONCURRENTLY interrompu laisse un index invalide
        _set_status(factory, index_id, "building", "failed", _INDEX_FAILED)


@app.task(queue="maintenance")
def drop_collection_index_task(index_id: str, tenant_id: str) -> None:
    factory = common_session_factory()
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is None or row.tenant_id != tenant_id or row.status != "dropping":
            return
        name = row.index_name
    _drop_index(factory, name)
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is not None and row.status == "dropping":
            session.delete(row)


@app.periodic(cron="*/10 * * * *")
@app.task(queue="maintenance", queueing_lock="sweep_collection_indexes_task")
def sweep_collection_indexes_task(timestamp: int) -> None:
    """Piège n°14 : un defer perdu après commit laisse `pending`/`dropping` à jamais ; un worker
    tué en pleine construction laisse `building`."""
    factory = common_session_factory()
    now = datetime.now(UTC).replace(tzinfo=None)
    todo: list[tuple[str, str, str]] = []
    stuck: list[tuple[str, str]] = []
    with request_scoped_session(factory) as session:
        rows = session.scalars(
            select(CollectionIndex).where(
                CollectionIndex.status.in_(("pending", "dropping", "building"))
            )
        ).all()
        for row in rows:
            age = now - (row.updated_at or row.created_at)
            if row.status == "building" and age > _INDEX_BUILD_TIMEOUT:
                stuck.append((row.id, row.index_name))
            elif row.status in ("pending", "dropping") and age > _INDEX_PENDING_GRACE:
                todo.append(("build" if row.status == "pending" else "drop", row.id, row.tenant_id))
    for row_id, name in stuck:
        state = _build_state(factory, name)
        if state == "running":
            continue  # grosse table : le CREATE tourne encore, on le laisse finir
        if state == "valid":
            _set_status(factory, row_id, "building", "ready", None)
            continue
        if state == "invalid":
            _drop_index(factory, name)
        _set_status(factory, row_id, "building", "failed", _INDEX_FAILED)
    for action, ident, tenant_id in todo:
        task = build_collection_index_task if action == "build" else drop_collection_index_task
        if not enqueue(task, best_effort=True, attempts=1, index_id=ident, tenant_id=tenant_id):
            break  # file indisponible : les lignes restantes attendent le tick suivant
