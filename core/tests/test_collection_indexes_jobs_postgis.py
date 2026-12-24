# SPDX-License-Identifier: Apache-2.0
"""Spec 0181 : CREATE/DROP INDEX CONCURRENTLY hors transaction, échec propre, reprise."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.collections import jobs as cjobs
from app.collections.indexes_routes import index_name
from app.collections.models import Collection, CollectionIndex
from app.db import Base, make_session_factory
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from tests.test_db_roles import role_sandbox  # noqa: F401  (fixture)
from tests.test_db_roles_runtime import _app_session, fresh_install  # noqa: F401  (fixture)

pytestmark = pytest.mark.postgis
T = "idx_demo"


@pytest.fixture()
def ctx(pg_engine, monkeypatch):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(
            text(f"CREATE TABLE {T} (id serial PRIMARY KEY, tenant_id text, nom text, n int)")
        )
        conn.execute(
            text(
                f"INSERT INTO {T} (tenant_id, nom, n) SELECT 'x', 'v' || g, g FROM generate_series(1, 500) g"  # noqa: E501
            )
        )
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Session = make_session_factory(pg_engine)
    monkeypatch.setattr(cjobs, "common_session_factory", lambda: Session)
    deferred: list = []
    monkeypatch.setattr(
        cjobs.build_collection_index_task,
        "defer",
        lambda **kw: deferred.append(("build", kw["index_id"])),
    )
    monkeypatch.setattr(
        cjobs.drop_collection_index_task,
        "defer",
        lambda **kw: deferred.append(("drop", kw["index_id"])),
    )
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="idx",
            username="idx",
            email=None,
            first_name="",
            last_name="",
        )
        s.add(
            Collection(
                id=T, tenant_id=tenant.id, owner_id=user.id, table_name=T, title="I", pk_column="id"
            )
        )
        s.commit()
        ids = (tenant.id, user.id)
    yield pg_engine, Session, ids, deferred
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text("TRUNCATE collection_indexes, collections, users, tenants CASCADE"))


def _declare(Session, ids, field, kind, status="pending", age_minutes=0):
    tenant_id, user_id = ids
    row_id = uuid.uuid4().hex
    with Session() as s:
        s.add(
            CollectionIndex(
                id=row_id,
                tenant_id=tenant_id,
                collection_id=T,
                field=field,
                kind=kind,
                index_name=index_name(T, field, kind),
                status=status,
                created_by=user_id,
                created_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=age_minutes),
                updated_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=age_minutes),
            )
        )
        s.commit()
    return row_id


def _exists(engine, name):
    with engine.begin() as conn:
        return conn.execute(
            text("SELECT to_regclass(:n) IS NOT NULL"), {"n": f"public.{name}"}
        ).scalar()


def _status(Session, row_id):
    with Session() as s:
        return s.get(CollectionIndex, row_id).status


@pytest.mark.parametrize("field,kind", [("n", "btree"), ("nom", "trgm")])
def test_build_creates_a_valid_index(ctx, field, kind):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, field, kind)
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert _status(Session, row_id) == "ready"
    assert _exists(engine, index_name(T, field, kind))
    with engine.begin() as conn:
        assert (
            conn.execute(
                text("SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:n)"),
                {"n": f"public.{index_name(T, field, kind)}"},
            ).scalar()
            is True
        )


def test_failed_build_leaves_no_invalid_index(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "disparue", "btree")  # colonne absente : CREATE échoue
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert _status(Session, row_id) == "failed"
    assert not _exists(engine, index_name(T, "disparue", "btree"))


def test_drop_removes_index_and_declaration(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "btree")
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    with Session() as s:
        s.get(CollectionIndex, row_id).status = "dropping"
        s.commit()
    cjobs.drop_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert not _exists(engine, index_name(T, "n", "btree"))
    with Session() as s:
        assert s.get(CollectionIndex, row_id) is None


def test_sweep_redefers_stale_pending_and_fails_stuck_building(ctx):
    _engine, Session, ids, deferred = ctx
    stale = _declare(Session, ids, "n", "btree", status="pending", age_minutes=30)
    fresh = _declare(Session, ids, "nom", "btree", status="pending", age_minutes=0)
    stuck = _declare(Session, ids, "nom", "trgm", status="building", age_minutes=120)
    dropping = _declare(Session, ids, "id", "btree", status="dropping", age_minutes=30)
    cjobs.sweep_collection_indexes_task(timestamp=0)
    assert ("build", stale) in deferred and ("build", fresh) not in deferred
    assert ("drop", dropping) in deferred
    assert _status(Session, stuck) == "failed"


def test_failed_build_after_creation_leaves_no_invalid_index(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "trgm")  # gin_trgm_ops sur int : échec à la création
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert _status(Session, row_id) == "failed"
    assert not _exists(engine, index_name(T, "n", "trgm"))


def test_build_and_drop_under_separated_least_privilege_roles(fresh_install):  # noqa: F811
    """Le DDL tourne sous le rôle applicatif (propriétaire des tables de collection)."""
    from app.collections.ddl import apply_collection_ddl

    tenant_id = None
    with _app_session(fresh_install) as s:
        s.execute(
            text(
                "CREATE TABLE public.idx_sec "
                "(id serial PRIMARY KEY, tenant_id text NOT NULL, nom text)"
            )
        )
        tenant = get_or_create_default_tenant(s)
        # REV-455 : hors scope, le runtime n'écrit que dans le tenant de l'instance.
        apply_collection_ddl(s, "idx_sec", tenant_id=tenant.id)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="i",
            username="i",
            email=None,
            first_name="",
            last_name="",
        )
        s.add(
            Collection(
                id="idx_sec",
                tenant_id=tenant.id,
                owner_id=user.id,
                table_name="idx_sec",
                title="I",
                pk_column="id",
            )
        )
        row_id = uuid.uuid4().hex
        s.add(
            CollectionIndex(
                id=row_id,
                tenant_id=tenant.id,
                collection_id="idx_sec",
                field="nom",
                kind="btree",
                index_name=index_name("idx_sec", "nom", "btree"),
                status="pending",
                created_by=user.id,
            )
        )
        s.commit()
        tenant_id = tenant.id
        engine = s.get_bind()
    factory = make_session_factory(engine)
    mp = pytest.MonkeyPatch()
    mp.setattr(cjobs, "common_session_factory", lambda: factory)
    try:
        cjobs.build_collection_index_task(index_id=row_id, tenant_id=tenant_id)
        with factory() as s:
            assert s.get(CollectionIndex, row_id).status == "ready"
            s.get(CollectionIndex, row_id).status = "dropping"
            s.commit()
        cjobs.drop_collection_index_task(index_id=row_id, tenant_id=tenant_id)
        with factory() as s:
            assert s.get(CollectionIndex, row_id) is None
    finally:
        mp.undo()


def test_build_is_a_noop_when_another_run_already_claimed_it(ctx, monkeypatch):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "btree", status="building")  # déjà pris
    calls: list = []
    monkeypatch.setattr(cjobs, "create_index_sql", lambda *a, **k: calls.append(a) or "SELECT 1")
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert calls == [] and _status(Session, row_id) == "building"


def test_two_concurrent_builds_run_a_single_create(ctx, monkeypatch):
    """Deux threads sur la même ligne `pending`, lâchés ensemble : prise atomique => un CREATE."""
    import threading

    _engine, Session, ids, _ = ctx
    calls: list = []
    real = cjobs.create_index_sql
    monkeypatch.setattr(cjobs, "create_index_sql", lambda *a, **k: calls.append(a) or real(*a, **k))
    for round_no in range(8):  # le test de concurrence est probabiliste : plusieurs manches
        calls.clear()
        row_id = _declare(Session, ids, "nom", "btree")
        barrier = threading.Barrier(2)
        errors: list = []

        def run(row_id=row_id, barrier=barrier, errors=errors):
            try:
                barrier.wait(timeout=10)
                cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in threads]
        [t.join(timeout=30) for t in threads]
        assert not errors and len(calls) == 1, (round_no, calls, errors)
        assert _status(Session, row_id) == "ready"
        with Session() as s:
            s.delete(s.get(CollectionIndex, row_id))
            s.commit()
        with _engine.begin() as conn:
            conn.execute(text(f"DROP INDEX IF EXISTS public.{index_name(T, 'nom', 'btree')}"))


def test_sweep_leaves_a_stale_building_whose_create_is_still_running(ctx, monkeypatch):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "btree", status="building", age_minutes=120)
    monkeypatch.setattr(cjobs, "_build_state", lambda *_a: "running")  # pg_stat_progress simulé
    dropped: list = []
    monkeypatch.setattr(cjobs, "_drop_index", lambda *a: dropped.append(a))
    cjobs.sweep_collection_indexes_task(timestamp=0)
    assert _status(Session, row_id) == "building" and dropped == []


def test_sweep_drops_an_invalid_leftover_index_and_fails_the_row(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "tenant_id", "btree", status="building", age_minutes=120)
    name = index_name(T, "tenant_id", "btree")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        with pytest.raises(Exception, match="duplicate"):  # 500 lignes à 'x' : index invalide
            conn.execute(text(f'CREATE UNIQUE INDEX CONCURRENTLY "{name}" ON {T} (tenant_id)'))
    assert _exists(engine, name)
    cjobs.sweep_collection_indexes_task(timestamp=0)
    assert _status(Session, row_id) == "failed" and not _exists(engine, name)


def test_sweep_marks_ready_a_stale_building_whose_index_is_valid(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "btree", status="building", age_minutes=120)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(
            text(
                cjobs.create_index_sql(
                    lambda x: f'"{x}"', T, "n", "btree", index_name(T, "n", "btree")
                )
            )
        )
    cjobs.sweep_collection_indexes_task(timestamp=0)
    assert _status(Session, row_id) == "ready"
    assert _exists(engine, index_name(T, "n", "btree"))
