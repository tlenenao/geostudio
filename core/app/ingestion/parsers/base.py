# SPDX-License-Identifier: Apache-2.0
"""Socle commun des parseurs : erreurs, source (octets ou chemin), réparation de
géométrie, mode de géométrie (lat/lon, WKT), noms réservés, valeurs natives."""

import io
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal

import numpy as np
import pyproj
import shapely
from shapely.errors import ShapelyError
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union


class IngestionParseError(Exception):
    """Message affiché tel quel comme ingestion_jobs.error_message."""


class EmptyImportError(IngestionParseError):
    """Le fichier ne contient aucune entité."""


# DATA-17 : un fichier à importer arrive en octets (inspection, tests) ou en chemin sur
# le disque du worker (import), jamais chargé en mémoire dans ce second cas.
Source = bytes | Path


def _head(src: Source, n: int = 4096) -> bytes:
    if isinstance(src, Path):
        with src.open("rb") as f:
            return f.read(n)
    return src[:n]


def _size(src: Source) -> int:
    return src.stat().st_size if isinstance(src, Path) else len(src)


def _binary(src: Source) -> IO[bytes]:
    """Flux binaire à fermer par l'appelant (`with`)."""
    return src.open("rb") if isinstance(src, Path) else io.BytesIO(src)


def _open_text(src: Source) -> IO[str]:
    """Texte UTF-8 (BOM toléré) ligne à ligne, depuis un fichier ou des octets."""
    if isinstance(src, Path):
        return src.open(encoding="utf-8-sig", newline="")
    return io.StringIO(src.decode("utf-8-sig"), newline="")


_DIM = {
    "Point": 0,
    "MultiPoint": 0,
    "LineString": 1,
    "MultiLineString": 1,
    "Polygon": 2,
    "MultiPolygon": 2,
}


def _repair_geometry(geom: BaseGeometry, where: str) -> BaseGeometry:
    """AUD-129 : une géométrie invalide (nœud papillon, auto-intersection) est réparée
    par make_valid au lieu de faire échouer tout le fichier. make_valid peut renvoyer une
    GeometryCollection mêlant dimensions : on ne garde que les parties de la dimension
    d'origine. Résultat vide/dégénéré -> rejet explicite (pas de perte silencieuse).
    #322 : point de contrôle commun à tous les formats (GeoJSON, WKT, GDAL, GeoParquet),
    appelé APRÈS toute reprojection d'un CRS déclaré : géométrie vide ou hors de l'étendue
    WGS84 refusée (jamais de reprojection devinée)."""
    _require_finite(geom, where)
    if geom.is_empty:
        raise IngestionParseError(f"{where} : géométrie vide")
    _require_wgs84_extent(geom, where)
    if geom.is_valid:
        return geom
    dim = _DIM.get(geom.geom_type, 0)
    fixed = shapely.make_valid(geom)
    if fixed.geom_type == "GeometryCollection":
        parts = [p for p in shapely.get_parts(fixed) if _DIM.get(p.geom_type, 0) == dim]
        fixed = unary_union(parts) if parts else fixed
    if fixed.is_empty or _DIM.get(fixed.geom_type, 0) != dim or not fixed.is_valid:
        raise IngestionParseError(f"{where} : géométrie invalide")
    return fixed


def _require_finite(geom: BaseGeometry, where: str) -> None:
    """T03 (fuzzing) : NaN/Infinity (littéraux JSON, `1e999`, WKT `nan`, GPX `lat="nan"`)
    font lever make_valid (GEOSException, hors d'IngestionParseError) ou, en WKT, entreraient
    tels quels en base. Refus explicite avant toute opération GEOS."""
    if not np.isfinite(shapely.get_coordinates(geom)).all():  # Z abandonné (force_2d)
        raise IngestionParseError(f"{where} : coordonnées non finies (NaN ou infini)")


def _probable_crs(minx: float, miny: float, maxx: float, maxy: float) -> str:
    """Indice affiché seulement : la donnée n'est jamais reprojetée sur cette base."""
    if -90 <= minx <= maxx <= 90 and -180 <= miny <= maxy <= 180:
        return "longitude et latitude probablement inversées (attendu : longitude, latitude)"
    if 0 <= minx <= maxx <= 1_300_000 and 6_000_000 <= miny <= maxy <= 7_200_000:
        return (
            "valeurs en mètres, probablement Lambert-93 (EPSG:2154), "
            "ou un autre CRS projeté, non déclaré"
        )
    if max(abs(minx), abs(maxx), abs(miny), abs(maxy)) <= 20_100_000:
        return (
            "valeurs en mètres, probablement un CRS projeté non déclaré "
            "(EPSG:3857 Web Mercator, UTM…)"
        )
    return "CRS source probablement non déclaré"


def _require_wgs84_extent(geom: BaseGeometry, where: str) -> None:
    """#322 : la colonne cible est geometry(…, 4326) et PostGIS y accepte n'importe quelle
    valeur ; un export en coordonnées projetées étiqueté WGS84 entrerait sans bruit."""
    minx, miny, maxx, maxy = geom.bounds
    if -180 <= minx and maxx <= 180 and -90 <= miny and maxy <= 90:
        return
    raise IngestionParseError(
        f"{where} : coordonnées hors de l'étendue WGS84 (longitude [-180, 180], "
        f"latitude [-90, 90]), emprise ({minx:g}, {miny:g}) – ({maxx:g}, {maxy:g}) : "
        f"{_probable_crs(minx, miny, maxx, maxy)}. Déclarez le CRS source (fichier .prj, "
        "membre « crs » du GeoJSON) ou reprojetez les données en EPSG:4326 avant l'import"
    )


_LAT_NAMES = {"lat", "latitude", "y"}
_LON_NAMES = {"lon", "lng", "longitude", "x"}
_WGS84 = pyproj.CRS.from_epsg(4326)


# Message GDAL brut volontairement écarté (chemin temporaire serveur, jargon).
_UNREADABLE = (
    "fichier illisible ou format non reconnu — vérifiez que le fichier n'est pas vide ni corrompu"
)


# AUD-014 : taille des fenêtres de lecture (OGR, Parquet) — borne la mémoire, pas le résultat.
_BATCH_ROWS = 10_000


def detect_lat_lon_fields(fieldnames: list[str]) -> tuple[str, str] | None:
    by_lower = {name.lower(): name for name in fieldnames}
    lat = next((by_lower[n] for n in _LAT_NAMES if n in by_lower), None)
    lon = next((by_lower[n] for n in _LON_NAMES if n in by_lower), None)
    if lat is None or lon is None:
        return None
    return lat, lon


@dataclass(frozen=True)
class GeometryMode:
    """Résolu une fois par import (jamais recalculé ligne à ligne) — kind
    fixe la stratégie, les champs optionnels portent les noms de colonnes
    déjà résolus (auto-détection ou choix explicite de l'utilisateur, faits
    en amont par l'appelant, jamais par extract_geometry elle-même)."""

    kind: Literal["latlon", "wkt", "none"]
    lat_field: str | None = None
    lon_field: str | None = None
    wkt_field: str | None = None


def _resolve_latlon_mode_from_fields(mode: GeometryMode, fieldnames: list[str]) -> GeometryMode:
    """Résout l'auto-détection lat/lon demandée par l'appelant (mode.kind ==
    "latlon" avec lat_field/lon_field absents, cas envoyé par le shell dès
    qu'il détecte lui-même des colonnes lat/lon-like et saute l'étape
    manuelle selecting-geometry) en un GeometryMode concret, via
    detect_lat_lon_fields sur `fieldnames`. Ne modifie rien pour un mode
    déjà résolu (lat_field/lon_field fournis) ni pour wkt/none — c'est le
    seul point de résolution, jamais fait par extract_geometry elle-même
    (cf. sa docstring). Partagé par parse_csv_latlon/parse_xlsx_sheet
    (revue finale GAP-29, C1) et par parse_jsonlines/parse_xml_generic/
    parse_parquet_tabular, qui n'avaient auparavant aucune étape de
    résolution — passaient le mode brut (lat_field=None) directement à
    extract_geometry, qui échouait alors sur toute ligne avec
    `IngestionParseError("lat/lon invalide ('None', 'None')")`."""
    if mode.kind == "latlon" and (mode.lat_field is None or mode.lon_field is None):
        detected = detect_lat_lon_fields(fieldnames)
        if detected is None:
            raise IngestionParseError(
                "colonnes lat/lon introuvables automatiquement — précisez-les"
            )
        lat_field, lon_field = detected
        return GeometryMode(kind="latlon", lat_field=lat_field, lon_field=lon_field)
    return mode


def _to_coord(raw) -> float:
    """Accepte la virgule décimale française ('48,85') ; refuse NaN/inf
    (float('nan') passerait sinon les bornes ci-dessous, comparaisons fausses)."""
    value = float(raw.replace(",", ".")) if isinstance(raw, str) else float(raw)
    if not math.isfinite(value):
        raise ValueError(raw)
    return value


def sniff_delimiter(text: str) -> str:
    """Séparateur CSV (',' ';' tab '|') deviné sur la ligne d'en-tête ;
    ',' par défaut. Même heuristique côté shell (ImportFileButton)."""
    # entre guillemets : un en-tête "Nom, Prénom";Age ne doit pas voter ','
    first = re.sub(r'"[^"]*"', "", text.split("\n", 1)[0])
    best = max(",;\t|", key=first.count)
    return best if first.count(best) else ","


def extract_geometry(row: dict, mode: GeometryMode) -> tuple[BaseGeometry | None, dict]:
    """Retourne (géométrie ou None, propriétés restantes — colonnes de
    géométrie retirées). Lève IngestionParseError sans contexte de ligne :
    l'appelant (qui seul connaît l'index de ligne) re-lève avec son propre
    contexte, cf. parse_csv_latlon/parse_xlsx_sheet."""
    if mode.kind == "none":
        return None, dict(row)
    if mode.kind == "latlon":
        raw_lat, raw_lon = row.get(mode.lat_field), row.get(mode.lon_field)
        try:
            lat, lon = _to_coord(raw_lat), _to_coord(raw_lon)
        except (TypeError, ValueError):
            raise IngestionParseError(f"lat/lon invalide ('{raw_lat}', '{raw_lon}')") from None
        if not -90.0 <= lat <= 90.0:
            raise IngestionParseError(f"latitude hors de [-90, 90] : '{raw_lat}'")
        if not -180.0 <= lon <= 180.0:
            raise IngestionParseError(f"longitude hors de [-180, 180] : '{raw_lon}'")
        rest = {k: v for k, v in row.items() if k not in (mode.lat_field, mode.lon_field)}
        return Point(lon, lat), rest
    # mode.kind == "wkt"
    raw_wkt = row.get(mode.wkt_field)
    if raw_wkt is None or (isinstance(raw_wkt, str) and raw_wkt.strip() == ""):
        raise IngestionParseError(f"WKT invalide ('{raw_wkt}') : valeur manquante")
    try:
        with np.errstate(over="ignore", invalid="ignore"):  # nan/1e999 : _require_finite
            geom = shapely.from_wkt(raw_wkt)
    except (ShapelyError, TypeError) as exc:
        raise IngestionParseError(f"WKT invalide ('{raw_wkt}') : {exc}") from exc
    geom = _repair_geometry(geom, f"WKT invalide ('{raw_wkt}')")
    rest = {k: v for k, v in row.items() if k != mode.wkt_field}
    return geom, rest


@dataclass
class LayerInfo:
    name: str
    feature_count: int
    geometry_type: str


def _native_value(value):
    if isinstance(value, np.ndarray | list | tuple):
        # champs multivalués (GML complexe : StringList/IntegerList) -> texte JSON
        return json.dumps([_native_value(v) for v in value], ensure_ascii=False)
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


# Le driver KML de GDAL impose un schéma de champs fixe sur TOUT Placemark,
# y compris un champ nommé "id" (l'attribut XML id="..." du Placemark, vide
# sinon) — vérifié par exécution réelle : même un KML minimal à un seul
# Placemark sans schéma personnalisé le produit. Ce nom entre en collision
# avec la colonne "id" (clé primaire serial) que run_import pose sur toute
# table importée ; sans renommage, TOUT import KML échouerait à la création
# de table ("column id specified more than once"), pas seulement un cas
# limite de nommage utilisateur. Renommé plutôt que supprimé pour ne pas
# perdre l'attribut id du Placemark quand il est renseigné.
_RESERVED_PROPERTY_NAMES = {"id", "tenant_id", "geom"}


def _rename_reserved_property_keys(props: dict, prefix: str) -> dict:
    """Toute source de données peut légitimement porter une colonne nommée
    id/tenant_id/geom, en collision avec les colonnes fixes que run_import
    pose sur chaque table (id serial PRIMARY KEY, tenant_id, geom) — pour
    KML, cette collision est garantie à 100% (le driver GDAL impose un
    champ id sur tout Placemark, SP-56). Fonction générique, préfixe fourni
    par l'appelant : parse_kml (préfixe "kml", inchangé), parse_gml
    ("gml"), parse_jsonlines ("jsonl"), parse_xml_generic ("xml")."""
    return {
        (f"{prefix}_{key}" if key in _RESERVED_PROPERTY_NAMES else key): value
        for key, value in props.items()
    }
