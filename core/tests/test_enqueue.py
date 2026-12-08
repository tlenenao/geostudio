# SPDX-License-Identifier: Apache-2.0
"""CORE-12 : une seule porte vers la file (piège n°14)."""

import ast
import pathlib

import pytest
from fastapi import HTTPException

from app.jobs import enqueue as enq

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


class _Task:
    name = "t"

    def __init__(self, fail: int = 0):
        self.fail, self.calls, self.scheduled = fail, [], None

    def configure(self, *, schedule_in):
        self.scheduled = schedule_in
        return self

    def defer(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) <= self.fail:
            raise RuntimeError("pool down")


def test_enqueue_defers_with_kwargs_and_schedule(monkeypatch):
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    task = _Task()
    assert enq.enqueue(task, schedule_in={"seconds": 5}, run_id="r") is True
    assert task.calls == [{"run_id": "r"}] and task.scheduled == {"seconds": 5}


def test_enqueue_raises_503_unless_best_effort(monkeypatch):
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    with pytest.raises(HTTPException) as exc:
        enq.enqueue(_Task(fail=9), run_id="r")
    assert exc.value.status_code == 503
    assert enq.enqueue(_Task(fail=9), best_effort=True, run_id="r") is False


def test_no_raw_defer_outside_app_jobs():
    offenders = []
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP.parent).as_posix()
        if rel.startswith("app/jobs/"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "defer" or (
                    isinstance(node.func, ast.Attribute) and node.func.attr == "defer_resilient"
                ):
                    offenders.append(f"{rel}:{node.lineno}")
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "defer_resilient":
                offenders.append(f"{rel}:{node.lineno}")
    assert offenders == [], "passer par app.jobs.enqueue.enqueue / enqueue_after_commit"


def test_enqueue_after_commit_tries_only_once(monkeypatch):
    """Suivi revue t9 : N écritures au commit ne coûtent pas N×3 essais."""
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    fired = []
    monkeypatch.setattr(enq, "run_after_commit", lambda _session, fn: fired.append(fn))
    task = _Task(fail=9)
    enq.enqueue_after_commit(object(), task, item_id="i")
    fired[0]()
    assert task.calls == [{"item_id": "i"}]
