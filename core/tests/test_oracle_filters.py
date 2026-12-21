# SPDX-License-Identifier: Apache-2.0
"""DATA-09/DATA-06 : un même filtre (égalité, __in, __gte, __lte, bbox) compte le même
nombre de lignes dans le lac (agrégat DuckDB), dans PostGIS (numberMatched de /items)
et dans l'oracle Python. C'est la garantie dont dépend le cross-filter."""

import random
import tempfile
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import Point
from sqlalchemy import text

from app.analytics.aggregate import AggregateRequestBody, run_collection_aggregate
from app.collections.introspection import ColumnInfo, TableInfo
from tests.test_features_tiles_postgis import pg_app  # noqa: F401

ORACLE_FEATURES = (
    "analytique-agregation-de-donnees-d-une-collection-groupby-multi-champs-mesures-c",
    "features-ogc-api-lister-lire-les-entites-d-une-collection-bbox-filtres-d-attribu",
    "builder-analytique-globale-contexte-analytique-global-periode-x-emprise-x-cross-",
)

TABLE_INFO = TableInfo(
    table_name="pts",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="cat", type="string", required=False),
        ColumnInfo(name="v", type="integer", required=False),
    ],
)
CATS = ["a", "b", "c", "d"]


def _match(row: dict, filters: dict[str, str], bbox) -> bool:
    for key, raw in filters.items():
        if key == "cat":
            ok = row["cat"] == raw
        elif key == "cat__in":
            ok = row["cat"] in raw.split(",")
        elif key == "v__gte":
            ok = row["v"] is not None and row["v"] >= int(raw)
        elif key == "v__lte":
            ok = row["v"] is not None and row["v"] <= int(raw)
        else:  # pragma: no cover
            raise AssertionError(key)
        if not ok:
            return False
    if bbox:
        w, s, e, n = bbox
        return w <= row["x"] <= e and s <= row["y"] <= n
    return True


_ROW = st.fixed_dictionaries(
    {
        "cat": st.sampled_from(CATS),
        "v": st.one_of(st.none(), st.integers(-50, 50)),
        "x": st.floats(-10, 10),
        "y": st.floats(-10, 10),
    }
)


@st.composite
def filter_set(draw):
    f: dict[str, str] = {}
    if draw(st.booleans()):
        f["cat"] = draw(st.sampled_from(CATS))
    elif draw(st.booleans()):
        f["cat__in"] = ",".join(draw(st.lists(st.sampled_from(CATS), min_size=1, unique=True)))
    if draw(st.booleans()):
        f["v__gte"] = str(draw(st.integers(-60, 60)))
    if draw(st.booleans()):
        f["v__lte"] = str(draw(st.integers(-60, 60)))
    bbox = None
    if draw(st.booleans()):
        w, s = draw(st.floats(-10, 5)), draw(st.floats(-10, 5))
        bbox = (w, s, w + draw(st.floats(0.5, 10)), s + draw(st.floats(0.5, 10)))
    return f, bbox


@given(st.lists(_ROW, min_size=1, max_size=60), filter_set())
def test_lake_aggregate_count_matches_the_oracle(rows, fb):
    filters, bbox = fb
    lake = [
        {
            "id": i + 1,
            "cat": r["cat"],
            "v": r["v"],
            "_op": "insert",
            "_lsn": 1,
            "_seq": i,
            "_ts": 1.0,
            "geometry": Point(r["x"], r["y"]),
        }
        for i, r in enumerate(rows)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        part = Path(tmp) / "tenant_id=t1" / "collection_id=pts" / "dt=2026-12-06"
        part.mkdir(parents=True)
        frame = pd.DataFrame(lake)
        frame["v"] = frame["v"].astype("Int64")
        gpd.GeoDataFrame(frame, geometry="geometry", crs="EPSG:4326").to_parquet(part / "p.parquet")
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        try:
            _, out = run_collection_aggregate(
                conn,
                base_uri=tmp,
                tenant_id="t1",
                collection_id="pts",
                table_info=TABLE_INFO,
                request=AggregateRequestBody(agg="count", filters=filters, bbox=bbox),
            )
        finally:
            conn.close()
    assert int(out[0]["value"]) == sum(_match(r, filters, bbox) for r in rows)


@pytest.mark.postgis
def test_items_number_matched_matches_the_oracle(pg_app):  # noqa: F811
    client, _, Session = pg_app
    with Session() as s:
        s.execute(text("ALTER TABLE demo_incidents ADD COLUMN IF NOT EXISTS cat text"))
        s.execute(text("ALTER TABLE demo_incidents ADD COLUMN IF NOT EXISTS v integer"))
        s.commit()
    # Introspection à empreinte (introspection_pg._FINGERPRINT_SQL) : ALTER visible sans
    # rafraîchissement ; droits par colonne du rôle RLS : cf. H6 des Écarts.
    rng = random.Random(42)
    rows = [
        {
            "cat": rng.choice(CATS),
            "v": rng.choice([None, *range(-50, 51)]),
            "x": rng.uniform(-10, 10),
            "y": rng.uniform(-10, 10),
        }
        for _ in range(200)
    ]
    with Session() as s:
        tenant = s.execute(text("SELECT id FROM tenants LIMIT 1")).scalar_one()
        for r in rows:
            s.execute(
                text(
                    "INSERT INTO demo_incidents (titre, cat, v, geom, tenant_id) VALUES "
                    "('p', :c, :v, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :t)"
                ),
                {"c": r["cat"], "v": r["v"], "x": r["x"], "y": r["y"], "t": tenant},
            )
        s.commit()
    for _ in range(30):
        filters: dict[str, str] = {}
        if rng.random() < 0.5:
            filters["cat__in"] = ",".join(rng.sample(CATS, rng.randint(1, 3)))
        if rng.random() < 0.5:
            filters["v__gte"] = str(rng.randint(-60, 60))
        if rng.random() < 0.5:
            filters["v__lte"] = str(rng.randint(-60, 60))
        bbox = None
        if rng.random() < 0.5:
            w, s_ = rng.uniform(-10, 5), rng.uniform(-10, 5)
            bbox = (w, s_, w + rng.uniform(0.5, 10), s_ + rng.uniform(0.5, 10))
        params = {"limit": "1", **filters}
        if bbox:
            params["bbox"] = ",".join(f"{c:.6f}" for c in bbox)
            bbox = tuple(float(f"{c:.6f}") for c in bbox)
        r = client.get("/v1/collections/demo_incidents/items", params=params)
        assert r.status_code == 200, r.text
        assert r.json()["numberMatched"] == sum(_match(x, filters, bbox) for x in rows), params
