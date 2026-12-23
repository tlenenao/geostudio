# SPDX-License-Identifier: Apache-2.0
"""Z05 : contre-pression — au-delà de N jobs `todo` dans la file d'un type de job, une mise en
file demandée par une route répond 503 `job_queue_full` (Retry-After) au lieu d'empiler."""

import pytest
from procrastinate import testing

from app.errors import ApiError
from app.ingestion.tasks import run_ingestion_task
from app.jobs import app as jobs_app
from app.jobs.enqueue import enqueue
from app.settings import get_settings


@pytest.fixture
def queue(monkeypatch):
    def configure(**env: str) -> None:
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        get_settings.cache_clear()

    with jobs_app.replace_connector(testing.InMemoryConnector()) as app:
        yield app, configure
    get_settings.cache_clear()


def _todo(app) -> int:
    return sum(1 for j in app.connector.jobs.values() if j["status"] == "todo")


def test_route_enqueue_refused_with_503_when_queue_full(queue):
    app, configure = queue
    configure(CORE_JOB_QUEUE_MAX_TODO="2")
    enqueue(run_ingestion_task, job_id="a", tenant_id="t")
    enqueue(run_ingestion_task, job_id="b", tenant_id="t")
    with pytest.raises(ApiError) as exc:
        enqueue(run_ingestion_task, job_id="c", tenant_id="t")
    assert exc.value.status_code == 503
    assert exc.value.code == "job_queue_full"
    assert exc.value.headers == {"Retry-After": "30"}
    assert _todo(app) == 2


def test_per_queue_override_and_zero_means_unlimited(queue):
    app, configure = queue
    configure(CORE_JOB_QUEUE_MAX_TODO="1", CORE_JOB_QUEUE_LIMITS="ingestion=0, export=5")
    for i in range(3):
        enqueue(run_ingestion_task, job_id=str(i), tenant_id="t")
    assert _todo(app) == 3


def test_override_tightens_one_queue(queue):
    _, configure = queue
    configure(CORE_JOB_QUEUE_MAX_TODO="0", CORE_JOB_QUEUE_LIMITS="ingestion=1")
    enqueue(run_ingestion_task, job_id="a", tenant_id="t")
    with pytest.raises(ApiError):
        enqueue(run_ingestion_task, job_id="b", tenant_id="t")


def test_best_effort_sweep_is_not_throttled(queue):
    """Le balayage de reprise relance des lignes déjà acceptées : il ne doit pas être refusé."""
    app, configure = queue
    configure(CORE_JOB_QUEUE_MAX_TODO="1")
    enqueue(run_ingestion_task, job_id="a", tenant_id="t")
    assert enqueue(run_ingestion_task, best_effort=True, job_id="b", tenant_id="t") is True
    assert _todo(app) == 2


def test_default_limit_is_bounded():
    assert get_settings().core_job_queue_max_todo == 1000


def test_malformed_limits_refused_at_startup(monkeypatch):
    monkeypatch.setenv("CORE_JOB_QUEUE_LIMITS", "ingestion=10,export")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="file=n"):
        get_settings()
    get_settings.cache_clear()
