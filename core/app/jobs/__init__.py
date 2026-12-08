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

import atexit
import contextlib
import threading
from collections.abc import Iterator
from typing import Any, cast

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
    # Jamais KeyError : ce module est importé par app.main dès la collecte pytest. Chaîne vide
    # = connecteur jamais ouvert (create_app() et le worker refusent de démarrer sans base).
    return (get_settings().database_url or "").replace("postgresql+psycopg://", "postgresql://")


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
        conninfo=_conninfo(),
        kwargs=dict(CONNECTION_KWARGS),
        configure=_utc_async,
        # ponytail: pool async du worker laissé au `timeout` par défaut de psycopg_pool (30 s) :
        # il sert aussi la boucle de fetch de procrastinate, qu'un délai court ferait échouer
        # sous charge. Les balayages s'arrêtent au premier échec : un essai (≤ 30 s par tick)
        # en général, mais 3 essais sur reports/jobs.py et pipelines/jobs.py (balayage
        # planifié), soit jusqu'à ~90 s par élément dû ; passer `timeout=` ici si cette
        # attente devient gênante.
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


# Un pool par conninfo (suivi revue plan t1) : un pool figé sur la première URL lue (dans
# la suite de tests, l'adresse injoignable par défaut) servirait tous les `defer` suivants.
_SYNC_POOLS: dict[str, psycopg_pool.ConnectionPool] = {}
_SYNC_POOL_LOCK = threading.Lock()


def _sync_pool() -> psycopg_pool.ConnectionPool:
    """Pool SYNC des `task.defer(...)` des routes (threadpool FastAPI), un par process et
    par conninfo. Ouvert SANS attendre (`wait=False`) : une base momentanément injoignable
    au démarrage ne bloque ni ne fait tomber l'API, les `defer` échouent seulement le temps
    de l'indisponibilité. Fermé à la sortie du process (le connecteur ne ferme jamais un
    pool qu'on lui a fourni). Verrouillé : deux threads ne créent jamais deux pools."""
    conninfo = _conninfo()
    with _SYNC_POOL_LOCK:
        pool = _SYNC_POOLS.get(conninfo)
        if pool is None:
            pool = _SYNC_POOLS[conninfo] = psycopg_pool.ConnectionPool(
                conninfo=conninfo,
                kwargs=dict(CONNECTION_KWARGS),
                configure=_utc_sync,
                open=False,
                check=psycopg_pool.ConnectionPool.check_connection,
                # Suivi revue t9 : attente d'une connexion bornée (défaut psycopg_pool 30 s) ;
                # 3 essais d'enqueue() rendent alors le 503 en ~15 s au pire, pas ~90 s.
                timeout=5.0,
            )
            pool.open(wait=False)
        return pool


def close_sync_pool() -> None:
    """Ferme tous les pools SYNC (idempotent ; l'atexit reste le filet). Le connecteur de
    `app` ne tient que `_CURRENT_SYNC_POOL` : l'usage suivant recrée un pool."""
    with _SYNC_POOL_LOCK:
        pools = list(_SYNC_POOLS.values())
        _SYNC_POOLS.clear()
    for pool in pools:
        pool.close()


atexit.register(close_sync_pool)


class _CurrentSyncPool:
    """Ce que le connecteur SYNC de `app` adopte à la place d'un pool : il garde à vie le
    premier pool fourni (`App.open` suivant sans effet, `App.close` sans effet sur un pool
    externe, CORE-13 interdit d'y toucher autrement). Fermer ce pool-là rendrait tout
    `defer` ultérieur du process en `PoolClosed` (deux lifespans successifs dans la suite
    de tests) ; ici chaque connexion est prise sur le pool courant, recréé après
    `close_sync_pool()`. Le connecteur n'appelle que `connection()`."""

    def connection(self, *args: Any, **kwargs: Any) -> Any:
        return _sync_pool().connection(*args, **kwargs)


_CURRENT_SYNC_POOL = cast(psycopg_pool.ConnectionPool, _CurrentSyncPool())


@contextlib.contextmanager
def open_sync_defer() -> Iterator[None]:
    """Ouvre le connecteur SYNC de `app` pour les `task.defer(...)` des routes (RC-1,
    sans quoi `AppNotOpen`) et ferme les pools SYNC à la sortie (arrêt du lifespan de
    l'API, fin du sous-processus d'un run). Réentrant : un second appel (create_app()
    rappelé par la suite de tests) retrouve un pool neuf. Le worker, lui, ouvre l'App
    via `scripts.run_worker`."""
    app.open(_CURRENT_SYNC_POOL)
    _sync_pool()  # ouverture sans attente dès l'entrée, comme avant
    try:
        yield
    finally:
        close_sync_pool()
