# SPDX-License-Identifier: Apache-2.0
"""Mesure rejouable (REV-368, DATA-04) du débit réel de stream_changes().

Trois modes :
- `individual` : N INSERT, un commit chacun (N écritures OGC API Features séparées) ;
- `bulk`       : N INSERT dans UNE transaction (import, writer.collection, sync) ;
- `e2e`        : N lignes ponctuelles en une transaction, consommées par le VRAI chemin du
  worker (CdcBufferManager + `_write_and_upload` : GeoParquet puis envoi S3), puis le lac
  est relu pour prouver zéro perte / zéro doublon (REV-368). Exige S3_ENDPOINT_URL,
  S3_ACCESS_KEY, S3_SECRET_KEY (un MinIO jetable, jamais celui de production).

Utilise un slot DÉDIÉ (`--slot`, défaut `geostudio_cdc_measure_slot`) : ne touche jamais
au slot de production. Exige `wal_level=logical` et wal2json sur la base visée.

Usage :
    cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data \\
        uv run python scripts/measure_cdc_consumer_throughput.py 2000 --mode bulk
"""

import argparse
import os
import sys
import tempfile
import time
import uuid

import psycopg2
import psycopg2.extras
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cdc.consumer import (  # noqa: E402
    OUTPUT_PLUGIN,
    decode_wal2json_message,
    stream_changes,
)

TABLE = "t_cdc_throughput_measure"
PUB = "throughput_measure_pub"
E2E_TABLE = "t_cdc_e2e_measure"
E2E_PUB = "e2e_measure_pub"


def _raw_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def _slot(raw_dsn: str, name: str, *, create: bool) -> None:
    conn = psycopg2.connect(
        raw_dsn, connection_factory=psycopg2.extras.LogicalReplicationConnection
    )
    cur = conn.cursor()
    try:
        try:
            cur.drop_replication_slot(name)
        except psycopg2.Error:
            pass
        if create:
            cur.create_replication_slot(name, output_plugin=OUTPUT_PLUGIN)
    finally:
        cur.close()
        conn.close()


def run_e2e(raw_dsn: str, *, n: int, slot: str, s3_client, bucket: str) -> dict:
    """Arriéré de `n` lignes (une transaction) vidangé par le chemin réel du worker."""
    import pyarrow.parquet as pq

    from app.cdc.buffer import CdcBufferManager
    from app.cdc.main import _write_and_upload, build_s3_key

    engine = create_engine(raw_dsn.replace("postgresql://", "postgresql+psycopg://"))
    with engine.begin() as conn:
        conn.execute(text(f"DROP PUBLICATION IF EXISTS {E2E_PUB}"))
        conn.execute(text(f"DROP TABLE IF EXISTS {E2E_TABLE}"))
        conn.execute(
            text(
                f"CREATE TABLE {E2E_TABLE} (id integer PRIMARY KEY, v text, "
                "geom geometry(Point, 4326))"
            )
        )
        conn.execute(text(f"CREATE PUBLICATION {E2E_PUB} FOR TABLE {E2E_TABLE}"))
    _slot(raw_dsn, slot, create=True)
    buffer = CdcBufferManager()
    keys: list[str] = []
    stats = {"received": 0, "flush_s": 0.0, "last_lsn": 0}

    def flush_table(table_name: str) -> None:
        t = time.monotonic()
        rows = buffer.drain(table_name, flush_ts=time.time())
        key = build_s3_key(tenant_id="measure", collection_id=table_name, dt="measure")
        _write_and_upload(
            rows,
            srid=4326,
            local_path=os.path.join(tempfile.gettempdir(), f"cdc-{uuid.uuid4().hex}.parquet"),
            s3_client=s3_client,
            bucket=bucket,
            key=key,
        )
        keys.append(key)
        stats["flush_s"] += time.monotonic() - t

    def do_flush():
        for table_name in buffer.tables_due_for_flush():
            flush_table(table_name)
        return buffer.safe_ack_lsn(last_seen_lsn=stats["last_lsn"])

    def on_message(payload, lsn):
        stats["last_lsn"] = lsn
        for d in decode_wal2json_message(
            payload, lsn=lsn, collection_meta={E2E_TABLE: ("id", "geom")}
        ):
            buffer.add(d.table_name, d.row)
            stats["received"] += 1

    try:
        t0 = time.monotonic()
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"INSERT INTO {E2E_TABLE} (id, v, geom) SELECT g, 'row-' || g, "
                    "ST_SetSRID(ST_MakePoint(g % 360 - 180, g % 170 - 85), 4326) "
                    "FROM generate_series(1, :n) g"
                ),
                {"n": n},
            )
        write_s = time.monotonic() - t0
        t1 = time.monotonic()
        stream_changes(
            raw_dsn,
            on_message=on_message,
            is_flush_due=lambda: bool(buffer.tables_due_for_flush()),
            do_flush=do_flush,
            should_stop=lambda: stats["received"] >= n or time.monotonic() - t1 > 1800,
            poll_timeout_s=0.2,
            slot_name=slot,
            has_pending=buffer.has_pending,
        )
        if buffer.has_pending():  # même flush final que app.cdc.main.run()
            flush_table(E2E_TABLE)
        consume_s = time.monotonic() - t1
    finally:
        _slot(raw_dsn, slot, create=False)
        with engine.begin() as conn:
            conn.execute(text(f"DROP PUBLICATION IF EXISTS {E2E_PUB}"))
            conn.execute(text(f"DROP TABLE IF EXISTS {E2E_TABLE}"))
        engine.dispose()

    pks: list = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, key in enumerate(keys):
            local = os.path.join(tmp, f"{i}.parquet")
            s3_client.download_file(bucket, key, local)
            pks.extend(pq.read_table(local, columns=["id"]).column("id").to_pylist())
    return {
        "n": n,
        "write_s": write_s,
        "consume_s": consume_s,
        "flush_s": stats["flush_s"],
        "files": len(keys),
        "rows_in_lake": len(pks),
        "distinct_pk_in_lake": len(set(pks)),
    }


def _main_e2e(n: int, slot: str) -> None:
    from app.cdc import storage

    raw_dsn = _raw_dsn(os.environ["CORE_TEST_DATABASE_URL"])
    s3 = storage.make_s3_client(
        endpoint_url=os.environ["S3_ENDPOINT_URL"],
        access_key=os.environ["S3_ACCESS_KEY"],
        secret_key=os.environ["S3_SECRET_KEY"],
    )
    bucket = f"cdc-measure-{uuid.uuid4().hex[:8]}"
    storage.ensure_cdc_bucket(s3, bucket)
    try:
        r = run_e2e(raw_dsn, n=n, slot=slot, s3_client=s3, bucket=bucket)
    finally:
        for obj in storage.list_objects(s3, bucket=bucket, prefix=""):
            s3.delete_object(Bucket=bucket, Key=obj["key"])
        s3.delete_bucket(Bucket=bucket)
    assert r["rows_in_lake"] == n == r["distinct_pk_in_lake"], f"perte/doublon : {r}"
    print("=== REPORT ===")
    print("mode                : e2e (GeoParquet + S3)")
    print(f"N messages          : {n}")
    print(f"Temps écriture      : {r['write_s']:.3f}s")
    print(f"Temps consommation  : {r['consume_s']:.3f}s (dont flush {r['flush_s']:.3f}s)")
    print(f"Fichiers Parquet    : {r['files']}")
    print(f"Débit bout en bout  : {n / r['consume_s']:.1f} lignes/s")
    print("Lac relu : aucune perte, aucun doublon : OK")


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=2000)
    ap.add_argument("--mode", choices=["individual", "bulk", "e2e"], default="bulk")
    ap.add_argument("--slot", default="geostudio_cdc_measure_slot")
    args = ap.parse_args(argv)
    if args.slot == "geostudio_cdc_slot":
        sys.exit("refus : le slot de production ne sert jamais à une mesure")
    if args.mode == "e2e":
        _main_e2e(args.n, args.slot)
        return
    url = os.environ["CORE_TEST_DATABASE_URL"]
    raw_dsn = _raw_dsn(url)
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(f"DROP PUBLICATION IF EXISTS {PUB}"))
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
        conn.execute(text(f"CREATE TABLE {TABLE} (id serial PRIMARY KEY, v text)"))
        conn.execute(text(f"CREATE PUBLICATION {PUB} FOR TABLE {TABLE}"))
    _slot(raw_dsn, args.slot, create=True)
    try:
        t0 = time.monotonic()
        with engine.connect() as conn:
            if args.mode == "bulk":
                with conn.begin():
                    for i in range(args.n):
                        conn.execute(
                            text(f"INSERT INTO {TABLE} (v) VALUES (:v)"), {"v": f"row-{i}"}
                        )
            else:
                for i in range(args.n):
                    with conn.begin():
                        conn.execute(
                            text(f"INSERT INTO {TABLE} (v) VALUES (:v)"), {"v": f"row-{i}"}
                        )
        write_s = time.monotonic() - t0
        seen: set[str] = set()

        def on_message(payload, lsn):
            for d in decode_wal2json_message(
                payload, lsn=lsn, collection_meta={TABLE: ("id", None)}
            ):
                seen.add(d.row.columns.get("v"))

        t1 = time.monotonic()
        stream_changes(
            raw_dsn,
            on_message=on_message,
            is_flush_due=lambda: False,
            do_flush=lambda: None,
            should_stop=lambda: len(seen) >= args.n or time.monotonic() - t1 > 600,
            poll_timeout_s=0.2,
            slot_name=args.slot,
        )
        consume_s = time.monotonic() - t1
    finally:
        _slot(raw_dsn, args.slot, create=False)
        with engine.begin() as conn:
            conn.execute(text(f"DROP PUBLICATION IF EXISTS {PUB}"))
            conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
    assert seen == {f"row-{i}" for i in range(args.n)}, f"perte : {len(seen)}/{args.n}"
    print("=== REPORT ===")
    print(f"mode                : {args.mode}")
    print(f"N messages          : {args.n}")
    print(f"Temps écriture      : {write_s:.3f}s")
    print(f"Temps consommation  : {consume_s:.3f}s")
    print(f"Débit mesuré        : {args.n / consume_s:.1f} messages/s")
    print("Aucune perte, aucun doublon de contenu : OK")


if __name__ == "__main__":
    main(sys.argv[1:])
