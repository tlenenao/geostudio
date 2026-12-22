# core/tests/test_db_roles_runtime.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-02 : preuve d'intégration du moindre privilège.

Contexte : `rls_scope` fait déjà `SET LOCAL ROLE gis_rls` depuis un superutilisateur, ce qui
applique la RLS dans le scope ; ce qui était contournable, c'est tout le reste (le superutilisateur
ignore la RLS, peut désactiver le trigger d'`audit_log`, lire la base Keycloak).

Prouvé : (1) une installation neuve s'applique entièrement en rôle migrateur non superutilisateur ;
(2) `SET ROLE gis_rls` fonctionne depuis le runtime non superutilisateur (appartenance exigée) et
isole les tenants ; (3) le runtime ne peut ni désactiver la garde d'`audit_log`, ni supprimer la
table, ni créer de rôle, ni ouvrir la base Keycloak ; (4) le CDC lit toutes les lignes ; (5) une
table créée par le migrateur après le bootstrap est utilisable par le runtime (privilèges par
défaut).

Limite assumée (D1) : hors `rls_scope`, le runtime reste propriétaire des tables de collection
qu'il crée, donc non soumis à leur RLS (pas de FORCE ROW LEVEL SECURITY : le code système lit ces
tables en entier) ; la RLS des tables de plateforme est post-1.0."""

import uuid

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from alembic import command
from app.audit.writer import write_audit
from app.collections.ddl import apply_collection_ddl
from app.features.rls import rls_scope
from scripts import db_roles
from scripts.ensure_procrastinate_schema import ensure_schema
from tests.test_db_roles import _plain, role_sandbox  # noqa: F401  (fixture)
from tests.test_migrations_p09 import _cfg, _seed_base

pytestmark = pytest.mark.postgis


@pytest.fixture()
def fresh_install(role_sandbox, monkeypatch):  # noqa: F811
    sb = role_sandbox
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.bootstrap(conn, sb.names, sb.passwords)
    migrator = sb.url_for(sb.names.migrator)
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", migrator)
    monkeypatch.setenv("DATABASE_URL", migrator)
    command.upgrade(_cfg(), "head")  # installation neuve entière, en rôle NON superutilisateur
    ensure_schema(_plain(migrator))
    with sa.create_engine(migrator, poolclass=NullPool).begin() as conn:
        _seed_base(conn)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
    return sb


def _app_session(sb) -> Session:
    return Session(sa.create_engine(sb.url_for(sb.names.app), poolclass=NullPool))


def test_runtime_is_neither_superuser_nor_bypassrls(fresh_install):
    with _app_session(fresh_install) as s:
        row = s.execute(
            sa.text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    assert tuple(row) == (False, False)


def test_rls_scope_isolates_tenants_from_the_non_superuser_runtime(fresh_install):
    with _app_session(fresh_install) as s:
        s.execute(
            sa.text(
                "CREATE TABLE public.sec_coll "
                "(id serial PRIMARY KEY, tenant_id text NOT NULL, name text)"
            )
        )
        apply_collection_ddl(s, "sec_coll", tenant_id="t1")
        s.execute(sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES ('t1', 'a'), ('t2', 'b')"))
        s.commit()
        with rls_scope(s, "t1", geo_limits=None):
            assert s.execute(sa.text("SELECT count(*) FROM sec_coll")).scalar_one() == 1
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="row-level security"):
            with rls_scope(s, "t1", geo_limits=None):
                s.execute(sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES ('t2', 'x')"))
        s.rollback()


def test_runtime_cannot_disable_or_drop_the_audit_guard(fresh_install):
    with _app_session(fresh_install) as s:
        write_audit(
            s,
            tenant_id="t1",
            actor_id="u1",
            actor_kind="user",
            action="sec.test",
            object_type="test",
            object_id="1",
            payload={},
        )
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="append-only"):
            s.execute(sa.text("UPDATE audit_log SET action = 'tampered'"))
        s.rollback()
        for statement in (
            "ALTER TABLE audit_log DISABLE TRIGGER audit_log_guard",
            "DROP TABLE audit_log",
            "TRUNCATE audit_log",
            "CREATE ROLE sec_intruder",
        ):
            with pytest.raises(sa.exc.ProgrammingError, match="permission denied|must be owner"):
                s.execute(sa.text(statement))
            s.rollback()


def test_runtime_cannot_hijack_the_tile_version_definer_function(fresh_install):
    """#274 : `app_bump_tile_version()` est SECURITY DEFINER (migrateur). Avec `public` dans son
    search_path, le runtime (CREATE sur `public`) pouvait y poser un opérateur `=(varchar, name)`
    plus spécifique que celui de pg_catalog, exécuté en migrateur (CVE-2018-1058) : propriétaire
    d'`audit_log`, il peut en désactiver la garde."""
    with _app_session(fresh_install) as s:
        s.execute(
            sa.text(
                "CREATE TABLE public.sec_hijack (id serial PRIMARY KEY, tenant_id text NOT NULL)"
            )
        )
        apply_collection_ddl(s, "sec_hijack", tenant_id="t1")
        s.execute(
            sa.text(
                "CREATE FUNCTION public.sec_eq(varchar, name) RETURNS boolean LANGUAGE plpgsql "
                "AS $$ BEGIN RAISE EXCEPTION 'hijack as %', current_user; END $$"
            )
        )
        s.execute(
            sa.text(
                "CREATE OPERATOR public.= (LEFTARG = varchar, RIGHTARG = name, "
                "FUNCTION = public.sec_eq)"
            )
        )
        s.commit()
        # Hors rls_scope : pas de GUC app.tenant_id, la fonction lit la dernière version.
        s.execute(sa.text("INSERT INTO sec_hijack (tenant_id) VALUES ('t1')"))
        s.commit()


def test_definer_functions_never_resolve_names_in_a_writable_schema(fresh_install):
    """Toute fonction SECURITY DEFINER doit figer un search_path sans schéma où le runtime peut
    créer des objets (ni `public`, ni search_path hérité de l'appelant)."""
    sb = fresh_install
    with psycopg.connect(sb.admin_url) as conn:
        rows = conn.execute(
            "SELECT p.oid::regprocedure::text, coalesce(p.proconfig, '{}') "
            "FROM pg_proc p WHERE p.prosecdef "
            "AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')"
        ).fetchall()
    assert len(rows) >= 2, "geostudio_pitr_ages + app_bump_tile_version attendues"
    assert [f for f, cfg in rows if "search_path=pg_catalog, pg_temp" not in cfg] == []


def test_privilege_matrix_negatives(fresh_install):
    """#274 §5 : chaque rôle n'a que ce dont son processus a besoin (matrice du runbook)."""
    sb = fresh_install
    n = sb.names
    with _app_session(sb) as s:
        s.execute(sa.text("CREATE TABLE public.sec_mx (id serial PRIMARY KEY, tenant_id text)"))
        apply_collection_ddl(s, "sec_mx", tenant_id="t1")
        s.commit()
    denied = {
        n.app: (
            f'SET ROLE "{n.migrator}"',
            f'SET ROLE "{n.cdc}"',
            "ALTER TABLE collections DISABLE ROW LEVEL SECURITY",
            "SELECT rolpassword FROM pg_authid",
        ),
        n.cdc: (
            "INSERT INTO sec_mx (tenant_id) VALUES ('t1')",
            "DELETE FROM collections",
            "CREATE TABLE public.sec_cdc_x (id int)",
            "SET ROLE gis_rls",
        ),
        n.monitor: (
            "SELECT count(*) FROM audit_log",
            "SELECT count(*) FROM sec_mx",
            "SELECT count(*) FROM tenants",
        ),
    }
    for role, statements in denied.items():
        # GUC posé : sinon le planificateur évalue la policy (current_setting strict) avant le
        # contrôle de privilège de l'exécuteur, et l'erreur masquerait le refus attendu.
        with psycopg.connect(_plain(sb.url_for(role)), options="-c app.tenant_id=t1") as conn:
            for statement in statements:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(statement)
                conn.rollback()
    with _app_session(sb) as s:
        write_audit(
            s,
            tenant_id="t1",
            actor_id="u1",
            actor_kind="user",
            action="sec.test",
            object_type="test",
            object_id="1",
            payload={},
        )
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="append-only"):
            s.execute(sa.text("DELETE FROM audit_log"))


def test_runtime_cannot_open_the_keycloak_database(fresh_install):
    sb = fresh_install
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(sb.url_for(sb.names.app, sb.names.keycloak_db))).close()


def test_cdc_role_reads_every_tenant(fresh_install):
    sb = fresh_install
    with _app_session(sb) as s:
        s.execute(
            sa.text("CREATE TABLE public.sec_cdc (id serial PRIMARY KEY, tenant_id text NOT NULL)")
        )
        apply_collection_ddl(s, "sec_cdc", tenant_id="t1")
        s.execute(sa.text("INSERT INTO sec_cdc (tenant_id) VALUES ('t1'), ('t2')"))
        s.commit()
    with psycopg.connect(_plain(sb.url_for(sb.names.cdc))) as conn:
        assert conn.execute("SELECT count(*) FROM sec_cdc").fetchone()[0] == 2
        assert conn.execute("SELECT count(*) FROM collections").fetchone()[0] >= 0


def test_cdc_role_can_create_a_logical_slot(fresh_install):
    sb = fresh_install
    with psycopg.connect(_plain(sb.url_for(sb.names.cdc)), autocommit=True) as conn:
        if conn.execute("SHOW wal_level").fetchone()[0] != "logical":
            pytest.skip("postgis-test sans wal_level=logical")
        slot = f"sec_{uuid.uuid4().hex[:8]}"
        conn.execute("SELECT pg_create_logical_replication_slot(%s, 'wal2json')", (slot,))
        conn.execute("SELECT pg_drop_replication_slot(%s)", (slot,))


def test_procrastinate_schema_uses_the_migration_url(monkeypatch, fresh_install):
    from scripts import ensure_procrastinate_schema

    seen = {}
    monkeypatch.setattr(
        ensure_procrastinate_schema, "ensure_schema", lambda url: seen.setdefault("url", url) and []
    )
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", "postgresql+psycopg://m:p@h/db")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://a:p@h/db")
    ensure_procrastinate_schema.main()
    assert seen["url"] == "postgresql://m:p@h/db"


def test_table_created_by_migrator_after_bootstrap_is_usable_by_runtime(fresh_install):
    """M4 : privilèges par défaut du migrateur (ALTER DEFAULT PRIVILEGES), sans GRANT explicite."""
    sb = fresh_install
    with sa.create_engine(sb.url_for(sb.names.migrator), poolclass=NullPool).begin() as conn:
        conn.execute(sa.text("CREATE TABLE public.sec_later (id serial PRIMARY KEY, v text)"))
    with _app_session(sb) as s:
        s.execute(sa.text("INSERT INTO sec_later (v) VALUES ('a')"))
        s.commit()
        assert s.execute(sa.text("SELECT count(*) FROM sec_later")).scalar_one() == 1
