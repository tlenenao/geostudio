# SPDX-License-Identifier: Apache-2.0
"""AUD-029 : run_pipeline_task supervise un enfant jetable ; le superviseur clôt
un run que l'enfant n'a pas pu clore (tué, OOM, crash) — jamais de zombie."""

import threading
import time

import pytest
from procrastinate import testing
from shapely.geometry import Point
from sqlalchemy import select, text

from app.collections.ddl import apply_collection_ddl
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import Base, make_session_factory
from app.items import repository as items_repo  # noqa: F401 -- enregistre Item sur Base.metadata
from app.notifications.models import Notification
from app.pipelines import isolation
from app.pipelines import jobs as pipeline_jobs
from app.pipelines import repository as pipelines_repo
from app.settings import reset_settings
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from tests import pipeline_isolation_targets as targets
from tests.test_pipeline_jobs import _write_partition

pytestmark = pytest.mark.postgis

PAYLOAD = {
    "nodes": [
        {
            "id": "r1",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "villes"},
        },
        {
            "id": "w1",
            "kind": "writer",
            "op": "writer.collection",
            "params": {"collectionId": "villes_propres"},
        },
    ],
    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
}


def _setenv(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    reset_settings()  # get_settings() est mis en cache par process


@pytest.fixture()
def real_env(pg_engine, monkeypatch, tmp_path):
    """Aucun monkeypatch du runtime : l'enfant `spawn` relit tout en base (config,
    collection, propriétaire) comme en production."""
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.execute(
            text(
                "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, abstract, "
                "is_published, is_public, keywords, created_at, updated_at) "
                "VALUES ('item-1', :t, :o, 'pipeline', 'P', '', false, false, '[]', now(), now())"
            ),
            {"t": tenant.id, "o": user.id},
        )
        for table in ("villes", "villes_propres"):
            s.execute(
                text(
                    "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, "
                    "description, pk_column, geometry_column, is_public, editable, created_at, "
                    "updated_at) VALUES (:id, :t, :o, :id, 'V', '', 'id', 'geometry', false, true, "
                    "now(), now())"
                ),
                {"id": table, "t": tenant.id, "o": user.id},
            )
            s.execute(
                text(
                    f"CREATE TABLE {table} (id SERIAL PRIMARY KEY, tenant_id VARCHAR, "
                    "region VARCHAR, pop INTEGER, geometry geometry(Point, 4326))"
                )
            )
            apply_collection_ddl(s, table)
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate({"kind": "pipeline", "pipeline": PAYLOAD}),
            "item-1",
            tenant_id=tenant.id,
        )
        s.commit()
    _write_partition(
        tmp_path,
        tenant_id=tenant.id,
        rows=[
            {
                "id": 1,
                "region": "Nord",
                "pop": 10,
                "_op": "insert",
                "_lsn": 1,
                "_ts": 1.0,
                "geometry": Point(1.0, 45.0),
            }
        ],
    )
    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    monkeypatch.setenv("S3_SECRET_KEY", "y")
    monkeypatch.setenv("S3_CDC_BUCKET_BASE_URI", str(tmp_path))
    monkeypatch.setenv("CORE_PIPELINE_CHECKPOINT_DIR", str(tmp_path / "ckpt"))
    monkeypatch.setenv("CORE_ETL_RUN_ISOLATION", "subprocess")
    _setenv(monkeypatch, "CORE_ETL_RUN_MEMORY_MB", "0")
    with pipeline_jobs.app.replace_connector(testing.InMemoryConnector()) as app:
        yield app, Session, tenant
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "DROP TABLE IF EXISTS villes, villes_propres; "
                "TRUNCATE pipeline_runs, items, configs, config_revisions, collections, "
                "notifications, audit_log, users, tenants CASCADE"
            )
        )


def _new_run(Session, tenant):
    with Session() as s:
        run = pipelines_repo.create_run(s, tenant_id=tenant.id, pipeline_item_id="item-1")
        s.commit()
        return run.id


def _run(Session, tenant, run_id):
    with Session() as s:
        return pipelines_repo.get_run(s, tenant_id=tenant.id, run_id=run_id)


def test_isolated_run_succeeds_end_to_end(real_env):
    app, Session, tenant = real_env
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    assert _run(Session, tenant, run_id).status == "succeeded"
    with Session() as s:
        assert s.execute(text("SELECT count(*) FROM villes_propres")).scalar() == 1


def test_blocked_node_is_killed_within_timeout_plus_30s(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setenv("CORE_PIPELINES_RUN_TIMEOUT_S", "2")
    _setenv(monkeypatch, "CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.blocking_pipeline_child)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    started = time.monotonic()
    app.run_worker(wait=False, queues=["etl"])
    assert time.monotonic() - started < 2 + 30
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"
    assert run.error.startswith("durée maximale du run dépassée")
    with Session() as s:
        notif = s.execute(select(Notification)).scalars().one()
        assert notif.status == "failure"


def test_out_of_memory_fails_only_its_run(real_env, monkeypatch):
    app, Session, tenant = real_env
    _setenv(monkeypatch, "CORE_ETL_RUN_MEMORY_MB", "2048")
    original = pipeline_jobs._run_pipeline_child
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.hungry_pipeline_child)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"
    assert run.error.startswith("mémoire du run épuisée")
    # le worker (ce process) a survécu et exécute encore un run sain
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", original)
    healthy = _new_run(Session, tenant)
    # appel direct : un 2e run_worker() ferme la boucle du connecteur en mémoire (artefact de test)
    pipeline_jobs.run_pipeline_task.func(run_id=healthy, tenant_id=tenant.id)
    assert _run(Session, tenant, healthy).status == "succeeded"


@pytest.mark.parametrize(
    ("outcome", "status", "prefix"),
    [
        (isolation.Outcome("timeout", -9, 5.0), "failed", "durée maximale du run dépassée"),
        (isolation.Outcome("memory", -9, 5.0), "failed", "mémoire du run épuisée"),
        (isolation.Outcome("error", 1, 5.0), "failed", "processus du run terminé anormalement"),
        (isolation.Outcome("aborted", -9, 5.0), "cancelled", None),
    ],
)
def test_supervisor_closes_a_run_the_child_left_active(
    real_env, monkeypatch, outcome, status, prefix
):
    app, Session, tenant = real_env
    monkeypatch.setattr(isolation, "run_in_subprocess", lambda *a, **k: outcome)
    run_id = _new_run(Session, tenant)
    with Session() as s:
        pipelines_repo.mark_running(s, run_id=run_id)
        s.commit()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == status
    if prefix:
        assert run.error.startswith(prefix)


def test_supervisor_never_overwrites_a_final_status(real_env, monkeypatch):
    app, Session, tenant = real_env
    monkeypatch.setattr(
        isolation, "run_in_subprocess", lambda *a, **k: isolation.Outcome("error", 1, 1.0)
    )
    run_id = _new_run(Session, tenant)
    with Session() as s:
        pipelines_repo.mark_running(s, run_id=run_id)
        pipelines_repo.mark_succeeded(s, run_id=run_id, node_stats={})
        s.commit()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    assert _run(Session, tenant, run_id).status == "succeeded"


def _set_retry(Session, tenant, max_retries: int):
    with Session() as s:
        cfg = configs_repo.get_config_by_item(s, "item-1")
        data = cfg.config.model_dump(by_alias=True)
        data["pipeline"]["retry"] = {"max": max_retries, "backoff": "fixed", "delaySeconds": 1}
        configs_repo.update_config(
            s, cfg.id, BuilderConfig.model_validate(data), tenant_id=tenant.id
        )
        s.commit()


def test_cancel_of_a_blocked_run_kills_it_after_grace(real_env, monkeypatch):
    app, Session, tenant = real_env
    _setenv(monkeypatch, "CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.blocking_pipeline_child)
    run_id = _new_run(Session, tenant)

    def cancel_once_running():
        for _ in range(100):
            time.sleep(0.3)
            with Session() as s:
                run = pipelines_repo.get_run(s, tenant_id=tenant.id, run_id=run_id)
                if run.status == "running":
                    pipelines_repo.request_cancel(s, run)
                    s.commit()
                    return

    canceller = threading.Thread(target=cancel_once_running)
    canceller.start()
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    started = time.monotonic()
    app.run_worker(wait=False, queues=["etl"])
    canceller.join()
    assert _run(Session, tenant, run_id).status == "cancelled"
    assert time.monotonic() - started < 60


def test_killed_run_with_checkpoints_is_resumable_and_never_auto_retried(real_env, monkeypatch):
    app, Session, tenant = real_env
    _set_retry(Session, tenant, max_retries=2)
    # R01 : l'enfant doit avoir écrit son point de reprise avant d'être tué ; sous la
    # charge du test-gate (suite complète en un process), ses seuls imports ont pris
    # ~2 s, et 2 s de délai le tuaient avant le manifest (resumable False).
    monkeypatch.setenv("CORE_PIPELINES_RUN_TIMEOUT_S", "10")
    _setenv(monkeypatch, "CORE_ETL_KILL_GRACE_S", "1")
    monkeypatch.setattr(pipeline_jobs, "_run_pipeline_child", targets.checkpoint_then_block)
    run_id = _new_run(Session, tenant)
    pipeline_jobs.run_pipeline_task.defer(run_id=run_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["etl"])
    run = _run(Session, tenant, run_id)
    assert run.status == "failed"  # jamais "retrying" après un processus tué
    assert run.resumable is True
