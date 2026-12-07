# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle des buckets temporels (hour…year) dans un fuseau IANA.

Référence indépendante : `zoneinfo` + troncature Python (semaine ISO = lundi,
trimestre = mois 1/4/7/10). Les instants sont écrits avec des décalages UTC
arbitraires (comme le CDC), le fuseau demandé est tiré parmi des fuseaux à
demi-heure, quart d'heure et changement d'heure."""

import tempfile
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import geopandas as gpd
import pandas as pd
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point

from app.analytics.aggregate import AggregateRequestBody, run_collection_aggregate
from app.collections.introspection import ColumnInfo, TableInfo

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
)

TABLE_INFO = TableInfo(
    table_name="evts",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="t", type="string", required=False)],
)

ZONES = [
    "UTC",
    "Europe/Paris",
    "America/New_York",
    "Asia/Kolkata",
    "Pacific/Chatham",
    "Australia/Lord_Howe",
]
BUCKETS = ["hour", "day", "week", "month", "quarter", "year"]

_INSTANT = st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2030, 12, 31)).map(
    lambda d: d.replace(microsecond=0, tzinfo=UTC)
)
_OFFSET_MIN = st.integers(-12 * 4, 14 * 4).map(lambda q: q * 15)


def _truncate(local: datetime, bucket: str) -> datetime:
    local = local.replace(tzinfo=None, microsecond=0)
    if bucket == "hour":
        return local.replace(minute=0, second=0)
    day = local.replace(hour=0, minute=0, second=0)
    if bucket == "day":
        return day
    if bucket == "week":
        return day - timedelta(days=day.weekday())
    if bucket == "month":
        return day.replace(day=1)
    if bucket == "quarter":
        return day.replace(day=1, month=3 * ((day.month - 1) // 3) + 1)
    return day.replace(day=1, month=1)


def _oracle(instants: list[datetime], bucket: str, zone: str) -> Counter:
    tz = ZoneInfo(zone)
    return Counter(f"{_truncate(i.astimezone(tz), bucket):%Y-%m-%d %H:%M:%S}" for i in instants)


@given(
    st.lists(st.tuples(_INSTANT, _OFFSET_MIN), min_size=1, max_size=30),
    st.sampled_from(BUCKETS),
    st.sampled_from(ZONES),
)
def test_buckets_match_zoneinfo(stamped, bucket, zone):
    rows = [
        {
            "id": i + 1,
            "t": inst.astimezone(timezone(timedelta(minutes=off))).isoformat(sep=" "),
            "_op": "insert",
            "_lsn": i + 1,
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(0, 0),
        }
        for i, (inst, off) in enumerate(stamped)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        part = Path(tmp) / "tenant_id=t1" / "collection_id=evts" / "dt=2026-12-06"
        part.mkdir(parents=True)
        gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs="EPSG:4326").to_parquet(
            part / "p.parquet"
        )
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, out = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="evts",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(
                    groupBy="t", bucket=bucket, agg="count", timeZone=zone
                ),
            )
        finally:
            conn.close()
    got = Counter({r["t"]: int(r["value"]) for r in out})
    assert got == _oracle([inst for inst, _ in stamped], bucket, zone)
