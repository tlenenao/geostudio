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
from app.cdc.compaction import TRASH_GRACE_SECONDS, purge_trash, run_compaction_cycle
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


def test_retries_once_on_a_local_file_removed_after_the_glob():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise duckdb.IOException(
                'IO Error: Cannot open file "/lac/part-1.parquet": No such file or directory'
            )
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


def _lake_with_three_entries(tmp_path) -> tuple[_DirS3Client, str]:
    client = _DirS3Client(tmp_path)
    prefix = "cdc/tenant_id=t/collection_id=c/dt=2026-12-01/"
    for i in range(3):
        gdf = gpd.GeoDataFrame(
            [{"id": i, "pop": i, "_op": "insert", "_lsn": i, "_ts": 1.0, "geometry": Point(i, i)}],
            geometry="geometry",
            crs="EPSG:4326",
        )
        buf = BytesIO()
        gdf.to_parquet(buf)
        client.put_object(Bucket="b", Key=f"{prefix}part-{i}.parquet", Body=buf.getvalue())
    return client, str(tmp_path / prefix / "*.parquet")


def _count(conn, source: str) -> tuple:
    """Lignes brutes, SANS dédoublonnage : un fichier refusionné se verrait."""
    return conn.execute(f"SELECT count(*) FROM read_parquet({source})").fetchone()


_LAKE_INFO = TableInfo(
    table_name="villes",
    pk_column="id",
    geometry_column=None,
    geometry_type=None,
    srid=None,
    columns=[ColumnInfo(name="pop", type="integer", required=False)],
)


class _StaleOnce:
    """Connexion dont la PREMIÈRE requête d'agrégat lit une liste de fichiers périmée (un
    lecteur qui a listé avant la purge) ; tout le reste, relecture comprise, est le vrai code."""

    def __init__(self, conn, glob: str, listed: list[str]):
        self._conn, self._glob, self._listed = conn, f"'{glob}'", listed
        self.stale_reads = 0

    def execute(self, sql, *args, **kwargs):
        if self._listed is not None and "WITH raw AS" in sql and self._glob in sql:
            sql, self._listed = sql.replace(self._glob, str(self._listed)), None
            self.stale_reads += 1
        return self._conn.execute(sql, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def _real_count(conn, base: str) -> list:
    from app.analytics import aggregate

    _key, rows = aggregate.run_collection_aggregate(
        conn,
        base_uri=base,
        tenant_id="t",
        collection_id="c",
        table_info=_LAKE_INFO,
        request=aggregate.AggregateRequestBody(agg="count"),
    )
    return [r["value"] for r in rows]


def test_a_reader_never_loses_a_listed_file_during_the_grace(tmp_path, monkeypatch):
    """Recouvrement réel, ordonné par événements (jamais par durée) : le lecteur liste,
    deux compactions passent, la corbeille expire ; la relecture passe par le vrai
    `run_collection_aggregate` (liste réévaluée par le code de production)."""
    from collections import OrderedDict

    from app.analytics import aggregate

    monkeypatch.setattr(aggregate, "_result_cache", OrderedDict())
    client, glob = _lake_with_three_entries(tmp_path)
    base = str(tmp_path / "cdc")
    conn = duckdb.connect()
    listed = [r[0] for r in conn.execute(f"SELECT file FROM glob('{glob}')").fetchall()]

    started = time.time()
    assert run_compaction_cycle(client, bucket="b", size_threshold_bytes=10**9).files_removed == 3
    assert run_compaction_cycle(client, bucket="b", size_threshold_bytes=10**9).files_removed == 0

    # Pendant la grâce : la liste du lecteur reste lisible, sans doublon.
    assert _count(conn, str(listed)) == (3,)
    assert _real_count(conn, base) == [3]
    assert purge_trash(client, bucket="b", now=time.time()) == 0

    # Grâce écoulée : seul le fusionné reste, et il ne porte que les 3 lignes réelles.
    assert purge_trash(client, bucket="b", now=started + TRASH_GRACE_SECONDS + 1) == 3
    assert _count(conn, f"'{glob}'") == (3,)
    with pytest.raises(duckdb.IOException):
        _count(conn, str(listed))
    monkeypatch.setattr(aggregate, "_result_cache", OrderedDict())
    stale = _StaleOnce(conn, f"{base}/tenant_id=t/collection_id=c/dt=*/*.parquet", listed)
    assert _real_count(stale, base) == [3]
    assert stale.stale_reads == 1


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


def test_pipeline_reader_retries_on_a_vanished_file(monkeypatch):
    """Lecteur de pipeline (`reader.collection`, jointure, widget Analyse) : un fichier
    disparu entre listage et lecture coûte une relecture, listage du lac compris."""
    from app.pipelines import runtime

    conn = duckdb.connect()
    monkeypatch.setattr(runtime, "_has_any_file", lambda *a, **k: True)
    cte, calls = _vanishing_once(lambda *a, **k: "WITH live AS (SELECT 1 AS id, 7 AS pop)")
    monkeypatch.setattr(runtime, "_dedup_cte", cte)
    runtime._materialize_reader(
        conn, view_name="v", base_uri="s3://b", tenant_id="t", collection_id="c", table_info=_INFO
    )
    assert conn.execute("SELECT id, pop FROM v").fetchall() == [(1, 7)]
    assert len(calls) == 2
