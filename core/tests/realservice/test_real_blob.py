# SPDX-License-Identifier: Apache-2.0
"""DATA-07 : reader.connector.blob lit un CSV et un Parquet depuis un vrai MinIO (s3://),
secret lié au bucket (REV-197), endpoint S3 compatible."""

import os

import boto3
import duckdb
import pytest

from app.pipelines import connector_runtime
from app.pipelines.ops.schemas import ReaderConnectorBlobParams
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice
BUCKET = "gs-real-blob"


@pytest.fixture()
def s3_endpoint(monkeypatch, tmp_path):
    # Le job core-s3-real expose déjà CORE_TEST_S3_ENDPOINT ; on le range sous le nom du socle.
    monkeypatch.setenv("CORE_TEST_S3BLOB_URL", os.environ.get("CORE_TEST_S3_ENDPOINT", ""))
    endpoint = real_url("s3blob")
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ["CORE_TEST_S3_KEY"],
        aws_secret_access_key=os.environ["CORE_TEST_S3_SECRET"],
        region_name="us-east-1",
    )
    try:
        s3.create_bucket(Bucket=BUCKET)
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    s3.put_object(Bucket=BUCKET, Key="in/towns.csv", Body=b"id,name\n1,Nord\n2,Sud\n")
    pq = tmp_path / "towns.parquet"
    duckdb.execute(
        f"COPY (SELECT * FROM (VALUES (1, 'Est'), (2, 'Ouest')) t(id, name)) "
        f"TO '{pq}' (FORMAT PARQUET)"
    )
    s3.upload_file(str(pq), BUCKET, "in/towns.parquet")
    return endpoint


def _read(fmt, glob, endpoint, rs_session, rs_tenant, rs_user, duck):
    store_secret(
        rs_session,
        rs_tenant,
        rs_user,
        "minio",
        {
            "kind": "s3_credentials",
            "awsAccessKeyId": os.environ["CORE_TEST_S3_KEY"],
            "awsSecretAccessKey": os.environ["CORE_TEST_S3_SECRET"],
            "endpointUrl": endpoint,
            "bucketUrl": f"s3://{BUCKET}",
        },
    )
    params = ReaderConnectorBlobParams(
        secretName="minio", path=f"s3://{BUCKET}/in/{glob}", format=fmt
    )
    connector_runtime.materialize_blob_connector(
        duck,
        secret_resolver=connector_runtime.PostgresSecretResolver(rs_session, rs_tenant.id, rs_user),
        node_id="b1",
        params=params,
        view_name="node_b1",
    )
    return duck.execute("SELECT CAST(id AS INT), name FROM node_b1 ORDER BY 1").fetchall()


def test_blob_reads_csv_from_minio(
    s3_endpoint, rs_session, rs_tenant, rs_user, duck, loopback_egress
):
    rows = _read("csv", "*.csv", s3_endpoint, rs_session, rs_tenant, rs_user, duck)
    assert rows == [(1, "Nord"), (2, "Sud")]


def test_blob_reads_parquet_from_minio(
    s3_endpoint, rs_session, rs_tenant, rs_user, duck, loopback_egress
):
    rows = _read("parquet", "*.parquet", s3_endpoint, rs_session, rs_tenant, rs_user, duck)
    assert rows == [(1, "Est"), (2, "Ouest")]


def test_blob_refuses_path_outside_secret_bucket_prefix(
    s3_endpoint, rs_session, rs_tenant, rs_user, duck, loopback_egress
):
    """REV-197 contre le vrai MinIO : le secret borne la lecture à `s3://bucket/in`."""
    store_secret(
        rs_session,
        rs_tenant,
        rs_user,
        "minio-scoped",
        {
            "kind": "s3_credentials",
            "awsAccessKeyId": os.environ["CORE_TEST_S3_KEY"],
            "awsSecretAccessKey": os.environ["CORE_TEST_S3_SECRET"],
            "endpointUrl": s3_endpoint,
            "bucketUrl": f"s3://{BUCKET}/in",
        },
    )
    params = ReaderConnectorBlobParams(
        secretName="minio-scoped", path=f"s3://{BUCKET}/other/*.csv", format="csv"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError):
        connector_runtime.materialize_blob_connector(
            duck,
            secret_resolver=connector_runtime.PostgresSecretResolver(
                rs_session, rs_tenant.id, rs_user
            ),
            node_id="b2",
            params=params,
            view_name="node_b2",
        )
