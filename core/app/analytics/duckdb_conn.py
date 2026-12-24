# SPDX-License-Identifier: Apache-2.0
"""Connexion DuckDB in-process, ÉPHÉMÈRE PAR REQUÊTE (SP-11b) — pas de pool
ni de connexion partagée entre requêtes concurrentes (simplicité d'abord,
le coût de chargement des extensions — dizaines de ms — est négligeable
face au budget de 2s ; cf. spec §Architecture, à revisiter seulement si le
profilage montre un goulot réel). Extensions httpfs (lecture S3/MinIO),
spatial (ST_Intersects sur la colonne géométrie WKB du GeoParquet CDC)
et h3 (fonctions H3, SP-15c, transform.h3Aggregate)
installées une fois sur le disque de l'image lors du build (`core/Dockerfile`,
étape dédiée juste après l'installation des paquets Python — jamais à
l'exécution) et vérifiées contre `core/duckdb-extensions.lock.json`, chargées à
chaque connexion (`LOAD` seul, autoinstall/autoload coupés) sans accès réseau.
Hors image (poste de dev), installer les trois extensions une fois, comme le fait
le conftest des tests ; `LOAD` échoue fermé si l'une manque.

Les valeurs SET ci-dessous viennent de variables d'environnement serveur
(pas d'entrée utilisateur) : interpolées directement, comme le reste du
cœur fait déjà confiance à ses propres variables d'environnement (ex.
CORE_BASE_URL dans app/main.py)."""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import duckdb

from app.settings import get_settings

_VANISHED = ("no files found", "http 404", "nosuchkey", "not found", "no such file or directory")
logger = logging.getLogger(__name__)


def fetch_row(conn: duckdb.DuckDBPyConnection, sql: str, params: Any = None) -> tuple[Any, ...]:
    """Ligne d'une requête qui en rend toujours une (agrégat, DESCRIBE filtré connu) ;
    aucune ligne = invariant rompu, erreur explicite plutôt qu'un `None[0]`."""
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise RuntimeError(f"query returned no row: {sql[:80]}")
    return row


def retry_on_vanished_file[T](fn: Callable[[], T]) -> T:
    """DATA-10 : une compaction peut effacer un fichier listé par un glob en cours de
    lecture (après sa grâce). Une seule relecture : le glob est réévalué."""
    try:
        return fn()
    except duckdb.IOException as exc:
        if not any(m in str(exc).lower() for m in _VANISHED):
            raise
        logger.info("lac : fichier disparu pendant la lecture, relecture unique (%s)", exc)
        return fn()


def _load(conn: duckdb.DuckDBPyConnection, *names: str) -> None:
    """#302 : LOAD seulement — jamais d'INSTALL (donc jamais de téléchargement de code natif)
    à l'exécution ; les extensions sont installées et vérifiées (sha256) au build de l'image,
    cf. `duckdb-extensions.lock.json`. Absente => LOAD échoue (fermé), pas de repli réseau."""
    conn.execute("SET autoinstall_known_extensions=false")
    conn.execute("SET autoload_known_extensions=false")
    for name in names:
        conn.execute(f"LOAD {name}")
    # h3 (communautaire) est chargé : plus aucun autre code communautaire sur cette connexion.
    conn.execute("SET allow_community_extensions=false")


def open_connection(
    *, endpoint_url: str, access_key: str, secret_key: str
) -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    _load(conn, "httpfs", "spatial", "h3")
    host = endpoint_url.split("://", 1)[-1]
    use_ssl = endpoint_url.startswith("https://")

    def q(v: str) -> str:
        return "'" + v.replace("'", "''") + "'"

    # REV-332 : CREATE SECRET et non SET s3_secret_access_key — current_setting()
    # et duckdb_settings() rendraient la clé à du SQL d'analyste/de pipeline ;
    # duckdb_secrets() la masque (redact=false est refusé).
    conn.execute(
        "CREATE OR REPLACE TEMPORARY SECRET lake (TYPE S3, "
        f"KEY_ID {q(access_key)}, SECRET {q(secret_key)}, ENDPOINT {q(host)}, "
        f"USE_SSL {str(use_ssl).lower()}, URL_STYLE 'path')"
    )
    # P16.03 : mémoire et débordement disque bornés (valeurs d'environnement
    # serveur, pas d'entrée utilisateur).
    conn.execute(f"SET memory_limit = '{get_settings().core_duckdb_memory_limit}'")
    conn.execute(f"SET max_temp_directory_size = '{get_settings().core_duckdb_max_temp_size}'")
    # P25.01 : threads bornés (comme sql_sandbox) pour qu'une requête HTTP
    # ne monopolise pas tous les coeurs.
    conn.execute(f"SET threads = {get_settings().core_duckdb_threads}")
    # REV-280g : fuseau fixé à la connexion (TIMESTAMPTZ, DATE_TRUNC, bornes
    # « YYYY-MM-DD ») au lieu de dépendre du fuseau de l'hôte ; aggregate.py le
    # repose par requête, par ceinture.
    conn.execute("SET TimeZone='UTC'")
    return conn


def statement_timeout_s() -> float:
    return get_settings().core_duckdb_statement_timeout_s


class StatementTimeout(Exception):
    pass


@contextmanager
def statement_timeout(
    conn: duckdb.DuckDBPyConnection, seconds: float | None = None
) -> Iterator[None]:
    """P25.01 : budget de temps d'une requête servie en HTTP — même mécanisme
    que sql_sandbox (Timer -> conn.interrupt). Lève StatementTimeout."""
    fired = threading.Event()

    def _fire() -> None:
        fired.set()
        conn.interrupt()

    timer = threading.Timer(statement_timeout_s() if seconds is None else seconds, _fire)
    timer.daemon = True
    timer.start()
    try:
        yield
    except duckdb.InterruptException as exc:
        raise StatementTimeout("query exceeded the time limit") from exc
    finally:
        timer.cancel()


def open_spatial_connection() -> duckdb.DuckDBPyConnection:
    """Connexion DuckDB in-process pour la seule conversion GPKG des exports
    (SP-16a) : contrairement à open_connection, ne touche jamais S3 — aucune
    variable d'environnement requise, aucun httpfs/h3 chargé."""
    conn = duckdb.connect(":memory:")
    _load(conn, "spatial")
    conn.execute("SET TimeZone='UTC'")  # REV-280g
    return conn


def open_local_connection() -> duckdb.DuckDBPyConnection:
    """Connexion DuckDB in-process pour le mini-serveur autoporté (SP-18c) :
    lit un instantané GeoParquet local (jamais S3/MinIO) — seule l'extension
    spatial est nécessaire (ST_Intersects/ST_MakeEnvelope/ST_AsGeoJSON/
    ST_GeomFromGeoJSON), aucune configuration s3_* requise."""
    conn = duckdb.connect(":memory:")
    _load(conn, "spatial")
    conn.execute("SET TimeZone='UTC'")  # REV-280g
    return conn
