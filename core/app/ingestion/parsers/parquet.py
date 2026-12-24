# SPDX-License-Identifier: Apache-2.0
"""Parquet : GeoParquet 1.0 (lu par lots via geopandas) et Parquet tabulaire."""

import json
import math
from collections.abc import Iterator

import pyarrow.parquet
from geopandas.io.arrow import _arrow_to_geopandas
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform

from app.ingestion.parsers import base
from app.ingestion.parsers.archive import _temp_file
from app.ingestion.parsers.base import (
    GeometryMode,
    IngestionParseError,
    Source,
    _native_value,
    _repair_geometry,
    _resolve_latlon_mode_from_fields,
    extract_geometry,
)
from app.ingestion.parsers.ogr import _is_ntf, _ntf_transform

# pyarrow.lib.ArrowIOError hérite d'OSError, pas d'ArrowException (vérifié par
# exécution réelle — les deux hiérarchies divergent) : les deux sont
# nécessaires pour couvrir aussi bien un fichier tronqué/illisible qu'un
# fichier qui n'est structurellement pas un Parquet.
_PARQUET_ERRORS = (pyarrow.lib.ArrowException, OSError)


def parse_geoparquet(content: Source) -> Iterator[tuple[BaseGeometry, dict]]:
    # PAS pyogrio : pyogrio.list_drivers()["Parquet"] vaut None dans ce build
    # (aucun driver OGR Parquet) — vérifié par exécution réelle (spec SP-56
    # §3). geopandas.read_parquet() lit correctement un GeoParquet 1.0,
    # y compris celui produit par app.cdc.parquet_writer.write_geoparquet
    # (SP-11). Un seul fichier, pas de concept de couches multiples ici :
    # ce format ne passe jamais par list_layers()/l'étape d'inspection.
    with _temp_file(content, ".parquet") as path:
        # AUD-014 : lot par lot (`iter_batches`) au lieu d'un `read_parquet` + `iterrows` sur
        # toute la table ; les métadonnées `geo` du schéma suivent chaque lot (Table.from_batches).
        pf = pyarrow.parquet.ParquetFile(path)
        offset = 0
        for batch in pf.iter_batches(batch_size=base._BATCH_ROWS):
            gdf = _arrow_to_geopandas(pyarrow.Table.from_batches([batch]))
            transform = None
            if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
                if _is_ntf(gdf.crs):  # AUD-127 : même exigence de grille que _crs_transform
                    transform = _ntf_transform(gdf.crs)
                else:
                    gdf = gdf.to_crs(epsg=4326)
            geom_col = gdf.geometry.name
            for i, row in enumerate(gdf.itertuples(index=False, name=None), start=offset):
                row = dict(zip(gdf.columns, row, strict=True))
                geom = row[geom_col]
                # Une géométrie manquante revient de geopandas en NaN (float), pas None —
                # vérifié par exécution réelle (écart avec la spec SP-56 §3.1).
                if geom is None or (isinstance(geom, float) and math.isnan(geom)):
                    raise IngestionParseError(f"entité {i} : géométrie manquante")
                if transform is not None:
                    geom = shapely_transform(transform, geom)
                geom = _repair_geometry(geom, f"entité {i}")
                props = {k: _native_value(v) for k, v in row.items() if k != geom_col}
                yield geom, props
            offset += len(gdf)


def _is_geoparquet(path: str) -> bool:
    """Sniffe la clé "geo" des métadonnées Parquet (spec GeoParquet 1.0) —
    lit le footer via read_schema, jamais les données."""
    try:
        schema = pyarrow.parquet.read_schema(path)
    except _PARQUET_ERRORS as exc:
        raise IngestionParseError(f"fichier Parquet illisible : {exc}") from exc
    return b"geo" in (schema.metadata or {})


def _is_geoparquet_from_bytes(content: Source) -> bool:
    """Variante bytes de _is_geoparquet, pour tout appelant qui n'a pas déjà
    de fichier temporaire ouvert sur ce contenu — routes.py (POST
    /uploads/inspect) et, depuis la revue finale GAP-29 (M5), run_import
    lui-même : ce dernier ouvrait auparavant son propre fichier temporaire
    rien que pour le sniff puis appelait _is_geoparquet(path), alors que le
    parseur choisi ensuite (parse_geoparquet/parse_parquet_tabular) en
    rouvre de toute façon un second sur le même `content` — appeler
    directement cette fonction est identique en coût et plus simple (évite
    d'importer _is_geoparquet/_temp_file, privés à ce module, dans
    importer.py)."""
    with _temp_file(content, ".parquet") as path:
        return _is_geoparquet(path)


def parse_parquet_tabular(
    content: Source,
    mode: GeometryMode,
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    with _temp_file(content, ".parquet") as path:
        try:
            pf = pyarrow.parquet.ParquetFile(path)
            # Auto-détection lat/lon résolue une fois, contre le schéma (mêmes noms que
            # read_parquet_header_fields), AVANT la boucle par ligne (revue finale GAP-29,
            # C1) ; lecture par lots (AUD-014) au lieu de read_table().to_pylist().
            effective_mode = _resolve_latlon_mode_from_fields(mode, list(pf.schema_arrow.names))
            for batch in pf.iter_batches(batch_size=10_000):
                for row in batch.to_pylist():
                    row = {
                        k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                        for k, v in row.items()
                    }
                    yield extract_geometry(row, effective_mode)
        except _PARQUET_ERRORS as exc:
            raise IngestionParseError(f"fichier Parquet illisible : {exc}") from exc


def read_parquet_header_fields(content: Source) -> list[str]:
    with _temp_file(content, ".parquet") as path:
        try:
            schema = pyarrow.parquet.read_schema(path)
        except _PARQUET_ERRORS as exc:
            raise IngestionParseError(f"fichier Parquet illisible : {exc}") from exc
        return list(schema.names)
