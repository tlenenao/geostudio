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

REV-455 (S08) : la RLS des collections est FORCÉE (le runtime propriétaire y est soumis hors
`rls_scope`) et les tables de plateforme portant `tenant_id` ont leur RLS (migration 0330). Hors
scope, le prédicat retombe sur le tenant de l'instance `default` (ADR 0037) : le code système voit
tout ce tenant, jamais une ligne d'un autre."""

import re
import uuid

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from alembic import command
from app.audit.writer import write_audit
from app.collections.ddl import apply_collection_ddl, spatial_index_name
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


def _as_tenant(s: Session, tenant: str) -> None:
    """Pose `app.tenant_id` pour la transaction, sans changer de rôle (code système d'un tenant)."""
    s.execute(sa.text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant})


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
        _as_tenant(s, "t1")  # journal de tuiles (plateforme) écrit au tenant t1
        apply_collection_ddl(s, "sec_coll", tenant_id="t1")
        for tenant, name in (("t1", "a"), ("t2", "b")):
            _as_tenant(s, tenant)
            s.execute(
                sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES (:t, :n)"),
                {"t": tenant, "n": name},
            )
            s.commit()
        with rls_scope(s, "t1", geo_limits=None):
            assert s.execute(sa.text("SELECT count(*) FROM sec_coll")).scalar_one() == 1
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="row-level security"):
            with rls_scope(s, "t1", geo_limits=None):
                s.execute(sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES ('t2', 'x')"))
        s.rollback()


def test_bbox_read_under_rls_uses_the_spatial_index(fresh_install):
    """Banc P4 : `&&` non LEAKPROOF derrière la politique de tenant = balayage complet de la
    table à chaque tuile ou bbox, l'index GiST restant ignoré."""
    with _app_session(fresh_install) as s:
        s.execute(sa.text("CREATE TABLE gx (id serial PRIMARY KEY, geom geometry(Point, 4326))"))
        s.execute(
            sa.text(
                "INSERT INTO gx (geom) SELECT ST_SetSRID(ST_MakePoint(mod(g, 100), g / 100), 4326) "
                "FROM generate_series(0, 4999) g"
            )
        )
        apply_collection_ddl(s, "gx", tenant_id="default")
        s.commit()  # sans ANALYZE : apply_collection_ddl s'en charge
        bbox = "SELECT id FROM gx WHERE geom && ST_MakeEnvelope(1, 1, 2, 2, 4326)"
        with rls_scope(s, "default", geo_limits=None):
            plan = "\n".join(s.execute(sa.text(f"EXPLAIN {bbox}")).scalars())
    assert spatial_index_name("gx") in plan, plan
    # Sans limite géographique (cas courant), la politique ne doit pas écraser l'estimation :
    # 5 lignes au lieu de 5 000 privait les agrégats denses de parallélisme.
    with _app_session(fresh_install) as s, rls_scope(s, "default", geo_limits=None):
        top = s.execute(sa.text("EXPLAIN SELECT * FROM gx")).scalars().first()
    assert int(re.search(r"rows=(\d+)", top).group(1)) >= 1000, top


def test_runtime_cannot_disable_or_drop_the_audit_guard(fresh_install):
    with _app_session(fresh_install) as s:
        write_audit(
            s,
            tenant_id="default",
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
        apply_collection_ddl(s, "sec_hijack", tenant_id="default")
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
        s.execute(sa.text("INSERT INTO sec_hijack (tenant_id) VALUES ('default')"))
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


def test_definer_functions_are_not_executable_by_public(fresh_install):
    """#274 : une fonction SECURITY DEFINER s'exécute avec les droits de son propriétaire ; son
    EXECUTE ne doit donc pas rester au défaut PUBLIC (ACL NULL ou `=X/…`). Seule exception : une
    fonction de déclencheur (RETURNS trigger), non appelable directement par un utilisateur
    (« trigger functions can only be called as triggers »)."""
    sb = fresh_install
    with psycopg.connect(sb.admin_url) as conn:
        rows = conn.execute(
            "SELECT p.oid::regprocedure::text FROM pg_proc p WHERE p.prosecdef "
            "AND p.prorettype <> 'trigger'::regtype "
            "AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e') "
            "AND (p.proacl IS NULL OR EXISTS (SELECT 1 FROM aclexplode(p.proacl) a "
            "WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'))"
        ).fetchall()
        guarded = conn.execute(
            "SELECT count(*) FROM pg_proc p "
            "WHERE p.prosecdef AND p.prorettype <> 'trigger'::regtype"
        ).fetchone()
    assert guarded and guarded[0] >= 1, "geostudio_pitr_ages attendue (garde non vide)"
    assert [r[0] for r in rows] == []


def test_privilege_matrix_negatives(fresh_install):
    """#274 §5 : chaque rôle n'a que ce dont son processus a besoin (matrice du runbook)."""
    sb = fresh_install
    n = sb.names
    with _app_session(sb) as s:
        s.execute(sa.text("CREATE TABLE public.sec_mx (id serial PRIMARY KEY, tenant_id text)"))
        _as_tenant(s, "t1")  # journal de tuiles (plateforme) écrit au tenant t1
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
            tenant_id="default",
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
        _as_tenant(s, "t1")  # journal de tuiles (plateforme) écrit au tenant t1
        apply_collection_ddl(s, "sec_cdc", tenant_id="t1")
        for tenant in ("t1", "t2"):
            _as_tenant(s, tenant)
            s.execute(sa.text("INSERT INTO sec_cdc (tenant_id) VALUES (:t)"), {"t": tenant})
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


def test_collection_rls_is_forced_on_the_owner_runtime(fresh_install):
    """REV-455 : hors rls_scope, le runtime propriétaire ne voit ni n'écrit d'autre tenant que celui
    de l'instance ; GUC posé, il est borné à ce tenant."""
    with _app_session(fresh_install) as s:
        s.execute(sa.text("CREATE TABLE public.sec_force (id serial PRIMARY KEY, tenant_id text)"))
        apply_collection_ddl(s, "sec_force", tenant_id="default")
        s.execute(sa.text("INSERT INTO sec_force (tenant_id) VALUES ('default')"))
        s.commit()
        _as_tenant(s, "t2")
        s.execute(sa.text("INSERT INTO sec_force (tenant_id) VALUES ('t2')"))
        assert s.execute(sa.text("SELECT count(*) FROM sec_force")).scalar_one() == 1
        s.commit()
        assert s.execute(sa.text("SELECT tenant_id FROM sec_force")).scalars().all() == ["default"]
        assert s.execute(
            sa.text("SELECT relforcerowsecurity FROM pg_class WHERE relname = 'sec_force'")
        ).scalar_one()
        with pytest.raises(sa.exc.DBAPIError, match="row-level security"):
            s.execute(sa.text("INSERT INTO sec_force (tenant_id) VALUES ('t2')"))
        s.rollback()


def test_every_platform_table_with_a_tenant_has_rls(fresh_install):
    """Garde : toute table du cœur portant `tenant_id` a la RLS et la policy `tenant_isolation`
    (nouvelle table : reprendre le motif de la migration 0330)."""
    from app.db import core_table_names

    with psycopg.connect(fresh_install.admin_url) as conn:
        rows = conn.execute(
            "SELECT c.relname, c.relrowsecurity, EXISTS (SELECT 1 FROM pg_policy p "
            "WHERE p.polrelid = c.oid AND p.polname = 'tenant_isolation') "
            "FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' "
            "AND c.relkind IN ('r', 'p') AND a.attname = 'tenant_id' AND NOT a.attisdropped"
        ).fetchall()
    core = core_table_names()
    covered = [name for name, *_ in rows if name in core]
    assert len(covered) > 50
    assert [name for name, rls, pol in rows if name in core and not (rls and pol)] == []


def test_runtime_is_bound_to_the_instance_tenant_on_platform_tables(fresh_install):
    """REV-455 : le runtime ne lit ni n'écrit hors du tenant courant sur les tables de plateforme
    (`users` semé en t1 par le migrateur reste invisible hors scope)."""
    with _app_session(fresh_install) as s:
        assert s.execute(sa.text("SELECT count(*) FROM users")).scalar_one() == 0
        _as_tenant(s, "t1")
        assert s.execute(sa.text("SELECT count(*) FROM users")).scalar_one() == 1
        s.rollback()
        with pytest.raises(sa.exc.DBAPIError, match="row-level security"):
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
            s.flush()
        s.rollback()


def test_geo_limits_do_not_outlive_rls_scope_on_forced_collections(fresh_install):
    """REV-455 : RLS forcée, le code système qui suit un `rls_scope` dans la même transaction ne
    doit pas hériter des limites géographiques de l'appelant."""
    with _app_session(fresh_install) as s:
        s.execute(
            sa.text(
                "CREATE TABLE public.sec_geo (id serial PRIMARY KEY, tenant_id text, "
                "geom geometry(Point, 4326))"
            )
        )
        apply_collection_ddl(s, "sec_geo", tenant_id="default")
        s.execute(
            sa.text(
                "INSERT INTO sec_geo (tenant_id, geom) VALUES ('default', 'SRID=4326;POINT(1 1)')"
            )
        )
        s.commit()
        with rls_scope(s, "default", geo_limits={"sec_geo": []}):  # limite vide : rien visible
            assert s.execute(sa.text("SELECT count(*) FROM sec_geo")).scalar_one() == 0
        assert s.execute(sa.text("SELECT count(*) FROM sec_geo")).scalar_one() == 1
        s.rollback()


@pytest.fixture()
def named_cdc_role(test_db_url):
    """Rôle CDC sous son nom de production (cité par la migration 0331), créé s'il manque. Demandé
    AVANT `fresh_install` : démonté après la suppression de la base bac à sable."""
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    exists = sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'geostudio_cdc'")
    with admin.connect() as conn:
        created = conn.execute(exists).first() is None
        if created:
            conn.execute(sa.text("CREATE ROLE geostudio_cdc NOLOGIN"))
    yield "geostudio_cdc"
    if created:
        with admin.connect() as conn:
            conn.execute(sa.text("DROP ROLE IF EXISTS geostudio_cdc"))
    admin.dispose()


_PLATFORM_SAMPLE = ("connector_secrets", "api_keys", "users", "audit_log", "alembic_version")


def _assert_cdc_reads_only_the_lake_sources(sb, *extra_denied: str) -> None:
    with psycopg.connect(_plain(sb.url_for(sb.names.cdc))) as conn:
        conn.execute("SELECT count(*) FROM collections")
        for table in _PLATFORM_SAMPLE + extra_denied:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"SELECT 1 FROM {table} LIMIT 1")
            conn.rollback()


def test_cdc_reads_only_collections_and_their_registry(fresh_install):
    """REV-461 : BYPASSRLS, le CDC ne lit que ce que le lac matérialise (collections et registre),
    y compris pour une table de plateforme créée après le bootstrap (privilèges par défaut)."""
    sb = fresh_install
    with sa.create_engine(sb.url_for(sb.names.migrator), poolclass=NullPool).begin() as conn:
        conn.execute(sa.text("CREATE TABLE public.sec_platform_later (id int)"))
    _assert_cdc_reads_only_the_lake_sources(sb, "sec_platform_later")


def test_db_init_withdraws_the_cdc_reads_granted_by_earlier_versions(fresh_install):
    """REV-461, montée : GRANT et privilège par défaut d'une version antérieure sont retirés."""
    sb = fresh_install
    n = sb.names
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        conn.execute(f'GRANT SELECT ON users, connector_secrets TO "{n.cdc}"')
        conn.execute(
            f'ALTER DEFAULT PRIVILEGES FOR ROLE "{n.migrator}" IN SCHEMA public '
            f'GRANT SELECT ON TABLES TO "{n.cdc}"'
        )
        db_roles.bootstrap(conn, n, sb.passwords)
        db_roles.transfer_ownership(conn, n)
    with sa.create_engine(sb.url_for(n.migrator), poolclass=NullPool).begin() as conn:
        conn.execute(sa.text("CREATE TABLE public.sec_after_upgrade (id int)"))
    _assert_cdc_reads_only_the_lake_sources(sb, "sec_after_upgrade")


def test_fresh_install_lets_the_production_cdc_role_read_the_registry(
    named_cdc_role, fresh_install
):
    """REV-461 : sans privilège par défaut, la migration 0331 accorde le registre au CDC dès
    l'installation neuve (db-init tourne avant les migrations : sans elle, le cdc-worker
    échouerait jusqu'au redémarrage suivant)."""
    with psycopg.connect(fresh_install.admin_url) as conn:
        granted = conn.execute(
            "SELECT has_table_privilege(%s, 'collections', 'SELECT'), "
            "has_table_privilege(%s, 'users', 'SELECT')",
            (named_cdc_role, named_cdc_role),
        ).fetchone()
    assert granted == (True, False)


def test_runtime_cannot_rewrite_the_migration_tracking(fresh_install):
    """REV-460 : le runtime lit le suivi des migrations sans pouvoir le réécrire ; le migrateur,
    propriétaire, rejoue toujours le schéma procrastinate."""
    sb = fresh_install
    with psycopg.connect(_plain(sb.url_for(sb.names.app))) as conn:
        conn.execute("SELECT version_num FROM alembic_version")
        conn.execute("SELECT name FROM gs_procrastinate_migrations")
        conn.rollback()
        for statement in (
            "UPDATE alembic_version SET version_num = version_num",
            "DELETE FROM gs_procrastinate_migrations",
            "INSERT INTO gs_procrastinate_migrations (name) VALUES ('x')",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)
            conn.rollback()
    assert ensure_schema(_plain(sb.url_for(sb.names.migrator))) == []
