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


@pytest.mark.postgis
def test_open_sync_defer_is_reentrant_and_defers(core_db, monkeypatch):
    """create_app() est appelé N fois par process (suite de tests) : chaque entrée doit permettre
    un defer, sans rouvrir de pool ni lever AppNotOpen."""
    from app import jobs

    monkeypatch.setattr(jobs, "_SYNC_POOL", None)
    with jobs.open_sync_defer():
        first = jobs._sync_pool()
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")
    with jobs.open_sync_defer():
        assert jobs._sync_pool() is first
        jobs.app.connector.get_sync_connector().execute_query_one(query="SELECT 1 AS one")
