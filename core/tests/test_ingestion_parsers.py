# SPDX-License-Identifier: Apache-2.0
import contextlib
import datetime
import io
import json
import os
import warnings
import zipfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
import shapely
from openpyxl import Workbook
from pyogrio.raw import write as pyogrio_write
from shapely.geometry import Point

from app.ingestion import parsers
from app.ingestion.parsers import (
    GeometryMode,
    IngestionParseError,
    LayerInfo,
    _is_geoparquet,
    _is_geoparquet_from_bytes,
    detect_lat_lon_fields,
    extract_geometry,
    list_layers,
    list_xlsx_sheets,
    parse_csv_latlon,
    parse_geojson,
    parse_geoparquet,
    parse_gml,
    parse_gpkg,
    parse_jsonlines,
    parse_kml,
    parse_parquet_tabular,
    parse_shapefile_zip,
    parse_xlsx_sheet,
    parse_xml_generic,
    read_jsonlines_header_fields,
    read_parquet_header_fields,
    read_xlsx_header_fields,
    read_xml_header_fields,
)

_FIXTURES = Path(__file__).parent / "fixtures" / "ingestion"


def test_extract_geometry_latlon_mode():
    geom, props = extract_geometry(
        {"lat": "48.85", "lon": "2.35", "name": "Paris"},
        GeometryMode(kind="latlon", lat_field="lat", lon_field="lon"),
    )
    assert geom.equals(Point(2.35, 48.85))
    assert props == {"name": "Paris"}


def test_extract_geometry_latlon_mode_invalid_value_fails_fast():
    with pytest.raises(IngestionParseError, match="lat/lon invalide"):
        extract_geometry(
            {"lat": "not-a-number", "lon": "2.35"},
            GeometryMode(kind="latlon", lat_field="lat", lon_field="lon"),
        )


def test_extract_geometry_wkt_mode():
    geom, props = extract_geometry(
        {"wkt": "POINT (2.35 48.85)", "name": "Paris"},
        GeometryMode(kind="wkt", wkt_field="wkt"),
    )
    assert geom.equals(Point(2.35, 48.85))
    assert props == {"name": "Paris"}


def test_extract_geometry_wkt_mode_invalid_value_fails_fast():
    with pytest.raises(IngestionParseError, match="WKT invalide"):
        extract_geometry({"wkt": "NOT WKT"}, GeometryMode(kind="wkt", wkt_field="wkt"))


def test_extract_geometry_wkt_mode_none_value_fails_fast():
    with pytest.raises(IngestionParseError, match="WKT invalide"):
        extract_geometry(
            {"wkt": None, "name": "Paris"},
            GeometryMode(kind="wkt", wkt_field="wkt"),
        )


def test_extract_geometry_wkt_mode_missing_column_fails_fast():
    with pytest.raises(IngestionParseError, match="WKT invalide"):
        extract_geometry(
            {"name": "Paris"},
            GeometryMode(kind="wkt", wkt_field="wkt"),
        )


def test_extract_geometry_none_mode_keeps_all_properties():
    geom, props = extract_geometry(
        {"name": "Paris", "population": 2148000},
        GeometryMode(kind="none"),
    )
    assert geom is None
    assert props == {"name": "Paris", "population": 2148000}


def test_parse_geojson_yields_geometry_and_properties():
    content = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":{"nom":"A"},"geometry":{"type":"Point","coordinates":[1.0,2.0]}}]}'
    )
    rows = list(parse_geojson(content))
    assert len(rows) == 1
    geom, props = rows[0]
    assert geom.geom_type == "Point"
    assert (geom.x, geom.y) == (1.0, 2.0)
    assert props == {"nom": "A"}


def test_parse_geojson_defaults_missing_properties_to_empty_dict():
    content = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"geometry":{"type":"Point","coordinates":[1.0,2.0]}}]}'
    )
    rows = list(parse_geojson(content))
    assert rows[0][1] == {}


def test_parse_geojson_rejects_malformed_json():
    with pytest.raises(IngestionParseError, match="JSON invalide"):
        list(parse_geojson(b"{not json"))


def test_parse_geojson_rejects_non_feature_collection():
    with pytest.raises(IngestionParseError, match="FeatureCollection"):
        list(parse_geojson(b'{"type":"Feature","properties":{},"geometry":null}'))


def test_parse_geojson_rejects_missing_geometry():
    content = b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{}}]}'
    with pytest.raises(IngestionParseError, match="feature 0"):
        list(parse_geojson(content))


def test_detect_lat_lon_fields_case_insensitive():
    assert detect_lat_lon_fields(["Lat", "Lon"]) == ("Lat", "Lon")
    assert detect_lat_lon_fields(["latitude", "longitude"]) == ("latitude", "longitude")
    assert detect_lat_lon_fields(["nom", "valeur"]) is None


def test_parse_csv_latlon_auto_detects_columns():
    content = b"nom,lat,lon\nParis,48.85,2.35\n"
    rows = list(
        parse_csv_latlon(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    assert len(rows) == 1
    geom, props = rows[0]
    assert (geom.x, geom.y) == (2.35, 48.85)
    assert props == {"nom": "Paris"}


def test_parse_csv_latlon_uses_explicit_field_names():
    content = b"nom,y_coord,x_coord\nParis,48.85,2.35\n"
    rows = list(
        parse_csv_latlon(
            content, GeometryMode(kind="latlon", lat_field="y_coord", lon_field="x_coord")
        )
    )
    geom, props = rows[0]
    assert (geom.x, geom.y) == (2.35, 48.85)


def test_parse_csv_latlon_fails_fast_on_invalid_row():
    content = b"nom,lat,lon\nParis,48.85,2.35\nCasse,abc,2.35\n"
    with pytest.raises(IngestionParseError, match="ligne 2"):
        list(parse_csv_latlon(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None)))


def test_parse_csv_latlon_raises_when_columns_cannot_be_detected():
    content = b"nom,valeur\nA,1\n"
    with pytest.raises(IngestionParseError, match="introuvables"):
        list(parse_csv_latlon(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None)))


def test_parse_csv_latlon_wkt_mode_yields_geometry():
    content = b"name,wkt\nA,POINT (1 2)\nB,POINT (3 4)\n"
    rows = list(parse_csv_latlon(content, GeometryMode(kind="wkt", wkt_field="wkt")))
    assert len(rows) == 2
    assert rows[0][0].equals(Point(1, 2))
    assert rows[0][1] == {"name": "A"}


def test_parse_csv_latlon_wkt_mode_invalid_wkt_fails_fast():
    content = b"name,wkt\nA,NOT WKT\n"
    with pytest.raises(IngestionParseError, match="ligne 1"):
        list(parse_csv_latlon(content, GeometryMode(kind="wkt", wkt_field="wkt")))


def test_parse_csv_latlon_none_mode_yields_no_geometry():
    content = b"name,value\nA,1\nB,2\n"
    rows = list(parse_csv_latlon(content, GeometryMode(kind="none")))
    assert len(rows) == 2
    assert rows[0][0] is None
    assert rows[0][1] == {"name": "A", "value": "1"}


def test_parse_geojson_rejects_unrecognized_geometry_type():
    content = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":{},"geometry":{"type":"Unknown","coordinates":[1,2]}}]}'
    )
    with pytest.raises(IngestionParseError, match="feature 0"):
        list(parse_geojson(content))


def test_parse_geojson_rejects_non_dict_feature():
    content = b'{"type":"FeatureCollection","features":[1,2,3]}'
    with pytest.raises(IngestionParseError, match="feature 0 : entrée invalide"):
        list(parse_geojson(content))


def test_parse_geojson_rejects_invalid_utf8_content():
    content = b'{"type":"FeatureCollection","nom":"Cass\xe9", "features":[]}'
    with pytest.raises(IngestionParseError, match="encodage invalide"):
        list(parse_geojson(content))


def test_parse_csv_latlon_rejects_non_utf8_content():
    content = "nom,lat,lon\nCassé,48.85,2.35\n".encode("latin-1")
    with pytest.raises(IngestionParseError, match="encodage invalide"):
        list(parse_csv_latlon(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None)))


def test_parse_geojson_rejects_non_iterable_features():
    content = b'{"type":"FeatureCollection","features":5}'
    with pytest.raises(IngestionParseError, match="FeatureCollection"):
        list(parse_geojson(content))


def test_parse_csv_latlon_wraps_oversized_field_error():
    content = ('nom,lat,lon\n"' + "x" * 200000 + "\n1,2\n").encode("utf-8")
    with pytest.raises(IngestionParseError, match="champ CSV trop volumineux ou mal formé"):
        list(parse_csv_latlon(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None)))


def test_parse_geojson_rejects_invalid_properties():
    content = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":[1,2],"geometry":{"type":"Point","coordinates":[1.0,2.0]}}]}'
    )
    with pytest.raises(IngestionParseError, match="feature 0 : properties invalide"):
        list(parse_geojson(content))


def _gpkg_bytes(tmp_path, *, layer="entites", crs="EPSG:4326", points=None, fields=None):
    points = points or [(1.0, 2.0), (3.0, 4.0)]
    fields = fields or {"nom": np.array(["A", "B"][: len(points)], dtype=object)}
    path = tmp_path / f"{layer}.gpkg"
    geometry = shapely.to_wkb(np.array([Point(x, y) for x, y in points], dtype=object))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pyogrio avertit si crs=None (cas volontaire d'un test)
        pyogrio_write(
            str(path),
            geometry=geometry,
            field_data=list(fields.values()),
            fields=list(fields.keys()),
            layer=layer,
            geometry_type="Point",
            crs=crs,
        )
    return path.read_bytes()


def _shapefile_zip_bytes(tmp_path) -> bytes:
    shp_path = tmp_path / "villes.shp"
    geometry = shapely.to_wkb(np.array([Point(1.0, 45.0), Point(2.0, 46.0)], dtype=object))
    pyogrio_write(
        str(shp_path),
        geometry=geometry,
        field_data=[np.array(["A", "B"], dtype=object)],
        fields=["nom"],
        geometry_type="Point",
        crs="EPSG:4326",
    )
    zip_path = tmp_path / "villes.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        for ext in ("shp", "shx", "dbf", "prj", "cpg"):
            p = tmp_path / f"villes.{ext}"
            if p.exists():
                z.write(p, arcname=p.name)
    return zip_path.read_bytes()


def test_list_layers_single_layer_gpkg(tmp_path):
    content = _gpkg_bytes(tmp_path)
    layers = list_layers(content, "villes.gpkg")
    assert layers == [LayerInfo(name="entites", feature_count=2, geometry_type="Point")]


def test_list_layers_multi_layer_gpkg(tmp_path):
    path = tmp_path / "multi.gpkg"
    geom = shapely.to_wkb(np.array([Point(1.0, 1.0)], dtype=object))
    pyogrio_write(
        str(path),
        geometry=geom,
        field_data=[np.array(["A"], dtype=object)],
        fields=["nom"],
        layer="a",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    pyogrio_write(
        str(path),
        geometry=geom,
        field_data=[np.array(["B"], dtype=object)],
        fields=["nom"],
        layer="b",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    layers = list_layers(path.read_bytes(), "multi.gpkg")
    assert {layer.name for layer in layers} == {"a", "b"}
    assert all(layer.feature_count == 1 for layer in layers)


def test_list_layers_shapefile_zip_names_layer_from_shp(tmp_path):
    content = _shapefile_zip_bytes(tmp_path)
    layers = list_layers(content, "villes.zip")
    assert layers == [LayerInfo(name="villes", feature_count=2, geometry_type="Point")]


def test_list_layers_rejects_unsupported_extension():
    with pytest.raises(ValueError, match="non concerné"):
        list_layers(b"nom,lat,lon\n", "villes.csv")


def test_list_layers_corrupted_file_raises_parse_error():
    with pytest.raises(IngestionParseError, match="illisible"):
        list_layers(b"not a real gpkg", "villes.gpkg")


def test_parse_gpkg_yields_geometry_and_properties(tmp_path):
    content = _gpkg_bytes(tmp_path)
    rows = list(parse_gpkg(content, "entites"))
    assert len(rows) == 2
    geom0, props0 = rows[0]
    assert geom0.geom_type == "Point"
    assert (geom0.x, geom0.y) == (1.0, 2.0)
    assert props0 == {"nom": "A"}


def test_parse_gpkg_auto_selects_layer_when_only_one(tmp_path):
    content = _gpkg_bytes(tmp_path)
    rows = list(parse_gpkg(content, layer_name=None))
    assert len(rows) == 2


def test_parse_gpkg_requires_explicit_layer_when_multiple(tmp_path):
    path = tmp_path / "multi.gpkg"
    geom = shapely.to_wkb(np.array([Point(1.0, 1.0)], dtype=object))
    pyogrio_write(
        str(path),
        geometry=geom,
        field_data=[np.array(["A"], dtype=object)],
        fields=["nom"],
        layer="a",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    pyogrio_write(
        str(path),
        geometry=geom,
        field_data=[np.array(["B"], dtype=object)],
        fields=["nom"],
        layer="b",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    with pytest.raises(IngestionParseError, match="plusieurs couches"):
        list(parse_gpkg(path.read_bytes(), layer_name=None))


def test_parse_gpkg_rejects_unknown_layer_name(tmp_path):
    content = _gpkg_bytes(tmp_path)
    with pytest.raises(IngestionParseError, match="introuvable"):
        list(parse_gpkg(content, "n-existe-pas"))


def test_parse_gpkg_normalizes_numpy_scalars_and_nan(tmp_path):
    content = _gpkg_bytes(
        tmp_path,
        fields={
            "nom": np.array(["A", "B"], dtype=object),
            "population": np.array([10, 20], dtype="int64"),
            "score": np.array([1.5, np.nan], dtype="float64"),
        },
    )
    rows = list(parse_gpkg(content, "entites"))
    _, props0 = rows[0]
    assert props0 == {"nom": "A", "population": 10, "score": 1.5}
    assert isinstance(props0["population"], int)
    _, props1 = rows[1]
    assert props1["score"] is None


def test_parse_gpkg_reprojects_non_wgs84_crs(tmp_path):
    import pyproj

    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
    x, y = transformer.transform(2.35, 48.85)
    content = _gpkg_bytes(
        tmp_path,
        crs="EPSG:2154",
        points=[(x, y)],
        fields={"nom": np.array(["Paris"], dtype=object)},
    )
    rows = list(parse_gpkg(content, "entites"))
    geom, _props = rows[0]
    assert geom.x == pytest.approx(2.35, abs=1e-6)
    assert geom.y == pytest.approx(48.85, abs=1e-6)


def test_parse_gpkg_skips_transform_when_already_wgs84(tmp_path):
    content = _gpkg_bytes(
        tmp_path,
        crs="EPSG:4326",
        points=[(2.35, 48.85)],
        fields={"nom": np.array(["Paris"], dtype=object)},
    )
    rows = list(parse_gpkg(content, "entites"))
    geom, _props = rows[0]
    assert (geom.x, geom.y) == (2.35, 48.85)


def test_parse_gpkg_missing_crs_fails_fast(tmp_path):
    content = _gpkg_bytes(tmp_path, crs=None)
    with pytest.raises(IngestionParseError, match="CRS"):
        list(parse_gpkg(content, "entites"))


def test_parse_gpkg_untransformable_crs_fails_fast(tmp_path):
    # ENGCRS (engineering/site-local CRS) : accepté par pyproj.CRS.from_user_input
    # mais sans chemin de transformation vers WGS84 — pyproj.Transformer.from_crs
    # lève ProjError, distinct de CRSError levé plus tôt pour un CRS non reconnu.
    eng_wkt = (
        'ENGCRS["Site Local CRS",'
        'EDATUM["Site Datum"],'
        "CS[Cartesian,2],"
        'AXIS["easting (X)",east,ORDER[1],LENGTHUNIT["metre",1]],'
        'AXIS["northing (Y)",north,ORDER[2],LENGTHUNIT["metre",1]]]'
    )
    content = _gpkg_bytes(tmp_path, crs=eng_wkt)
    with pytest.raises(IngestionParseError, match="CRS"):
        list(parse_gpkg(content, "entites"))


def test_parse_shapefile_zip_yields_geometry_and_properties(tmp_path):
    content = _shapefile_zip_bytes(tmp_path)
    rows = list(parse_shapefile_zip(content, "villes"))
    assert len(rows) == 2
    geom0, props0 = rows[0]
    assert geom0.geom_type == "Point"
    assert props0 == {"nom": "A"}


def test_parse_shapefile_zip_auto_selects_single_layer(tmp_path):
    content = _shapefile_zip_bytes(tmp_path)
    rows = list(parse_shapefile_zip(content, layer_name=None))
    assert len(rows) == 2


def _xlsx_bytes(rows: list[list], headers: list[str]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_xlsx_sheet_auto_detects_columns():
    content = _xlsx_bytes([["Paris", 48.85, 2.35]], ["nom", "lat", "lon"])
    rows = list(
        parse_xlsx_sheet(content, None, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    assert len(rows) == 1
    geom, props = rows[0]
    assert (geom.x, geom.y) == (2.35, 48.85)
    assert props == {"nom": "Paris"}


def test_parse_xlsx_sheet_uses_explicit_field_names():
    content = _xlsx_bytes([["Paris", 48.85, 2.35]], ["nom", "y_coord", "x_coord"])
    rows = list(
        parse_xlsx_sheet(
            content, None, GeometryMode(kind="latlon", lat_field="y_coord", lon_field="x_coord")
        )
    )
    geom, _props = rows[0]
    assert (geom.x, geom.y) == (2.35, 48.85)


def test_parse_xlsx_sheet_raises_when_columns_cannot_be_detected():
    content = _xlsx_bytes([["A", 1]], ["nom", "valeur"])
    with pytest.raises(IngestionParseError, match="introuvables"):
        list(
            parse_xlsx_sheet(
                content, None, GeometryMode(kind="latlon", lat_field=None, lon_field=None)
            )
        )


def test_parse_xlsx_sheet_fails_fast_on_invalid_row():
    content = _xlsx_bytes([["Paris", 48.85, 2.35], ["Casse", "abc", 2.35]], ["nom", "lat", "lon"])
    with pytest.raises(IngestionParseError, match="ligne 2"):
        list(
            parse_xlsx_sheet(
                content, None, GeometryMode(kind="latlon", lat_field=None, lon_field=None)
            )
        )


def test_parse_xlsx_sheet_serializes_datetime_property_to_iso_string():
    when = datetime.datetime(2026, 9, 5, 10, 30)
    content = _xlsx_bytes([["Paris", 48.85, 2.35, when]], ["nom", "lat", "lon", "maj"])
    rows = list(
        parse_xlsx_sheet(content, None, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    _geom, props = rows[0]
    assert props["maj"] == when.isoformat()
    assert isinstance(props["maj"], str)


def test_parse_xlsx_sheet_empty_cell_becomes_none_property():
    content = _xlsx_bytes([["Paris", 48.85, 2.35, None]], ["nom", "lat", "lon", "notes"])
    rows = list(
        parse_xlsx_sheet(content, None, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    _geom, props = rows[0]
    assert props["notes"] is None


def test_parse_xlsx_sheet_corrupted_file_raises_parse_error():
    with pytest.raises(IngestionParseError, match="illisible"):
        list(
            parse_xlsx_sheet(
                b"not a real xlsx",
                None,
                GeometryMode(kind="latlon", lat_field=None, lon_field=None),
            )
        )


def test_list_xlsx_sheets_multi_sheet_workbook():
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    sheets = list_xlsx_sheets(content)
    assert len(sheets) >= 2
    assert all(s.geometry_type == "Tabular" for s in sheets)
    assert all(s.feature_count >= 0 for s in sheets)


def test_list_xlsx_sheets_single_sheet_workbook_returns_one_entry(tmp_path):
    wb = Workbook()
    wb.active.append(["name", "value"])
    wb.active.append(["A", 1])
    path = tmp_path / "single.xlsx"
    wb.save(path)
    sheets = list_xlsx_sheets(path.read_bytes())
    assert len(sheets) == 1


def test_list_xlsx_sheets_corrupted_file_raises_parse_error():
    with pytest.raises(IngestionParseError, match="illisible"):
        list_xlsx_sheets(b"not a real xlsx")


def test_read_xlsx_header_fields_rejects_unknown_sheet_name():
    # Trouvaille de la revue finale de Task 5 (GAP-29) : depuis que
    # POST /uploads/inspect relaie InspectRequest.layerName tel quel à
    # read_xlsx_header_fields (routes.py), un sheet_name inconnu levait un
    # KeyError d'openpyxl non catché — 500 côté HTTP au lieu d'un 422
    # propre, seule fonction xlsx du module à ne pas déjà convertir ses
    # erreurs GDAL/openpyxl en IngestionParseError.
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    with pytest.raises(IngestionParseError, match="introuvable"):
        read_xlsx_header_fields(content, sheet_name="NoSuchSheet")


def test_parse_xlsx_sheet_rejects_unknown_sheet_name():
    """Revue finale GAP-29, I3 : Task 5 avait corrigé read_xlsx_header_fields
    (ci-dessus) mais pas parse_xlsx_sheet — la fonction qui lit réellement
    les DONNÉES, pas seulement les en-têtes. Task 11 câble désormais
    layer_name jusqu'à parse_xlsx_sheet dans le vrai chemin d'import
    (run_import), rendant ce KeyError bare atteignable pour de vrai via un
    job d'import async avec un layerName périmé/erroné."""
    content = (_FIXTURES / "TwoSheetsNoneHidden.xlsx").read_bytes()
    with pytest.raises(IngestionParseError, match="introuvable"):
        list(
            parse_xlsx_sheet(
                content,
                "NoSuchSheet",
                GeometryMode(kind="none"),
            )
        )


def _kml_bytes(name: str = "Paris", lon: float = 2.35, lat: float = 48.85) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<Placemark><name>{name}</name>"
        f"<Point><coordinates>{lon},{lat},0</coordinates></Point>"
        "</Placemark></Document></kml>"
    ).encode()


def _kmz_bytes(name: str = "Paris", lon: float = 2.35, lat: float = 48.85) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.kml", _kml_bytes(name, lon, lat))
    return buf.getvalue()


def test_parse_kml_yields_geometry_and_properties():
    rows = list(parse_kml(_kml_bytes()))
    assert len(rows) == 1
    geom, props = rows[0]
    assert geom.geom_type == "Point"
    assert (geom.x, geom.y) == pytest.approx((2.35, 48.85))
    assert props["Name"] == "Paris"


def test_parse_kmz_yields_same_result_as_kml_without_vsizip():
    # Un .kmz est un zip contenant un doc.kml, mais se lit DIRECTEMENT par
    # pyogrio (driver LIBKML détecté sur l'extension .kmz elle-même) —
    # contrairement à .zip (Shapefile) qui exige le préfixe /vsizip/. Si le
    # code préfixait /vsizip/ sur ce chemin par erreur, GDAL lèverait "n'est
    # pas un fichier kmz valide" et ce test échouerait (cf. Step 3 du plan).
    rows = list(parse_kml(_kmz_bytes()))
    assert len(rows) == 1
    geom, props = rows[0]
    assert (geom.x, geom.y) == pytest.approx((2.35, 48.85))
    assert props["Name"] == "Paris"


def test_parse_kml_renames_reserved_id_property():
    # Le driver KML de GDAL impose un champ "id" sur tout Placemark (son
    # attribut XML id="...", vide sinon), y compris sur un KML minimal sans
    # schéma personnalisé — vérifié par exécution réelle. Ce nom collide
    # avec la colonne "id" (PK serial) posée par run_import sur toute table
    # importée : sans renommage, tout import KML échouerait à la création
    # de table (voir aussi le test d'intégration bout en bout, Tâche 4).
    rows = list(parse_kml(_kml_bytes()))
    _geom, props = rows[0]
    assert "id" not in props
    assert "kml_id" in props


def test_rename_reserved_property_keys_applies_given_prefix():
    from app.ingestion.parsers import _rename_reserved_property_keys

    result = _rename_reserved_property_keys(
        {"id": "1", "tenant_id": "x", "geom": "y", "name": "ok"}, "jsonl"
    )
    assert result == {"jsonl_id": "1", "jsonl_tenant_id": "x", "jsonl_geom": "y", "name": "ok"}


def test_parse_kml_corrupted_file_raises_parse_error():
    with pytest.raises(IngestionParseError, match="illisible"):
        list(parse_kml(b"not a real kml"))


def test_list_layers_kml_single_layer():
    layers = list_layers(_kml_bytes(), "villes.kml")
    assert len(layers) == 1
    assert layers[0].feature_count == 1


def test_list_layers_kmz_single_layer():
    layers = list_layers(_kmz_bytes(), "villes.kmz")
    assert len(layers) == 1
    assert layers[0].feature_count == 1


def test_parse_gml_yields_geometry_and_properties_reprojected():
    content = (_FIXTURES / "archsites.gml").read_bytes()
    rows = list(parse_gml(content))
    assert len(rows) > 0
    geom, props = rows[0]
    # archsites.gml est en EPSG:26713 (non-WGS84) — vérifier que la
    # reprojection de _read_features s'est bien appliquée : les
    # coordonnées ne doivent plus être de l'ordre de 10^5-10^6 (UTM-like)
    # mais de l'ordre de longitudes/latitudes WGS84 plausibles pour
    # l'Ouest américain (le jeu de données archsites est du Colorado).
    assert -110 < geom.x < -100
    assert 35 < geom.y < 45
    # Les propriétés du fixture réel (§5 de la spec) : à vérifier au nom
    # local exact renvoyé par pyogrio (peut être "cat"/"str1" sans le
    # préfixe de namespace "og:" — à confirmer empiriquement ici).
    assert "cat" in props or "og:cat" in props


def test_list_layers_gml_single_layer():
    content = (_FIXTURES / "archsites.gml").read_bytes()
    layers = list_layers(content, "archsites.gml")
    assert len(layers) == 1
    assert layers[0].geometry_type == "Point"


def test_parse_gml_reserved_property_collision_check():
    """Vérifie empiriquement (piège CLAUDE.md n°3) si le driver GML de GDAL
    impose, comme KML, un champ 'id' — si oui, il doit être renommé
    'gml_id' (comme kml_id pour KML) plutôt que provoquer une collision
    SQL en aval (run_import, Task 11)."""
    content = (_FIXTURES / "archsites.gml").read_bytes()
    _geom, props = next(iter(parse_gml(content)))
    assert "id" not in props  # soit jamais présent, soit déjà renommé gml_id


def test_parse_geoparquet_yields_geometry_and_attributes(tmp_path):
    import geopandas as gpd

    gdf = gpd.GeoDataFrame(
        {"nom": ["Paris", "Lyon"]},
        geometry=[Point(2.35, 48.85), Point(4.83, 45.76)],
        crs="EPSG:4326",
    )
    path = tmp_path / "villes.parquet"
    gdf.to_parquet(path)
    rows = list(parse_geoparquet(path.read_bytes()))
    assert len(rows) == 2
    geom0, props0 = rows[0]
    assert geom0.geom_type == "Point"
    assert (geom0.x, geom0.y) == pytest.approx((2.35, 48.85))
    assert props0 == {"nom": "Paris"}


def test_parse_geoparquet_reprojects_non_4326_crs(tmp_path):
    import geopandas as gpd
    import pyproj

    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
    x, y = transformer.transform(2.35, 48.85)
    gdf = gpd.GeoDataFrame({"nom": ["Paris"]}, geometry=[Point(x, y)], crs="EPSG:2154")
    path = tmp_path / "villes.parquet"
    gdf.to_parquet(path)
    rows = list(parse_geoparquet(path.read_bytes()))
    geom, _props = rows[0]
    assert geom.x == pytest.approx(2.35, abs=1e-6)
    assert geom.y == pytest.approx(48.85, abs=1e-6)


def test_parse_geoparquet_rejects_null_geometry(tmp_path):
    import geopandas as gpd

    gdf = gpd.GeoDataFrame(
        {"nom": ["Paris", "Sans géométrie"]},
        geometry=[Point(2.35, 48.85), None],
        crs="EPSG:4326",
    )
    path = tmp_path / "villes.parquet"
    gdf.to_parquet(path)
    with pytest.raises(IngestionParseError, match="géométrie"):
        list(parse_geoparquet(path.read_bytes()))


def test_parse_geoparquet_round_trips_write_geoparquet_output(tmp_path):
    from app.cdc.parquet_writer import ChangeRow, write_geoparquet

    rows = [
        ChangeRow(
            op="insert",
            lsn=1,
            ts=1721212121.0,
            pk_column="id",
            pk_value=1,
            columns={"id": 1, "titre": "a"},
            geometry_column="geom",
            geometry_wkb_hex=shapely.to_wkb(Point(2.3, 48.8), hex=True),
        ),
    ]
    path = tmp_path / "batch.parquet"
    write_geoparquet(rows, srid=4326, path=str(path))
    parsed = list(parse_geoparquet(path.read_bytes()))
    assert len(parsed) == 1
    geom, props = parsed[0]
    assert (geom.x, geom.y) == pytest.approx((2.3, 48.8))
    assert props["titre"] == "a"
    assert props["_op"] == "insert"
    assert props["id"] == 1


def _write_tabular_parquet(path, rows: list[dict]):
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pylist(rows)
    pq.write_table(table, path)  # aucune métadonnée "geo" — non-géo par construction


def test_is_geoparquet_false_for_plain_parquet(tmp_path):
    path = tmp_path / "plain.parquet"
    _write_tabular_parquet(path, [{"name": "A", "value": 1}])
    assert _is_geoparquet(str(path)) is False


def test_is_geoparquet_true_for_existing_geoparquet_fixture(tmp_path):
    import geopandas as gpd

    gdf = gpd.GeoDataFrame({"name": ["A"]}, geometry=[Point(1, 2)], crs="EPSG:4326")
    path = tmp_path / "geo.parquet"
    gdf.to_parquet(path)
    assert _is_geoparquet(str(path)) is True


def test_is_geoparquet_from_bytes_true_for_existing_geoparquet_fixture(tmp_path):
    import geopandas as gpd

    gdf = gpd.GeoDataFrame({"name": ["A"]}, geometry=[Point(1, 2)], crs="EPSG:4326")
    path = tmp_path / "geo.parquet"
    gdf.to_parquet(path)
    assert _is_geoparquet_from_bytes(path.read_bytes()) is True


def test_is_geoparquet_from_bytes_false_for_plain_parquet(tmp_path):
    path = tmp_path / "plain.parquet"
    _write_tabular_parquet(path, [{"name": "A", "value": 1}])
    assert _is_geoparquet_from_bytes(path.read_bytes()) is False


def test_parse_parquet_tabular_none_mode(tmp_path):
    path = tmp_path / "plain.parquet"
    _write_tabular_parquet(path, [{"name": "A", "value": 1}, {"name": "B", "value": 2}])
    rows = list(parse_parquet_tabular(path.read_bytes(), GeometryMode(kind="none")))
    assert len(rows) == 2
    assert rows[0][0] is None
    assert rows[0][1] == {"name": "A", "value": 1}


def test_parse_parquet_tabular_serializes_nested_struct(tmp_path):
    path = tmp_path / "nested.parquet"
    _write_tabular_parquet(path, [{"name": "A", "tags": ["x", "y"]}])
    rows = list(parse_parquet_tabular(path.read_bytes(), GeometryMode(kind="none")))
    assert isinstance(rows[0][1]["tags"], str)
    assert json.loads(rows[0][1]["tags"]) == ["x", "y"]


def test_parse_parquet_tabular_latlon_auto_detected_from_field_names(tmp_path):
    """Revue finale GAP-29, C1 : même correctif que parse_jsonlines/
    parse_xml_generic — parse_parquet_tabular n'avait aucune étape de
    résolution de l'auto-détection lat/lon avant ce correctif."""
    path = tmp_path / "latlon.parquet"
    _write_tabular_parquet(path, [{"lat": 48.85, "lon": 2.35, "name": "Paris"}])
    rows = list(
        parse_parquet_tabular(
            path.read_bytes(), GeometryMode(kind="latlon", lat_field=None, lon_field=None)
        )
    )
    assert len(rows) == 1
    geom, props = rows[0]
    assert geom.equals(Point(2.35, 48.85))
    assert props["name"] == "Paris"


def test_read_parquet_header_fields(tmp_path):
    path = tmp_path / "plain.parquet"
    _write_tabular_parquet(path, [{"name": "A", "value": 1}])
    fields = read_parquet_header_fields(path.read_bytes())
    assert set(fields) == {"name", "value"}


# --- Suffixe de fichier temporaire : aucune donnée utilisateur ne doit
# atteindre un chemin du système de fichiers (alerte CodeQL py/path-injection
# sur app/ingestion/parsers/archive.py, `_temp_file(content, suffix)`).


def test_list_layers_never_derives_its_temp_suffix_from_the_filename():
    """`list_layers` recevait le nom de fichier fourni par l'appelant
    (POST /uploads/inspect → body.filename) et en dérivait le suffixe du
    fichier temporaire par `lower[lower.rfind("."):]`. Le résultat était en
    pratique toujours ".kml" ou ".kmz" — le dernier point est forcément
    celui de l'extension puisque la branche est gardée par endswith() —
    donc non exploitable, mais un flux « entrée utilisateur → chemin » que
    rien dans le code ne bornait explicitement. Ce test fixe le contrat :
    le suffixe est choisi parmi deux littéraux, jamais découpé dans
    l'entrée."""
    from app.ingestion.parsers import ogr

    seen: list[str] = []
    real_temp_file = ogr._temp_file

    @contextmanager
    def _spy(content: bytes, suffix: str):
        seen.append(suffix)
        with real_temp_file(content, suffix) as path:
            yield path

    ogr._temp_file = _spy  # type: ignore[assignment]
    try:
        for filename in (
            "a.kml",
            "A.KMZ",
            "../../etc/passwd.kml",
            "x/../../tmp/evil.kmz",
            "un.nom.avec.des.points.kml",
        ):
            with contextlib.suppress(IngestionParseError):
                list_layers(b"pas un vrai kml", filename)
    finally:
        ogr._temp_file = real_temp_file  # type: ignore[assignment]

    assert seen, "list_layers n'a jamais appelé _temp_file"
    assert set(seen) <= {".kml", ".kmz"}, seen


@pytest.mark.parametrize(
    "suffix",
    [
        "/../../etc/passwd",
        "x/y.kml",
        ".kml/../../evil",
        "..",
    ],
)
def test_temp_file_refuses_a_suffix_that_is_not_a_bare_extension(suffix):
    """Défense en profondeur au point de passage unique : `_temp_file` est le
    seul endroit du domaine où un suffixe devient un chemin réel, et
    `tempfile.NamedTemporaryFile` ne filtre RIEN (un suffixe contenant « / »
    écrit hors du répertoire temporaire). Aucun appelant actuel ne peut y
    faire entrer une telle valeur ; ce garde existe pour que le prochain ne
    le puisse pas non plus en silence."""
    from app.ingestion.parsers import _temp_file

    with pytest.raises(ValueError, match="suffixe"):
        with _temp_file(b"x", suffix):
            pass


# --- JSON Lines (Task 8) --------------------------------------------------


def test_parse_jsonlines_scalar_and_nested_values():
    content = (_FIXTURES / "scifact_claims_sample.jsonl").read_bytes()
    rows = list(parse_jsonlines(content, GeometryMode(kind="none")))
    assert len(rows) == 10
    geom, props = rows[0]
    assert geom is None
    # collision réservée : la clé "id" du fixture doit être renommée
    assert "id" not in props
    assert "jsonl_id" in props
    # valeur imbriquée (dict/list) sérialisée en JSON compact, pas un objet
    # Python
    assert isinstance(props["evidence"], str)
    json.loads(props["evidence"])  # doit rester du JSON valide


def test_parse_jsonlines_rejects_malformed_line():
    content = b'{"a": 1}\nnot json\n'
    with pytest.raises(IngestionParseError, match="ligne 2"):
        list(parse_jsonlines(content, GeometryMode(kind="none")))


def test_parse_jsonlines_rejects_non_object_line():
    content = b'{"a": 1}\n[1, 2, 3]\n'
    with pytest.raises(IngestionParseError, match="objet JSON"):
        list(parse_jsonlines(content, GeometryMode(kind="none")))


def test_parse_jsonlines_latlon_mode():
    content = b'{"lat": 48.85, "lon": 2.35, "name": "Paris"}\n'
    rows = list(
        parse_jsonlines(content, GeometryMode(kind="latlon", lat_field="lat", lon_field="lon"))
    )
    assert rows[0][0].equals(Point(2.35, 48.85))


def test_read_jsonlines_header_fields_samples_first_lines():
    # "id" est renommé "jsonl_id" (revue finale GAP-29, I1) : ce fixture
    # porte une clé "id" réservée, exactement comme parse_jsonlines le
    # verrait au moment réel de l'import.
    content = (_FIXTURES / "scifact_claims_sample.jsonl").read_bytes()
    fields = read_jsonlines_header_fields(content, sample_lines=3)
    assert "jsonl_id" in fields and "claim" in fields
    assert "id" not in fields


def test_read_jsonlines_header_fields_renames_reserved_keys():
    """Revue finale GAP-29, I1 : read_jsonlines_header_fields (utilisée par
    POST /uploads/inspect pour peupler le sélecteur de champ de l'UI)
    n'appliquait pas _rename_reserved_property_keys, contrairement à
    parse_jsonlines (le parseur réel) — un choix de la clé brute "id" dans
    le sélecteur échouait ensuite avec "valeur manquante" puisque le vrai
    import ne voit jamais que "jsonl_id"."""
    content = b'{"id": "abc", "name": "Paris"}\n'
    fields = read_jsonlines_header_fields(content)
    assert "jsonl_id" in fields
    assert "id" not in fields


def test_parse_jsonlines_latlon_auto_detected_from_field_names():
    """Revue finale GAP-29, C1 : le shell envoie lat_field=None/lon_field=None
    dès qu'il détecte lui-même des colonnes lat/lon-like et saute l'étape
    manuelle selecting-geometry (ImportFileButton.tsx::detectLatLon) —
    exactement le cas le plus courant en pratique. Avant le correctif,
    parse_jsonlines passait ce mode brut tel quel à extract_geometry, qui
    levait IngestionParseError("lat/lon invalide ('None', 'None')") sur
    toute ligne."""
    content = b'{"lat": 48.85, "lon": 2.35, "name": "Paris"}\n'
    rows = list(
        parse_jsonlines(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    assert len(rows) == 1
    geom, props = rows[0]
    assert geom.equals(Point(2.35, 48.85))
    assert props["name"] == "Paris"


# --- XML générique (Task 10) -----------------------------------------------


def test_parse_xml_generic_detects_repeated_book_element():
    content = (_FIXTURES / "books.xml").read_bytes()
    rows = list(parse_xml_generic(content, GeometryMode(kind="none")))
    assert len(rows) > 1
    geom, props = rows[0]
    assert geom is None
    assert props["author"] == "Gambardella, Matthew"
    assert props["title"] == "XML Developer's Guide"
    # collision réservée : l'attribut id="bk101" doit être renommé xml_id
    assert "id" not in props
    assert props["xml_id"] == "bk101"
    # enfant texte multi-lignes : doit être strippé, pas laissé avec
    # l'indentation XML brute
    assert not props["description"].startswith("\n")


def test_parse_xml_generic_no_repeated_element_fails_fast():
    content = b"<root><a>1</a><b>2</b></root>"
    with pytest.raises(IngestionParseError, match="aucun élément répété"):
        list(parse_xml_generic(content, GeometryMode(kind="none")))


def test_parse_xml_generic_ignores_structured_children():
    content = b"""<catalog>
      <item><name>A</name><nested><x>1</x></nested></item>
      <item><name>B</name><nested><x>2</x></nested></item>
    </catalog>"""
    rows = list(parse_xml_generic(content, GeometryMode(kind="none")))
    assert len(rows) == 2
    assert "nested" not in rows[0][1]
    assert rows[0][1]["name"] == "A"


def test_local_name_strips_namespace_uri():
    content = b"""<ns:catalog xmlns:ns="http://example.org">
      <ns:item><ns:name>A</ns:name></ns:item>
      <ns:item><ns:name>B</ns:name></ns:item>
    </ns:catalog>"""
    rows = list(parse_xml_generic(content, GeometryMode(kind="none")))
    assert rows[0][1] == {"name": "A"}


def test_parse_xml_generic_latlon_mode():
    content = b"""<rows>
      <row><lat>48.85</lat><lon>2.35</lon></row>
      <row><lat>45.75</lat><lon>4.85</lon></row>
    </rows>"""
    rows = list(
        parse_xml_generic(content, GeometryMode(kind="latlon", lat_field="lat", lon_field="lon"))
    )
    assert rows[0][0].equals(Point(2.35, 48.85))


def test_parse_xml_generic_latlon_auto_detected_from_field_names():
    """Revue finale GAP-29, C1 : même correctif que parse_jsonlines — le
    shell envoie lat_field=None/lon_field=None dès qu'il auto-détecte des
    colonnes lat/lon-like, et parse_xml_generic n'avait aucune étape de
    résolution avant ce correctif."""
    content = b"""<rows>
      <row><lat>48.85</lat><lon>2.35</lon></row>
      <row><lat>45.75</lat><lon>4.85</lon></row>
    </rows>"""
    rows = list(
        parse_xml_generic(content, GeometryMode(kind="latlon", lat_field=None, lon_field=None))
    )
    assert len(rows) == 2
    assert rows[0][0].equals(Point(2.35, 48.85))


def test_parse_xml_generic_rejects_malformed_xml():
    content = b"<not valid xml"
    with pytest.raises(IngestionParseError, match="XML invalide"):
        list(parse_xml_generic(content, GeometryMode(kind="none")))


def test_parse_xml_generic_rejects_xxe_payload_without_crashing():
    """defusedxml lève defusedxml.common.EntitiesForbidden pour une entité
    externe (XXE) — PAS defusedxml.ElementTree.ParseError (vérifié par
    exécution réelle : EntitiesForbidden hérite de ValueError, pas de
    ParseError). Sans un except dédié, cette exception traverserait
    parse_xml_generic sans jamais devenir un IngestionParseError propre —
    piège CLAUDE.md n°3, à ne pas supposer sur la seule foi du nom de
    l'exception attendue par les tests de malformation."""
    content = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<foo>&xxe;</foo>"
    )
    with pytest.raises(IngestionParseError, match="XML invalide"):
        list(parse_xml_generic(content, GeometryMode(kind="none")))


def test_read_xml_header_fields():
    content = (_FIXTURES / "books.xml").read_bytes()
    fields = read_xml_header_fields(content)
    assert "author" in fields and "title" in fields and "xml_id" in fields


def test_csv_latitude_out_of_range_names_line_and_value():
    # P28.01 (j03-004)
    content = b"latitude,longitude\n48.8,2.3\n146.1,2.1\n"
    with pytest.raises(IngestionParseError, match=r"ligne 2.*latitude hors de.*146\.1"):
        list(parse_csv_latlon(content, GeometryMode(kind="latlon")))


def test_csv_longitude_out_of_range_and_nan_refused():
    with pytest.raises(IngestionParseError, match="longitude hors de"):
        list(parse_csv_latlon(b"lat,lon\n1,200\n", GeometryMode(kind="latlon")))
    with pytest.raises(IngestionParseError, match="lat/lon invalide"):
        list(parse_csv_latlon(b"lat,lon\nnan,2\n", GeometryMode(kind="latlon")))


def test_csv_semicolon_with_decimal_comma_is_parsed():
    # P28.02 (j03-005)
    content = b"nom;lat;lon\nParis;48,85;2,35\n"
    [(geom, props)] = list(parse_csv_latlon(content, GeometryMode(kind="latlon")))
    assert (geom.x, geom.y) == (2.35, 48.85)
    assert props == {"nom": "Paris"}


def test_unreadable_zip_message_leaks_no_server_path():
    # P28.03 (j03-006)
    from app.ingestion.parsers import parse_shapefile_zip

    with pytest.raises(IngestionParseError) as exc:
        list(parse_shapefile_zip(b"PK\x05\x06" + b"\x00" * 18, None))
    assert "/tmp" not in str(exc.value) and "vsizip" not in str(exc.value)


def test_sniff_delimiter_ignores_separators_inside_quotes():
    from app.ingestion.parsers import sniff_delimiter

    assert sniff_delimiter('"a;b;c;d",e,f\n1,2,3') == ","
    assert sniff_delimiter('"Nom, Prénom";Age\r\nx;1') == ";"
    assert sniff_delimiter("seule\n1") == ","


BOWTIE = [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]]  # nœud papillon, invalide


def _fc(*geoms):
    return json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"n": i}, "geometry": g}
                for i, g in enumerate(geoms)
            ],
        }
    ).encode()


def test_geojson_invalid_polygon_is_repaired_not_rejected():
    ok = {"type": "Point", "coordinates": [1, 1]}
    bad = {"type": "Polygon", "coordinates": BOWTIE}
    rows = list(parse_geojson(_fc(ok, bad, ok)))
    assert len(rows) == 3
    geom = rows[1][0]
    assert geom.is_valid
    assert geom.geom_type in {"Polygon", "MultiPolygon"}
    assert geom.area == pytest.approx(2.0)  # deux triangles d'aire 1


def test_geojson_unrepairable_empty_still_rejected():
    # polygone dégénéré (aire nulle) : la réparation ne donne plus de polygone
    flat = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [2, 2], [0, 0]]]}
    with pytest.raises(IngestionParseError, match="feature 0 : géométrie invalide"):
        list(parse_geojson(_fc(flat)))


def test_parse_geojson_streams_features_whatever_the_key_order():
    content = (
        b'{"features":[{"type":"Feature","properties":{"a":1},'
        b'"geometry":{"type":"Point","coordinates":[1.0,2.0]}}],'
        b'"crs":{"type":"name","properties":{"name":"EPSG:4326"}},"type":"FeatureCollection"}'
    )
    rows = list(parse_geojson(content))
    assert [props for _g, props in rows] == [{"a": 1}]


def test_parse_geojson_rejects_trailing_garbage():
    with pytest.raises(IngestionParseError, match="JSON invalide"):
        list(parse_geojson(b'{"type":"FeatureCollection","features":[]} x'))


@pytest.mark.parametrize(
    "content",
    [
        b"[]",
        b"{}",
        b'{"type":"Feature","features":[]}',
        b'{"type":"FeatureCollection","features":{}}',
        b'{"features":[],"type":"Feature"}',
    ],
)
def test_parse_geojson_still_requires_a_feature_collection(content):
    with pytest.raises(IngestionParseError, match="FeatureCollection"):
        list(parse_geojson(content))


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{",
        b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},'
        b'"geometry":{"type":"Point","coordinates":[1,2]}}',
        b'{"type" 1}',
        b"{,}",
    ],
)
def test_parse_geojson_rejects_truncated_or_malformed_json(content):
    with pytest.raises(IngestionParseError, match="JSON invalide"):
        list(parse_geojson(content))


# REV-450 : bombe de décompression refusée avant toute extraction ou analyse,
# pour tout conteneur zip (KMZ, XLSX, zip) — inspection synchrone comme import.
def _zip_bomb(name: str = "doc.kml") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, b"\0" * (32 * 1024**2))
    return buf.getvalue()


@pytest.mark.parametrize(
    "call",
    [
        lambda b: parsers.list_layers(b, "bombe.kmz"),
        lambda b: parsers.list_layers(b, "bombe.zip"),
        lambda b: list(parsers.parse_kml(b)),
        parsers.list_xlsx_sheets,
        parsers.read_xlsx_header_fields,
        lambda b: list(parsers.parse_xlsx_sheet(b, None, parsers.GeometryMode(kind="none"))),
    ],
)
def test_zip_bomb_is_refused_before_parsing(call):
    bomb = _zip_bomb()
    assert len(bomb) < 100_000  # minuscule : 32 Mio de zéros
    with pytest.raises(parsers.IngestionParseError, match="décompressée"):
        call(bomb)


def test_zip_with_too_many_members_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i in range(10_001):
            z.writestr(f"f{i}", b"")
    with pytest.raises(parsers.IngestionParseError, match="fichiers"):
        parsers.list_xlsx_sheets(buf.getvalue())


def test_ordinary_compressible_zip_is_accepted_by_the_guard():
    # Contrôle positif : ratio élevé mais sous le plancher, ou gros mais peu compressé.
    assert parsers._check_zip_archive(_small_zip(b"\0" * 1024**2))
    assert parsers._check_zip_archive(_small_zip(os.urandom(20 * 1024**2)))


def _small_zip(data: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.bin", data)
    return buf.getvalue()


def test_parsers_split_by_format_into_small_modules():
    """Q04 : le module de parseurs (1194 lignes) est un paquet découpé par format ; aucun
    morceau ne redevient un fourre-tout, et `_BATCH_ROWS` n'est pas réexporté par le paquet
    (un monkeypatch de `parsers._BATCH_ROWS` serait silencieusement sans effet)."""
    from pathlib import Path

    from app.ingestion import parsers

    assert Path(parsers.__file__).name == "__init__.py"
    files = Path(parsers.__file__).parent.glob("*.py")
    sizes = {f.name: len(f.read_text().splitlines()) for f in files}
    assert len(sizes) >= 6 and max(sizes.values()) <= 400, sizes
    assert not hasattr(parsers, "_BATCH_ROWS")


# --- #322 : étendue WGS84, géométries vides, WKT invalide, membre crs GeoJSON ---------

_L93 = (652_000.0, 6_862_000.0)  # Paris en Lambert-93 (EPSG:2154)
_OUT_OF_WGS84 = "hors de l'étendue WGS84"
_WKT = GeometryMode(kind="wkt", wkt_field="wkt")


def _pt(x, y):
    return {"type": "Point", "coordinates": [x, y]}


def _l93_of(lon, lat):
    import pyproj

    return pyproj.Transformer.from_crs(4326, 2154, always_xy=True).transform(lon, lat)


def test_geojson_lambert93_labelled_wgs84_rejected_with_probable_crs():
    with pytest.raises(IngestionParseError) as exc:
        list(parse_geojson(_fc(_pt(2.35, 48.85), _pt(*_L93))))
    msg = str(exc.value)
    assert msg.startswith("feature 1 : ") and _OUT_OF_WGS84 in msg
    assert "Lambert-93 (EPSG:2154)" in msg and "EPSG:4326" in msg


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": []},
        {"type": "LineString", "coordinates": []},
        {"type": "Polygon", "coordinates": []},
        {"type": "MultiPolygon", "coordinates": []},
        {"type": "GeometryCollection", "geometries": []},
    ],
)
def test_geojson_empty_geometry_rejected(geometry):
    with pytest.raises(IngestionParseError, match="feature 0 : géométrie vide"):
        list(parse_geojson(_fc(geometry)))


@pytest.mark.parametrize(
    "geometry",
    [
        _pt(180, 90),
        _pt(-180, -90),
        {"type": "LineString", "coordinates": [[179.5, 10], [180, 10]]},
        {"type": "LineString", "coordinates": [[-180, -10], [-179.5, -10]]},
        {"type": "MultiLineString", "coordinates": [[[170, 0], [180, 0]], [[-180, 0], [-170, 0]]]},
        {
            "type": "Polygon",
            "coordinates": [[[-180, -90], [180, -90], [180, 90], [-180, 90], [-180, -90]]],
        },
    ],
)
def test_geojson_bounds_inclusive_and_antimeridian_accepted(geometry):
    assert len(list(parse_geojson(_fc(geometry)))) == 1


@pytest.mark.parametrize(
    "x, y", [(180.000001, 0), (-180.000001, 0), (0, 90.000001), (0, -90.000001)]
)
def test_geojson_just_outside_bounds_rejected(x, y):
    with pytest.raises(IngestionParseError, match=_OUT_OF_WGS84):
        list(parse_geojson(_fc(_pt(x, y))))


def test_geojson_swapped_lat_lon_hint():
    with pytest.raises(IngestionParseError, match="inversées"):
        list(parse_geojson(_fc(_pt(48.85, 120.0))))


def test_geojson_web_mercator_hint():
    with pytest.raises(IngestionParseError, match="EPSG:3857"):
        list(parse_geojson(_fc(_pt(-8_238_310.0, 4_970_072.0))))  # New York, EPSG:3857


def _fc_crs(crs, *geoms, crs_last=False):
    fc = {"type": "FeatureCollection"}
    feats = [{"type": "Feature", "properties": {}, "geometry": g} for g in geoms]
    if crs_last:
        fc["features"], fc["crs"] = feats, crs
    else:
        fc["crs"], fc["features"] = crs, feats
    return json.dumps(fc).encode()


def _named(name):
    return {"type": "name", "properties": {"name": name}}


@pytest.mark.parametrize("name", ["urn:ogc:def:crs:EPSG::2154", "EPSG:2154"])
def test_geojson_declared_crs_member_is_reprojected(name):
    ((geom, _),) = parse_geojson(_fc_crs(_named(name), _pt(*_l93_of(2.35, 48.85))))
    assert (geom.x, geom.y) == pytest.approx((2.35, 48.85), abs=1e-6)


@pytest.mark.parametrize(
    "crs",
    [
        _named("urn:ogc:def:crs:OGC:1.3:CRS84"),
        _named("urn:ogc:def:crs:EPSG::4326"),
        _named("EPSG:4326"),
        None,
    ],
)
def test_geojson_wgs84_crs_member_keeps_lon_lat_order(crs):
    ((geom, _),) = parse_geojson(_fc_crs(crs, _pt(2.35, 48.85)))
    assert (geom.x, geom.y) == (2.35, 48.85)


def test_geojson_declared_crs_after_features_is_still_honoured():
    # crs projeté placé après features, coordonnées petites (dans les bornes) : sans
    # garde, elles entreraient telles quelles comme des degrés.
    with pytest.raises(IngestionParseError, match="crs.*avant.*features"):
        list(parse_geojson(_fc_crs(_named("EPSG:2154"), _pt(10.0, 10.0), crs_last=True)))


@pytest.mark.parametrize(
    "crs",
    [
        _named("EPSG:999999"),
        {"type": "link", "properties": {"href": "http://x/crs", "type": "proj4"}},
        "EPSG:2154",
    ],
)
def test_geojson_unrecognised_crs_member_rejected(crs):
    with pytest.raises(IngestionParseError, match="CRS"):
        list(parse_geojson(_fc_crs(crs, _pt(2.35, 48.85))))


def _wkt_csv(*wkts):
    return b"wkt,nom\n" + b"".join(json.dumps(w).encode() + b",a\n" for w in wkts)


@pytest.mark.parametrize(
    "wkt", ["POINT EMPTY", "POLYGON EMPTY", "GEOMETRYCOLLECTION EMPTY", "MULTIPOINT EMPTY"]
)
def test_wkt_empty_geometry_rejected_with_line(wkt):
    with pytest.raises(IngestionParseError, match=r"ligne 2 : .*géométrie vide"):
        list(parse_csv_latlon(_wkt_csv("POINT (1 1)", wkt), _WKT))


def test_wkt_bowtie_repaired_like_geojson():
    ((geom, _),) = parse_csv_latlon(_wkt_csv("POLYGON ((0 0, 2 2, 2 0, 0 2, 0 0))"), _WKT)
    assert geom.is_valid and geom.area == pytest.approx(2.0)


def test_wkt_lambert93_rejected_with_probable_crs():
    with pytest.raises(IngestionParseError, match=r"ligne 1 : .*Lambert-93 \(EPSG:2154\)"):
        list(parse_csv_latlon(_wkt_csv(f"POINT ({_L93[0]} {_L93[1]})"), _WKT))


def test_wkt_bounds_inclusive_accepted():
    rows = list(parse_csv_latlon(_wkt_csv("POINT (180 90)", "LINESTRING (-180 -90, 180 90)"), _WKT))
    assert len(rows) == 2


def test_jsonlines_wkt_empty_rejected():
    data = b'{"wkt": "POINT (1 1)"}\n{"wkt": "POINT EMPTY"}\n'
    with pytest.raises(IngestionParseError, match=r"ligne 2 : .*géométrie vide"):
        list(parse_jsonlines(data, _WKT))


@pytest.mark.parametrize("lat, lon", [("90", "180"), ("-90", "-180"), ("0", "180"), ("90", "0")])
def test_latlon_bounds_inclusive_accepted(lat, lon):
    rows = list(parse_csv_latlon(f"lat,lon\n{lat},{lon}\n".encode(), GeometryMode(kind="latlon")))
    assert len(rows) == 1


def test_gpkg_lambert93_declared_wgs84_rejected(tmp_path):
    content = _gpkg_bytes(tmp_path, crs="EPSG:4326", points=[(2.35, 48.85), _L93])
    with pytest.raises(IngestionParseError, match=r"entité 1 : .*Lambert-93"):
        list(parse_gpkg(content, "entites"))


def test_shapefile_prj_wgs84_with_projected_coords_rejected(tmp_path):
    shp = tmp_path / "faux.shp"
    pyogrio_write(
        str(shp),
        geometry=shapely.to_wkb(np.array([Point(*_L93)], dtype=object)),
        field_data=[np.array(["A"], dtype=object)],
        fields=["nom"],
        geometry_type="Point",
        crs="EPSG:4326",
    )
    zip_path = tmp_path / "faux.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        for p in tmp_path.glob("faux.*"):
            if p.suffix != ".zip":
                z.write(p, arcname=p.name)
    with pytest.raises(IngestionParseError, match=_OUT_OF_WGS84):
        list(parse_shapefile_zip(zip_path.read_bytes()))


def test_gpkg_empty_geometry_rejected(tmp_path):
    path = tmp_path / "vide.gpkg"
    pyogrio_write(
        str(path),
        geometry=shapely.to_wkb(np.array([Point(1, 1), shapely.from_wkt("POINT EMPTY")])),
        field_data=[np.array(["A", "B"], dtype=object)],
        fields=["nom"],
        layer="entites",
        geometry_type="Point",
        crs="EPSG:4326",
    )
    with pytest.raises(IngestionParseError, match="entité 1 : géométrie vide"):
        list(parse_gpkg(path.read_bytes(), "entites"))


def test_kml_out_of_range_coordinates_rejected():
    with pytest.raises(IngestionParseError, match=_OUT_OF_WGS84):
        list(parse_kml(_kml_bytes(lon=_L93[0], lat=_L93[1])))


def test_geoparquet_lambert93_labelled_wgs84_rejected(tmp_path):
    import geopandas as gpd

    path = tmp_path / "faux.parquet"
    gpd.GeoDataFrame({"n": [1]}, geometry=[Point(*_L93)], crs="EPSG:4326").to_parquet(path)
    with pytest.raises(IngestionParseError, match=r"entité 0 : .*Lambert-93"):
        list(parse_geoparquet(path.read_bytes()))


def test_geoparquet_empty_geometry_rejected(tmp_path):
    import geopandas as gpd

    path = tmp_path / "vide.parquet"
    gdf = gpd.GeoDataFrame(
        {"n": [1, 2]}, geometry=[Point(1, 1), shapely.from_wkt("POINT EMPTY")], crs="EPSG:4326"
    )
    gdf.to_parquet(path)
    with pytest.raises(IngestionParseError, match="entité 1 : géométrie vide"):
        list(parse_geoparquet(path.read_bytes()))


def test_rename_reserved_property_keys_ignores_case():
    from app.ingestion.parsers import _rename_reserved_property_keys

    assert _rename_reserved_property_keys({"ID": 1, "Geom": 2}, "kml") == {
        "kml_ID": 1,
        "kml_Geom": 2,
    }
