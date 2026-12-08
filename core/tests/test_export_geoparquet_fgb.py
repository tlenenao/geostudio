# SPDX-License-Identifier: Apache-2.0
"""GEO-09 : export GeoParquet et FlatGeobuf (relus par pyarrow et pyogrio)."""

import io
import json

import geopandas as gpd
import pyarrow.parquet as pq
import pytest

from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    export_job_max,
    features_to_flatgeobuf,
    features_to_format,
    features_to_geoparquet,
)
from app.features.routes import EXPORT_FORMATS_ITEMS
from app.harvest.routes import _EXPORT_FORMATS_ITEMS

FEATURES = [
    {
        "type": "Feature",
        "properties": {"nom": "A", "n": 1},
        "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
    },
    {
        "type": "Feature",
        "properties": {"nom": "B", "n": 2},
        "geometry": {"type": "Point", "coordinates": [4.83, 45.76]},
    },
]


def test_geoparquet_carries_geo_metadata_and_rows():
    data = features_to_geoparquet(FEATURES)
    table = pq.read_table(io.BytesIO(data))
    geo = json.loads(table.schema.metadata[b"geo"])
    assert geo["primary_column"] in table.column_names
    assert table.num_rows == 2
    assert sorted(table.column("nom").to_pylist()) == ["A", "B"]


def test_flatgeobuf_reads_back(tmp_path):
    path = tmp_path / "out.fgb"
    path.write_bytes(features_to_flatgeobuf(FEATURES))
    frame = gpd.read_file(path, engine="pyogrio")
    assert len(frame) == 2 and frame.crs.to_epsg() == 4326


@pytest.mark.parametrize("fmt", ["parquet", "fgb"])
def test_formats_are_routed_and_bounded(fmt):
    assert fmt in EXPORT_FORMATS_ITEMS and fmt in _EXPORT_FORMATS_ITEMS
    assert fmt in EXPORT_MEDIA_TYPES
    assert features_to_format(FEATURES, format=fmt)
    assert export_job_max(fmt) == 200_000  # en mémoire, comme gpkg/xlsx


NULL_GEOM = [
    FEATURES[0],
    {"type": "Feature", "properties": {"nom": "C", "n": 3}, "geometry": None},
]


def test_empty_export_is_a_valid_file(tmp_path):
    """Suivi revue t6 : zéro entité -> fichier valide vide, pas de 500 (comme gpkg)."""
    assert pq.read_table(io.BytesIO(features_to_geoparquet([]))).num_rows == 0
    path = tmp_path / "e.fgb"
    path.write_bytes(features_to_flatgeobuf([]))
    assert len(gpd.read_file(path, engine="pyogrio")) == 0


def test_null_geometry_is_accepted_by_both_formats(tmp_path):
    """Suivi revue t6 : une entité sans géométrie n'invalide pas l'export."""
    table = pq.read_table(io.BytesIO(features_to_geoparquet(NULL_GEOM)))
    assert sorted(table.column("nom").to_pylist()) == ["A", "C"]
    path = tmp_path / "n.fgb"
    path.write_bytes(features_to_flatgeobuf(NULL_GEOM))
    frame = gpd.read_file(path, engine="pyogrio")
    assert sorted(frame["nom"]) == ["A", "C"]


def test_empty_geometry_collection_is_accepted_by_flatgeobuf(tmp_path):
    """Suivi revue t7 : une géométrie vide (pas nulle) coupe aussi l'index spatial."""
    empty = {"type": "GeometryCollection", "geometries": []}
    path = tmp_path / "g.fgb"
    path.write_bytes(
        features_to_flatgeobuf(
            [
                FEATURES[0],
                {"type": "Feature", "properties": {"nom": "D", "n": 4}, "geometry": empty},
            ]
        )
    )
    assert sorted(gpd.read_file(path, engine="pyogrio")["nom"]) == ["A", "D"]
