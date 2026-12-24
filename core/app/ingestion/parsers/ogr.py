# SPDX-License-Identifier: Apache-2.0
"""Formats lus par GDAL/pyogrio (GeoPackage, FlatGeobuf, Shapefile/FileGDB zippés,
DXF/DGN, KML/KMZ, GML), lecture par fenêtres, reprojection vers WGS84 (grille NTF)."""

import warnings
from collections.abc import Iterator

import pyogrio
import pyproj
import shapely
from pyogrio.errors import DataLayerError, DataSourceError
from pyproj.exceptions import ProjError
from pyproj.transformer import TransformerGroup
from shapely.errors import ShapelyError
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform

from app.ingestion.parsers import base
from app.ingestion.parsers.archive import _temp_file, _zip_dataset_path
from app.ingestion.parsers.base import (
    _UNREADABLE,
    _WGS84,
    IngestionParseError,
    LayerInfo,
    Source,
    _head,
    _native_value,
    _rename_reserved_property_keys,
    _repair_geometry,
)

# T03 (fuzzing) : pyogrio décode les noms de champs/couches selon le .cpg du Shapefile ;
# un octet hors de cet encodage lève UnicodeDecodeError, pas une erreur OGR. Un .prj non
# UTF-8 fait lever UnboundLocalError à pyogrio 0.13 (_io.pyx, lecture du WKT du CRS).
_OGR_ERRORS = (DataSourceError, DataLayerError, UnicodeDecodeError, UnboundLocalError)


_NTF_GEODETIC = {4275, 4807}  # NTF, NTF (Paris)


def _is_ntf(crs: pyproj.CRS) -> bool:
    geodetic = crs.geodetic_crs
    return geodetic is not None and geodetic.to_epsg() in _NTF_GEODETIC


def _ntf_transform(src: pyproj.CRS):
    """AUD-127 : NTF -> RGF93 exige la grille IGN fr_ign_gr3df97a.tif. Sans elle, PROJ
    retombe en silence sur un Helmert (~2 m vers 4326) ou un « ballpark » (vers 4171) :
    on exige la grille vers RGF93 v1 (EPSG:4171), puis RGF93 -> WGS84."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # pyproj avertit quand une grille manque
        group = TransformerGroup(src, 4171, always_xy=True)
    if not group.best_available or not group.transformers:
        raise IngestionParseError(
            "Données en NTF : grille IGN fr_ign_gr3df97a.tif absente de l'installation PROJ, "
            "transformation métrique impossible (python -m pyproj sync --file fr_ign_gr3df97a.tif)"
        )
    to_rgf93 = group.transformers[0]
    to_wgs84 = pyproj.Transformer.from_crs(4171, _WGS84, always_xy=True)

    def transform(x, y, z=None):
        lon, lat = to_rgf93.transform(x, y)
        return to_wgs84.transform(lon, lat)

    return transform


def _crs_transform(crs: str | None):
    try:
        src = pyproj.CRS.from_user_input(crs)
    except ProjError as exc:
        raise IngestionParseError(f"CRS manquant ou non reconnu : {crs!r}") from exc
    if src.equals(_WGS84, ignore_axis_order=True):  # CRS84 compris (always_xy plus bas)
        return None
    if _is_ntf(src):
        return _ntf_transform(src)
    try:
        transformer = pyproj.Transformer.from_crs(src, _WGS84, always_xy=True)
    except ProjError as exc:
        raise IngestionParseError(f"CRS non transformable vers WGS84 : {crs!r}") from exc
    return transformer.transform


def _read_features(
    path: str, layer_name: str | None, *, cad: bool = False
) -> Iterator[tuple[BaseGeometry, dict]]:
    """`cad` (DXF/DGN, sans CRS dans le fichier) : coordonnées lues en WGS84 si
    elles en respectent l'étendue, sinon refus (CRS requis) ; entités sans
    géométrie (textes, blocs) ignorées."""
    try:
        raw_layers = pyogrio.list_layers(path)
    except _OGR_ERRORS as exc:
        raise IngestionParseError(_UNREADABLE) from exc
    available = [str(name) for name, _geom_type in raw_layers]
    if layer_name is None:
        if len(available) != 1:
            raise IngestionParseError(
                f"plusieurs couches disponibles ({', '.join(available)}) — précisez layerName"
            )
        layer_name = available[0]
    elif layer_name not in available:
        raise IngestionParseError(
            f"couche '{layer_name}' introuvable — couches disponibles : {', '.join(available)}"
        )

    def _window(skip: int):
        try:
            # pyogrio/numpy émet un DeprecationWarning interne ("generic unit for
            # NumPy timedelta") sur des champs datetime NaT (rencontré en
            # pratique sur les champs begin/end du schéma KML par défaut) —
            # vérifié par exécution réelle (SP-56), quirk de la bibliothèque
            # tierce, sans rapport avec la validité des données lues.
            with warnings.catch_warnings():
                warnings.filterwarnings(
                    "ignore",
                    message=".*generic.*unit for NumPy timedelta.*",
                    category=DeprecationWarning,
                )
                return pyogrio.raw.read(
                    path,
                    layer=layer_name,
                    force_2d=True,
                    skip_features=skip,
                    max_features=base._BATCH_ROWS,
                )
        except _OGR_ERRORS as exc:
            raise IngestionParseError(f"couche '{layer_name}' illisible") from exc

    # AUD-014 : couche lue par fenêtres de `_BATCH_ROWS` entités (jamais entière en mémoire).
    meta, _index, geometry, field_data = _window(0)
    crs = meta["crs"] or ("EPSG:4326" if cad else None)
    transform = _crs_transform(crs)
    fields = list(meta["fields"])
    offset = 0
    while len(geometry):
        for k, wkb in enumerate(geometry):
            i = offset + k
            if wkb is None and cad:
                continue
            if wkb is None:
                raise IngestionParseError(f"entité {i} : géométrie manquante")
            try:
                geom = shapely.from_wkb(wkb)
            except ShapelyError as exc:
                raise IngestionParseError(f"entité {i} : géométrie invalide ({exc})") from exc
            if cad and not meta["crs"]:
                minx, miny, maxx, maxy = geom.bounds
                if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
                    raise IngestionParseError(
                        f"entité {i} : CRS absent et coordonnées hors étendue WGS84 "
                        "(CAO en repère local non supporté)"
                    )
            if transform is not None:
                geom = shapely_transform(transform, geom)
            geom = _repair_geometry(geom, f"entité {i}")
            properties = {f: _native_value(field_data[j][k]) for j, f in enumerate(fields)}
            yield geom, properties
        offset += len(geometry)
        if len(geometry) < base._BATCH_ROWS:
            break
        _meta, _index, geometry, field_data = _window(offset)


def parse_gpkg(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    with _temp_file(content, ".gpkg") as path:
        yield from _read_features(path, layer_name)


def parse_flatgeobuf(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    """AUD-143 : FlatGeobuf (une seule couche, lue par le driver GDAL/pyogrio)."""
    with _temp_file(content, ".fgb") as path:
        yield from _read_features(path, layer_name)


def parse_shapefile_zip(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    with _temp_file(content, ".zip") as path:
        yield from _read_features(_zip_dataset_path(path, content), layer_name)


def parse_filegdb_zip(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    """File Geodatabase (OpenFileGDB, lecture seule) : zip d'un dossier `X.gdb`."""
    with _temp_file(content, ".zip") as path:
        yield from _read_features(_zip_dataset_path(path, content, require_gdb=True), layer_name)


def parse_dxf(
    content: Source, layer_name: str | None = None
) -> Iterator[tuple[BaseGeometry, dict]]:
    with _temp_file(content, ".dxf") as path:
        for geom, props in _read_features(path, layer_name, cad=True):
            yield geom, _rename_reserved_property_keys(props, "dxf")


def parse_dgn(
    content: Source, layer_name: str | None = None
) -> Iterator[tuple[BaseGeometry, dict]]:
    """DGN v7 uniquement (le V8 n'a pas de driver libre)."""
    with _temp_file(content, ".dgn") as path:
        for geom, props in _read_features(path, layer_name, cad=True):
            yield geom, _rename_reserved_property_keys(props, "dgn")


def parse_kml(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    # Un .kmz est un zip contenant un doc.kml, mais GDAL/pyogrio le détecte
    # et le lit DIRECTEMENT sur l'extension .kmz elle-même — PAS de préfixe
    # /vsizip/ ici, contrairement à parse_shapefile_zip (.zip) : ce préfixe
    # casserait la lecture ("n'est pas un fichier kmz valide"), vérifié par
    # exécution réelle avant d'écrire ce code (spec SP-56 §Contexte). Le
    # suffixe temporaire distingue .kml/.kmz uniquement pour que GDAL
    # sélectionne le bon driver depuis l'extension.
    suffix = ".kmz" if _looks_like_zip(content) else ".kml"
    with _temp_file(content, suffix) as path:
        for geom, props in _read_features(path, layer_name):
            yield geom, _rename_reserved_property_keys(props, "kml")


def _looks_like_zip(content: Source) -> bool:
    return _head(content, 2) == b"PK"


# Vérifié empiriquement sur archsites.gml (EPSG:26713, driver GML de GDAL) :
# contrairement à KML, ce driver n'expose PAS de champ "id" — l'attribut
# gml:id du Placemark est déjà nommé "gml_id" en sortie de
# pyogrio.raw.read()/read_info() (champs observés : gml_id, lowerCorner,
# upperCorner, cat, str1 — pas de préfixe de namespace "og:"). Aucune
# collision avec la colonne "id" (PK serial) de run_import : le renommage
# _rename_reserved_property_keys ci-dessous est appliqué par défense en
# profondeur (une autre source GML pourrait légitimement porter un champ
# "id"), sans effet réel sur ce fixture.
def parse_gml(
    content: Source,
    layer_name: str | None = None,
) -> Iterator[tuple[BaseGeometry, dict]]:
    """GML/INSPIRE traité exactement comme KML (GAP-29, §2.6 de la spec) :
    réutilisation brute de _read_features, aucune logique spécifique au
    schéma INSPIRE. Pas de variante zip (contrairement à KML/KMZ) — un seul
    suffixe possible."""
    with _temp_file(content, ".gml") as path:
        for geom, props in _read_features(path, layer_name):
            yield geom, _rename_reserved_property_keys(props, "gml")


def list_layers(content: Source, filename: str) -> list[LayerInfo]:
    lower = filename.lower()
    if lower.endswith(".gpkg"):
        suffix, wrap = ".gpkg", (lambda p: p)
    elif lower.endswith(".fgb"):
        suffix, wrap = ".fgb", (lambda p: p)
    elif lower.endswith(".zip"):
        suffix, wrap = ".zip", None
    elif lower.endswith((".dxf", ".dgn")):
        suffix, wrap = (".dxf" if lower.endswith(".dxf") else ".dgn"), (lambda p: p)
    elif lower.endswith((".kml", ".kmz", ".gml")):
        # Identité : PAS le wrap /vsizip/ de la branche .zip ci-dessus, cf.
        # parse_kml/parse_gml — un .kmz ou un .gml se lit tel quel.
        #
        # Trois littéraux explicites, et non `lower[lower.rfind("."):]` comme
        # auparavant : le résultat était en pratique toujours ".kml", ".kmz"
        # ou ".gml" (le dernier point est forcément celui de l'extension,
        # puisque cette branche est gardée par endswith), donc non
        # exploitable — mais c'était un flux « nom de fichier fourni par
        # l'appelant → chemin du système de fichiers » que rien dans le code
        # ne bornait, et que CodeQL signalait à juste titre comme
        # py/path-injection. Même forme que parse_kml/parse_gml ci-dessus.
        if lower.endswith(".kmz"):
            suffix = ".kmz"
        elif lower.endswith(".gml"):
            suffix = ".gml"
        else:
            suffix = ".kml"
        wrap = lambda p: p  # noqa: E731 — cohérent avec la forme déjà en vigueur ici
    else:
        raise ValueError(f"format non concerné par l'inspection : {filename}")
    with _temp_file(content, suffix) as tmp_path:
        path = _zip_dataset_path(tmp_path, content) if wrap is None else wrap(tmp_path)
        try:
            raw_layers = pyogrio.list_layers(path)
        except _OGR_ERRORS as exc:
            raise IngestionParseError(_UNREADABLE) from exc
        layers = []
        for name, _geom_type in raw_layers:
            try:
                info = pyogrio.read_info(path, layer=name)
            except _OGR_ERRORS as exc:
                raise IngestionParseError(f"couche '{name}' illisible") from exc
            layers.append(
                LayerInfo(
                    name=str(name),
                    feature_count=int(info["features"]),
                    geometry_type=str(info["geometry_type"] or "Unknown"),
                )
            )
        if not layers:
            raise IngestionParseError("aucune couche trouvée dans le fichier")
        return layers
