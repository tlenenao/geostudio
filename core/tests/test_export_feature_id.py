# SPDX-License-Identifier: Apache-2.0
"""#334 : la clé primaire (`id` top-level de la feature) survit à l'export dans chaque
format — aller-retour : on exporte, on RELIT le fichier, on retrouve les identifiants."""

import csv
import io
import json
from pathlib import Path

import geopandas as gpd
import pyogrio
import pytest
from openpyxl import load_workbook

from app.analytics.duckdb_conn import open_spatial_connection
from app.analytics.export import StreamingFeatureWriter, features_to_format


def _features(extra_props=None, ids=(7, 9)):
    return [
        {
            "type": "Feature",
            "id": pk,
            "geometry": {"type": "Point", "coordinates": [i + 1, i + 2]},
            "properties": {"name": f"n{pk}", **(extra_props or {})},
        }
        for i, pk in enumerate(ids)
    ]


def _reread(fmt: str, content: bytes, tmp_path: Path) -> list[dict]:
    """Relit le fichier exporté en liste de dicts (colonnes -> valeurs)."""
    if fmt == "csv":
        return list(csv.DictReader(io.StringIO(content.decode("utf-8"))))
    if fmt == "xlsx":
        rows = list(load_workbook(io.BytesIO(content)).active.iter_rows(values_only=True))
        return [dict(zip(rows[0], r, strict=True)) for r in rows[1:]]
    path = tmp_path / f"out.{fmt}"
    path.write_bytes(content)
    if fmt == "parquet":
        return gpd.read_parquet(path).to_dict("records")
    return pyogrio.read_dataframe(path).to_dict("records")


def _export(fmt, features):
    if fmt != "gpkg":
        return features_to_format(features, format=fmt)
    conn = open_spatial_connection()
    try:
        return features_to_format(features, format=fmt, conn=conn)
    finally:
        conn.close()


FILE_FORMATS = ["csv", "xlsx", "gpkg", "parquet", "fgb", "pmtiles"]


@pytest.mark.parametrize("fmt", FILE_FORMATS)
def test_primary_key_round_trips_as_id_column(fmt, tmp_path):
    rows = _reread(fmt, _export(fmt, _features()), tmp_path)
    assert {str(r["id"]): r["name"] for r in rows} == {"7": "n7", "9": "n9"}


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_id_is_the_first_column(fmt, tmp_path):
    rows = _reread(fmt, _export(fmt, _features()), tmp_path)
    assert list(rows[0])[:2] == ["id", "name"] and list(rows[0])[-1] == "geometry"


@pytest.mark.parametrize("fmt", FILE_FORMATS)
def test_non_key_id_property_coexists_with_feature_id(fmt, tmp_path):
    """Une propriété `id` (table externe dont la clé est ailleurs) n'est jamais la clé :
    elle garde son nom, la clé part en `feature_id` — deux colonnes non trompeuses."""
    rows = _reread(fmt, _export(fmt, _features({"id": "pas-la-cle"})), tmp_path)
    assert {str(r["feature_id"]) for r in rows} == {"7", "9"}
    assert {r["id"] for r in rows} == {"pas-la-cle"}


def test_feature_id_also_taken_falls_back_to_a_suffix(tmp_path):
    rows = _reread("csv", _export("csv", _features({"id": "a", "feature_id": "b"})), tmp_path)
    assert list(rows[0])[:3] == ["feature_id_2", "name", "id"]
    assert {r["feature_id_2"] for r in rows} == {"7", "9"}


@pytest.mark.parametrize("fmt", ["csv", "gpkg", "parquet", "fgb"])
def test_text_primary_key_round_trips(fmt, tmp_path):
    rows = _reread(fmt, _export(fmt, _features(ids=("a-1", "b-2"))), tmp_path)
    assert {r["id"] for r in rows} == {"a-1", "b-2"}


def test_geojson_keeps_the_top_level_id_verbatim():
    body = json.loads(features_to_format(_features(), format="geojson"))
    assert [f["id"] for f in body["features"]] == [7, 9]
    assert all("id" not in f["properties"] for f in body["features"])  # contrat inchangé


def test_streamed_csv_carries_the_id_column_on_every_page(tmp_path):
    out = tmp_path / "o.csv"
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = StreamingFeatureWriter(fh, format="csv", with_geometry=True)
        w.write(_features(ids=(1, 2)))
        w.write(_features(ids=(3,)))
        w.close()
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert [r["id"] for r in rows] == ["1", "2", "3"]


def test_features_without_id_add_no_column():
    feats = [{"type": "Feature", "geometry": None, "properties": {"name": "x"}}]
    assert features_to_format(feats, format="csv").decode().splitlines()[0] == "name"
