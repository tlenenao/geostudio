# SPDX-License-Identifier: Apache-2.0
"""Mesure rejouable (REV-368, DATA-04) du débit réel de stream_changes().

Deux modes :
- `individual` : N INSERT, un commit chacun (N écritures OGC API Features séparées) ;
- `bulk`       : N INSERT dans UNE transaction (import, writer.collection, sync).

Utilise un slot DÉDIÉ (`--slot`, défaut `geostudio_cdc_measure_slot`) : ne touche jamais
au slot de production. Exige `wal_level=logical` et wal2json sur la base visée.

Usage :
    cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_data \\
        uv run python scripts/measure_cdc_consumer_throughput.py 2000 --mode bulk
"""

import argparse
import os
import sys
import time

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


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=2000)
    ap.add_argument("--mode", choices=["individual", "bulk"], default="bulk")
    ap.add_argument("--slot", default="geostudio_cdc_measure_slot")
    args = ap.parse_args(argv)
    if args.slot == "geostudio_cdc_slot":
        sys.exit("refus : le slot de production ne sert jamais à une mesure")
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
