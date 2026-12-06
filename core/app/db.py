# SPDX-License-Identifier: Apache-2.0
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def make_engine(
    url: str, *, statement_timeout_ms: int = 0, idle_in_transaction_timeout_ms: int = 0
) -> Engine:
    if "memory" in url and url.startswith("sqlite"):
        # StaticPool ensures all threads share the single in-memory connection,
        # which is required when TestClient runs the ASGI handler in a worker thread.
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        # `check_same_thread=False` only lifts sqlite3's own thread-affinity
        # check, it does not make concurrent cursor use on this one shared
        # connection safe. A lock around the whole checkout (session
        # lifetime) was tried and reverted: FastAPI keeps every `yield`
        # dependency open until the whole request finishes, so that
        # serialized two full concurrent requests end to end — exactly the
        # property test_synchronous_provider_call_does_not_block_the_event_loop
        # checks is false. Locking only the actual cursor.execute() calls
        # (the GIL-releasing C operation where two threads' statements can
        # interleave on the shared connection) keeps that window to
        # microseconds instead of a whole request.
        #
        # Known residual (mesuré 2026-09-20, CI dev cassée) : ce verrou ne
        # couvre que `execute()`, pas la lecture des lignes qui suit
        # (`cursor.fetchall()`/matérialisation ORM), qui reste hors verrou.
        # Deux effets distincts en découlent :
        # 1. TOCTOU applicatif (get_or_create_default_tenant/
        #    ensure_built_in_roles/get_or_create_user lisent « rien
        #    n'existe » avant qu'une requête concurrente n'ait committé le
        #    sien → IntegrityError sur une contrainte unique) — CORRIGÉ
        #    (SAVEPOINT + retry sur IntegrityError dans les trois
        #    fonctions, app/tenants/repository.py et app/roles/
        #    repository.py et app/users/repository.py).
        # 2. Corruption de ligne au niveau du curseur C (deux threads OS
        #    matérialisant des lignes sur le même curseur partagé en
        #    même temps → une ligne tronquée au lieu d'un tuple complet,
        #    `IndexError` dans le row processor SQLAlchemy) — CORRIGÉ
        #    (2026-09-20) sans élargir le verrou à la lecture des lignes
        #    (ça resérialiserait execute() et fetch() et redéviendrait la
        #    même sérialisation bout-en-bout déjà écartée au paragraphe
        #    précédent, vu que fetch() suit execute() dans le même thread
        #    sans jamais relâcher le GIL entre les deux). À la place :
        #    `retry_on_sqlite_row_corruption()` relit la même requête —
        #    la ligne réelle en base n'a pas bougé, seule sa lecture a été
        #    corrompue par la course, une deuxième lecture immédiate
        #    suffit. Appliqué aux 3 lectures déjà identifiées comme
        #    partageant cette course TOCTOU (get_or_create_default_tenant/
        #    ensure_built_in_roles/get_or_create_user, voir leurs
        #    commentaires) — artefact du harnais de test (StaticPool +
        #    SQLite en mémoire), jamais reproductible en prod (Postgres via
        #    PgBouncer, connexions réellement isolées).
        _execute_lock = threading.Lock()

        @event.listens_for(engine, "before_cursor_execute")
        def _lock_before_execute(conn, cursor, statement, parameters, context, executemany):
            _execute_lock.acquire()

        @event.listens_for(engine, "after_cursor_execute")
        def _unlock_after_execute(conn, cursor, statement, parameters, context, executemany):
            _execute_lock.release()

        @event.listens_for(engine, "handle_error")
        def _unlock_on_error(exception_context):
            if _execute_lock.locked():
                _execute_lock.release()
    else:
        connect_args: dict[str, object] = {}
        if url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        elif url.startswith("postgresql"):
            # PgBouncer runs in transaction pooling mode (docker-compose.yml,
            # POOL_MODE: transaction): a client's logical connection can be
            # handed a different physical backend connection between
            # statements. psycopg3 autoprepares a query as a named server-side
            # statement ("_pg3_N") after `prepare_threshold` uses of it
            # (default 5) — the name collides as soon as it's already
            # prepared on whichever backend connection this client gets
            # handed next, raising psycopg.errors.DuplicatePreparedStatement.
            # Disabling autoprepare is what psycopg's own docs recommend for
            # transaction-mode poolers (found in production: every request
            # calls get_or_create_default_tenant(), hitting the threshold
            # almost immediately).
            connect_args["prepare_threshold"] = None
        # pre_ping : les Engines mis en cache (worker, API) survivent à un
        # redémarrage de pgbouncer/postgres sans échouer sur une connexion morte.
        engine = create_engine(
            url, connect_args=connect_args, pool_pre_ping=url.startswith("postgresql")
        )

    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    if engine.dialect.name == "postgresql":
        # REV-280g : horodatages et now() en UTC quel que soit le fuseau du
        # client ou du rôle. Pas de `-c timezone=UTC` au démarrage : PgBouncer
        # refuse `options` ; il suit en revanche TimeZone (ParameterStatus) et
        # le rejoue sur chaque backend attribué.
        @event.listens_for(engine, "connect")
        def _utc_session(dbapi_connection, connection_record):
            with dbapi_connection.cursor() as cur:
                cur.execute("SET TIME ZONE 'UTC'")
            dbapi_connection.commit()

        # CORE-14 : bornes posées par SET LOCAL au début de CHAQUE transaction de ce moteur.
        # PgBouncer (mode transaction) partage les backends entre cœur, worker et CDC sous le
        # même rôle : un SET de session ou un ALTER ROLE fuirait vers des jobs longs légitimes.
        bounds: list[str] = []
        if statement_timeout_ms > 0:
            bounds.append(f"SET LOCAL statement_timeout = {int(statement_timeout_ms)}")
        if idle_in_transaction_timeout_ms > 0:
            bounds.append(
                "SET LOCAL idle_in_transaction_session_timeout = "
                f"{int(idle_in_transaction_timeout_ms)}"
            )
        if bounds:

            @event.listens_for(engine, "begin")
            def _bound_transaction(conn):
                for statement in bounds:
                    conn.exec_driver_sql(statement)

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def core_table_names() -> frozenset[str]:
    """Noms des tables du cœur, calculés APRÈS import de tous les modules
    models. Les imports paresseux sont indispensables : un appelant peut être
    importé avant app.items/app.configs (ordre alphabétique dans main.py), et
    ``Base.metadata`` ne connaît que les modèles déjà importés. Source de
    vérité de la denylist du registre de collections."""
    from app.alerts import models as alerts_models  # noqa: F401
    from app.apikeys import models as apikeys_models  # noqa: F401
    from app.appexport import models as appexport_models  # noqa: F401
    from app.attachments import models as attachments_models  # noqa: F401
    from app.audit import models as audit_models  # noqa: F401
    from app.collect import models as collect_models  # noqa: F401
    from app.collections import models as collections_models  # noqa: F401
    from app.compliance import models as compliance_models  # noqa: F401
    from app.configs import models  # noqa: F401
    from app.copilot import models as copilot_models  # noqa: F401
    from app.dataexport import models as dataexport_models  # noqa: F401
    from app.export import models as export_models  # noqa: F401
    from app.extensions import models as extensions_models  # noqa: F401
    from app.geocoding import models as geocoding_models  # noqa: F401
    from app.harvest import models as harvest_models  # noqa: F401
    from app.history import models as history_models  # noqa: F401
    from app.ingestion import models as ingestion_models  # noqa: F401
    from app.items import models as items_models  # noqa: F401
    from app.mapicons import models as mapicons_models  # noqa: F401
    from app.notifications import models as notifications_models  # noqa: F401
    from app.outbox import models as outbox_models  # noqa: F401
    from app.pipelines import models as pipelines_models  # noqa: F401
    from app.public_submit import models as public_submit_models  # noqa: F401
    from app.quality import models as quality_models  # noqa: F401
    from app.quotas import models as quotas_models  # noqa: F401
    from app.raster import models as raster_models  # noqa: F401
    from app.ratelimit import models as ratelimit_models  # noqa: F401
    from app.relations import models as relations_models  # noqa: F401
    from app.reports import models as reports_models  # noqa: F401
    from app.roles import models as roles_models  # noqa: F401
    from app.saved_queries import models as saved_queries_models  # noqa: F401
    from app.secrets import models as secrets_models  # noqa: F401
    from app.sharing import models as sharing_models  # noqa: F401
    from app.tenants import models as tenants_models  # noqa: F401
    from app.terrain3d import models as terrain3d_models  # noqa: F401
    from app.tileset3d import models as tileset3d_models  # noqa: F401
    from app.users import models as users_models  # noqa: F401

    return frozenset(Base.metadata.tables)


def init_db(engine: Engine) -> None:
    # Import models (via core_table_names) so they register on Base.metadata
    # before create_all.
    core_table_names()

    # Alembic migrations (core/alembic/versions/) are the sole source of truth
    # for schema on real databases (Postgres). create_all() is only safe/used
    # for the fast-test and local-dev SQLite path, where there is no migration
    # history to conflict with. Running it against Postgres too would race
    # with `alembic upgrade head`: whichever runs second fails with
    # "relation already exists".
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)


def retry_on_sqlite_row_corruption[T](read: Callable[[], T]) -> T:
    """Relit `read()` jusqu'à 3 fois si SQLAlchemy lève `IndexError` en
    matérialisant une ligne — l'artefact de curseur documenté dans
    `make_engine` (StaticPool + connexion SQLite en mémoire partagée entre
    threads, jamais reproductible en prod). La ligne en base n'a pas bougé,
    seule cette lecture a été corrompue par la course ; une relecture
    immédiate suffit."""
    attempts = 3
    for attempt in range(attempts):
        try:
            return read()
        except IndexError:
            if attempt == attempts - 1:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


@contextmanager
def request_scoped_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Own the transaction boundary for one request/test.

    Repository/writer functions never commit themselves — they only
    ``flush()`` within the open transaction. This wrapper commits once when
    the block completes successfully, or rolls back everything on any
    exception, so a mid-request failure can never leave a partial write
    (e.g. an orphaned Item with no linked Config).
    """
    with session_factory() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_session() -> Iterator[Session]:  # pragma: no cover - overridden at runtime
    raise RuntimeError("get_session dependency not configured")
