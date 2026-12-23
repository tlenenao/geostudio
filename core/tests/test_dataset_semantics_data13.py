# SPDX-License-Identifier: Apache-2.0
"""DATA-13 (REV-547) : métriques dérivées (ratio), dimensions nommées, export."""

import duckdb
import geopandas as gpd
import pytest
from pydantic import ValidationError
from shapely.geometry import Point

from app.analytics.aggregate import (
    AggregateMeasure,
    AggregateRequestBody,
    UnknownAggregateField,
    apply_dataset,
    run_collection_aggregate,
)
from app.collections.introspection import ColumnInfo, TableInfo
from app.configs.schemas import BuilderConfig, DatasetPayload

INFO = TableInfo(
    table_name="villes",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="region", type="string", required=True),
        ColumnInfo(name="jour", type="string", required=True),
        ColumnInfo(name="pop", type="integer", required=True),
        ColumnInfo(name="surface", type="integer", required=True),
    ],
)

METRICS = {
    "pop": {"field": "pop", "agg": "sum"},
    "surf": {"field": "surface", "agg": "sum"},
    "densite": {"agg": "ratio", "numerator": "pop", "denominator": "surf"},
}
DIMS = {"zone": {"field": "region", "label": "Zone"}, "mois": {"field": "jour", "bucket": "month"}}


def _ds(**extra) -> DatasetPayload:
    return DatasetPayload(source="collection", collectionId="c", metrics=METRICS, **extra)


def _run(tmp_path, request, rows, masked=frozenset()):
    d = tmp_path / "tenant_id=t1" / "collection_id=villes" / "dt=2026-07-18"
    d.mkdir(parents=True)
    recs = [
        {"id": i, "region": r, "jour": j, "pop": p, "surface": s, "_op": "insert", "_lsn": 1,
         "_seq": 0, "_ts": 1.0, "geometry": Point(0, 0)}
        for i, (r, j, p, s) in enumerate(rows)
    ]  # fmt: skip
    gpd.GeoDataFrame(recs, geometry="geometry", crs="EPSG:4326").to_parquet(d / "p.parquet")
    conn = duckdb.connect(":memory:")
    conn.execute("INSTALL spatial; LOAD spatial;")
    return run_collection_aggregate(
        conn, base_uri=str(tmp_path), tenant_id="t1", collection_id="villes",
        table_info=INFO, request=request, masked_fields=masked,
    )  # fmt: skip


def test_ratio_metric_schema_roundtrip():
    cfg = BuilderConfig.model_validate({"kind": "dataset", "dataset": _ds().model_dump()})
    assert cfg.dataset.metrics["densite"].numerator == "pop"


@pytest.mark.parametrize(
    "metrics",
    [
        {"r": {"agg": "ratio", "numerator": "x", "denominator": "x"}},  # référence absente
        {**METRICS, "r2": {"agg": "ratio", "numerator": "densite", "denominator": "pop"}},
        {"a": {"agg": "count"}, "r": {"agg": "ratio", "numerator": "a"}},  # dénominateur
        {
            "a": {"agg": "count"},
            "r": {"agg": "ratio", "field": "x", "numerator": "a", "denominator": "a"},
        },  # fmt: skip
        {"a": {"agg": "count", "numerator": "a"}},  # numerator hors ratio
    ],
)
def test_invalid_ratio_metrics_rejected(metrics):
    with pytest.raises(ValidationError):
        DatasetPayload(source="collection", collectionId="c", metrics=metrics)


def test_invalid_dimension_rejected():
    with pytest.raises(ValidationError):
        _ds(dimensions={"Bad-Key": {"field": "region"}})
    with pytest.raises(ValidationError):
        _ds(dimensions={"z": {"field": "a b"}})


def test_ratio_measure_requires_valid_terms():
    with pytest.raises(ValidationError):
        AggregateMeasure(agg="ratio", numerator={"agg": "sum", "field": "pop"})
    with pytest.raises(ValidationError):
        AggregateMeasure(agg="sum", field="pop", numerator={"agg": "count"})
    with pytest.raises(ValidationError):
        AggregateMeasure(agg="ratio", numerator={"agg": "ratio"}, denominator={"agg": "count"})


def test_ratio_metric_and_dimension_execute(tmp_path):
    req = apply_dataset(
        AggregateRequestBody(dimensions=["zone"], measures=[AggregateMeasure(metric="densite")]),
        _ds(dimensions=DIMS),
    )
    assert req.groupBy == "region" and req.dimensions is None
    _, rows = _run(
        tmp_path,
        req,
        [("N", "2026-01-02", 10, 4), ("N", "2026-01-03", 20, 6), ("S", "2026-02-01", 5, 0)],
    )
    by = {r["region"]: r["densite"] for r in rows}
    assert by == {"N": 3.0, "S": None}  # 30/10 ; dénominateur nul -> null, jamais une erreur


def test_dimension_bucket_is_applied(tmp_path):
    req = apply_dataset(
        AggregateRequestBody(dimensions=["mois"], measures=[AggregateMeasure(metric="pop")]),
        _ds(dimensions=DIMS),
    )
    assert (req.groupBy, req.bucket) == ("jour", "month")
    _, rows = _run(tmp_path, req, [("N", "2026-01-02", 1, 1), ("N", "2026-01-20", 2, 1)])
    assert [r["pop"] for r in rows] == [3]


def test_unknown_dimension_and_groupby_conflict_refused():
    with pytest.raises(UnknownAggregateField):
        apply_dataset(AggregateRequestBody(dimensions=["nope"]), _ds(dimensions=DIMS))
    with pytest.raises(UnknownAggregateField):
        apply_dataset(
            AggregateRequestBody(dimensions=["zone"], groupBy="jour"), _ds(dimensions=DIMS)
        )


def test_unresolved_dimensions_refused_at_execution(tmp_path):
    with pytest.raises(UnknownAggregateField):
        _run(tmp_path, AggregateRequestBody(dimensions=["zone"]), [("N", "x", 1, 1)])


def test_ratio_term_field_is_checked_against_masked_fields(tmp_path):
    req = AggregateRequestBody(
        measures=[
            AggregateMeasure(
                agg="ratio",
                numerator={"agg": "count"},
                denominator={"agg": "sum", "field": "pop"},
            )
        ]
    )
    with pytest.raises(UnknownAggregateField, match="pop"):
        _run(tmp_path, req, [("N", "x", 1, 1)], masked=frozenset({"pop"}))
