# SPDX-License-Identifier: Apache-2.0
"""Sérialisation d'export (SP-16a) : lignes attributaires (mode agrégé,
sans géométrie par construction) ou features GeoJSON (mode entités brutes)
vers CSV/XLSX/GeoJSON/GPKG. Fonctions pures, réutilisables telles quelles
par SP-16b (rapports planifiés) sans passer par un appel HTTP interne."""

import io
import json
import re
import tempfile
import unicodedata
from csv import DictWriter
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, TextIO
from uuid import UUID
from zoneinfo import ZoneInfo

import duckdb
from openpyxl import Workbook

from app.cell_safety import sanitize_cell
from app.settings import get_settings


def export_sync_max() -> int:
    """Au-delà (total exact), `export/items` répond 202 au lieu d'un fichier."""
    return get_settings().core_export_sync_max


def export_job_max(format: str | None = None) -> int:
    """Plafond d'entités d'un export asynchrone (413 / job `failed` au-delà).
    REV-324 : CSV/GeoJSON sont écrits en flux (125 Mo de pic à 500 000 entités,
    mesuré) → défaut relevé à 1 000 000 ; gpkg/xlsx restent en mémoire (200 000).
    `CORE_EXPORT_JOB_MAX`, s'il est posé, prime pour tous les formats."""
    default = "1000000" if format in ("csv", "geojson") else "200000"
    return get_settings().core_export_job_max or int(default)


EXPORT_MEDIA_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "geojson": "application/geo+json",
    "gpkg": "application/geopackage+sqlite3",
    "parquet": "application/vnd.apache.parquet",
    "fgb": "application/flatgeobuf",
    "pmtiles": "application/vnd.pmtiles",
}


def _json_default(value: object) -> str | None:
    """Encodeur de repli pour json.dumps() sur des properties issues de psycopg
    brut (contrairement à GET /collections/{id}/items, protégé par
    jsonable_encoder de FastAPI) : date/datetime/time -> isoformat,
    Decimal/UUID -> str, bytes/memoryview -> None (binaire non représentable
    en JSON/GeoJSON)."""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return None
    raise TypeError(f"unserializable value of type {type(value).__name__}")


def _xlsx_cell_value(value: object, tz: str | None = None) -> object:
    """Coercition avant écriture d'une cellule (rows_to_xlsx) : openpyxl gère
    nativement str/int/float/bool/None/date/Decimal/datetime naïf, mais
    rejette les datetime tz-aware, les dict/list/tuple, et — comme colonnes
    Postgres uuid/bytea remontées brutes par psycopg — UUID et bytes/
    memoryview (mêmes choix de coercition que _json_default ci-dessus)."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        # AUD-115 : heure murale du fuseau de l'utilisateur (UTC par défaut), sans tzinfo.
        return value.astimezone(ZoneInfo(tz or "UTC")).replace(tzinfo=None)
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, default=str)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return None
    return sanitize_cell(value)


def export_filename(title: str, *, format: str, tz: str | None = None) -> str:
    normalized = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower() or "export"
    stamp = datetime.now(ZoneInfo(tz or "UTC")).strftime("%Y%m%d-%H%M%S")
    return f"{slug}-{stamp}.{format}"


def rows_to_csv(rows: list[dict[str, Any]], columns: list[str] | None = None) -> bytes:
    # P25.09 : sans ligne, l'en-tête reste écrit si `columns` est connu.
    fields = list(rows[0].keys()) if rows else list(columns or [])
    if not fields:
        return b""
    buf = StringIO()
    writer = DictWriter(buf, fieldnames=fields)
    writer.writerow({f: sanitize_cell(f) for f in fields})
    writer.writerows({k: sanitize_cell(v) for k, v in row.items()} for row in rows)
    return buf.getvalue().encode("utf-8")


def rows_to_xlsx(
    rows: list[dict[str, Any]], columns: list[str] | None = None, tz: str | None = None
) -> bytes:
    # write_only : flux de lignes, pas tout le classeur en mémoire (export 10^5 lignes).
    wb = Workbook(write_only=True)
    ws = wb.create_sheet()
    headers = list(rows[0].keys()) if rows else list(columns or [])
    if headers:
        ws.append([sanitize_cell(h) for h in headers])
        for row in rows:
            ws.append([_xlsx_cell_value(row.get(h), tz) for h in headers])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def rows_to_format(
    rows: list[dict[str, Any]],
    *,
    format: str,
    columns: list[str] | None = None,
    tz: str | None = None,
) -> bytes:
    if format == "csv":
        return rows_to_csv(rows, columns)
    if format == "xlsx":
        return rows_to_xlsx(rows, columns, tz)
    raise ValueError(f"unsupported row format '{format}'")


def features_to_geojson(features: list[dict[str, Any]]) -> bytes:
    return json.dumps(
        {"type": "FeatureCollection", "features": features},
        default=_json_default,
    ).encode("utf-8")


def _with_id_property(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """#334 : la clé primaire n'est portée que par l'`id` top-level (exclue des
    properties, cf. features.repository._row_to_feature) ; hors GeoJSON, chaque format
    ne garde que les properties. On la copie donc en PREMIÈRE propriété : `id`, ou
    `feature_id` (puis `feature_id_2`…) si une propriété — jamais la clé — porte déjà
    ce nom. L'`id` top-level est retiré (GDAL en ferait un FID ou un champ en doublon)."""
    if not any(f.get("id") is not None for f in features):
        return features
    taken = {k for f in features for k in (f.get("properties") or {})}
    key, n = "id", 1
    while key in taken:
        n += 1
        key = "feature_id" if n == 2 else f"feature_id_{n - 1}"
    return [
        {
            **{k: v for k, v in f.items() if k != "id"},
            "properties": {key: f.get("id"), **(f.get("properties") or {})},
        }
        for f in features
    ]


def features_to_gpkg(features: list[dict[str, Any]], conn: duckdb.DuckDBPyConnection) -> bytes:
    features = _with_id_property(features)
    with tempfile.TemporaryDirectory(prefix="gs-export-") as scratch_dir:
        in_path = Path(scratch_dir) / "in.geojson"
        out_path = Path(scratch_dir) / "out.gpkg"
        in_path.write_text(
            json.dumps({"type": "FeatureCollection", "features": features}, default=_json_default),
        )
        conn.execute(f"CREATE TABLE t AS SELECT * FROM ST_Read('{in_path}')")
        conn.execute("ALTER TABLE t DROP COLUMN IF EXISTS OGC_FID")  # absent si `id` entier
        conn.execute(f"COPY t TO '{out_path}' WITH (FORMAT GDAL, DRIVER 'GPKG', SRS 'EPSG:4326')")
        return out_path.read_bytes()


def _frame(features: list[dict[str, Any]]) -> Any:  # GeoDataFrame (geopandas sans stubs)
    import geopandas as gpd

    clean = json.loads(json.dumps(_with_id_property(features), default=_json_default))
    if not clean:  # from_features([]) n'a pas de colonne géométrie : CRS impossible
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    return gpd.GeoDataFrame.from_features(clean, crs="EPSG:4326")


def features_to_geoparquet(features: list[dict[str, Any]]) -> bytes:
    """GEO-09 : geopandas -> métadonnée GeoParquet `geo` (comme le lac)."""
    buf = io.BytesIO()
    _frame(features).to_parquet(buf, index=False)
    return buf.getvalue()


def features_to_flatgeobuf(features: list[dict[str, Any]]) -> bytes:
    with tempfile.TemporaryDirectory(prefix="gs-export-") as scratch_dir:
        out = Path(scratch_dir) / "out.fgb"
        frame = _frame(features)
        # FlatGeobuf refuse une géométrie nulle ou vide avec l'index spatial : on le coupe alors.
        has_null = bool((frame.geometry.isna() | frame.geometry.is_empty).any())
        frame.to_file(
            out,
            driver="FlatGeobuf",
            engine="pyogrio",
            **({"SPATIAL_INDEX": "NO"} if has_null else {}),
        )
        return out.read_bytes()


class NoGeometryToTileError(ValueError):
    """E06 : rien à tuiler (sélection vide ou sans géométrie) ; GDAL refuse un PMTiles vide."""


# ponytail: zoom 0-12 figé (MapLibre surzoome au-delà) ; un réglage par export si on en a besoin.
_PMTILES_MAX_ZOOM = 12


def features_to_pmtiles(features: list[dict[str, Any]]) -> bytes:
    """E06 : tuiles vectorielles MVT en PMTiles v3 (driver GDAL, reprojeté en 3857),
    une couche `features` ; les entités sans géométrie n'ont pas de tuile."""
    with_geometry = [f for f in features if f.get("geometry")]
    frame = _frame(with_geometry) if with_geometry else None
    if frame is None or bool((frame.geometry.isna() | frame.geometry.is_empty).all()):
        raise NoGeometryToTileError("no geometry to tile, refine your filters")
    with tempfile.TemporaryDirectory(prefix="gs-export-") as scratch_dir:
        out = Path(scratch_dir) / "out.pmtiles"
        frame.to_file(
            out,
            driver="PMTiles",
            engine="pyogrio",
            layer="features",
            MINZOOM=0,
            MAXZOOM=_PMTILES_MAX_ZOOM,
        )
        return out.read_bytes()


class StreamingFeatureWriter:
    """REV-324 : écrit CSV / GeoJSON page par page dans un fichier ouvert en texte
    (mémoire O(page)). Équivalent à `features_to_format` ; `with_geometry` (la
    collection a une colonne géométrie) fixe la colonne WKT dès l'en-tête, même si la
    1re page n'a aucune géométrie. Le nom (`geometry`/`geometry_wkt`) est décidé sur la 1re page."""

    def __init__(self, fh: TextIO, *, format: str, with_geometry: bool = False) -> None:
        if format not in ("csv", "geojson"):
            raise ValueError(f"unsupported streaming format '{format}'")
        self._fh, self._format, self._with_geometry = fh, format, with_geometry
        self._n = 0
        self._csv: Any = None
        if format == "geojson":
            fh.write('{"type": "FeatureCollection", "features": [')

    def write(self, features: list[dict[str, Any]]) -> None:
        if not features:
            return
        if self._format == "geojson":
            for f in features:
                self._fh.write((", " if self._n else "") + json.dumps(f, default=_json_default))
                self._n += 1
            return
        rows = _rows_with_wkt(features, force=self._with_geometry)
        if self._csv is None:
            fields = list(rows[0].keys())
            self._csv = DictWriter(self._fh, fieldnames=fields, extrasaction="ignore")
            self._csv.writerow({f: sanitize_cell(f) for f in fields})
        self._csv.writerows({k: sanitize_cell(v) for k, v in row.items()} for row in rows)
        self._n += len(rows)

    def close(self) -> None:
        if self._format == "geojson":
            self._fh.write("]}")


def _rows_with_wkt(features: list[dict[str, Any]], force: bool = False) -> list[dict[str, Any]]:
    """P29.07 : CSV/XLSX portent la géométrie en WKT (colonne `geometry`, ou
    `geometry_wkt` si une propriété porte déjà ce nom) au lieu de la perdre ; #334 : la
    clé primaire en première colonne (`_with_id_property`)."""
    from shapely.geometry import shape

    features = _with_id_property(features)
    if not force and not any(f.get("geometry") for f in features):
        return [f.get("properties") or {} for f in features]
    taken = any("geometry" in (f.get("properties") or {}) for f in features)
    key = "geometry_wkt" if taken else "geometry"
    return [
        {
            **(f.get("properties") or {}),
            key: shape(f["geometry"]).wkt if f.get("geometry") else None,
        }
        for f in features
    ]


def features_to_format(
    features: list[dict[str, Any]], *, format: str, conn: duckdb.DuckDBPyConnection | None = None
) -> bytes:
    if format in ("csv", "xlsx"):
        return rows_to_format(_rows_with_wkt(features), format=format)
    if format == "geojson":
        return features_to_geojson(features)
    if format == "gpkg":
        assert conn is not None, "features_to_format(format='gpkg') requires a duckdb connection"
        return features_to_gpkg(features, conn)
    if format == "parquet":
        return features_to_geoparquet(features)
    if format == "fgb":
        return features_to_flatgeobuf(features)
    if format == "pmtiles":
        return features_to_pmtiles(features)
    raise ValueError(f"unsupported feature format '{format}'")
