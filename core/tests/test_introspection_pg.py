# SPDX-License-Identifier: Apache-2.0
import pytest
from sqlalchemy import text

from app.collections.introspection import TableNotFound, UnsupportedTable
from app.collections.introspection_pg import introspect_table, list_public_tables

pytestmark = pytest.mark.postgis


@pytest.fixture()
def pg_session(pg_session_factory, pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_incidents"))
        conn.execute(text("DROP TYPE IF EXISTS t_gravite"))
        conn.execute(text("CREATE TYPE t_gravite AS ENUM ('faible','moyenne','haute')"))
        conn.execute(
            text("""
            CREATE TABLE t_incidents (
                id serial PRIMARY KEY,
                titre varchar(200) NOT NULL,
                gravite t_gravite,
                date_incident date,
                resolu boolean DEFAULT false,
                payload jsonb,
                tags text[],
                scores integer[],
                geom geometry(Point, 4326)
            )""")
        )
    with pg_session_factory() as session:
        yield session
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_incidents"))
        conn.execute(text("DROP TYPE IF EXISTS t_gravite"))


def test_introspects_types(pg_session):
    info = introspect_table(pg_session, "t_incidents")
    assert info.pk_column == "id"
    assert info.geometry_column == "geom"
    assert info.geometry_type == "Point" and info.srid == 4326
    by_name = {c.name: c for c in info.columns}
    assert by_name["titre"].type == "string" and by_name["titre"].required is True
    assert by_name["titre"].max_length == 200
    assert by_name["gravite"].type == "enum"
    assert by_name["gravite"].enum_values == ["faible", "moyenne", "haute"]
    assert by_name["date_incident"].type == "date"
    assert by_name["resolu"].type == "boolean"
    assert by_name["resolu"].required is False  # NOT NULL absent / défaut présent
    assert by_name["payload"].type == "unsupported"  # jsonb hors périmètre v1


def test_array_columns_introspect_as_list_with_item_type(pg_session):
    info = introspect_table(pg_session, "t_incidents")
    by_name = {c.name: c for c in info.columns}
    assert by_name["tags"].type == "list"
    assert by_name["tags"].list_item_type == "string"
    assert by_name["scores"].type == "list"
    assert by_name["scores"].list_item_type == "integer"


def test_unknown_table(pg_session):
    with pytest.raises(TableNotFound):
        introspect_table(pg_session, "nope_table")


def test_composite_pk_refused(pg_session, pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_composite"))
        conn.execute(text("CREATE TABLE t_composite (a int, b int, PRIMARY KEY (a, b))"))
    try:
        with pytest.raises(UnsupportedTable):
            introspect_table(pg_session, "t_composite")
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP TABLE t_composite"))


def test_enum_lookup_is_schema_qualified(pg_session, pg_engine):
    # Un type homonyme dans un autre schéma ne doit pas polluer les valeurs.
    with pg_engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS decoy"))
        conn.execute(text("DROP TYPE IF EXISTS decoy.t_gravite"))
        conn.execute(text("CREATE TYPE decoy.t_gravite AS ENUM ('polluee')"))
    try:
        info = introspect_table(pg_session, "t_incidents")
        by_name = {c.name: c for c in info.columns}
        assert by_name["gravite"].enum_values == ["faible", "moyenne", "haute"]
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP TYPE IF EXISTS decoy.t_gravite"))
            conn.execute(text("DROP SCHEMA IF EXISTS decoy"))


def test_table_without_pk_refused(pg_session, pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_nopk"))
        conn.execute(text("CREATE TABLE t_nopk (a int)"))
    try:
        with pytest.raises(UnsupportedTable):
            introspect_table(pg_session, "t_nopk")
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP TABLE t_nopk"))


def test_two_geometry_columns_refused(pg_session, pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_twogeom"))
        conn.execute(
            text(
                "CREATE TABLE t_twogeom (id serial PRIMARY KEY, "
                "g1 geometry(Point,4326), g2 geometry(Point,4326))"
            )
        )
    try:
        with pytest.raises(UnsupportedTable):
            introspect_table(pg_session, "t_twogeom")
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP TABLE t_twogeom"))


def test_lists_public_base_tables_only(pg_session, pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS t_extra"))
        conn.execute(text("DROP VIEW IF EXISTS t_a_view"))
        conn.execute(text("CREATE TABLE t_extra (id serial PRIMARY KEY)"))
        conn.execute(text("CREATE VIEW t_a_view AS SELECT id FROM t_extra"))
    try:
        names = list_public_tables(pg_session)
        assert "t_incidents" in names  # from the pg_session fixture
        assert "t_extra" in names
        assert "t_a_view" not in names  # views are excluded
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text("DROP VIEW IF EXISTS t_a_view"))
            conn.execute(text("DROP TABLE IF EXISTS t_extra"))


def test_cache_is_invalidated_by_alter_and_drop_create(pg_session, pg_engine, pg_session_factory):
    # P24.08 : l'empreinte (oid+xmin) doit invalider le cache, même pour un DDL
    # fait par une autre connexion, sans attendre le TTL.
    assert "extra" not in {c.name for c in introspect_table(pg_session, "t_incidents").columns}
    with pg_engine.begin() as conn:
        conn.execute(text("ALTER TABLE t_incidents ADD COLUMN extra text"))
    pg_session.rollback()
    cols = {c.name: c for c in introspect_table(pg_session, "t_incidents").columns}
    assert "extra" in cols and cols["extra"].required is False
    with pg_engine.begin() as conn:
        conn.execute(text("ALTER TABLE t_incidents ALTER COLUMN extra SET NOT NULL"))
    pg_session.rollback()
    assert introspect_table(pg_session, "t_incidents").columns[-1].required is True
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE t_incidents"))
        conn.execute(text("CREATE TABLE t_incidents (pk uuid PRIMARY KEY, n integer)"))
    pg_session.rollback()
    info = introspect_table(pg_session, "t_incidents")
    assert info.pk_column == "pk" and [c.name for c in info.columns] == ["pk", "n"]
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE t_incidents"))
    pg_session.rollback()
    with pytest.raises(TableNotFound):
        introspect_table(pg_session, "t_incidents")


def test_cached_info_is_isolated_from_caller_mutation(pg_session):
    a = introspect_table(pg_session, "t_incidents")
    a.columns.clear()
    assert introspect_table(pg_session, "t_incidents").columns


def test_cache_is_bounded_lru_and_forgets_dropped_tables(pg_session, pg_engine, monkeypatch):
    """REV-279d : plafond LRU, et une table supprimée ne laisse pas d'entrée."""
    from collections import OrderedDict

    from app.collections import introspection_pg

    monkeypatch.setattr(introspection_pg, "_CACHE_MAX", 2)
    monkeypatch.setattr(introspection_pg, "_cache", OrderedDict())
    url = str(pg_session.get_bind().url)
    introspection_pg._cache[(url, "old_a")] = (0.0, "x", None)
    introspection_pg._cache[(url, "old_b")] = (0.0, "x", None)
    introspect_table(pg_session, "t_incidents")
    keys = list(introspection_pg._cache)
    assert len(keys) == 2 and (url, "old_a") not in keys and keys[-1] == (url, "t_incidents")

    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE t_incidents"))
    pg_session.rollback()
    with pytest.raises(TableNotFound):
        introspect_table(pg_session, "t_incidents")
    assert (url, "t_incidents") not in introspection_pg._cache


def test_columns_the_database_fills_are_not_required(pg_session, pg_engine):
    """#434 : défaut de domaine et colonne générée ne sont pas à fournir par le client ; un
    trigger d'insertion rend la réponse inconnaissable, la base tranche alors."""
    drop = (
        "DROP TABLE IF EXISTS t_filled, t_trig; DROP DOMAIN IF EXISTS t_auto_uuid; "
        "DROP FUNCTION IF EXISTS t_fill()"
    )
    with pg_engine.begin() as conn:
        conn.execute(text(drop))
        conn.execute(text("CREATE DOMAIN t_auto_uuid AS uuid DEFAULT gen_random_uuid()"))
        conn.execute(
            text(
                "CREATE TABLE t_filled (id t_auto_uuid PRIMARY KEY, n int NOT NULL, "
                "double int GENERATED ALWAYS AS (n * 2) STORED NOT NULL)"
            )
        )
        conn.execute(text("CREATE TABLE t_trig (code text PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE FUNCTION t_fill() RETURNS trigger LANGUAGE plpgsql AS "
                "$$ BEGIN NEW.code := 'x'; RETURN NEW; END $$"
            )
        )
        conn.execute(
            text(
                "CREATE TRIGGER fill BEFORE INSERT ON t_trig FOR EACH ROW EXECUTE FUNCTION t_fill()"
            )
        )
    try:
        filled = introspect_table(pg_session, "t_filled")
        assert {c.name: c.required for c in filled.columns} == {
            "id": False,
            "n": True,
            "double": False,
        }
        assert filled.insert_trigger is False
        assert introspect_table(pg_session, "t_trig").insert_trigger is True
        pg_session.rollback()
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(drop))
