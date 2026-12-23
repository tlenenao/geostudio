# SPDX-License-Identifier: Apache-2.0
"""Parseurs GeoJSON, CSV+lat/lon (SP-6a) et GeoPackage/Shapefile zippé
(SP-6b, via pyogrio — wheels manylinux, GDAL/GEOS/PROJ embarqués, aucun
paquet système requis). Chaque parseur produit un flux (géométrie shapely,
propriétés) ; toute ligne/feature/entité invalide lève IngestionParseError
immédiatement (fail-fast) — pas d'import partiel silencieux. Les géométries
invalides réparables sont réparées (make_valid, AUD-129).

Q04 : paquet découpé par format (base, archive, text, xlsx, ogr, parquet, xml_generic).
Les réglages (`base._BATCH_ROWS`) ne sont pas réexportés : un monkeypatch vise le module
qui les lit."""

from app.ingestion.parsers.archive import _check_zip_archive, _temp_file
from app.ingestion.parsers.base import (
    EmptyImportError,
    GeometryMode,
    IngestionParseError,
    LayerInfo,
    Source,
    _head,
    _rename_reserved_property_keys,
    detect_lat_lon_fields,
    extract_geometry,
    sniff_delimiter,
)
from app.ingestion.parsers.ogr import (
    _crs_transform,
    list_layers,
    parse_dgn,
    parse_dxf,
    parse_filegdb_zip,
    parse_flatgeobuf,
    parse_gml,
    parse_gpkg,
    parse_kml,
    parse_shapefile_zip,
)
from app.ingestion.parsers.parquet import (
    _is_geoparquet,
    _is_geoparquet_from_bytes,
    parse_geoparquet,
    parse_parquet_tabular,
    read_parquet_header_fields,
)
from app.ingestion.parsers.text import (
    parse_csv_latlon,
    parse_geojson,
    parse_jsonlines,
    read_jsonlines_header_fields,
)
from app.ingestion.parsers.xlsx import (
    list_xlsx_sheets,
    parse_xlsx_sheet,
    read_xlsx_header_fields,
)
from app.ingestion.parsers.xml_generic import parse_xml_generic, read_xml_header_fields

__all__ = [
    "EmptyImportError",
    "GeometryMode",
    "IngestionParseError",
    "LayerInfo",
    "Source",
    "_check_zip_archive",
    "_crs_transform",
    "_head",
    "_is_geoparquet",
    "_is_geoparquet_from_bytes",
    "_rename_reserved_property_keys",
    "_temp_file",
    "detect_lat_lon_fields",
    "extract_geometry",
    "list_layers",
    "list_xlsx_sheets",
    "parse_csv_latlon",
    "parse_dgn",
    "parse_dxf",
    "parse_filegdb_zip",
    "parse_flatgeobuf",
    "parse_geojson",
    "parse_geoparquet",
    "parse_gml",
    "parse_gpkg",
    "parse_jsonlines",
    "parse_kml",
    "parse_parquet_tabular",
    "parse_shapefile_zip",
    "parse_xlsx_sheet",
    "parse_xml_generic",
    "read_jsonlines_header_fields",
    "read_parquet_header_fields",
    "read_xlsx_header_fields",
    "read_xml_header_fields",
    "sniff_delimiter",
]
