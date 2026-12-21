# SPDX-License-Identifier: Apache-2.0
"""`run_after_commit` et savepoints (suivi revue t5, REV-346) : rien ne part avant le commit
externe ; un savepoint annulé ne jette que ses propres callbacks."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.jobs.after_commit import run_after_commit


def _session(url):
    s = Session(create_engine(url))
    s.execute(text("select 1"))
    return s


def test_released_savepoint_callback_waits_for_the_outer_commit_and_rejected_one_is_dropped(
    core_db,
):
    s, fired = _session(core_db), []
    run_after_commit(s, lambda: fired.append("outer"))
    with s.begin_nested():
        run_after_commit(s, lambda: fired.append("applied"))
    assert fired == []  # RELEASE SAVEPOINT ne déclenche rien
    try:
        with s.begin_nested():
            run_after_commit(s, lambda: fired.append("rejected"))
            raise ValueError
    except ValueError:
        pass
    s.commit()
    assert fired == ["outer", "applied"]


def test_outer_rollback_drops_everything(core_db):
    s, fired = _session(core_db), []
    with s.begin_nested():
        run_after_commit(s, lambda: fired.append("applied"))
    run_after_commit(s, lambda: fired.append("outer"))
    s.rollback()
    s.commit()
    assert fired == []
