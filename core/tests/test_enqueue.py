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


_DEFER_ATTRS = {
    "defer",
    "defer_async",
    "batch_defer",
    "batch_defer_async",
    "defer_job",
    "defer_job_async",
    "batch_defer_jobs",
}
_GATE = {"app/jobs/enqueue.py", "app/jobs/defer.py"}


def _raw_defer_offenders(rel: str, source: str) -> list[str]:
    """Toute référence à `.defer*` (appel, `f = t.defer`, `partial(t.defer)`), tout nom
    `"defer*"` en chaîne (`getattr(t, "defer")`), tout import de `app.jobs.defer` (alias de
    `defer_resilient`) et tout usage du nom `defer_resilient`. Exception : `orm.defer`
    (option de chargement SQLAlchemy, sans rapport avec la file)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        hit = (
            (
                isinstance(node, ast.Attribute)
                and node.attr in _DEFER_ATTRS | {"defer_resilient"}
                and getattr(node.value, "id", None) != "orm"
            )
            or (isinstance(node, ast.Constant) and node.value in _DEFER_ATTRS)
            or (isinstance(node, ast.Name) and node.id == "defer_resilient")
            or (isinstance(node, ast.ImportFrom) and node.module == "app.jobs.defer")
            or (isinstance(node, ast.alias) and node.name in {"app.jobs.defer", "defer_resilient"})
        )
        if hit:
            found.append(f"{rel}:{getattr(node, 'lineno', '?')}")
    return found


def test_no_raw_defer_outside_the_gate():
    offenders = []
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP.parent).as_posix()
        if rel not in _GATE:
            offenders += _raw_defer_offenders(rel, path.read_text(encoding="utf-8"))
    assert offenders == [], "passer par app.jobs.enqueue.enqueue / enqueue_after_commit"


@pytest.mark.parametrize(
    "snippet",
    [
        "t.defer(a=1)",
        "t.configure(schedule_in={}).defer(a=1)",
        "t.defer_async(a=1)",
        "t.batch_defer({})",
        "t.batch_defer_async({})",
        'getattr(t, "defer")(a=1)',
        "f = t.defer",
        "functools.partial(t.defer, a=1)",
        "from app.jobs.defer import defer_resilient as dr",
        "import app.jobs.defer",
        "defer_resilient(lambda: None)",
        "jobs.defer_resilient(lambda: None)",
    ],
)
def test_raw_defer_guard_catches_bypasses(snippet):
    assert _raw_defer_offenders("x.py", snippet)


def test_raw_defer_guard_ignores_sqlalchemy_orm_defer():
    assert _raw_defer_offenders("x.py", "q.options(orm.defer(Item.embedding))") == []


def test_enqueue_after_commit_tries_only_once(monkeypatch):
    """Suivi revue t9 : N écritures au commit ne coûtent pas N×3 essais."""
    monkeypatch.setattr("app.jobs.defer.time.sleep", lambda s: None)
    fired = []
    monkeypatch.setattr(enq, "run_after_commit", lambda _session, fn: fired.append(fn))
    task = _Task(fail=9)
    enq.enqueue_after_commit(object(), task, item_id="i")
    fired[0]()
    assert task.calls == [{"item_id": "i"}]
