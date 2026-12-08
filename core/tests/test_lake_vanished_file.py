# SPDX-License-Identifier: Apache-2.0
"""DATA-10 : un fichier du lac effacé entre le listage et la lecture coûte une relecture,
jamais une erreur ni un « lac vide »."""

import time
from io import BytesIO
from pathlib import Path

import duckdb
import geopandas as gpd
import pytest
from shapely.geometry import Point

from app.analytics.duckdb_conn import retry_on_vanished_file
from app.cdc.compaction import TRASH_GRACE_SECONDS, compact_partition, purge_trash
from app.collections.introspection import ColumnInfo, TableInfo


def test_retries_once_on_a_vanished_file():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise duckdb.IOException('IO Error: No files found that match the pattern "s3://b/x"')
        return 42

    assert retry_on_vanished_file(flaky) == 42
    assert len(calls) == 2


def test_does_not_retry_other_io_errors():
    def broken():
        raise duckdb.IOException("IO Error: Permission denied")

    with pytest.raises(duckdb.IOException):
        retry_on_vanished_file(broken)


def test_second_failure_propagates():
    def gone():
        raise duckdb.HTTPException("HTTP Error: HTTP GET error on 's3://b/x' (HTTP 404)")

    with pytest.raises(duckdb.IOException):
        retry_on_vanished_file(gone)


class _DirS3Client:
    """S3 minimal adossé à un répertoire : DuckDB lit les mêmes fichiers que la compaction."""

    def __init__(self, root: Path):
        self.root = root

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):  # noqa: N803
        keys = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())
        return {
            "Contents": [
                {"Key": k, "Size": (self.root / k).stat().st_size}
                for k in keys
                if k.startswith(Prefix)
            ],
            "IsTruncated": False,
        }

    def get_object(self, Bucket, Key):  # noqa: N803
        return {"Body": BytesIO((self.root / Key).read_bytes())}

    def put_object(self, Bucket, Key, Body):  # noqa: N803
        (self.root / Key).parent.mkdir(parents=True, exist_ok=True)
        (self.root / Key).write_bytes(Body)

    def delete_objects(self, Bucket, Delete):  # noqa: N803
        for o in Delete["Objects"]:
            (self.root / o["Key"]).unlink(missing_ok=True)


def test_a_reader_never_loses_a_listed_file_during_the_grace(tmp_path):
    """Recouvrement réel, ordonné par événements (jamais par durée) : le lecteur liste,
    la compaction passe, le lecteur lit sa liste ; puis la corbeille expire."""
    client = _DirS3Client(tmp_path)
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        gdf = gpd.GeoDataFrame(
            [{"id": i, "_lsn": i, "geometry": Point(i, i)}], geometry="geometry", crs="EPSG:4326"
        )
        buf = BytesIO()
        gdf.to_parquet(buf)
        client.put_object(Bucket="b", Key=f"{prefix}part-{i}.parquet", Body=buf.getvalue())
    glob = str(tmp_path / prefix / "*.parquet")
    conn = duckdb.connect()

    listed = [r[0] for r in conn.execute(f"SELECT file FROM glob('{glob}')").fetchall()]
    files = [
        {"key": o["Key"], "size": o["Size"]}
        for o in client.list_objects_v2(Bucket="b", Prefix=prefix)["Contents"]
    ]
    started = time.time()
    assert (
        compact_partition(
            client, bucket="b", partition_prefix=prefix, files=files, size_threshold_bytes=10**9
        )
        == 3
    )
    dedup = "SELECT count(DISTINCT id) FROM read_parquet({})"

    # Pendant la grâce : la liste du lecteur reste lisible, le glob voit entrées + fusionné.
    assert conn.execute(dedup.format(listed)).fetchone() == (3,)
    assert conn.execute(dedup.format(f"'{glob}'")).fetchone() == (3,)
    assert purge_trash(client, bucket="b", now=time.time()) == 0

    # Grâce écoulée : la liste périmée échoue, la relecture réévalue le glob.
    assert purge_trash(client, bucket="b", now=started + TRASH_GRACE_SECONDS + 1) == 3
    with pytest.raises(duckdb.IOException):
        conn.execute(dedup.format(listed)).fetchone()
    sources = iter([listed, f"'{glob}'"])
    assert retry_on_vanished_file(lambda: conn.execute(dedup.format(next(sources))).fetchone()) == (
        3,
    )


_INFO = TableInfo(
    table_name="villes",
    pk_column="id",
    geometry_column=None,
    geometry_type=None,
    srid=None,
    columns=[ColumnInfo(name="pop", type="integer", required=False)],
)


def _vanishing_once(real):
    calls = []

    def wrapper(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise duckdb.HTTPException("HTTP Error: HTTP GET error on 's3://b/x' (HTTP 404)")
        return real(*args, **kwargs)

    return wrapper, calls


def test_aggregate_profile_and_sql_lab_read_sites_retry(monkeypatch, tmp_path):
    """Câblage des sites de lecture : chacun survit à UN fichier disparu."""
    from app.analytics import aggregate, profile, sql_sandbox

    conn = duckdb.connect()
    base = str(tmp_path)

    agg, agg_calls = _vanishing_once(lambda *a, **k: ("group", []))
    monkeypatch.setattr(aggregate, "_run_collection_aggregate", agg)
    request = aggregate.AggregateRequestBody(groupBy="pop", agg="count")
    assert aggregate.run_collection_aggregate(
        conn, base_uri=base, tenant_id="t", collection_id="c", table_info=_INFO, request=request
    ) == ("group", [])
    assert len(agg_calls) == 2

    prof, prof_calls = _vanishing_once(lambda *a, **k: {"rowCount": 0})
    monkeypatch.setattr(profile, "_profile", prof)
    assert profile.run_collection_profile(
        conn, base_uri=base, tenant_id="t", collection_id="c", table_info=_INFO
    ) == {"rowCount": 0}
    assert len(prof_calls) == 2

    mat, mat_calls = _vanishing_once(
        lambda c, **k: c.execute("CREATE TEMP TABLE villes AS SELECT 7 AS pop")
    )
    monkeypatch.setattr(sql_sandbox, "_materialize", mat)
    cols, rows, _ = sql_sandbox.run_analyst_sql(
        conn, sql="SELECT pop FROM villes", allowed={"villes": _INFO}, base_uri=base, tenant_id="t"
    )
    assert (cols, rows) == (["pop"], [[7]])
    assert len(mat_calls) == 2
