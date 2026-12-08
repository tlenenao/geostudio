# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : op sans rejeu possible supprimées avant 1.0 ; une config qui en contient une
est refusée avec un message qui nomme l'op et son remplacement, à l'écriture et à l'exécution."""

import pytest

from app.configs.schemas import PipelinePayload
from app.pipelines.ops import contracts
from app.pipelines.runtime import PipelineRuntimeError, _prepare

REMOVED_T1 = {
    "writer.trello",
    "writer.sns",
    "writer.kinesis",
    "reader.kinesis",
    "writer.servicebus",
    "writer.azurequeue",
    "reader.azurequeue",
    "reader.cloudfile",
    "transform.mcpCall",
    "reader.arcgisonline",
    "reader.connector.googlesheets",
    "writer.slack",
    "reader.ckan",
}


def test_removed_ops_are_gone_from_the_registry():
    assert not REMOVED_T1 & contracts.OPERATIONS.keys()
    assert REMOVED_T1 <= contracts.REMOVED_OPS.keys()
    assert not REMOVED_T1 & contracts.EXPERIMENTAL_OPS


def test_every_removed_op_names_a_replacement():
    for op, hint in contracts.REMOVED_OPS.items():
        assert hint.strip(), op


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


def test_execution_of_a_stored_pipeline_with_a_removed_op_fails_clearly():
    with pytest.raises(
        PipelineRuntimeError, match=r"supprimée.*writer\.slack.*transform\.httpCall"
    ):
        _prepare(None, None, _payload("writer.slack"), tenant_id="t", user=None, base_uri="")  # type: ignore[arg-type]


def test_refusal_lists_ops_sorted():
    assert contracts.removed_ops(["writer.trello", "transform.filter", "writer.slack"]) == [
        "writer.slack",
        "writer.trello",
    ]


REMOVED_T2 = {
    "reader.connector.snowflake",
    "reader.connector.bigquery",
    "reader.connector.databricks",
}


def test_proprietary_warehouses_are_removed():
    assert not REMOVED_T2 & contracts.OPERATIONS.keys()
    assert REMOVED_T2 <= contracts.REMOVED_OPS.keys()
    assert not REMOVED_T2 & contracts.OPTIONAL_DRIVERS.keys()


def test_blob_only_reads_s3():
    from app.pipelines import connector_runtime
    from app.secrets.schemas import S3CredentialsPayload

    assert connector_runtime._BLOB_SCHEME_PAYLOADS == {"s3": S3CredentialsPayload}
    assert contracts.OPTIONAL_DRIVERS["reader.connector.blob"] == ("s3fs", "aiohttp")


def test_retired_secret_kinds_cover_removed_backends():
    from app.secrets.schemas import RETIRED_SECRET_KINDS

    assert {
        "oauth2_client",
        "snowflake_dsn",
        "bigquery_dsn",
        "databricks_dsn",
        "azure_blob_credentials",
        "gcs_credentials",
    } == RETIRED_SECRET_KINDS
