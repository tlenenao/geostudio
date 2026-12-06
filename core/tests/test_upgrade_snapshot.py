"""Empreintes de montée (porte V5) : une table dont une seule valeur change est détectée ;
une colonne ajoutée par migration ne l'est pas (empreinte sur les colonnes d'avant)."""

import uuid

import pytest
from sqlalchemy import text

from scripts.upgrade_snapshot import snapshot, verify

pytestmark = pytest.mark.postgis


@pytest.fixture
def schema(pg_engine):
    name = f"upg_{uuid.uuid4().hex[:8]}"
    with pg_engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {name}"))
        conn.execute(
            text(f"CREATE TABLE {name}.items (id int PRIMARY KEY, title text, at timestamptz)")
        )
        conn.execute(
            text(
                f"INSERT INTO {name}.items VALUES (1, 'a', '2026-01-01T00:00:00Z'), (2, 'b', NULL)"
            )
        )
        conn.execute(text(f"CREATE TABLE {name}.audit_log (id int)"))
        conn.execute(text(f"INSERT INTO {name}.audit_log VALUES (1)"))
        conn.execute(text(f"CREATE TABLE {name}.alembic_version (version_num text)"))
    yield name
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP SCHEMA {name} CASCADE"))


def _snap(pg_engine, schema):
    with pg_engine.connect() as conn:
        return snapshot(conn, schema)


def _verify(pg_engine, schema, before, allowed=frozenset()):
    with pg_engine.connect() as conn:
        return verify(conn, before, set(allowed), schema)


def test_identical_data_has_no_difference_and_ignores_technical_tables(pg_engine, schema):
    before = _snap(pg_engine, schema)
    assert "alembic_version" not in before
    assert "digest" not in before["audit_log"]
    assert _verify(pg_engine, schema, before) == []


def test_a_changed_value_is_reported(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"UPDATE {schema}.items SET title = 'B' WHERE id = 2"))
    assert _verify(pg_engine, schema, before) == [
        "items : contenu modifié (2 lignes avant, 2 après)"
    ]


def test_a_column_added_by_a_migration_is_not_a_difference(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {schema}.items ADD COLUMN status text DEFAULT 'draft'"))
        conn.execute(text(f"CREATE TABLE {schema}.new_table (id int)"))
    assert _verify(pg_engine, schema, before) == []


def test_dropped_tables_and_columns_and_shrinking_audit_are_reported(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {schema}.items DROP COLUMN at"))
        conn.execute(text(f"DELETE FROM {schema}.audit_log"))
    diffs = _verify(pg_engine, schema, before)
    assert "items : colonnes disparues ['at']" in diffs
    assert "audit_log : 1 lignes avant, 0 après (journal en ajout seul)" in diffs


def test_an_allowed_table_may_change(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DELETE FROM {schema}.items"))
    assert _verify(pg_engine, schema, before, {"items"}) == []
