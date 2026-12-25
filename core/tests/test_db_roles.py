# core/tests/test_db_roles.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-02 : rôles Postgres à moindre privilège (core/scripts/db_roles.py).

Les rôles sont globaux au cluster : chaque test suffixe leurs noms (sessions concurrentes sur le
même postgis-test, piège SP-49) et les supprime en sortie."""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from alembic import command
from app.collections.ddl import _GEO_LIMIT_FUNCTION_SQL
from scripts import db_roles
from scripts.db_roles import RoleNames
from scripts.ensure_procrastinate_schema import ensure_schema
from tests.test_migrations_p09 import _cfg, _seed_base

pytestmark = pytest.mark.postgis


def _plain(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


@dataclass
class Sandbox:
    url_for: Callable[[str, str], str]
    names: RoleNames
    passwords: dict[str, str]
    admin_url: str
    db: str


@pytest.fixture()
def role_sandbox(test_db_url):
    suffix = uuid.uuid4().hex[:8]
    names = RoleNames(
        app=f"gsapp_{suffix}",
        migrator=f"gsmig_{suffix}",
        cdc=f"gscdc_{suffix}",
        monitor=f"gsmon_{suffix}",
        keycloak=f"gskc_{suffix}",
        keycloak_db=f"gskcdb_{suffix}",
    )
    passwords = {key: f"pw{key}{suffix}" for key in db_roles.ATTRIBUTES}
    db = f"gs_sec_{suffix}"
    base = make_url(test_db_url)
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{db}"'))

    def url_for(user: str, database: str = db) -> str:
        password = base.password if user == base.username else passwords[_key_of(names, user)]
        return base.set(username=user, password=password, database=database).render_as_string(
            hide_password=False
        )

    try:
        yield Sandbox(url_for, names, passwords, _plain(url_for(base.username)), db)
    finally:
        with admin.connect() as conn:
            for database in (db, names.keycloak_db):
                conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{database}"'))
            if conn.execute(
                sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": names.monitor}
            ).first():  # sinon DROP ROLE échoue (privilège sur la base postgres)
                conn.execute(sa.text(f'REVOKE ALL ON DATABASE postgres FROM "{names.monitor}"'))
            for role in (names.app, names.migrator, names.cdc, names.monitor, names.keycloak):
                conn.execute(sa.text(f'DROP ROLE IF EXISTS "{role}"'))
        admin.dispose()


def _key_of(names: RoleNames, user: str) -> str:
    return next(k for k in db_roles.ATTRIBUTES if getattr(names, k) == user)


def _bootstrap(sandbox: Sandbox) -> None:
    with psycopg.connect(sandbox.admin_url, autocommit=True) as conn:
        db_roles.bootstrap(conn, sandbox.names, sandbox.passwords)


def _scalar(url: str, query: str, params: tuple = ()):
    with psycopg.connect(_plain(url)) as conn:
        return conn.execute(query, params).fetchone()[0]


def test_runtime_and_migrator_are_least_privilege(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    for role in (n.app, n.migrator, n.monitor, n.keycloak):
        row = _scalar(
            role_sandbox.admin_url,
            "SELECT (rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication)::text "
            "FROM pg_roles WHERE rolname = %s",
            (role,),
        )
        assert row == "(f,f,f,f,f)", (role, row)
    cdc = _scalar(
        role_sandbox.admin_url,
        "SELECT (rolsuper, rolbypassrls, rolreplication)::text FROM pg_roles WHERE rolname = %s",
        (n.cdc,),
    )
    assert cdc == "(f,t,t)"


def test_bootstrap_is_idempotent_and_resyncs_passwords(role_sandbox):
    _bootstrap(role_sandbox)
    role_sandbox.passwords["app"] = "rotated-password"
    _bootstrap(role_sandbox)
    assert _scalar(role_sandbox.url_for(role_sandbox.names.app), "SELECT current_user") == (
        role_sandbox.names.app
    )


def test_runtime_is_member_of_the_rls_roles_and_migrator_can_grant_them(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    for rls in db_roles.RLS_ROLES:
        assert _scalar(role_sandbox.admin_url, "SELECT pg_has_role(%s, %s, 'MEMBER')", (n.app, rls))
        assert _scalar(
            role_sandbox.admin_url,
            "SELECT pg_has_role(%s, %s, 'USAGE WITH ADMIN OPTION')",
            (n.migrator, rls),
        )


def test_keycloak_has_its_own_database_and_no_access_to_the_app_database(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    assert (
        _scalar(role_sandbox.url_for(n.keycloak, n.keycloak_db), "SELECT current_database()")
        == n.keycloak_db
    )
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(role_sandbox.url_for(n.keycloak))).close()
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(role_sandbox.url_for(n.app, n.keycloak_db))).close()


def test_publication_is_owned_by_the_runtime(role_sandbox):
    _bootstrap(role_sandbox)
    owner = _scalar(
        role_sandbox.admin_url,
        "SELECT pg_get_userbyid(pubowner) FROM pg_publication WHERE pubname = %s",
        (db_roles.PUBLICATION,),
    )
    assert owner == role_sandbox.names.app


def test_empty_password_is_refused_before_any_change(role_sandbox):
    role_sandbox.passwords["cdc"] = ""
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        with pytest.raises(ValueError, match="cdc"):
            db_roles.bootstrap(conn, role_sandbox.names, role_sandbox.passwords)
    assert (
        _scalar(
            role_sandbox.admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname = %s",
            (role_sandbox.names.app,),
        )
        == 0
    )


def test_main_reports_a_missing_password_without_a_traceback(monkeypatch, capsys, role_sandbox):
    monkeypatch.setenv("CORE_DB_SUPERUSER_URL", role_sandbox.admin_url)
    for var in (
        "PG_APP_PASSWORD",
        "PG_MIGRATOR_PASSWORD",
        "PG_CDC_PASSWORD",
        "PG_MONITOR_PASSWORD",
        "KC_DB_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)
    assert db_roles.main(["bootstrap"]) == 2
    err = capsys.readouterr().err
    assert "PG_APP_PASSWORD" in err


def test_attribute_fragments_never_grant_superuser_powers_to_the_runtime():
    assert (
        "NOSUPERUSER" in db_roles.ATTRIBUTES["app"] and "NOBYPASSRLS" in db_roles.ATTRIBUTES["app"]
    )
    assert (
        "NOSUPERUSER" in db_roles.ATTRIBUTES["migrator"]
        and "NOBYPASSRLS" in db_roles.ATTRIBUTES["migrator"]
    )
    assert not re.search(r"(?<!NO)SUPERUSER", " ".join(db_roles.ATTRIBUTES.values()))


@pytest.fixture()
def legacy_v02_instance(role_sandbox, monkeypatch):
    """Instance v0.2 simulée : tout appartient au superutilisateur, Keycloak dans la même base."""
    superuser = role_sandbox.url_for(make_url(role_sandbox.admin_url).username)
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", superuser)
    monkeypatch.setenv("DATABASE_URL", superuser)
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        for ext in db_roles.EXTENSIONS:
            conn.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
    command.upgrade(_cfg(), "head")
    ensure_schema(role_sandbox.admin_url)
    eng = sa.create_engine(superuser)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(
            sa.text("CREATE TABLE legacy_coll (id serial PRIMARY KEY, tenant_id text NOT NULL)")
        )
        conn.execute(
            sa.text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column, "
                "created_at, updated_at) "
                "VALUES ('legacy_coll', 't1', 'u1', 'legacy_coll', 'L', 'id', now(), now())"
            )
        )
        conn.execute(sa.text("CREATE TABLE realm (id varchar(36) PRIMARY KEY, name varchar(255))"))
        conn.execute(sa.text("INSERT INTO realm VALUES ('r1', 'geostudio')"))
        conn.execute(
            sa.text(
                "CREATE TABLE user_entity (id varchar(36) PRIMARY KEY, realm_id varchar(36), "
                "service_account_client_link varchar(36))"
            )
        )
        conn.execute(sa.text("INSERT INTO user_entity VALUES ('k1', 'r1')"))
        conn.execute(sa.text("CREATE TABLE databasechangelog (id varchar(255))"))
        # v0.2 : le runtime (superutilisateur) créait la fonction à la 1re collection géo.
        conn.execute(sa.text(_GEO_LIMIT_FUNCTION_SQL))
    eng.dispose()
    return role_sandbox


def _owner(url: str, table: str) -> str:
    return _scalar(
        url, "SELECT tableowner FROM pg_tables WHERE schemaname='public' AND tablename=%s", (table,)
    )


def test_transfer_moves_platform_to_migrator_and_collections_to_runtime(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        moved = db_roles.transfer_ownership(conn, sb.names)
    assert {"items", "audit_log", "procrastinate_jobs", "alembic_version", "legacy_coll"} <= set(
        moved
    )
    assert _owner(sb.admin_url, "items") == sb.names.migrator
    assert _owner(sb.admin_url, "procrastinate_jobs") == sb.names.migrator
    assert _owner(sb.admin_url, "legacy_coll") == sb.names.app
    assert (
        _scalar(
            sb.admin_url,
            "SELECT pg_get_userbyid(proowner) FROM pg_proc WHERE proname = 'audit_log_guard'",
        )
        == sb.names.migrator
    )
    assert (
        _scalar(
            sb.admin_url,
            "SELECT pg_get_userbyid(typowner) FROM pg_type "
            "WHERE typname = 'procrastinate_job_status'",
        )
        == sb.names.migrator
    )


def test_transfer_never_grants_the_runtime_on_foreign_tables(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
        assert db_roles.list_foreign_tables(conn, sb.names) == [
            "databasechangelog",
            "realm",
            "user_entity",
        ]
    assert _owner(sb.admin_url, "realm") != sb.names.migrator
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _scalar(sb.url_for(sb.names.app), "SELECT count(*) FROM realm")


def test_runtime_can_write_platform_tables_after_transfer(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
    with psycopg.connect(_plain(sb.url_for(sb.names.app))) as conn:
        conn.execute("UPDATE users SET first_name = 'x' WHERE id = 'u1'")
        conn.execute(
            "INSERT INTO procrastinate_jobs (queue_name, task_name) VALUES ('etl', 'sec.test')"
        )
        assert conn.execute("SELECT count(*) FROM legacy_coll").fetchone()[0] == 0
        # R02 (V5) : montée réelle v0.2.0 -> edge, 1er import GeoJSON en échec « must be owner
        # of function app_geo_limit » (ensure_geo_limit_policy la recrée au runtime).
        conn.execute(_GEO_LIMIT_FUNCTION_SQL)


def test_transfer_gives_the_runtime_the_geo_limit_function_it_replaces_at_runtime(
    legacy_v02_instance,
):
    """Montée v0.2 : `app_geo_limit` posée par l'ancien rôle unique ; le runtime la remplace à
    chaque import de collection géométrique (CREATE OR REPLACE exige d'en être propriétaire)."""
    from app.collections.ddl import _GEO_LIMIT_FUNCTION_SQL

    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        conn.execute(_GEO_LIMIT_FUNCTION_SQL)
        db_roles.transfer_ownership(conn, sb.names)
    owner_sql = "SELECT pg_get_userbyid(proowner) FROM pg_proc WHERE proname = 'app_geo_limit'"
    assert _scalar(sb.admin_url, owner_sql) == sb.names.app
    with psycopg.connect(_plain(sb.url_for(sb.names.app)), autocommit=True) as conn:
        conn.execute(_GEO_LIMIT_FUNCTION_SQL)  # ne lève plus InsufficientPrivilege


def test_transfer_is_idempotent(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
        assert db_roles.transfer_ownership(conn, sb.names) == []


def test_check_keycloak_blocks_when_legacy_tables_exist_and_target_is_empty(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert (
            db_roles.check_keycloak(conn, sb.admin_url, sb.names) == db_roles.EXIT_LEGACY_KEYCLOAK
        )
    kc_url = _plain(sb.url_for(sb.names.keycloak, sb.names.keycloak_db))
    with psycopg.connect(kc_url, autocommit=True) as kc:
        kc.execute("CREATE TABLE realm (id varchar(36) PRIMARY KEY, name varchar(255))")
        kc.execute(
            "CREATE TABLE user_entity (id varchar(36) PRIMARY KEY, realm_id varchar(36), "
            "service_account_client_link varchar(36))"
        )
    # Table `realm` créée par Liquibase mais realm `geostudio` pas (ou pas encore) importé.
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert (
            db_roles.check_keycloak(conn, sb.admin_url, sb.names) == db_roles.EXIT_LEGACY_KEYCLOAK
        )
    with psycopg.connect(kc_url, autocommit=True) as kc:
        kc.execute("INSERT INTO realm VALUES ('r1', 'geostudio')")
    # Realm présent mais sans utilisateur alors que l'ancienne base en avait.
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert (
            db_roles.check_keycloak(conn, sb.admin_url, sb.names) == db_roles.EXIT_LEGACY_KEYCLOAK
        )
    with psycopg.connect(kc_url, autocommit=True) as kc:
        kc.execute("INSERT INTO user_entity VALUES ('k1', 'r1')")
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert db_roles.check_keycloak(conn, sb.admin_url, sb.names) == 0


def test_check_keycloak_passes_on_a_fresh_install(role_sandbox):
    _bootstrap(role_sandbox)
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        assert db_roles.check_keycloak(conn, role_sandbox.admin_url, role_sandbox.names) == 0


def test_passwords_are_scram_verifiers_and_login_works(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    stored = _scalar(
        role_sandbox.admin_url, "SELECT passwd FROM pg_shadow WHERE usename = %s", (n.app,)
    )
    assert stored.startswith("SCRAM-SHA-256$")
    assert role_sandbox.passwords["app"] not in stored
    assert _scalar(role_sandbox.url_for(n.app), "SELECT current_user") == n.app


def test_runtime_and_keycloak_cannot_connect_to_postgres_db(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    for role in (n.app, n.keycloak):
        with pytest.raises(psycopg.OperationalError, match="CONNECT privilege"):
            _scalar(role_sandbox.url_for(role, "postgres"), "SELECT 1")
    assert _scalar(role_sandbox.url_for(n.monitor, "postgres"), "SELECT 1") == 1


def test_clear_password_never_appears_in_the_sql_sent_by_bootstrap(role_sandbox, monkeypatch):
    """Revue T1 (I2) : le serveur hache lui-même un `PASSWORD` en clair, donc lire `pg_shadow` ne
    prouve rien ; on espionne le SQL émis (il finit dans les journaux et `pg_stat_activity`)."""
    sent: list[str] = []
    original = psycopg.Cursor.execute

    def spy(self, query, params=None, **kwargs):
        text = query.as_string(self.connection) if hasattr(query, "as_string") else str(query)
        sent.append(text + " " + repr(params))
        return original(self, query, params, **kwargs)

    monkeypatch.setattr(psycopg.Cursor, "execute", spy)
    _bootstrap(role_sandbox)
    assert any("PASSWORD" in s for s in sent)
    for clear in role_sandbox.passwords.values():
        assert not [s for s in sent if clear in s]


def test_monitor_reads_the_pitr_ages_through_a_definer_function_only(role_sandbox):
    """Revue T4 (I2) : `pg_stat_file`/`pg_ls_dir` sont réservées aux superutilisateurs ; le monitor
    n'a que `pg_monitor`. Sans la fonction SECURITY DEFINER, `ops-pitr-archive` alerterait à vie."""
    _bootstrap(role_sandbox)
    url = role_sandbox.url_for(role_sandbox.names.monitor)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _scalar(url, "SELECT (pg_stat_file('/nonexistent/.since', true)).modification")
    # Sans PITR (aucun /wal-archive) : des âges, jamais NULL ni erreur (la série reste présente).
    with psycopg.connect(_plain(url)) as conn:
        ship_age, base_age = conn.execute(
            "SELECT ship_age, base_age FROM public.geostudio_pitr_ages()"
        ).fetchone()
    assert ship_age is not None and base_age is not None
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _scalar(role_sandbox.url_for(role_sandbox.names.app), "SELECT * FROM geostudio_pitr_ages()")


def test_each_role_carries_its_own_transaction_bounds(role_sandbox):
    """REV-405 : bornes posées par rôle (le worker partage le runtime, jobs longs : plafond large ;
    migrateur et CDC sans statement_timeout : migrations longues, walsender)."""
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    expected = {
        n.app: ("1h", "15min"),
        n.migrator: ("0", "15min"),
        n.cdc: ("0", "15min"),
        n.monitor: ("30s", "1min"),
    }
    for role, bounds in expected.items():
        with psycopg.connect(_plain(role_sandbox.url_for(role))) as conn:
            got = conn.execute(
                "SELECT current_setting('statement_timeout'), "
                "current_setting('idle_in_transaction_session_timeout')"
            ).fetchone()
        assert got == bounds, role
    with psycopg.connect(_plain(role_sandbox.url_for(n.app))) as conn:
        assert conn.execute("SHOW jit").fetchone() == (
            "off",
        )  # tuiles : JIT plus long que la lecture
