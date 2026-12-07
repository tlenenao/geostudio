# SPDX-License-Identifier: Apache-2.0
"""GEO-13 : banc agentique rejouable. Mode scripté = la trajectoire de référence de chaque
tâche réussit contre le vrai serveur MCP (porte de régression de la surface MCP) ; une
trajectoire vide échoue (le checker n'est pas complaisant)."""

import asyncio

import pytest

from scripts import agentic_bench as bench

pytestmark = pytest.mark.postgis


def test_resolve_refs_and_seeds():
    results = [{"id": "g1"}, {"items": [{"id": "i9"}]}]
    seeds = {"map": "m1"}
    assert bench.resolve(
        {"a": "$1.id", "b": ["$2.items.0.id", "{{map}}"], "c": 3}, results, seeds
    ) == {
        "a": "g1",
        "b": ["i9", "m1"],
        "c": 3,
    }


def test_tasks_file_is_well_formed():
    tasks = bench.load_tasks()
    ids = [t["id"] for t in tasks]
    assert len(ids) == len(set(ids)) and len(tasks) >= 15
    for t in tasks:
        assert t["prompt"] and t["check"]["type"] in bench.agentic_checks.CHECKS


def _run(core_db, tasks, factory):
    return asyncio.run(bench.run_bench(tasks, factory, database_url=core_db))


def test_scripted_trajectories_pass_on_the_real_mcp_server(core_db):
    tasks = bench.load_tasks()
    results = _run(
        core_db, tasks, lambda t, seeds: bench.ScriptedProvider(t["script"], t["answer"], seeds)
    )
    failed = [(r.id, r.detail) for r in results if not r.ok]
    assert not failed, failed


def test_an_empty_trajectory_fails_the_checks(core_db):
    tasks = [t for t in bench.load_tasks() if t["id"] in {"R02", "R06"}]
    results = _run(
        core_db, tasks, lambda t, seeds: bench.ScriptedProvider([], "je ne sais pas", seeds)
    )
    assert [r.ok for r in results] == [False, False]
