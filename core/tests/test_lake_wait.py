# SPDX-License-Identifier: Apache-2.0
"""DATA-03 : attente bornée « lac à jour » — cible = LSN courante figée à l'appel."""

import contextlib

import pytest

from app.analytics import lake_lag
from app.analytics.lake_lag import wait_for_lake
from app.pipelines import runtime
from app.pipelines.errors import PipelineCancelledError, PipelineRuntimeError
from app.pipelines.ops.operation_contract import IN_PREVIEW


class _Res:
    def __init__(self, value):
        self.value = value

    def first(self):
        return None if self.value is None else (self.value,)


class _Session:
    """1er execute = pg_current_wal_lsn() ; suivants = confirmed_flush_lsn >= cible.
    Trace les commits et les sommeils pour prouver qu'aucune transaction n'est tenue
    pendant l'attente."""

    new: tuple = ()
    dirty: tuple = ()
    deleted: tuple = ()

    def __init__(self, reached, log=None):
        self.reached = list(reached)
        self.calls = 0
        self.log = log if log is not None else []

    def begin_nested(self):
        return contextlib.nullcontext()

    def execute(self, *_a, **_k):
        self.calls += 1
        if self.calls == 1:
            return _Res("0/16B3748")
        return _Res(self.reached.pop(0))

    def commit(self):
        self.log.append("commit")


def test_returns_true_as_soon_as_the_slot_confirms_the_target():
    log = []
    s = _Session([False, False, True], log)
    assert wait_for_lake(
        s, max_wait_s=60, poll_s=2.0, sleep=lambda d: log.append(d), clock=lambda: 0.0
    )
    # Chaque sommeil est précédé d'un commit : aucune transaction ouverte pendant l'attente.
    assert log == ["commit", 2.0, "commit", 2.0, "commit"]


def test_gives_up_after_the_deadline_without_sleeping_past_it():
    now = [0.0]
    sleeps = []

    def sleep(d):
        sleeps.append(d)
        now[0] += d

    s = _Session([False] * 10)
    assert not wait_for_lake(s, max_wait_s=5, poll_s=2.0, sleep=sleep, clock=lambda: now[0])
    assert sleeps == [2.0, 2.0, 1.0] and now[0] == 5.0  # dernier sommeil raccourci


def test_no_slot_means_no_wait():
    assert not wait_for_lake(
        _Session([None]), max_wait_s=10, sleep=lambda _: None, clock=lambda: 0.0
    )


def test_sql_failure_gives_false():
    class Boom(_Session):
        def execute(self, *_a, **_k):
            raise RuntimeError("denied")

    assert not wait_for_lake(Boom([]), max_wait_s=10, sleep=lambda _: None, clock=lambda: 0.0)


def test_run_guard_interruption_is_never_swallowed():
    def check():
        raise PipelineCancelledError("run annulé")

    with pytest.raises(PipelineCancelledError):
        wait_for_lake(
            _Session([False]), max_wait_s=60, sleep=lambda _: None, clock=lambda: 0.0, check=check
        )


def test_refuses_a_session_with_pending_writes():
    """Revue T20 M5 : l'attente commite — une écriture en attente serait commitée en silence
    avant la fin du run. Refus explicite avant toute sonde."""
    s = _Session([True])
    s.new = (object(),)
    with pytest.raises(RuntimeError, match="écriture"):
        wait_for_lake(s, max_wait_s=10, sleep=lambda _: None, clock=lambda: 0.0)
    assert s.calls == 0


def test_reader_reports_a_refused_wait_as_a_run_error_with_its_node(monkeypatch):
    """Revue finale m4 : la garde de session remonte en `PipelineRuntimeError` portant le
    nœud (AUD-087), pas en `RuntimeError` anonyme."""
    s = _Session([True])
    s.new = (object(),)
    monkeypatch.setattr(runtime, "_require_readable_collection_id", lambda *a, **k: "villes")
    with pytest.raises(PipelineRuntimeError, match="écriture") as exc:
        runtime._read_collection(
            None,
            session=s,
            tenant_id="t1",
            node_id="r1",
            params={"collectionId": "villes", "waitForLake": True},
            view_name="v",
            user=object(),
            base_uri="/nowhere",
        )
    assert exc.value.node_id == "r1"


class _Reached(Exception):
    """Levée par la résolution du schéma : prouve que le lecteur a continué après l'attente."""


def _reached(*_a, **_k):
    raise _Reached


def _call_reader(monkeypatch, *, wait_result, params):
    calls = []
    monkeypatch.setattr(runtime, "wait_for_lake", lambda s, **k: calls.append(k) or wait_result)
    monkeypatch.setattr(runtime, "_require_readable_collection_id", lambda *a, **k: "villes")
    monkeypatch.setattr(runtime, "_readable_table_info", _reached)
    with pytest.raises((PipelineRuntimeError, _Reached)) as exc:
        runtime._read_collection(
            None,
            session=object(),
            tenant_id="t1",
            node_id="r1",
            params=params,
            view_name="v",
            user=object(),
            base_uri="/nowhere",
        )
    return calls, exc


def test_reader_waits_then_fails_loudly_when_the_lake_stays_behind(monkeypatch):
    calls, exc = _call_reader(
        monkeypatch,
        wait_result=False,
        params={"collectionId": "villes", "waitForLake": True, "maxWaitSeconds": 30},
    )
    assert calls == [{"max_wait_s": 30, "check": None}]
    assert exc.type is PipelineRuntimeError and "30 s" in str(exc.value)


def test_reader_passes_the_run_guard_to_the_wait(monkeypatch):
    def guard():
        return None

    token = runtime.RUN_CHECK.set(guard)
    try:
        calls, exc = _call_reader(
            monkeypatch, wait_result=True, params={"collectionId": "villes", "waitForLake": True}
        )
    finally:
        runtime.RUN_CHECK.reset(token)
    assert calls == [{"max_wait_s": 120, "check": guard}] and exc.type is _Reached


def test_reader_without_database_says_so_instead_of_a_timeout(monkeypatch):
    """Revue T20 M2 : sans session (sidecar desktop), aucune attente n'a lieu — le message
    ne doit pas prétendre à un dépassement de délai."""
    calls = []
    monkeypatch.setattr(runtime, "wait_for_lake", lambda s, **k: calls.append(k) or True)
    monkeypatch.setattr(runtime, "_require_readable_collection_id", lambda *a, **k: "villes")
    with pytest.raises(PipelineRuntimeError) as exc:
        runtime._read_collection(
            None,
            session=None,
            tenant_id="t1",
            node_id="r1",
            params={"collectionId": "villes", "waitForLake": True, "maxWaitSeconds": 30},
            view_name="v",
            user=object(),
            base_uri="/nowhere",
        )
    assert calls == [] and "30 s" not in str(exc.value) and "base" in str(exc.value)


def test_the_lake_target_is_frozen_once_per_run(monkeypatch):
    """Revue T20 M1 : N lecteurs `waitForLake` d'un même run n'attendent qu'une fois
    (le slot est global : la 1re cible atteinte vaut pour tous) — plafond par run =
    `maxWaitSeconds`, pas N × `maxWaitSeconds`. Hors run (pas de mémo), chaque appel attend."""
    token = runtime.RUN_LAKE_WAIT.set({})
    try:
        params = {"collectionId": "villes", "waitForLake": True}
        first, _ = _call_reader(monkeypatch, wait_result=True, params=params)
        second, exc = _call_reader(monkeypatch, wait_result=True, params=params)
    finally:
        runtime.RUN_LAKE_WAIT.reset(token)
    assert len(first) == 1 and second == [] and exc.type is _Reached
    again, _ = _call_reader(monkeypatch, wait_result=True, params=params)
    assert len(again) == 1


def test_reader_does_not_wait_in_preview(monkeypatch):
    token = IN_PREVIEW.set(True)
    try:
        calls, exc = _call_reader(
            monkeypatch, wait_result=False, params={"collectionId": "villes", "waitForLake": True}
        )
    finally:
        IN_PREVIEW.reset(token)
    assert calls == [] and exc.type is _Reached  # a continué jusqu'à la lecture


def test_wait_for_lake_param_is_bounded():
    from app.pipelines.ops.schemas import ReaderCollectionParams

    with pytest.raises(ValueError):  # ValidationError Pydantic est une ValueError
        ReaderCollectionParams.model_validate({"collectionId": "c", "maxWaitSeconds": 5000})
    p = ReaderCollectionParams.model_validate({"collectionId": "c"})
    assert (p.waitForLake, p.maxWaitSeconds) == (False, 120)


@pytest.mark.postgis
def test_wait_for_lake_against_a_real_slot(pg_engine, monkeypatch):
    """Slot réel sans consommateur (nom de test, jamais le slot de production) :
    la cible ne peut être atteinte → False borné, sans transaction tenue après."""
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    name = "data03_wait_test_slot"
    monkeypatch.setattr(lake_lag, "_CDC_SLOT", name)
    with pg_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        try:
            c.execute(
                text("SELECT pg_create_logical_replication_slot(:n, 'test_decoding')"), {"n": name}
            )
        except Exception:
            pytest.skip("wal_level != logical ou test_decoding indisponible")
        try:
            c.execute(text("SELECT pg_logical_emit_message(false, 'data03', 'x')"))  # WAL > slot
            with Session(pg_engine) as s:
                assert wait_for_lake(s, max_wait_s=1, poll_s=0.2) is False
                assert not s.in_transaction()  # rien de tenu après l'attente
        finally:
            c.execute(text("SELECT pg_drop_replication_slot(:n)"), {"n": name})
