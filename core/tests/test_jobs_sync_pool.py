# SPDX-License-Identifier: Apache-2.0
"""CORE-13 : le cœur ne touche aucun attribut privé de procrastinate."""

import ast
import pathlib

import pytest

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def test_no_private_procrastinate_attribute_in_app():
    offenders = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in {
                "_pool",
                "_pool_args",
                "_sync_connector",
                "_async_pool",
            }:
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
    assert offenders == []


@pytest.fixture()
def fresh_sync_pool():
    """Repart sans pool SYNC, puis ferme ceux que le test a créés et restaure l'état
    d'origine. Exception : un pool adopté par le connecteur (premier `app.open` du process)
    ne peut pas lui être retiré par l'API publique ; il reste le pool du process."""
    from procrastinate.exceptions import AppNotOpen

    from app import jobs

    original = jobs._SYNC_POOL
    jobs._SYNC_POOL = None
    yield jobs
    created = jobs._SYNC_POOL
    try:
        adopted = jobs.app.connector.get_sync_connector().pool
    except AppNotOpen:
        adopted = None
    if created is not None and created is adopted:
        return
    if created is not None:
        created.close()
    jobs._SYNC_POOL = original


@pytest.mark.postgis
def test_open_sync_defer_is_reentrant_and_defers(core_db, fresh_sync_pool):
    """create_app() est appelé N fois par process (suite de tests) : chaque entrée doit permettre
    un defer, sans rouvrir de pool ni lever AppNotOpen."""
    jobs = fresh_sync_pool
    with jobs.open_sync_defer():
        first = jobs._sync_pool()
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")
    with jobs.open_sync_defer():
        assert jobs._sync_pool() is first
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")


def test_close_sync_pool_is_idempotent_and_lets_a_new_pool_be_created(fresh_sync_pool):
    jobs = fresh_sync_pool
    pool = jobs._sync_pool()
    jobs.close_sync_pool()
    jobs.close_sync_pool()
    assert pool.closed and jobs._SYNC_POOL is None


def test_sync_pool_is_created_once_under_concurrency(fresh_sync_pool, monkeypatch):
    """Deux threads qui entrent ensemble dans `_sync_pool()` : un seul pool construit.
    Le premier constructeur est retenu sur une barrière pendant que le second thread entre ;
    l'assertion porte sur le nombre de constructions, jamais sur une durée."""
    import threading

    jobs = fresh_sync_pool
    built = []
    real = jobs.psycopg_pool.ConnectionPool
    entered = threading.Event()

    class SlowPool(real):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            built.append(1)
            entered.set()
            if len(built) > 1:  # sans verrou : le second thread construit aussi
                gate.set()
            # avec verrou, le second thread attend le verrou : la barrière expire
            gate.wait(timeout=0.5)
            super().__init__(*args, **kwargs)

    gate = threading.Event()
    monkeypatch.setattr(jobs.psycopg_pool, "ConnectionPool", SlowPool)
    results = []
    threads = [threading.Thread(target=lambda: results.append(jobs._sync_pool())) for _ in range(2)]
    threads[0].start()
    entered.wait(timeout=5)
    threads[1].start()
    for t in threads:
        t.join(timeout=10)
    assert len(built) == 1
    assert results[0] is results[1]
