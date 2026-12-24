# SPDX-License-Identifier: Apache-2.0
import io
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

import openpyxl
import pytest

from app.analytics.duckdb_conn import open_spatial_connection
from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    export_filename,
    features_to_format,
    rows_to_format,
)


def test_rows_to_format_csv_has_header_and_data_rows():
    content = rows_to_format(
        [{"region": "Nord", "pop": 10}, {"region": "Sud", "pop": 5}], format="csv"
    )
    text = content.decode("utf-8")
    assert text.splitlines()[0] == "region,pop"
    assert "Nord,10" in text


def test_rows_to_format_csv_empty_rows_is_empty_bytes():
    assert rows_to_format([], format="csv") == b""


def test_rows_to_format_xlsx_round_trips_through_openpyxl():
    content = rows_to_format([{"region": "Nord", "pop": 10}], format="xlsx")
    import io

    wb = openpyxl.load_workbook(io.BytesIO(content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows == [("region", "pop"), ("Nord", 10)]


def test_rows_to_format_rejects_geojson():
    with pytest.raises(ValueError):
        rows_to_format([{"a": 1}], format="geojson")


def test_features_to_format_geojson_wraps_a_feature_collection():
    features = [
        {
            "type": "Feature",
            "properties": {"nom": "X"},
            "geometry": {"type": "Point", "coordinates": [1, 2]},
        }
    ]
    content = features_to_format(features, format="geojson")
    body = json.loads(content)
    assert body == {"type": "FeatureCollection", "features": features}


def test_features_to_format_csv_flattens_properties_and_appends_wkt_geometry():
    features = [
        {
            "type": "Feature",
            "properties": {"nom": "X", "pop": 3},
            "geometry": {"type": "Point", "coordinates": [1, 2]},
        }
    ]
    content = features_to_format(features, format="csv")
    text = content.decode("utf-8")
    assert text.splitlines()[0] == "nom,pop,geometry"
    assert "POINT (1 2)" in text


def test_features_to_format_gpkg_requires_a_connection():
    with pytest.raises(AssertionError):
        features_to_format([{"type": "Feature", "properties": {}, "geometry": None}], format="gpkg")


def test_features_to_format_gpkg_round_trips_a_point():
    features = [
        {
            "type": "Feature",
            "properties": {"nom": "X"},
            "geometry": {"type": "Point", "coordinates": [1.0, 2.0]},
        }
    ]
    conn = open_spatial_connection()
    try:
        content = features_to_format(features, format="gpkg", conn=conn)
        assert content[:16] == b"SQLite format 3\x00"
        read_back = open_spatial_connection()
        try:
            with open("/tmp/sp16a_test.gpkg", "wb") as f:
                f.write(content)
            row = read_back.execute("SELECT nom FROM ST_Read('/tmp/sp16a_test.gpkg')").fetchone()
            assert row[0] == "X"
        finally:
            read_back.close()
    finally:
        conn.close()


def test_export_filename_slugifies_the_title_and_appends_the_format():
    name = export_filename("Bâtiments (2026)", format="csv")
    assert name.startswith("batiments-2026")
    assert name.endswith(".csv")


def test_export_filename_falls_back_to_export_for_an_empty_title():
    assert export_filename("", format="xlsx").startswith("export")


def test_export_media_types_cover_all_formats():
    assert set(EXPORT_MEDIA_TYPES) == {
        "csv",
        "xlsx",
        "geojson",
        "gpkg",
        "parquet",
        "fgb",
        "pmtiles",
    }


def test_features_to_format_geojson_encodes_datetime_decimal_and_uuid_properties():
    # Regression (SP-16a final review, Critical #2): properties from raw psycopg
    # rows carry native datetime/Decimal/UUID objects (no jsonable_encoder step,
    # unlike GET /collections/{id}/items) — bare json.dumps() used to raise
    # TypeError on any of these.
    when = datetime(2026, 3, 1, 12, 30, tzinfo=UTC)
    row_id = UUID("12345678-1234-5678-1234-567812345678")
    features = [
        {
            "type": "Feature",
            "geometry": None,
            "properties": {
                "seen_at": when,
                "amount": Decimal("12.50"),
                "row_id": row_id,
                "d": date(2026, 3, 1),
            },
        }
    ]
    content = features_to_format(features, format="geojson")
    body = json.loads(content)
    props = body["features"][0]["properties"]
    assert props["seen_at"] == when.isoformat()
    assert props["amount"] == "12.50"
    assert props["row_id"] == str(row_id)
    assert props["d"] == "2026-03-01"


def test_features_to_format_gpkg_does_not_crash_on_datetime_and_decimal_properties():
    # Same bug as above but through the GPKG path, which round-trips features
    # through an intermediate .geojson scratch file (features_to_gpkg).
    when = datetime(2026, 3, 1, 12, 30, tzinfo=UTC)
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [1.0, 2.0]},
            "properties": {"seen_at": when, "amount": Decimal("12.50")},
        }
    ]
    conn = open_spatial_connection()
    try:
        content = features_to_format(features, format="gpkg", conn=conn)
        assert content[:16] == b"SQLite format 3\x00"
    finally:
        conn.close()


def test_rows_to_xlsx_normalizes_a_tz_aware_datetime_to_utc_naive():
    # Regression (SP-16a final review, Important #3): openpyxl raises
    # "Excel does not support timezones in datetimes" on tz-aware values.
    # A non-UTC offset must be normalized to UTC before dropping tzinfo,
    # not just have tzinfo stripped in place (which would silently shift
    # the wall-clock value).
    paris_time = datetime(2026, 3, 1, 14, 30, tzinfo=ZoneInfo("Europe/Paris"))  # UTC+1
    content = rows_to_format([{"seen_at": paris_time}], format="xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][0] == datetime(2026, 3, 1, 13, 30)  # UTC-normalized, tzinfo dropped


def test_rows_to_xlsx_serializes_dict_and_list_values_as_json_strings():
    # Regression (SP-16a final review, Important #3): openpyxl raises
    # ValueError on dict/list cell values (e.g. a jsonb column).
    content = rows_to_format([{"tags": ["a", "b"], "meta": {"k": "v"}}], format="xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][0] == json.dumps(["a", "b"])
    assert rows[1][1] == json.dumps({"k": "v"})


def test_rows_to_xlsx_coerces_uuid_and_bytes_values():
    # Regression (SP-16a second fix pass, Blocking #2): a Postgres uuid/bytea
    # column comes back from psycopg as a native UUID/bytes-or-memoryview
    # object — openpyxl's _bind_value raises ValueError on both, just like it
    # did for tz-aware datetimes and dict/list above. _json_default in this
    # same module already handles both (str(uuid), None for binary); the
    # xlsx coercion helper was missing them.
    row_id = UUID("12345678-1234-5678-1234-567812345678")
    content = rows_to_format(
        [{"id": row_id, "blob": b"\x00\x01", "chunk": memoryview(b"\x02\x03")}],
        format="xlsx",
    )
    wb = openpyxl.load_workbook(io.BytesIO(content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][0] == str(row_id)
    assert rows[1][1] is None
    assert rows[1][2] is None
