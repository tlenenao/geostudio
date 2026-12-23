# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : toute écriture validée sur une table de collection (tout rôle) change sa version ;
journal append-only : écrivains concurrents non sérialisés, compaction qui conserve la version."""

import threading
import time

import pytest
from sqlalchemy import text

from app.collections.ddl import apply_collection_ddl, compact_tile_versions, drop_managed_table
from app.collections.models import CollectionTileVersion  # noqa: F401  (create_all)
from app.db import Base, make_session_factory
from app.features.rls import rls_scope
from app.features.tile_cache import data_version
from tests.test_db_roles import role_sandbox  # noqa: F401  (fixture)
from tests.test_db_roles_runtime import _app_session, fresh_install  # noqa: F401  (fixture)

pytestmark = pytest.mark.postgis
T = "tv_demo"
T2 = "tv_demo_b"


def _version(conn, table=T):
    return data_version(conn, table)


def _rows(conn, table=T):
    return conn.execute(
        text("SELECT count(*) FROM collection_tile_versions WHERE table_name = :t"), {"t": table}
    ).scalar()


@pytest.fixture()
def table(pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        for t in (T, T2):
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
            conn.execute(
                text(f"CREATE TABLE {t} (id serial PRIMARY KEY, n int, geom geometry(Point, 4326))")
            )
            conn.execute(
                text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": t}
            )
    factory = make_session_factory(pg_engine)
    with factory() as s:
        for t in (T, T2):
            apply_collection_ddl(s, t, tenant_id="default")
        s.commit()
    yield pg_engine
    with pg_engine.begin() as conn:
        for t in (T, T2):
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
            conn.execute(
                text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": t}
            )


def test_registration_creates_a_version(table):
    with table.begin() as conn:
        assert _version(conn) is not None
        assert (
            conn.execute(
                text("SELECT tenant_id FROM collection_tile_versions WHERE table_name = :t"),
                {"t": T},
            ).scalar()
            == "default"
        )


def test_unknown_table_has_no_version(table):
    with table.begin() as conn:
        assert data_version(conn, "tv_never_registered") is None


@pytest.mark.parametrize(
    "stmt",
    [
        f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)",
        f"UPDATE {T} SET n = 2",
        f"DELETE FROM {T}",
        f"TRUNCATE {T}",
    ],
)
def test_every_write_bumps_the_version(table, stmt):
    with table.begin() as conn:
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 0)"))
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text(stmt))
        assert _version(conn) > before  # visible dans la transaction de l'écrivain
    with table.begin() as conn:
        assert _version(conn) > before  # et après validation


def test_a_rolled_back_write_does_not_change_the_version(table):
    with table.begin() as conn:
        before = _version(conn)
    conn = table.connect()
    tx = conn.begin()
    conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)"))
    conn.execute(text(f"TRUNCATE {T}"))
    tx.rollback()
    conn.close()
    with table.begin() as conn:
        assert _version(conn) == before


def test_a_write_under_the_rls_role_bumps_the_version(table):
    with table.begin() as conn:
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', 't-rls', true)"))
        conn.execute(text("SET LOCAL ROLE gis_rls"))
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('t-rls', 5)"))
        conn.execute(text("RESET ROLE"))
        assert _version(conn) == before + 1
        last = conn.execute(
            text(
                "SELECT tenant_id FROM collection_tile_versions WHERE table_name = :t "
                "ORDER BY id DESC LIMIT 1"
            ),
            {"t": T},
        ).scalar()
        assert last == "t-rls"


def test_reapplying_ddl_bumps_the_version_without_recreating_the_trigger(table):
    factory = make_session_factory(table)
    oid_sql = text(
        "SELECT oid FROM pg_trigger WHERE tgname = 'gs_tile_version' AND tgrelid = to_regclass(:t)"
    )
    with table.begin() as conn:
        before = _version(conn)
        oid = conn.execute(oid_sql, {"t": T}).scalar()
    with factory() as s:
        apply_collection_ddl(s, T, tenant_id="default")
        s.commit()
    with table.begin() as conn:
        assert _version(conn) > before
        assert conn.execute(oid_sql, {"t": T}).scalar() == oid  # pas de DROP/CREATE


def test_slow_transaction_committed_after_a_fast_one_still_changes_the_version(table):
    """Un `max(séquence)` resterait inchangé ici (séquence tirée avant celle du rapide)."""
    slow = table.connect()
    slow_tx = slow.begin()
    slow.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)"))
    with table.begin() as fast:
        fast.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 2)"))
    with table.begin() as conn:
        after_fast = _version(conn)
    slow_tx.commit()
    slow.close()
    with table.begin() as conn:
        assert _version(conn) > after_fast


def _overlapping_writers(engine, plan):
    """Chaque écrivain exécute ses étapes ; une barrière entre deux étapes impose que les deux
    transactions soient ouvertes ensemble. Écritures sérialisées => un écrivain bloque avant la
    barrière, qui expire. Renvoie les intervalles (fin de dernière écriture, début de commit)."""
    barrier = threading.Barrier(len(plan), timeout=10)
    spans: dict[int, tuple[float, float]] = {}
    errors: list[BaseException] = []

    def run(i, steps):
        try:
            with engine.connect() as conn:
                tx = conn.begin()
                conn.execute(text("SET LOCAL lock_timeout = '8s'"))
                for stmt in steps:
                    conn.execute(text(stmt))
                    written = time.monotonic()
                    barrier.wait()
                committing = time.monotonic()
                tx.commit()
                spans[i] = (written, committing)
        except BaseException as exc:  # noqa: BLE001 — remonté au fil principal
            errors.append(exc)
            barrier.abort()

    threads = [threading.Thread(target=run, args=(i, s)) for i, s in enumerate(plan)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    assert not errors, errors
    return spans


def test_concurrent_writers_on_one_table_are_not_serialized(table):
    with table.begin() as conn:
        before = _version(conn)
    ins = f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)"
    spans = _overlapping_writers(table, [[ins], [ins]])
    # Recouvrement : chaque écrivain a fini d'écrire avant que l'autre ne valide.
    assert spans[0][0] <= spans[1][1] and spans[1][0] <= spans[0][1]
    with table.begin() as conn:
        assert _version(conn) == before + 2


def test_crossed_writes_on_two_tables_do_not_deadlock(table):
    """A écrit T puis T2, B écrit T2 puis T : une ligne de version verrouillée par table
    produisait un deadlock (I1)."""
    a = [f"INSERT INTO {T} (tenant_id) VALUES ('default')", f"UPDATE {T2} SET n = 1"]
    b = [f"INSERT INTO {T2} (tenant_id) VALUES ('default')", f"UPDATE {T} SET n = 1"]
    with table.begin() as conn:
        before = (_version(conn), _version(conn, T2))
    _overlapping_writers(table, [a, b])
    with table.begin() as conn:
        assert (_version(conn), _version(conn, T2)) == (before[0] + 2, before[1] + 2)


def test_compaction_keeps_the_version_and_folds_the_journal(table):
    with table.begin() as conn:
        for _ in range(5):
            conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)"))
    # Écrivain concurrent ouvert pendant la compaction : sa ligne n'est ni perdue ni doublée.
    pending = table.connect()
    pending_tx = pending.begin()
    pending.execute(text(f"UPDATE {T} SET n = 3"))
    with table.begin() as conn:
        before = _version(conn)
        assert _rows(conn) > 1
    factory = make_session_factory(table)
    with factory() as s:
        assert compact_tile_versions(s) >= 1
        s.commit()
    with table.begin() as conn:
        assert _version(conn) == before
        assert _rows(conn) == 1
    pending_tx.commit()
    pending.close()
    with table.begin() as conn:
        assert _version(conn) == before + 1


def test_dropping_a_managed_table_forgets_its_journal(pg_engine):
    Base.metadata.create_all(pg_engine)
    name = "ingest_0123456789ab"
    factory = make_session_factory(pg_engine)
    with factory() as s:
        s.execute(text(f"DROP TABLE IF EXISTS {name}"))
        s.execute(text(f"CREATE TABLE {name} (id serial PRIMARY KEY)"))
        apply_collection_ddl(s, name, tenant_id="default")
        s.commit()
        assert data_version(s, name) is not None
        assert drop_managed_table(s, name)
        s.commit()
        assert data_version(s, name) is None


def test_versioning_under_separated_least_privilege_roles(fresh_install):  # noqa: F811
    """C1 : en production la migration tourne en migrateur (propriétaire de la fonction) et le
    runtime en `geostudio_app` ; l'ancien `CREATE OR REPLACE FUNCTION` à chaque DDL échouait en
    `must be owner of function`. Tenant de l'instance : hors scope, la RLS de
    `tile_versions` (REV-455) borne le runtime à `default`."""
    with _app_session(fresh_install) as s:
        s.execute(
            text("CREATE TABLE public.tv_sec (id serial PRIMARY KEY, tenant_id text NOT NULL)")
        )
        apply_collection_ddl(s, "tv_sec", tenant_id="default")
        s.commit()
        v0 = data_version(s, "tv_sec")
        with rls_scope(s, "default", geo_limits=None):  # SET LOCAL ROLE gis_rls
            s.execute(text("INSERT INTO tv_sec (tenant_id) VALUES ('default')"))
        s.commit()
        v1 = data_version(s, "tv_sec")
        assert v1 == v0 + 1
        s.execute(text("TRUNCATE tv_sec"))  # le runtime est propriétaire de la table
        s.commit()
        assert data_version(s, "tv_sec") == v1 + 1
        apply_collection_ddl(s, "tv_sec", tenant_id="default")  # ré-enregistrement
        s.commit()
        assert compact_tile_versions(s) >= 1
        s.commit()
        assert data_version(s, "tv_sec") == v1 + 2
        owner = s.execute(
            text(
                "SELECT pg_get_userbyid(proowner) FROM pg_proc "
                "WHERE proname = 'app_bump_tile_version'"
            )
        ).scalar()
        assert owner == fresh_install.names.migrator


def test_an_append_of_n_rows_writes_one_journal_row(table):
    from app.collections.introspection_pg import introspect_table
    from app.features import repository as repo

    factory = make_session_factory(table)
    with factory() as s:
        info = introspect_table(s, T)
        before = _rows(s)
        with rls_scope(s, "default"):
            repo.insert_features(
                s,
                info,
                [({"n": i}, {"type": "Point", "coordinates": [i % 90, 10]}) for i in range(50)],
            )
        s.commit()
        assert _rows(s) == before + 1
        assert s.execute(text(f"SELECT count(*) FROM {T}")).scalar() == 50
        assert s.execute(text(f"SELECT count(*) FROM {T} WHERE geom IS NOT NULL")).scalar() == 50


def test_append_with_mixed_python_types_in_one_column(table):
    from app.collections.introspection_pg import introspect_table
    from app.features import repository as repo

    factory = make_session_factory(table)
    with factory() as s:
        s.execute(
            text(
                f"ALTER TABLE {T} ADD COLUMN IF NOT EXISTS lbl text, "
                f"ADD COLUMN IF NOT EXISTS val numeric"
            )
        )
        info = introspect_table(s, T)
        pt = {"type": "Point", "coordinates": [1, 2]}
        with rls_scope(s, "default"):
            repo.insert_features(
                s,
                info,
                [
                    ({"lbl": 1, "val": 2}, pt),
                    ({"lbl": "a", "val": 1.5}, pt),
                    ({"lbl": None, "val": None}, pt),
                ],
            )
        got = s.execute(
            text(f"SELECT lbl, val FROM {T} WHERE lbl IS NOT NULL OR val IS NOT NULL ORDER BY lbl")
        ).all()
        assert [(r[0], float(r[1])) for r in got][-2:] == [("1", 2.0), ("a", 1.5)]
        s.rollback()


def test_version_after_forget_and_recreate_never_repeats_an_earlier_one(table):
    from app.collections import repository as collections_repo
    from app.collections.ddl import forget_tile_versions
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    factory = make_session_factory(table)

    def make_collection(s):
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="tv-o",
            username="tv-o",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.flush()
        collections_repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            table_name=T,
            title="tv",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        s.commit()

    try:
        with factory() as s:
            make_collection(s)
            before = data_version(s, T)
            s.execute(text("DELETE FROM collections WHERE table_name = :t"), {"t": T})
            forget_tile_versions(s, [T])
            s.commit()
        time.sleep(0.01)
        with factory() as s:
            apply_collection_ddl(s, T, tenant_id="default")  # journal repart : somme = 1
            make_collection(s)
            assert data_version(s, T) != before
    finally:
        with table.begin() as conn:
            conn.execute(
                text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE")
            )
