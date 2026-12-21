# SPDX-License-Identifier: Apache-2.0
"""CORE-01 : purge des jobs procrastinate terminés au-delà de la rétention."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.jobs.recovery import jobs_retention_days, purge_finished_jobs

Q = "urg-purge-test"


def _job(conn, status: str, *, age_days: int) -> int:
    job_id = conn.execute(
        text(
            "INSERT INTO procrastinate_jobs (queue_name, task_name, status) "
            "VALUES (:q, 'urg.t', 'todo') RETURNING id"
        ),
        {"q": Q},
    ).scalar_one()
    # Les événements sont créés par les triggers de procrastinate (insert en 'todo', puis
    # chaque changement de statut) : un job inséré directement terminé n'en aurait aucun.
    if status != "todo":
        conn.execute(
            text(
                "UPDATE procrastinate_jobs SET status = CAST(:s AS procrastinate_job_status) "
                "WHERE id = :id"
            ),
            {"s": status, "id": job_id},
        )
    conn.execute(
        text(
            "UPDATE procrastinate_events SET at = now() - make_interval(days => :d) "
            "WHERE job_id = :id"
        ),
        {"d": age_days, "id": job_id},
    )
    return job_id


@pytest.mark.postgis
def test_purge_keeps_recent_unfinished_and_last_of_queue_and_unlinks_periodic(
    pg_engine_with_procrastinate_schema,
):
    engine = pg_engine_with_procrastinate_schema
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM procrastinate_periodic_defers WHERE task_name = 'urg.periodic'")
        )
        conn.execute(text("DELETE FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q})
        old_ok = _job(conn, "succeeded", age_days=40)
        old_failed = _job(conn, "failed", age_days=40)
        old_periodic = _job(conn, "succeeded", age_days=40)
        conn.execute(
            text(
                "INSERT INTO procrastinate_periodic_defers "
                "(task_name, defer_timestamp, job_id, periodic_id) "
                "VALUES ('urg.periodic', 1, :id, '')"
            ),
            {"id": old_periodic},
        )
        recent_ok = _job(conn, "succeeded", age_days=2)
        old_todo = _job(conn, "todo", age_days=40)
        last_of_queue = _job(conn, "succeeded", age_days=40)

    with Session(engine) as session:
        purged = purge_finished_jobs(session, days=30)

    with engine.begin() as conn:
        left = set(
            conn.execute(
                text("SELECT id FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q}
            ).scalars()
        )
        events = conn.execute(
            text("SELECT count(*) FROM procrastinate_events WHERE job_id = ANY(:ids)"),
            {"ids": [old_ok, old_failed]},
        ).scalar_one()
        periodic_job_id = conn.execute(
            text(
                "SELECT job_id FROM procrastinate_periodic_defers WHERE task_name = 'urg.periodic'"
            )
        ).scalar_one()
        conn.execute(
            text("DELETE FROM procrastinate_periodic_defers WHERE task_name = 'urg.periodic'")
        )
        conn.execute(text("DELETE FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q})
    assert left == {recent_ok, old_todo, last_of_queue}
    assert events == 0
    # procrastinate 3.9 : le trigger BEFORE DELETE met job_id à NULL, la FK ne bloque pas.
    assert periodic_job_id is None
    assert purged >= 2


@pytest.mark.postgis
def test_purge_works_in_batches(pg_engine_with_procrastinate_schema):
    engine = pg_engine_with_procrastinate_schema
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q})
        ids = [_job(conn, "succeeded", age_days=40) for _ in range(6)]
    with Session(engine) as session:
        purge_finished_jobs(session, days=30, batch=2)
    with engine.begin() as conn:
        left = list(
            conn.execute(
                text("SELECT id FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q}
            ).scalars()
        )
        conn.execute(text("DELETE FROM procrastinate_jobs WHERE queue_name = :q"), {"q": Q})
    assert left == [ids[-1]]


def test_zero_retention_disables_the_purge():
    assert purge_finished_jobs(None, days=0) == 0  # type: ignore[arg-type]


def test_retention_defaults_to_30_days(monkeypatch):
    monkeypatch.delenv("CORE_JOBS_RETENTION_DAYS", raising=False)
    assert jobs_retention_days() == 30
    monkeypatch.setenv("CORE_JOBS_RETENTION_DAYS", "7")
    assert jobs_retention_days() == 7
