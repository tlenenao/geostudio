# SPDX-License-Identifier: Apache-2.0
"""Empreintes de montée (porte V5) : une table dont une seule valeur change est détectée ;
une colonne ajoutée par migration ne l'est pas (empreinte sur les colonnes d'avant)."""

import importlib
import json
import pkgutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

import app
from app.db import Base
from scripts import upgrade_snapshot as us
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
    assert "audit_log : 1 lignes avant, 0 après (perte)" in diffs


def test_an_allowed_table_may_change_but_not_lose_rows(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"UPDATE {schema}.items SET title = 'Z'"))
    assert _verify(pg_engine, schema, before, {"items"}) == []
    with pg_engine.begin() as conn:
        conn.execute(text(f"DELETE FROM {schema}.items WHERE id = 1"))
    assert _verify(pg_engine, schema, before, {"items"}) == [
        "items : 2 lignes avant, 1 après (perte)"
    ]


def test_digest_ignores_row_order_and_sees_an_added_row(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {schema}.t1 (a int, b text)"))
        conn.execute(text(f"CREATE TABLE {schema}.t2 (a int, b text)"))
        conn.execute(text(f"INSERT INTO {schema}.t1 VALUES (1,'x'),(2,'y'),(2,'y')"))
        conn.execute(text(f"INSERT INTO {schema}.t2 VALUES (2,'y'),(1,'x'),(2,'y')"))
    snap = _snap(pg_engine, schema)
    assert snap["t1"]["digest"] == snap["t2"]["digest"]
    with pg_engine.begin() as conn:
        conn.execute(text(f"INSERT INTO {schema}.t1 VALUES (3,'z')"))
    diffs = _verify(pg_engine, schema, snap)
    assert diffs == ["t1 : contenu modifié (3 lignes avant, 4 après)"]
    assert before  # silence : snapshot initial valide


def test_a_vanished_table_is_reported(pg_engine, schema):
    before = _snap(pg_engine, schema)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE {schema}.items"))
    assert "items : table disparue" in _verify(pg_engine, schema, before)


def test_procrastinate_tables_are_excluded_and_geometry_is_fingerprinted(pg_engine, schema):
    with pg_engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE {schema}.procrastinate_jobs (id int)"))
        conn.execute(text(f"CREATE TABLE {schema}.feat (id int, geom geometry(Point,4326))"))
        conn.execute(
            text(f"INSERT INTO {schema}.feat VALUES (1, ST_SetSRID(ST_MakePoint(1,2),4326))")
        )
    before = _snap(pg_engine, schema)
    assert "procrastinate_jobs" not in before
    assert "digest" in before["feat"]
    with pg_engine.begin() as conn:
        conn.execute(text(f"UPDATE {schema}.feat SET geom = ST_SetSRID(ST_MakePoint(1,3),4326)"))
    assert _verify(pg_engine, schema, before) == [
        "feat : contenu modifié (1 lignes avant, 1 après)"
    ]


def test_volatile_table_is_counted_never_lost_unless_purged(pg_engine, schema, monkeypatch):
    monkeypatch.setattr(us, "VOLATILE", {**us.VOLATILE, "items": "test", "audit_log": "x"})
    monkeypatch.setattr(us, "PURGED", us.PURGED | {"audit_log"})
    monkeypatch.setattr(us, "APPEND_ONLY", set())
    before = _snap(pg_engine, schema)
    assert "digest" not in before["items"]
    with pg_engine.begin() as conn:
        conn.execute(text(f"UPDATE {schema}.items SET title = 'Q'"))  # contenu libre
        conn.execute(text(f"DELETE FROM {schema}.audit_log"))  # purgée : tolérée
        assert _verify(pg_engine, schema, before) == []
        conn.execute(text(f"DELETE FROM {schema}.items WHERE id = 1"))
    assert _verify(pg_engine, schema, before) == ["items : 2 lignes avant, 1 après (perte)"]


def test_restricted_role_is_refused(pg_engine, schema):
    role = f"upg_r_{uuid.uuid4().hex[:8]}"
    with pg_engine.begin() as conn:
        conn.execute(text(f"CREATE ROLE {role} NOLOGIN"))
        conn.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {role}"))
        conn.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {role}"))
        conn.execute(text(f"ALTER TABLE {schema}.items ENABLE ROW LEVEL SECURITY"))
    try:
        with pg_engine.connect() as conn:
            assert snapshot(conn, schema)  # propriétaire/superuser : accepté
        with pg_engine.connect() as conn:
            conn.execute(text(f"SET ROLE {role}"))
            conn.commit()
            try:
                with pytest.raises(SystemExit, match="soumis à la RLS sur \\['items'\\]"):
                    snapshot(conn, schema)
            finally:
                conn.rollback()
                conn.execute(text("RESET ROLE"))
                conn.commit()
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f"DROP OWNED BY {role}"))
            conn.execute(text(f"DROP ROLE {role}"))


def _all_model_tables():
    for m in pkgutil.walk_packages(app.__path__, "app."):
        if m.name.rsplit(".", 1)[-1] == "models":
            importlib.import_module(m.name)
    return set(Base.metadata.tables) - us.EXCLUDED


COMPARED_TABLES = {
    "api_keys",
    "attachments",
    "collection_geo_limits",
    "collection_indexes",
    "collection_relations",
    "collection_shares",
    "collections",
    "config_revisions",
    "configs",
    "connector_secrets",
    "entity_history",
    "extensions",
    "file_triggers",
    "group_claim_mappings",
    "group_members",
    "groups",
    "harvest_sources",
    "item_shares",
    "items",
    "map_icons",
    "notification_preferences",
    "outbound_webhooks",
    "pipeline_webhook_tokens",
    "purge_receipts",
    "raster_assets",
    "roles",
    "sample_datasets",
    "saved_queries",
    "share_link",
    "submission_files",
    "submission_tokens",
    "submissions",
    "tenant_basemaps",
    "tenant_brands",
    "tenant_limits",
    "tenant_llm_settings",
    "tenants",
    "users",
}


def test_every_table_is_compared_or_explicitly_volatile():
    """Une nouvelle table force une décision : l'ajouter à COMPARED ou à VOLATILE (avec raison)."""
    compared = set(COMPARED_TABLES)
    tables = _all_model_tables()
    undecided = tables - compared - set(us.VOLATILE) - us.APPEND_ONLY
    assert not undecided, f"tables sans décision (comparée ou VOLATILE) : {sorted(undecided)}"
    stale = (compared | set(us.VOLATILE)) - tables
    assert not stale, f"entrées périmées : {sorted(stale)}"
    assert not (compared & set(us.VOLATILE))
    assert us.PURGED <= set(us.VOLATILE)
    assert not (us.NEVER_VOLATILE & set(us.VOLATILE))
    assert us.NEVER_VOLATILE <= compared


def test_cli_exit_codes_and_versioned_exemptions(pg_engine, schema, tmp_path, test_db_url):
    script = str(Path(us.__file__))
    cwd = str(Path(us.__file__).parents[1])
    dsn = test_db_url
    # restreint le CLI au schéma de test : snapshot() lit `public`, donc on teste load_exemptions
    allow = tmp_path / "e.json"
    allow.write_text(json.dumps({"tables": {"items": {"version": "v1", "reason": ""}}}))
    with pytest.raises(SystemExit, match="'version' et 'reason'"):
        us.load_exemptions(allow, "v1")
    allow.write_text(json.dumps({"tables": {"items": {"version": "v1", "reason": "migration"}}}))
    assert us.load_exemptions(allow, "v1") == {"items"}
    assert us.load_exemptions(allow, "v2") == set()
    allow.write_text(json.dumps({"tables": {"items": {"version": ["v1", "edge"], "reason": "m"}}}))
    assert us.load_exemptions(allow, "edge") == {"items"}
    assert us.load_exemptions(allow, "v1") == {"items"}
    assert us.load_exemptions(allow, "v2") == set()
    allow.write_text(json.dumps({"tables": {"items": {"version": "v1", "reason": "migration"}}}))
    r = subprocess.run(
        [sys.executable, script, "verify", dsn, str(tmp_path / "b.json"), "--allow", str(allow)],
        capture_output=True, text=True, cwd=cwd,
    )  # fmt: skip
    assert r.returncode == 2 and "--version" in r.stderr
    out = tmp_path / "b.json"
    env = {"PYTHONPATH": cwd}
    r = subprocess.run([sys.executable, script, "snapshot", dsn, str(out)], capture_output=True,
                       text=True, cwd=cwd, env=env)  # fmt: skip
    assert r.returncode == 0, r.stderr
    r = subprocess.run([sys.executable, script, "verify", dsn, str(out)], capture_output=True,
                       text=True, cwd=cwd, env=env)  # fmt: skip
    assert r.returncode == 0 and "0 écart" in r.stdout
    snap = json.loads(out.read_text())
    snap["items"] = {"count": 0, "columns": ["id"], "digest": "1"} if "items" in snap else None
    snap = {k: v for k, v in snap.items() if v}
    snap["zz_vanished"] = {"count": 1, "columns": ["id"], "digest": "1"}
    out.write_text(json.dumps(snap))
    r = subprocess.run([sys.executable, script, "verify", dsn, str(out)], capture_output=True,
                       text=True, cwd=cwd, env=env)  # fmt: skip
    assert r.returncode == 1 and "zz_vanished : table disparue" in r.stderr


def test_keycloak_runtime_tables_are_excluded_but_business_tables_never_are():
    """Les sessions et la découverte de cluster de Keycloak changent à chaque démarrage ; aucune
    table métier n'a le droit de se cacher derrière cette exclusion."""
    assert us.KEYCLOAK_RUNTIME <= us.EXCLUDED
    assert not (us.EXCLUDED & us.NEVER_VOLATILE)
    assert not (us.KEYCLOAK_RUNTIME & set(COMPARED_TABLES))


def test_keycloak_runtime_tables_left_in_the_app_base_by_v02_are_excluded(pg_engine, schema):
    # R02 (V5) : montée réelle v0.2.0 -> edge, keycloak-move-db.sh démarre Keycloak sur
    # l'ancienne base pour l'export : jgroups_ping et les sessions persistées y changent.
    with pg_engine.begin() as conn:
        for t in ("jgroups_ping", "offline_user_session", "offline_client_session"):
            conn.execute(text(f"CREATE TABLE {schema}.{t} (id int)"))
    before = _snap(pg_engine, schema)
    assert not {"jgroups_ping", "offline_user_session", "offline_client_session"} & set(before)
    with pg_engine.begin() as conn:
        conn.execute(text(f"INSERT INTO {schema}.offline_user_session VALUES (1)"))
    assert _verify(pg_engine, schema, before) == []
