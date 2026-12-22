# SPDX-License-Identifier: Apache-2.0
"""GEO-13 : banc agentique rejouable. Mode scripté = la trajectoire de référence de chaque
tâche réussit contre le vrai serveur MCP (porte de régression de la surface MCP) ; une
trajectoire vide échoue (le checker n'est pas complaisant)."""

import asyncio
import json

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
    assert len(ids) == len(set(ids))
    assert len(tasks) >= 40
    assert sum(t["id"].startswith("C") for t in tasks) >= 10
    assert sum(t["check"]["type"] != "answer_contains" for t in tasks) >= 25  # l'état, pas le récit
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


def _scripted(tasks, **override):
    def factory(t, seeds):
        return bench.ScriptedProvider(override.get("script", t["script"]), t["answer"], seeds)

    return factory


def test_tool_errors_and_wrong_tool_outputs_fail_the_run(core_db):
    by_id = {t["id"]: t for t in bench.load_tasks()}
    unknown = dict(by_id["R05"], script=[{"tool": "outil_inexistant", "args": {}}])
    wrong_expect = dict(by_id["R01"], expect=[{"tool": "whoami", "contains": ["zzz-absent"]}])
    never_called = dict(by_id["R01"], script=[{"tool": "list_groups", "args": {}}])
    seen = {t["id"]: t for t in (unknown, wrong_expect, never_called)}
    results = []
    for t in (unknown, wrong_expect, never_called):
        results += _run(core_db, [t], _scripted([t], script=t["script"]))
    assert [r.ok for r in results] == [False, False, False], [r.detail for r in results]
    assert "erreur" in results[0].detail or "inexistant" in results[0].detail
    assert "zzz-absent" in results[1].detail and "jamais appelé" in results[2].detail
    assert seen


def test_a_missing_write_step_fails_the_state_check(core_db):
    c01 = next(t for t in bench.load_tasks() if t["id"] == "C01")
    results = _run(core_db, [c01], _scripted([c01], script=c01["script"][:1]))
    assert not results[0].ok and "partage editor absent" in results[0].detail


def test_bench_refuses_a_non_disposable_database_and_restores_env(core_db):
    with pytest.raises(SystemExit):
        bench.assert_disposable_database("postgresql+psycopg://u:p@h:5432/geostudio")
    with pytest.raises(SystemExit):  # « latest » contient « test » sans être un segment
        bench.assert_disposable_database("postgresql+psycopg://u:p@h:5432/geostudio_latest")
    bench.assert_disposable_database("postgresql+psycopg://u:p@h:5432/gs_v1_bench?x=1")
    before = dict(__import__("os").environ)
    _run(core_db, [bench.load_tasks()[0]], _scripted([0]))
    assert dict(__import__("os").environ) == before


def test_bench_leaves_no_demo_table_nor_registered_collection(core_db):
    """A01 : le banc DROP/CREATE `incidents`/`points_interet` et enregistre leurs collections ;
    laissés derrière lui, ils cassaient les tests suivants sur la même base (DuplicateTable dans
    test_alert_jobs, feature_count=12 dans test_seed_demo, test-gate de release v0.6.0)."""
    from sqlalchemy import create_engine, text

    _run(core_db, [bench.load_tasks()[0]], _scripted([0]))
    engine = create_engine(core_db)
    try:
        with engine.connect() as conn:
            leftover = conn.execute(
                text("SELECT to_regclass('incidents'), to_regclass('points_interet')")
            ).one()
            collections = conn.execute(text("SELECT count(*) FROM collections")).scalar()
    finally:
        engine.dispose()
    assert tuple(leftover) == (None, None)
    assert collections == 0


def test_a_write_with_wrong_content_fails_the_content_check(core_db):
    """Falsification : l'élément existe mais son contenu (paramètre d'op) est faux."""
    task = next(t for t in bench.load_tasks() if t["id"] == "W10")
    script = json.loads(json.dumps(task["script"]))
    script[0]["args"]["nodes"][1]["params"]["distance"] = 5
    results = _run(core_db, [task], _scripted([task], script=script))
    assert not results[0].ok and "distance" in results[0].detail


def test_expect_ignores_json_formatting():
    task = {"expect": [{"tool": "get_app_config", "contains": ['"widget": "map"']}]}
    for out in ('{"widget":"map"}', '{\n  "widget" :  "map"\n}'):
        res = bench.TaskResult("x", True, "", tool_calls=["get_app_config"], outputs=[out])
        assert bench.check_tool_outputs(task, res) is None
    bad = bench.TaskResult(
        "x", True, "", tool_calls=["get_app_config"], outputs=['{"widget":"table"}']
    )
    assert bench.check_tool_outputs(task, bad) is not None


def test_report_refuses_duplicate_labels(tmp_path, capsys):
    run = {"label": "x", "model": "m", "passed": 40, "total": 40, "rate": 1.0}
    paths = []
    for n in ("a", "b"):
        f = tmp_path / f"{n}.json"
        f.write_text(json.dumps(run))
        paths.append(str(f))
    assert bench.report(paths, 0.85) == 2
    assert "identiques" in capsys.readouterr().err
    run2 = dict(run, label="y")
    (tmp_path / "b.json").write_text(json.dumps(run2))
    assert bench.report(paths, 0.85) == 0
