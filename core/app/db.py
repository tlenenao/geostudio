# SPDX-License-Identifier: Apache-2.0
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def psycopg_url(url: str) -> str:
    """Le cœur ne parle à PostgreSQL qu'avec psycopg 3 : ses gardes d'erreur lisent
    `exc.orig.sqlstate`, que psycopg2 n'expose pas (il a `pgcode`). Or `postgresql://` sans
    pilote sélectionne psycopg2 sous SQLAlchemy : `rls_scope` masquait alors l'erreur SQL
    d'origine par l'échec du RESET ROLE (25P02 non reconnu). On normalise l'URL nue et on
    refuse tout autre pilote."""
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if not url.startswith("postgresql+psycopg://"):
        raise ValueError(
            "DATABASE_URL doit être une URL postgresql:// ou postgresql+psycopg:// "
            "(seul PostgreSQL via psycopg 3 est supporté)"
        )
    return url


def make_engine(
    url: str,
    *,
    statement_timeout_ms: int = 0,
    idle_in_transaction_timeout_ms: int = 0,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout: float = 30,
) -> Engine:
    """CORE-05 : PostgreSQL seulement (tests compris, via la fixture core_db)."""
    url = psycopg_url(url)
    # PgBouncer en pool transaction : l'autoprepare de psycopg3 nomme des statements côté
    # serveur qui entrent en collision d'un backend à l'autre (DuplicatePreparedStatement).
    # pre_ping : les Engines en cache survivent à un redémarrage de pgbouncer/postgres.
    # Pool : défauts de SQLAlchemy (5 + 10 par process, 30 s d'attente) ; au-delà, l'API répond
    # 503 database_busy (Z08, bootstrap/errors.py).
    engine = create_engine(
        url,
        connect_args={"prepare_threshold": None},
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
    )

    # REV-280g : horodatages et now() en UTC quel que soit le fuseau du client ou du rôle. Pas
    # de `-c timezone=UTC` au démarrage : PgBouncer refuse `options` ; il suit TimeZone
    # (ParameterStatus) et le rejoue sur chaque backend attribué.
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
            f"SET LOCAL idle_in_transaction_session_timeout = {int(idle_in_transaction_timeout_ms)}"
        )
    if bounds:

        @event.listens_for(engine, "begin")
        def _bound_transaction(conn):
            # Un seul aller-retour : sans paramètre, psycopg 3 envoie les deux ordres ensemble.
            conn.exec_driver_sql("; ".join(bounds))

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def core_table_names() -> frozenset[str]:
    """Noms des tables du cœur, calculés APRÈS import de tous les modules
    models. Les imports paresseux sont indispensables : un appelant peut être
    importé avant app.items/app.configs (ordre alphabétique dans main.py), et
    ``Base.metadata`` ne connaît que les modèles déjà importés. Source de
    vérité de la denylist du registre de collections."""
    from app import idempotency  # noqa: F401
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
    from app.looks import models as looks_models  # noqa: F401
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
    from app.starter import models as starter_models  # noqa: F401
    from app.tenants import models as tenants_models  # noqa: F401
    from app.terrain3d import models as terrain3d_models  # noqa: F401
    from app.tileset3d import models as tileset3d_models  # noqa: F401
    from app.users import models as users_models  # noqa: F401

    return frozenset(Base.metadata.tables)


def init_db(engine: Engine) -> None:
    """Enregistre tous les modèles sur Base.metadata. Le schéma réel vient des migrations
    Alembic (et, en test, de la fixture de session `_core_schema`)."""
    core_table_names()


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
