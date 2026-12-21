# SPDX-License-Identifier: Apache-2.0
"""Lot 9 : op expérimentales (flag CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED)."""

from dataclasses import replace

import pytest

from app.configs.schemas import PipelinePayload
from app.pipelines.ops import contracts
from app.pipelines.ops.contracts import EXPERIMENTAL_OPS, OPERATIONS, ops_catalog
from app.pipelines.runtime import PipelineRuntimeError, _prepare

FLAG = "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED"


@pytest.fixture()
def email_is_experimental(monkeypatch):
    """Plus aucune op n'est expérimentale en 1.0 (DATA P6) : le mécanisme reste testé sur une
    op stable rendue expérimentale le temps du test."""
    op = "writer.email"
    monkeypatch.setattr(contracts, "EXPERIMENTAL_OPS", frozenset({op}))
    monkeypatch.setitem(
        contracts.OPERATIONS, op, replace(contracts.OPERATIONS[op], experimental=True)
    )
    return op


def test_contract_flag_matches_registry():
    assert EXPERIMENTAL_OPS <= OPERATIONS.keys()
    assert {op for op, c in OPERATIONS.items() if c.experimental} == EXPERIMENTAL_OPS
    # Les op simples et celles testées contre un vrai service restent stables.
    for op in ("transform.filter", "reader.connector.postgres", "reader.connector.rest"):
        assert not OPERATIONS[op].experimental


def test_catalog_hides_experimental_ops_by_default(monkeypatch):
    monkeypatch.setenv(FLAG, "false")
    catalog = ops_catalog()
    assert not EXPERIMENTAL_OPS & catalog.keys()
    assert catalog["transform.filter"]["experimental"] is False


def test_catalog_exposes_experimental_ops_when_enabled(monkeypatch, email_is_experimental):
    monkeypatch.setenv(FLAG, "true")
    catalog = ops_catalog()
    assert catalog[email_is_experimental]["experimental"] is True
    assert catalog["transform.filter"]["experimental"] is False


def test_flag_defaults_to_false_when_unset(monkeypatch, email_is_experimental):
    monkeypatch.delenv(FLAG, raising=False)
    assert email_is_experimental not in ops_catalog()


def _payload(op: str) -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                {
                    "id": "r1",
                    "kind": "reader",
                    "op": "reader.collection",
                    "params": {"collectionId": "c"},
                },
                {"id": "w1", "kind": "writer", "op": op, "params": {}},
            ],
            "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
        }
    )


def _reader_payload(op: str) -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                {"id": "r1", "kind": "reader", "op": op, "params": {}},
                {"id": "w1", "kind": "writer", "op": "writer.export", "params": {}},
            ],
            "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
        }
    )


def test_execution_refuses_stored_experimental_node_when_flag_off(
    monkeypatch, email_is_experimental
):
    monkeypatch.setenv(FLAG, "false")
    with pytest.raises(PipelineRuntimeError, match="Opération expérimentale désactivée"):
        _prepare(None, None, _payload(email_is_experimental), tenant_id="t", user=None, base_uri="")  # type: ignore[arg-type]


def test_prepare_refuses_op_whose_driver_is_missing(monkeypatch):
    """CORE-07 : pilote absent de l'image -> refus explicite nommant l'op, pas d'ImportError."""
    from app.pipelines.ops import contracts

    monkeypatch.setenv(FLAG, "true")
    monkeypatch.setattr(contracts, "_importable", lambda module: module != "pymongo")
    with pytest.raises(PipelineRuntimeError, match=r"reader\.mongodb.*connectors"):
        _prepare(
            None, None, _reader_payload("reader.mongodb"), tenant_id="t", user=None, base_uri=""
        )  # type: ignore[arg-type]
