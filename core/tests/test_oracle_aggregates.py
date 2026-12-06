# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle de justesse des agrégats du lac (DuckDB).

Chaque cas généré est recalculé en Python pur — état courant = dernière version
par clé (`_lsn`, puis `_seq`), tombstones exclues — puis comparé à
`run_collection_aggregate`. Propriété métamorphique : répartir les mêmes
changements sur 1 ou 3 fichiers Parquet ne change rien au résultat."""

import math
import tempfile
from collections import defaultdict
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point

from app.analytics.aggregate import (
    AggregateMeasure,
    AggregateRequestBody,
    run_collection_aggregate,
)
from app.collections.introspection import ColumnInfo, TableInfo

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
)

TABLE_INFO = TableInfo(
    table_name="mesures",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="cat", type="string", required=False),
        ColumnInfo(name="v", type="integer", required=False),
    ],
)

_CHANGE = st.fixed_dictionaries(
    {
        "id": st.integers(1, 15),
        "cat": st.sampled_from(["a", "b", "c", None]),
        "lsn": st.integers(1, 6),  # petite plage : ex-aequo de _lsn fréquents, départagés par _seq
        "v": st.one_of(st.none(), st.integers(-10_000, 10_000)),
        "op": st.sampled_from(["insert", "insert", "update", "delete"]),
    }
)


def write_lake(base: Path, rows: list[dict], *, n_files: int, collection_id: str = "mesures"):
    part_dir = base / "tenant_id=t1" / f"collection_id={collection_id}" / "dt=2026-12-06"
    part_dir.mkdir(parents=True)
    for k in range(n_files):
        chunk = rows[k::n_files]
        if not chunk:
            continue
        frame = pd.DataFrame(chunk)
        frame["v"] = frame["v"].astype("Int64")  # colonne toute NULL : type stable entre fichiers
        frame["cat"] = frame["cat"].astype("string")
        gdf = gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:4326")
        gdf.to_parquet(part_dir / f"part-{k}.parquet")


def _lake_rows(changes: list[dict]) -> list[dict]:
    return [
        {
            "id": c["id"],
            "cat": c["cat"],
            "v": c["v"],
            "_op": c["op"],
            "_lsn": c["lsn"],
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(0, 0),
        }
        for i, c in enumerate(changes)
    ]


def _python_oracle(changes: list[dict]) -> dict[str | None, dict]:
    current: dict[int, dict] = {}
    # la version gagnante par clé est le max de (_lsn, _seq), _seq = index d'ajout
    for _, c in sorted(enumerate(changes), key=lambda ic: (ic[1]["lsn"], ic[0])):
        current[c["id"]] = c
    groups: dict[str | None, list] = defaultdict(list)
    for c in current.values():
        if c["op"] != "delete":
            groups[c["cat"]].append(c["v"])
    out = {}
    for cat, values in groups.items():
        nn = [v for v in values if v is not None]
        out[cat] = {
            "n": len(values),
            "s": sum(nn) if nn else None,
            "lo": min(nn) if nn else None,
            "hi": max(nn) if nn else None,
            "avg": (sum(nn) / len(nn)) if nn else None,
        }
    return out


_MEASURES = [
    AggregateMeasure(agg="count", label="n"),
    AggregateMeasure(field="v", agg="sum", label="s"),
    AggregateMeasure(field="v", agg="min", label="lo"),
    AggregateMeasure(field="v", agg="max", label="hi"),
    AggregateMeasure(field="v", agg="avg", label="avg"),
]


def _run(changes: list[dict], n_files: int) -> dict[str | None, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        write_lake(Path(tmp), _lake_rows(changes), n_files=n_files)
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, rows = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="mesures",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(groupBy="cat", measures=_MEASURES),
            )
        finally:
            conn.close()
    return {r["cat"]: {k: r[k] for k in ("n", "s", "lo", "hi", "avg")} for r in rows}


def _same(actual: dict[str | None, dict], expected: dict[str | None, dict]) -> None:
    assert set(actual) == set(expected)
    for cat, exp in expected.items():
        got = actual[cat]
        assert int(got["n"]) == exp["n"], cat
        for key in ("s", "lo", "hi"):
            assert (None if got[key] is None else int(got[key])) == exp[key], (cat, key)
        if exp["avg"] is None:
            assert got["avg"] is None
        else:
            assert math.isclose(float(got["avg"]), exp["avg"], rel_tol=1e-12, abs_tol=1e-9)


@given(st.lists(_CHANGE, min_size=1, max_size=40))
def test_grouped_measures_match_the_python_oracle(changes):
    _same(_run(changes, n_files=1), _python_oracle(changes))


@given(st.lists(_CHANGE, min_size=1, max_size=40))
def test_splitting_the_lake_into_files_changes_nothing(changes):
    split = _run(changes, n_files=3)
    assert split == _run(changes, n_files=1)
    _same(split, _python_oracle(changes))
