# SPDX-License-Identifier: Apache-2.0
"""Fixtures partagées. Les tests du cœur tournent sur PostGIS via `core_db` (CORE-05) ;
ce conftest porte aussi l'infra PostGIS (`pg_engine`…) et la clé de test fixe du coffre
de secrets (SP-15e, ci-dessous)."""

import gc
import http.client
import json
import os
import re
import statistics
import time
import weakref
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import settings as _hyp_settings
from sqlalchemy import Engine, create_engine, event, text

from app.db import Base, core_table_names, make_session_factory, psycopg_url
from app.tile_proxy import clear_cache as _clear_tile_proxy_cache

# v0.3-A : profil unique des oracles — reproductible (derandomize), aucune base
# d'exemples écrite sur disque, pas de deadline (DuckDB/PROJ ont un démarrage à froid).
_hyp_settings.register_profile(
    "geostudio", max_examples=60, deadline=None, derandomize=True, database=None, print_blob=True
)
_hyp_settings.load_profile("geostudio")


@pytest.fixture(scope="session", autouse=True)
def _duckdb_extensions_installed():
    """#302 : le code applicatif ne fait que `LOAD` ; l'image les installe au build, la session
    de test les installe ici (no-op si déjà en cache ~/.duckdb)."""
    import duckdb

    c = duckdb.connect()
    for name in ("httpfs", "spatial"):
        c.execute(f"INSTALL {name}")
    c.execute("INSTALL h3 FROM community")
    c.close()


@pytest.fixture(autouse=True)
def _fresh_tile_proxy_cache():
    """AUD-056 : le cache de tuiles TiTiler est un état de processus, isolé par test."""
    _clear_tile_proxy_cache()


@pytest.fixture(autouse=True)
def _no_periodic_jobs(monkeypatch):
    """Un worker de test n'exécute que ce que le test diffère : sinon les balayages périodiques
    s'y glissent dès que l'horloge passe un multiple de 5 min (porte de release v0.6.2)."""

    async def _idle(self):
        return None

    monkeypatch.setattr("procrastinate.periodic.PeriodicDeferrer.worker", _idle)


# Valeur fixe, committée, dev/test uniquement — create_app() (SP-15e)
# valide CORE_SECRETS_MASTER_KEY de façon eager ; sans ce défaut, TOUT test
# appelant create_app() (le pattern `env()` répété dans tout le dépôt)
# échouerait à la collecte. setdefault() : un test qui monkeypatch.setenv()
# explicitement (ex. test_secrets_crypto.py) reste maître de sa propre
# valeur.
os.environ.setdefault("CORE_SECRETS_MASTER_KEY", "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=")
# Même raison, même patron (SP-26/3.1) : create_app() refuse désormais de
# démarrer en CORE_AUTH_MODE=mock (le défaut de _mock_mode() quand la
# variable est absente) sans CORE_ENV=development. setdefault() : un test
# qui monkeypatch.setenv("CORE_ENV", ...) explicitement reste maître de sa
# propre valeur (ex. test_mock_mode_guard.py ci-dessus).
os.environ.setdefault("CORE_ENV", "development")
# CORE-04/05 : `app.main` construit `app = create_app()` à l'import, qui refuse de démarrer
# sans DATABASE_URL. Défaut délibérément INJOIGNABLE (port 9 refusé) : un test qui touche la
# base sans la fixture core_db échoue bruyamment au lieu de tomber sur une base silencieuse.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://no-core-db@127.0.0.1:9/no-core-db")
# SEC-06 : en production, un nouveau compte est Lecteur. La suite historique a été écrite
# quand tout nouveau compte était Créateur (fixtures qui créent des items avec un compte
# neuf) : elle garde ce comportement explicitement ; test_default_role.py couvre le défaut.
os.environ.setdefault("CORE_DEFAULT_ROLE", "creator")
# QDC-08 : op expérimentales et preuve de travail suivent les défauts LIVRÉS (éteintes / exigée) ;
# un test qui a besoin du contraire le demande par fixture (`experimental_ops`, `pow_disabled`),
# cf. tests/test_shipped_defaults.py. `CORE_ENV=development` reste global (seule voie du mode
# mock, SP-26) et `If-Match: *` reste injecté (REV-383, marqueur `strict_if_match`).
# AUD-029 : la suite exerce le corps du run en processus (monkeypatch) ; l'isolation réelle
# est testée explicitement (tests/test_pipeline_isolation.py, test_pipeline_jobs_isolation.py).
os.environ.setdefault("CORE_ETL_RUN_ISOLATION", "inline")
# Même pilote que le cœur pour toute la suite (fixtures et lectures directes de la variable) :
# une URL `postgresql://` y sélectionnait psycopg2 et faisait échouer
# test_scope_preserves_original_sql_error, longtemps classé « intermittent ».
if os.environ.get("CORE_TEST_DATABASE_URL"):
    os.environ["CORE_TEST_DATABASE_URL"] = psycopg_url(os.environ["CORE_TEST_DATABASE_URL"])

# T08 : après les défauts d'environnement ci-dessus (la clé du coffre est lue à l'import).
from app.settings import reset_settings  # noqa: E402
from tests import factories  # noqa: E402

_original_setenv = pytest.MonkeyPatch.setenv
_original_delenv = pytest.MonkeyPatch.delenv


def _setenv_and_reset(self, name, value, prepend=None):
    _original_setenv(self, name, value, prepend)
    reset_settings()


def _delenv_and_reset(self, name, raising=True):
    _original_delenv(self, name, raising)
    reset_settings()


# CORE-06 : get_settings() est mis en cache par processus ; un monkeypatch.setenv/delenv
# doit être vu immédiatement, comme quand chaque site relisait os.environ.
pytest.MonkeyPatch.setenv = _setenv_and_reset
pytest.MonkeyPatch.delenv = _delenv_and_reset


@pytest.fixture(autouse=True)
def _fresh_settings():
    reset_settings()
    yield
    reset_settings()


@pytest.fixture
def pow_disabled(monkeypatch):
    """QDC-08 : la preuve de travail est exigée par défaut (comme en production) ; un test
    qui n'exerce pas la PoW la coupe EXPLICITEMENT."""
    monkeypatch.setenv("CORE_PUBLIC_SUBMIT_POW_DISABLED", "1")


@pytest.fixture
def experimental_ops(monkeypatch):
    """QDC-08 : les op expérimentales sont éteintes par défaut (comme en production) ; un test
    qui les exerce les allume EXPLICITEMENT."""
    monkeypatch.setenv("CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED", "true")


# Fichier de test EICAR, assemblé à l'exécution : jamais contigu dans le dépôt (un antivirus de
# poste ne met pas ce conftest en quarantaine).
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


@pytest.fixture
def fake_clamd(monkeypatch):
    """REV-451 : faux clamd (protocole INSTREAM) sur 127.0.0.1 ; CORE_CLAMAV_ADDRESS le pointe.
    Répond FOUND si le flux contient la chaîne EICAR, OK sinon (ou `reply` s'il est posé) ;
    `streams` garde chaque flux reçu."""
    import socket
    import struct
    import threading
    from types import SimpleNamespace

    server = socket.create_server(("127.0.0.1", 0))
    state = SimpleNamespace(streams=[], reply=None)

    def _recv_exact(conn, n):
        data = b""
        while len(data) < n and (part := conn.recv(n - len(data))):
            data += part
        return data

    def _serve():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn:
                if _recv_exact(conn, 10) != b"zINSTREAM\0":
                    continue
                stream = b""
                while size := struct.unpack("!I", _recv_exact(conn, 4))[0]:
                    stream += _recv_exact(conn, size)
                state.streams.append(stream)
                found = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in stream
                reply = state.reply or (
                    b"stream: Eicar-Test-Signature FOUND\0" if found else b"stream: OK\0"
                )
                conn.sendall(reply)

    threading.Thread(target=_serve, daemon=True).start()
    monkeypatch.setenv("CORE_CLAMAV_ADDRESS", f"127.0.0.1:{server.getsockname()[1]}")
    yield state
    server.close()


_WRITE_GUARDED = re.compile(r"^(/v1)?/(configs/(?!.*/rollback)[^/]+(/[^/]+)?|items/[^/]+)$")


@pytest.fixture(autouse=True)
def _implicit_if_match(request, monkeypatch):
    """REV-383 : `If-Match` est obligatoire (428) sur PUT /configs et PATCH /items. La plupart des
    tests n'exercent pas la concurrence : on leur injecte `If-Match: *` (écrasement explicite).
    `@pytest.mark.strict_if_match` désactive l'injection (tests de 428/412)."""
    if request.node.get_closest_marker("strict_if_match"):
        return
    original = TestClient.request

    def patched(self, method, url, **kwargs):
        if method.upper() in {"PUT", "PATCH"} and _WRITE_GUARDED.match(str(url).split("?")[0]):
            headers = dict(kwargs.get("headers") or {})
            if not any(k.lower() == "if-match" for k in headers):
                headers["If-Match"] = "*"
            kwargs["headers"] = headers
        return original(self, method, url, **kwargs)

    monkeypatch.setattr(TestClient, "request", patched)


# M07 (#276) : durée moyenne de chaque fichier en CI (scripts/ci/core_shard_durations.py).
SHARD_DURATIONS: dict[str, float] = json.loads(
    (Path(__file__).parent / "shard_durations.json").read_text()
)


def assign_shards(files: list[str], total: int, weights: dict[str, float]) -> dict[str, int]:
    """Fichier -> index (0-based) de shard. Par FICHIER : fixtures de module et tests
    couplés restent ensemble. Plus long d'abord, vers le shard le moins chargé (LPT) ; un
    fichier absent des mesures pèse la médiane. Chaque shard collecte la même suite, donc
    calcule la même répartition."""
    default = statistics.median(weights.values()) if weights else 1.0
    loads = [0.0] * total
    out: dict[str, int] = {}
    for f in sorted(set(files), key=lambda f: (-weights.get(f, default), f)):
        i = min(range(total), key=lambda k: (loads[k], k))
        out[f] = i
        loads[i] += weights.get(f, default)
    return out


def pytest_collection_modifyitems(config, items):
    """CORE_TEST_SHARD=i/N (i de 1 à N) : ne garde que les tests du shard i.
    Sert à répartir la suite sur N jobs CI (ci.yml, `core-tests`)."""
    spec = os.environ.get("CORE_TEST_SHARD")
    if not spec:
        return
    index, total = (int(x) for x in spec.split("/"))
    shard = assign_shards([i.nodeid.split("::")[0] for i in items], total, SHARD_DURATIONS)
    kept = [i for i in items if shard[i.nodeid.split("::")[0]] == index - 1]
    config.hook.pytest_deselected(items=[i for i in items if i not in kept])
    items[:] = kept


@pytest.fixture()
def httpserver(make_httpserver):
    """Remplace la fixture de pytest-httpserver : le serveur est partagé par la session et un
    gestionnaire lent d'un test précédent (client parti sur délai) inscrivait sa requête dans le
    journal du test suivant. Serveur mono-thread : obtenir une réponse prouve qu'il a fini."""
    connection = http.client.HTTPConnection(make_httpserver.host, make_httpserver.port, timeout=30)
    try:
        connection.request("GET", "/__drain__")
        connection.getresponse().read()
    finally:
        connection.close()
    make_httpserver.clear()
    return make_httpserver


@pytest.fixture()
def frozen_clock(monkeypatch):
    """Les limiteurs comptent par fenêtre fixe (`time.time() // fenêtre`) : sans horloge figée,
    un changement de minute entre deux appels remet le budget à zéro (rouge aléatoire en CI)."""
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)


@pytest.fixture(scope="session")
def test_db_url():
    """URL du postgis de test, point unique du skip conditionnel (P27.01/02).
    CORE_REQUIRE_DB=1 (posé en CI) transforme le skip silencieux en échec."""
    url = os.environ.get("CORE_TEST_DATABASE_URL")
    if not url:
        msg = "CORE_TEST_DATABASE_URL non défini — test postgis skippé"
        if os.environ.get("CORE_REQUIRE_DB") == "1":
            pytest.fail(msg + " (CORE_REQUIRE_DB=1 : base réelle obligatoire)")
        pytest.skip(msg)
    return url


def _ensure_rls_roles(conn) -> None:
    for role in ("gis_rls", "gis_rls_masked"):
        conn.execute(
            text(
                f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') "
                f"THEN CREATE ROLE {role} NOLOGIN; END IF; END $$;"
            )
        )


@pytest.fixture(scope="session", autouse=True)
def _rls_roles_survive_downgrades():
    """Les rôles RLS sont globaux au cluster : le downgrade de 0042/0008 qu'un test de migration
    joue dans une base jetable du MÊME cluster les supprime dès qu'aucune autre base ne leur
    accorde de privilège. pg_engine (session) ne les recrée pas : tout test DDL/RLS suivant du
    même processus échouait en `role "gis_rls" does not exist` (shard CI selon l'ordre des
    fichiers). Toutes les suites appellent `alembic.command.downgrade` : on rétablit
    l'invariant juste après, sans toucher aux migrations."""
    from alembic import command

    original = command.downgrade

    def downgrade(*args, **kwargs):
        try:
            return original(*args, **kwargs)
        finally:
            if url := os.environ.get("CORE_TEST_DATABASE_URL"):
                engine = create_engine(url)
                try:
                    with engine.begin() as conn:
                        _ensure_rls_roles(conn)
                finally:
                    engine.dispose()

    command.downgrade = downgrade
    yield
    command.downgrade = original


@pytest.fixture(scope="session")
def pg_engine(test_db_url):
    url = test_db_url
    engine = create_engine(url)
    # Les rôles RLS et les extensions vector/pg_trgm existent dans la base de
    # test (idempotent) : les tests DDL (SP-3) et d'embedding (SP-7)
    # construisent leur schéma via Base.metadata.create_all(), jamais
    # `alembic upgrade head` — la migration seule ne suffit donc pas ici.
    # gis_rls_masked (GAP-22, Task 2/0042) suit le même besoin : les tests
    # DDL qui exercent sync_masked_role_grants() (Task 3) contournent aussi
    # la migration, révisé en revue de la Task 3.
    with engine.begin() as conn:
        _ensure_rls_roles(conn)
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        # GEO-06 : apply_collection_ddl pose un trigger sur app_bump_tile_version(), dont la
        # migration 0311 est l'unique source ; create_all ne la crée pas.
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('app_bump_tile_version_fn'))"))
        conn.execute(text(tile_version_function_sql()))
    yield engine
    engine.dispose()


def tile_version_function_sql() -> str:
    import importlib.util

    path = Path(__file__).parents[1] / "alembic/versions/0311_tile_version_definer_search_path.py"
    spec = importlib.util.spec_from_file_location("_migration_0311", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.FUNCTION_SQL


@pytest.fixture(scope="session")
def chromium_available():
    """Sonde le binaire Chromium de Playwright sans jamais ouvrir de page ;
    skip proprement (miroir du patron pg_engine ci-dessus)
    si le package n'est pas installé ou si `playwright install --with-deps
    chromium` n'a pas été exécuté dans cet environnement. Utilise
    start()/stop() explicites (jamais le context manager `with
    sync_playwright()`) : c'est le même patron que
    app/export/jobs.py::_launch_and_navigate — voir son commentaire sur la
    fuite de driver/event-loop qui corrompt le Runner anyio partagé par les
    tests async du même process si stop() n'est jamais appelé."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright non installé — test playwright skippé")
    driver = sync_playwright().start()
    try:
        executable = Path(driver.chromium.executable_path)
    finally:
        driver.stop()
    if not executable.exists():
        if os.environ.get("GEOSTUDIO_REQUIRE_CHROMIUM") == "1":
            pytest.fail(f"binaire Chromium introuvable ({executable}) alors qu'il est exigé")
        pytest.skip(
            f"binaire Chromium introuvable ({executable}) — "
            "playwright install --with-deps chromium requis — test playwright skippé"
        )


@pytest.fixture()
def pg_session_factory(pg_engine):
    return make_session_factory(pg_engine)


@pytest.fixture(scope="session")
def pg_engine_with_procrastinate_schema(pg_engine):
    """pg_engine, avec le schéma procrastinate (table procrastinate_jobs et
    dépendances) appliqué s'il est absent. apply_schema() n'est PAS
    idempotent — un second appel sur une base où le schéma existe déjà lève
    (CREATE TYPE échoue), vérifié empiriquement — d'où la garde has_table()
    pour rester rejouable d'une session pytest à l'autre sur une base de
    test persistante."""
    import procrastinate
    from sqlalchemy import inspect as sa_inspect

    if not sa_inspect(pg_engine).has_table("procrastinate_jobs"):
        conninfo = os.environ["CORE_TEST_DATABASE_URL"].replace(
            "postgresql+psycopg://", "postgresql://"
        )
        app = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=conninfo))
        with app.open():
            app.schema_manager.apply_schema()
    return pg_engine


@pytest.fixture(scope="session")
def dcat_shacl_shapes():
    """Shapes SHACL DCAT-AP 2.1.1 officielles, vendues statiquement (jamais de
    récupération réseau en test). Chargées une fois par session pytest."""
    import rdflib

    g = rdflib.Graph()
    g.parse(
        Path(__file__).parent / "fixtures" / "dcat" / "dcat-ap-SHACL.ttl",
        format="turtle",
    )
    return g


# AUD-192 : les tests d'aller-retour des migrations rétrogradent des bases PEUPLÉES (leur objet,
# piège n°8) ; la garde de downgrade destructif (app/migration_guard.py) est donc levée par défaut
# ici. test_migrations_populated.py la rétablit explicitement (monkeypatch.delenv) pour la tester.
os.environ.setdefault("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", "1")


@pytest.fixture(autouse=True)
def _clear_verified_callers():
    """Le registre des appelants vérifiés (limiteur, SEC-07) est global au process."""
    from app.ratelimit import limiter

    limiter._verified.clear()
    yield
    limiter._verified.clear()


@pytest.fixture(scope="session")
def _core_schema(pg_engine_with_procrastinate_schema):
    """CORE-05 : schéma du cœur posé une fois par session (create_all, patron des fixtures pg_*
    existantes ; l'aller-retour des migrations a ses propres tests). Rejouable : create_all ne
    crée que l'absent. Après une migration qui modifie une table existante, recréer la base
    (DROP/CREATE DATABASE gs_v1_core) : create_all n'altère jamais une table (piège SP-42)."""
    engine = pg_engine_with_procrastinate_schema
    core_table_names()  # enregistre tous les modèles sur Base.metadata
    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        procrastinate = (
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename LIKE 'procrastinate\\_%'"
                )
            )
            .scalars()
            .all()
        )
    tables = [t.name for t in Base.metadata.sorted_tables] + list(procrastinate)
    # Un TRUNCATE de ~100 tables coûte ~0,5 s (E/S) : on ne vide que les tables non vides.
    probe = text(
        " UNION ALL ".join(f"SELECT '{t}' WHERE EXISTS (SELECT 1 FROM \"{t}\")" for t in tables)
    )
    truncate = (probe, tables)
    return engine, truncate


_PUBLIC_TABLES = text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")


def _blank(core_schema) -> set[str]:
    """Vide la base partagée ; rend les tables présentes avant le test."""
    engine, (probe, _) = core_schema
    with engine.begin() as conn:
        dirty = conn.execute(probe).scalars().all()
        if dirty:
            conn.execute(
                text("TRUNCATE " + ", ".join(f'"{t}"' for t in dirty) + " RESTART IDENTITY CASCADE")
            )
        return set(conn.execute(_PUBLIC_TABLES).scalars())


def _drop_new_tables(engine: Engine, before: set[str]) -> None:
    # REV-577 : une table de données créée par le test (`incidents`…) survivait au TRUNCATE et
    # cassait le prochain test du shard qui la recrée (DuplicateTable).
    with engine.begin() as conn:
        for t in sorted(set(conn.execute(_PUBLIC_TABLES).scalars()) - before):
            conn.execute(text(f'DROP TABLE IF EXISTS "{t}" CASCADE'))


@pytest.fixture(autouse=True)
def _blank_pg_engine(request):
    """Un test qui prend `pg_engine` sans `core_db` partait des lignes laissées par le précédent
    (échec selon l'ordre d'exécution) : même base vierge que `core_db`."""
    names = request.fixturenames
    if "pg_engine" not in names or "core_db" in names:
        yield
        return
    core_schema = request.getfixturevalue("_core_schema")
    before = _blank(core_schema)
    yield
    _drop_new_tables(core_schema[0], before)


@pytest.fixture()
def core_db(_core_schema, test_db_url, monkeypatch):
    """CORE-05 : base PostGIS vierge pour un test."""
    engine = _core_schema[0]
    before = _blank(_core_schema)
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    # Le connecteur procrastinate fige son conninfo à l'import de app.jobs (vide hors
    # DATABASE_URL) : open_sync_defer() ouvrirait un pool vers un conninfo invalide et chaque defer
    # attendrait l'expiration du pool (504 du copilote). On le pointe sur la base de test : les
    # defer réussissent dans la vraie table procrastinate_jobs.
    from app import jobs

    monkeypatch.setitem(
        jobs.app.connector._pool_args,
        "conninfo",
        test_db_url.replace("postgresql+psycopg://", "postgresql://"),
    )
    monkeypatch.setattr(jobs.app.connector, "_sync_connector", None)
    opened: weakref.WeakSet[Engine] = weakref.WeakSet()

    def _track(connection):
        opened.add(connection.engine)

    # Chaque create_app()/make_engine() du test ouvre son propre pool : sans dispose(), des
    # centaines de tests épuisent max_connections du conteneur de test.
    pids: set[int] = set()

    def _track_pid(dbapi_connection, _record):
        # Les tests réels ouvrent aussi des moteurs non-Postgres (pymssql, oracledb) : pas d'`info`.
        info = getattr(dbapi_connection, "info", None)
        if info is not None:
            pids.add(info.backend_pid)

    event.listen(Engine, "engine_connect", _track)
    event.listen(Engine, "connect", _track_pid)
    try:
        yield test_db_url
    finally:
        event.remove(Engine, "engine_connect", _track)
        event.remove(Engine, "connect", _track_pid)
        # Une Session non fermée ne rend sa connexion au pool qu'au ramasse-miettes. gc.collect()
        # coûte ~0,3 s (×3 sous couverture) : à chaque test, il triplait la durée des shards CI
        # (timeout 45 min du shard 3). On ne le paie que si une connexion est encore empruntée.
        if any(getattr(e.pool, "checkedout", lambda: 0)() for e in opened):
            gc.collect()
        for other in list(opened):
            if other is not engine:
                other.dispose()
        # Une connexion encore « idle in transaction » (session fuitée par le test) bloquerait le
        # TRUNCATE du test suivant : on ne coupe QUE les connexions ouvertes par ce test, dans ce
        # processus (jamais celles d'une autre session sur la base partagée).
        if pids:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE pid = ANY(:pids) AND datname = current_database() "
                        "AND state = 'idle in transaction'"
                    ),
                    {"pids": list(pids)},
                )
        _drop_new_tables(engine, before)


# T08 : fixtures de données communes, fabriquées par tests/factories.py. Un fichier qui
# définit sa propre fixture du même nom garde la main (résolution pytest au plus proche).
@pytest.fixture()
def session_factory(core_db):
    return factories.session_factory(core_db)


@pytest.fixture()
def session(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture()
def tenant(session):
    # Commité : l'audit passe par une session séparée (FK audit_log.tenant_id).
    return factories.tenant(session, commit=True)


@pytest.fixture()
def user(session, tenant):
    # Utilisateur réel : `created_by` des secrets est une vraie FK vers `users.id`.
    return factories.user(session, tenant_id=tenant.id, sub="u1", commit=True)


@pytest.fixture()
def tenant_and_user(session):
    return factories.tenant_and_user(session)


@pytest.fixture()
def app_client(core_db, monkeypatch):
    """Client HTTP de l'app en mode mock, agissant comme `factories.mock_user`.

    Attributs posés : `session_factory`, `tenant`, `mock_user` (voir les tests MCP).
    """
    from app import db
    from app.db import request_scoped_session
    from app.main import create_app

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_BASE_URL", "http://localhost:8200")
    # create_app() construit son propre moteur depuis DATABASE_URL (posé par core_db) :
    # la fixture et l'app partagent la même base de test.
    Session = factories.session_factory(core_db)
    with Session() as setup_session:
        tenant = factories.tenant(setup_session)
        mock_user = factories.mock_user(setup_session, tenant_id=tenant.id, commit=True)

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    test_client = TestClient(app, base_url="http://localhost:8200")
    test_client.session_factory = Session  # type: ignore[attr-defined]
    test_client.tenant = tenant  # type: ignore[attr-defined]
    test_client.mock_user = mock_user  # type: ignore[attr-defined]
    return test_client
