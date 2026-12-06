# SPDX-License-Identifier: Apache-2.0
"""Instance procrastinate.App partagée par tout le cœur — un seul worker
process (docker-compose.yml, service `worker`) exécute toutes les tâches de
tous les modules `*.jobs`/`*.tasks`, quel que soit le domaine qui les a
déférées. Module volontairement hors du contrat de couches import-linter
(comme app.db) : app.items et app.collections doivent pouvoir l'importer
sans que ce soit une violation de couche.

`import_paths` est nécessaire (pas cosmétique) : docker-compose.yml lance le
worker avec `procrastinate --app app.jobs.app worker ...`, qui n'importe QUE
ce module (pour résoudre `app.jobs.app`) — pas app.ingestion.tasks,
app.items.jobs ni app.collections.jobs, les modules qui enregistrent
réellement les tâches (`@app.task(...)`) sur cette App partagée en import
time. Sans `import_paths`, le worker démarre avec un registre de tâches vide
(hors tâches builtin) et toute tâche déférée par un autre process (qui, lui,
a bien importé ces modules) échoue faute d'être connue du worker. Procrastinate
importe ces chemins lui-même, paresseusement, via `App.perform_import_paths()`
au démarrage du worker (et de `configure_task`) — voir
`tests/test_jobs.py::test_import_paths_registers_all_domain_tasks`."""

import contextlib
import os
from collections.abc import Iterator

import procrastinate
import psycopg_pool

from app import observability
from app.settings import get_settings, reject_example_values

# Le worker réel (docker-compose.yml, `python -m procrastinate --app
# app.jobs.app worker ...`) n'exécute jamais app.main/create_app() — la même
# raison exacte que celle documentée ci-dessus pour import_paths : quel que
# soit le process qui importe ce module EST le point d'entrée du worker.
# setup() doit donc être appelé ici pour que le worker ait un TracerProvider/
# MeterProvider OTLP et des logs JSON — sans quoi otel_worker_middleware crée
# des spans contre un tracer proxy no-op jamais exportés. Idempotent
# (_configured), donc sans risque même si create_app() l'appelle aussi dans
# le même process (API + worker co-localisés, tests, etc.).
observability.setup()
# CORE-06 : le worker ne passe jamais par create_app() — même validation à l'import.
reject_example_values(get_settings())


def _conninfo() -> str:
    # .get() avec repli, jamais os.environ[...] : ce module est importé
    # transitivement par app.main dans toute la suite de tests, y compris
    # les tests SQLite qui ne définissent jamais DATABASE_URL — un KeyError
    # ici casserait la collecte pytest entière. Le repli n'est jamais
    # utilisé pour de vrai (le worker/cœur déployés reçoivent toujours
    # DATABASE_URL via docker-compose).
    database_url = os.environ.get("DATABASE_URL", "postgresql://localhost/geostudio_dev")
    return database_url.replace("postgresql+psycopg://", "postgresql://")


# PgBouncer en pool transaction (docker-compose.yml, POOL_MODE=transaction) :
# l'autoprepare de psycopg3 nomme des statements côté serveur qui entrent en
# collision d'un backend à l'autre. Même raison et même remède que
# app/db.py (connect_args["prepare_threshold"] = None).
CONNECTION_KWARGS: dict[str, object] = {"prepare_threshold": None}


async def _utc_async(conn) -> None:
    # REV-301 : même garantie que app/db.py (REV-280g) pour les connexions du
    # pool procrastinate. SET (pas `options`, refusé par PgBouncer).
    await conn.execute("SET TIME ZONE 'UTC'")
    await conn.commit()


def _utc_sync(conn) -> None:
    conn.execute("SET TIME ZONE 'UTC'")
    conn.commit()


app = procrastinate.App(
    # PsycopgConnector (async), pas SyncPsycopgConnector : le CLI procrastinate
    # refuse tout connecteur qui n'est pas une sous-classe de BaseAsyncConnector
    # (`procrastinate --app app.jobs.app worker`, la commande exacte de
    # docker-compose.yml, levait "The connector provided by the app is not
    # async" — le worker ne démarrait jamais). PsycopgConnector reste
    # utilisable en synchrone par `.defer(...)` dans les routes FastAPI (non
    # async) : tant qu'il n'est pas ouvert explicitement en async, il crée un
    # SyncPsycopgConnector interne à la demande (get_sync_connector()).
    connector=procrastinate.PsycopgConnector(
        conninfo=_conninfo(), kwargs=dict(CONNECTION_KWARGS), configure=_utc_async
    ),
    import_paths=[
        "app.ingestion.tasks",
        "app.items.jobs",
        "app.collections.jobs",
        "app.cdc.jobs",
        "app.harvest.jobs",
        "app.pipelines.jobs",
        "app.alerts.jobs",
        "app.export.jobs",
        "app.appexport.jobs",
        "app.dataexport.jobs",
        "app.geocoding.jobs",
        "app.reports.jobs",
        "app.tileset3d.jobs",
        "app.terrain3d.jobs",
        "app.raster.jobs",
        "app.security.jobs",
        "app.compliance.jobs",
        "app.quality.jobs",
        "app.webhooks.jobs",
        "app.jobs.recovery",
    ],
    worker_defaults={"worker_middleware": [observability.otel_worker_middleware]},
)


@contextlib.contextmanager
def open_sync_defer() -> Iterator[None]:
    """Ouvre le connecteur SYNC de `app` pour les `task.defer(...)` des routes
    FastAPI (threadpool) — sans cela `AppNotOpen` (RC-1). Pool ouvert SANS
    attendre (`wait=False`, contrairement à `SyncPsycopgConnector.open()` qui
    bloque 30 s puis lève) : une base momentanément injoignable au démarrage
    ne bloque ni ne fait tomber l'API, les `defer` échouent seulement le temps
    de l'indisponibilité. Le worker, lui, ouvre l'App via le CLI procrastinate.
    # ponytail: pose le pool sur `_pool`/`_pool_args` (privés procrastinate) —
    # `open(pool=...)` marquerait le pool « externe » et `close()` ne le
    # libérerait plus ; à revoir à chaque montée de version de procrastinate."""
    if not os.environ.get("DATABASE_URL", "").startswith("postgresql"):
        # Process sans base Postgres (tests unitaires SQLite) : ouvrir un pool vers un
        # conninfo inutilisable ferait attendre chaque `defer` 30 s au lieu d'échouer.
        yield
        return
    connector = app.connector.get_sync_connector()
    pool = psycopg_pool.ConnectionPool(
        **{**connector._pool_args, "configure": _utc_sync},  # type: ignore[attr-defined]
        open=False,
        check=psycopg_pool.ConnectionPool.check_connection,
    )
    pool.open()
    connector._pool = pool  # type: ignore[attr-defined]
    try:
        yield
    finally:
        connector.close()  # type: ignore[attr-defined]
