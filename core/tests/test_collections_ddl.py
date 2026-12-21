# SPDX-License-Identifier: Apache-2.0
import pytest
from sqlalchemy import text

from app.collections.ddl import TenantColumnMismatch, apply_collection_ddl, sync_masked_role_grants

pytestmark = pytest.mark.postgis


@pytest.fixture()
def pg_table(pg_engine, pg_session_factory):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_rls"))
        conn.execute(
            text(
                "CREATE TABLE t_rls (id serial PRIMARY KEY, titre text, geom geometry(Point, 4326))"
            )
        )
    yield "t_rls"
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_rls"))


def test_ddl_adds_tenant_and_rls(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.commit()
    with pg_session_factory() as session:
        cols = (
            session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 't_rls'"
                )
            )
            .scalars()
            .all()
        )
        assert "tenant_id" in cols
        rls = session.execute(
            text("SELECT relrowsecurity FROM pg_class WHERE relname = 't_rls'")
        ).scalar()
        assert rls is True
        policies = (
            session.execute(text("SELECT policyname FROM pg_policies WHERE tablename = 't_rls'"))
            .scalars()
            .all()
        )
        assert "tenant_isolation" in policies


def test_ddl_is_idempotent(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        apply_collection_ddl(session, pg_table)  # ne doit pas lever
        session.commit()


def test_ddl_creates_tenant_index(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.commit()
    with pg_session_factory() as session:
        idx = (
            session.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 't_rls'"))
            .scalars()
            .all()
        )
        assert "ix_t_rls_tenant_id" in idx


def test_rls_blocks_update_across_tenants(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.execute(text("INSERT INTO t_rls (titre, tenant_id) VALUES ('a', 'default')"))
        session.commit()
    with pg_session_factory() as session:
        # Mauvais tenant : l'UPDATE ne voit aucune ligne (USING) — 0 modifiée.
        session.execute(text("SELECT set_config('app.tenant_id', 'other', true)"))
        session.execute(text("SET LOCAL ROLE gis_rls"))
        r = session.execute(text("UPDATE t_rls SET titre = 'hack'"))
        assert r.rowcount == 0
    with pg_session_factory() as session:
        # Bon tenant : impossible de réécrire tenant_id vers un autre (WITH CHECK).
        session.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        session.execute(text("SET LOCAL ROLE gis_rls"))
        import sqlalchemy.exc

        with pytest.raises(sqlalchemy.exc.DBAPIError):
            session.execute(text("UPDATE t_rls SET tenant_id = 'other'"))


def test_rls_blocks_wrong_tenant(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.execute(text("INSERT INTO t_rls (titre, tenant_id) VALUES ('a', 'default')"))
        session.commit()
    with pg_session_factory() as session:
        # Sous le rôle RLS avec le bon tenant : la ligne est visible.
        session.execute(text("SET LOCAL ROLE gis_rls"))
        session.execute(text("SET LOCAL app.tenant_id = 'default'"))
        assert session.execute(text("SELECT count(*) FROM t_rls")).scalar() == 1
    with pg_session_factory() as session:
        # Mauvais tenant : rien à lire, et l'écriture est rejetée par WITH CHECK.
        session.execute(text("SET LOCAL ROLE gis_rls"))
        session.execute(text("SET LOCAL app.tenant_id = 'other'"))
        assert session.execute(text("SELECT count(*) FROM t_rls")).scalar() == 0
        import sqlalchemy.exc

        with pytest.raises(sqlalchemy.exc.DBAPIError):
            session.execute(text("INSERT INTO t_rls (titre, tenant_id) VALUES ('b', 'default')"))


@pytest.fixture()
def pg_table_with_foreign_tenant_column(pg_engine):
    # Table PRÉEXISTANTE portant déjà une colonne tenant_id peuplée par un
    # autre système (pas créée par notre pipeline d'ingestion, qui se
    # protège lui-même — cf. app/ingestion/importer.py:129-135).
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_rls_foreign"))
        conn.execute(
            text(
                "CREATE TABLE t_rls_foreign (id serial PRIMARY KEY, tenant_id text NOT NULL, "
                "geom geometry(Point, 4326))"
            )
        )
        conn.execute(
            text(
                "INSERT INTO t_rls_foreign (tenant_id, geom) VALUES "
                "('acme', ST_SetSRID(ST_MakePoint(1, 1), 4326))"
            )
        )
    yield "t_rls_foreign"
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_rls_foreign"))


def test_ddl_rejects_preexisting_tenant_column_with_foreign_values(
    pg_table_with_foreign_tenant_column, pg_session_factory
):
    # SP-42/F-securite-tenant-rls-01 : ADD COLUMN IF NOT EXISTS est un no-op
    # silencieux quand tenant_id existe déjà — sans cette garde, la policy
    # RLS serait posée sur des valeurs étrangères ('acme' != 'default') et
    # toutes les lectures sous RLS renverraient 0 ligne malgré un COUNT(*)
    # hors RLS non nul.
    with pg_session_factory() as session:
        with pytest.raises(TenantColumnMismatch):
            apply_collection_ddl(session, pg_table_with_foreign_tenant_column, tenant_id="default")
        session.rollback()


def test_ddl_accepts_preexisting_tenant_column_with_matching_values(
    pg_table_with_foreign_tenant_column, pg_session_factory
):
    # Contre-épreuve : le même mécanisme ne doit pas refuser une table dont
    # la colonne tenant_id préexistante correspond déjà au tenant appelant.
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table_with_foreign_tenant_column, tenant_id="acme")
        session.commit()


def test_ddl_backfills_a_new_tenant_id_column_with_the_callers_tenant(pg_table, pg_session_factory):
    # SP-42, revue de la dernière passe de correctifs (point 4, Important) :
    # apply_collection_ddl stampait TOUJOURS le littéral DEFAULT 'default'
    # sur une colonne tenant_id nouvellement ajoutée, quel que soit le
    # tenant_id passé par l'appelant — celui-ci ne servait qu'à la garde
    # TenantColumnMismatch, jamais à la valeur réellement écrite. Pour un
    # tenant != "default" sur une table SANS colonne préexistante, les
    # lignes déjà présentes (et toute ligne insérée sans préciser
    # explicitement tenant_id) héritaient donc du mauvais tenant : COUNT(*)
    # hors RLS comptait des lignes qu'aucune lecture sous RLS ne pouvait
    # jamais voir pour ce tenant.
    with pg_session_factory() as session:
        session.execute(text("INSERT INTO t_rls (titre) VALUES ('a')"))
        apply_collection_ddl(session, pg_table, tenant_id="acme")
        session.commit()
    with pg_session_factory() as session:
        tenant_id = session.execute(text("SELECT tenant_id FROM t_rls")).scalar()
        assert tenant_id == "acme"
        session.execute(text("SET LOCAL ROLE gis_rls"))
        session.execute(text("SET LOCAL app.tenant_id = 'acme'"))
        assert session.execute(text("SELECT count(*) FROM t_rls")).scalar() == 1


def test_apply_collection_ddl_grants_all_columns_to_masked_role_by_default(
    pg_table, pg_session_factory
):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.execute(text("ALTER TABLE t_rls ADD COLUMN salary integer"))
        sync_masked_role_grants(session, pg_table, [])  # re-sync après ALTER manuel du test
        session.execute(
            text("INSERT INTO t_rls (titre, tenant_id, salary) VALUES ('a', 'default', 100)")
        )
        session.commit()
    with pg_session_factory() as session:
        session.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        session.execute(text("SET LOCAL ROLE gis_rls_masked"))
        row = session.execute(text("SELECT titre, salary FROM t_rls")).first()
        assert row == ("a", 100)


def test_sync_masked_role_grants_revokes_sensitive_column(pg_table, pg_session_factory):
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.execute(text("ALTER TABLE t_rls ADD COLUMN salary integer"))
        sync_masked_role_grants(session, pg_table, ["salary"])
        session.execute(
            text("INSERT INTO t_rls (titre, tenant_id, salary) VALUES ('a', 'default', 100)")
        )
        session.commit()
    with pg_session_factory() as session:
        session.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        session.execute(text("SET LOCAL ROLE gis_rls_masked"))
        # titre reste lisible
        assert session.execute(text("SELECT titre FROM t_rls")).scalar() == "a"
        # salary ne l'est plus
        import sqlalchemy.exc

        with pytest.raises(sqlalchemy.exc.DBAPIError):
            session.execute(text("SELECT salary FROM t_rls")).first()


def test_reapplying_ddl_with_sensitive_fields_keeps_the_column_masked(pg_table, pg_session_factory):
    """REV-186 : apply_collection_ddl codait `[]` en dur → ré-appliquer la DDL
    sur une collection sensible rouvrait la colonne à gis_rls_masked."""
    with pg_session_factory() as session:
        apply_collection_ddl(session, pg_table)
        session.execute(text("ALTER TABLE t_rls ADD COLUMN salary integer"))
        sync_masked_role_grants(session, pg_table, ["salary"])
        # Ré-application de la DDL (idempotente) en déclarant le champ sensible.
        apply_collection_ddl(session, pg_table, sensitive_fields=["salary"])
        session.execute(
            text("INSERT INTO t_rls (titre, tenant_id, salary) VALUES ('a', 'default', 100)")
        )
        session.commit()
    with pg_session_factory() as session:
        session.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        session.execute(text("SET LOCAL ROLE gis_rls_masked"))
        assert session.execute(text("SELECT titre FROM t_rls")).scalar() == "a"
        import sqlalchemy.exc

        with pytest.raises(sqlalchemy.exc.DBAPIError):
            session.execute(text("SELECT salary FROM t_rls")).first()


def test_ddl_is_not_bounded_by_the_api_statement_timeout(pg_table, pg_engine):
    from sqlalchemy.orm import sessionmaker

    from app.db import make_engine

    engine = make_engine(
        str(pg_engine.url.render_as_string(hide_password=False)), statement_timeout_ms=1
    )
    seen = []
    try:
        with sessionmaker(bind=engine)() as session:
            session.execute(text("SELECT 1"))
            apply_collection_ddl(session, pg_table)
            # restaurée pour la suite de la transaction
            seen.append(session.execute(text("SHOW statement_timeout")).scalar_one())
            session.commit()
    finally:
        engine.dispose()
    assert seen == ["1ms"]
