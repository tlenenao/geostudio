# SPDX-License-Identifier: Apache-2.0
"""DATA-03 : un run qui lit le lac dit, par nœud lecteur, de quand datent les données."""

from app.configs.schemas import PipelinePayload
from app.pipelines import runtime
from tests.test_pipeline_runtime import (  # noqa: F401
    _FakeS3,
    _no_masking_by_default,
    _row,
    _table_info_for,
    _write_partition,
)


def _payload() -> PipelinePayload:
    return PipelinePayload.model_validate(
        {
            "nodes": [
                {
                    "id": "r1",
                    "kind": "reader",
                    "op": "reader.collection",
                    "params": {"collectionId": "villes"},
                },
                {
                    "id": "w1",
                    "kind": "writer",
                    "op": "writer.export",
                    "params": {"format": "csv", "key": "o.csv"},
                },
            ],
            "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
        }
    )


def _mock_collections(monkeypatch):
    monkeypatch.setattr(
        runtime,
        "_table_info_for_collection",
        lambda s, collection_id: _table_info_for(collection_id),
    )
    monkeypatch.setattr(
        runtime,
        "_require_readable_collection_id",
        lambda session, *, tenant_id, user, collection_id: collection_id,
    )


def _run(tmp_path, payload, *, session=None, user=None):
    return runtime.run_pipeline(
        session,
        payload=payload,
        tenant_id="t1",
        user=user,
        endpoint_url="http://localhost:9000",
        access_key="x",
        secret_key="y",
        base_uri=str(tmp_path),
        s3_client=_FakeS3(),
        exports_bucket="exports",
    )


def test_reader_stat_carries_the_lake_as_of(tmp_path, monkeypatch):
    _write_partition(tmp_path, rows=[_row(1, "Nord", 10)])
    _mock_collections(monkeypatch)
    stats = _run(tmp_path, _payload())
    reader = next(s for s in stats if s.nodeId == "r1").to_dict()
    assert reader["lakeAsOf"] == "1970-01-01T00:00:01+00:00"
    assert reader.get("lakeLagBytes") is None  # pas d'utilisateur exploitant


def test_join_from_lake_carries_its_own_as_of(tmp_path, monkeypatch):
    _write_partition(tmp_path, collection_id="ecoles", rows=[_row(1, "Nord", 1)])
    _write_partition(tmp_path, collection_id="incidents", rows=[_row(1, "Nord", 1)])
    _mock_collections(monkeypatch)
    payload = PipelinePayload.model_validate(
        {
            "nodes": [
                {
                    "id": "r1",
                    "kind": "reader",
                    "op": "reader.collection",
                    "params": {"collectionId": "ecoles"},
                },
                {
                    "id": "t1",
                    "kind": "transform",
                    "op": "transform.countWithin",
                    "params": {"withCollectionId": "incidents", "countColumn": "n"},
                },
                {
                    "id": "w1",
                    "kind": "writer",
                    "op": "writer.export",
                    "params": {"format": "csv", "key": "o.csv"},
                },
            ],
            "edges": [
                {"id": "e1", "from": "r1", "to": "t1"},
                {"id": "e2", "from": "t1", "to": "w1"},
            ],
        }
    )
    stats = {s.nodeId: s.to_dict() for s in _run(tmp_path, payload)}
    assert stats["t1"]["joinLakeAsOf"] == "1970-01-01T00:00:01+00:00"
    assert "lakeAsOf" not in stats["t1"]


def test_operator_sees_the_lake_lag(tmp_path, monkeypatch):
    _write_partition(tmp_path, rows=[_row(1, "Nord", 10)])
    _mock_collections(monkeypatch)
    monkeypatch.setattr(runtime, "has_privilege", lambda session, user, privilege: True)
    monkeypatch.setattr(runtime, "lake_lag_bytes", lambda session: 4096)
    monkeypatch.setattr(runtime, "_chain_resolver", lambda *a: None)
    stats = _run(tmp_path, _payload(), session=object(), user=object())
    reader = next(s for s in stats if s.nodeId == "r1").to_dict()
    assert reader["lakeLagBytes"] == 4096
