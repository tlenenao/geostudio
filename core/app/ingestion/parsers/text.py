# SPDX-License-Identifier: Apache-2.0
"""Formats texte : GeoJSON (FeatureCollection lue en flux), CSV lat/lon ou WKT,
JSON Lines."""

import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import IO

import numpy as np
from shapely.errors import ShapelyError
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform

from app.cell_safety import unsanitize_cell
from app.ingestion.parsers.base import (
    GeometryMode,
    IngestionParseError,
    Source,
    _head,
    _open_text,
    _rename_reserved_property_keys,
    _repair_geometry,
    _resolve_latlon_mode_from_fields,
    extract_geometry,
    sniff_delimiter,
)
from app.ingestion.parsers.ogr import _crs_transform

_JSON_WS = json.decoder.WHITESPACE  # type: ignore[attr-defined]
_JSON_TOO_DEEP = "JSON trop profondément imbriqué"


def _iter_geojson_features(text: str, meta: dict) -> Iterator[object]:
    """AUD-014 : parcourt la FeatureCollection sans construire l'arbre JSON entier. Les
    valeurs de premier niveau autres que `features` sont décodées (petites : crs, name…),
    puis chaque élément de `features` un à un (raw_decode). JSON invalide ->
    json.JSONDecodeError ; objet qui n'est pas une FeatureCollection ->
    IngestionParseError, au plus tard en fin de parcours (l'import analyse tout le
    fichier avant d'écrire quoi que ce soit, cf. importer._open_rows). Le membre `crs`
    (GeoJSON 2008), s'il existe, est déposé dans `meta` dès qu'il est lu."""
    dec = json.JSONDecoder()
    not_fc = IngestionParseError("le GeoJSON doit être une FeatureCollection")

    def ws(p: int) -> int:
        return _JSON_WS.match(text, p).end()

    def expect(p: int, ch: str) -> int:
        p = ws(p)
        if text[p : p + 1] != ch:
            raise json.JSONDecodeError(f"'{ch}' attendu", text, p)
        return p + 1

    pos = ws(0)
    if text[pos : pos + 1] != "{":
        dec.raw_decode(text, pos)  # JSON invalide -> JSONDecodeError
        raise not_fc
    pos = ws(pos + 1)
    kind = None
    if text[pos : pos + 1] == "}":
        raise not_fc
    while True:
        key, pos = dec.raw_decode(text, ws(pos))
        if not isinstance(key, str):
            raise json.JSONDecodeError("clé attendue", text, pos)
        pos = ws(expect(pos, ":"))
        if key == "features" and text[pos : pos + 1] == "[":
            if kind not in (None, "FeatureCollection"):
                raise not_fc
            pos = ws(pos + 1)
            if text[pos : pos + 1] == "]":
                pos += 1
            else:
                while True:
                    feature, pos = dec.raw_decode(text, pos)
                    yield feature
                    pos = ws(pos)
                    if text[pos : pos + 1] == ",":
                        pos = ws(pos + 1)
                        continue
                    pos = expect(pos, "]")
                    break
        else:
            value, pos = dec.raw_decode(text, pos)
            if key == "type":
                kind = value
            elif key == "crs":
                meta["crs"] = value
            elif key == "features":  # présent mais pas une liste
                raise not_fc
        pos = ws(pos)
        if text[pos : pos + 1] == ",":
            pos += 1
            continue
        pos = expect(pos, "}")
        break
    if ws(pos) != len(text):
        raise json.JSONDecodeError("données en trop", text, ws(pos))
    if kind != "FeatureCollection":
        raise not_fc


def _geojson_crs_transform(crs: object):
    """#322 : le membre `crs` (GeoJSON 2008, retiré de la RFC 7946 mais toujours écrit par
    QGIS/ogr2ogr pour un export non WGS84) est respecté : reprojection vers EPSG:4326."""
    if crs is None:
        return None
    name = None
    if isinstance(crs, dict) and crs.get("type") == "name":
        props = crs.get("properties")
        name = props.get("name") if isinstance(props, dict) else None
    if not isinstance(name, str):
        raise IngestionParseError(
            "CRS du GeoJSON non reconnu : seul un membre « crs » de type « name » "
            "(ex. urn:ogc:def:crs:EPSG::2154) est pris en charge"
        )
    return _crs_transform(name)


def _geojson_feature(i: int, feature: object, transform=None) -> tuple[BaseGeometry, dict]:
    if not isinstance(feature, dict):
        raise IngestionParseError(f"feature {i} : entrée invalide")
    geometry = feature.get("geometry")
    if geometry is None:
        raise IngestionParseError(f"feature {i} : géométrie manquante")
    try:
        with np.errstate(over="ignore", invalid="ignore"):  # NaN/inf : _require_finite
            geom = shape(geometry)
    except (ValueError, AttributeError, KeyError, IndexError, TypeError, ShapelyError) as exc:
        raise IngestionParseError(f"feature {i} : géométrie invalide ({exc})") from exc
    if transform is not None:
        geom = shapely_transform(transform, geom)
    geom = _repair_geometry(geom, f"feature {i}")
    properties = feature.get("properties")
    if properties is not None and not isinstance(properties, dict):
        raise IngestionParseError(f"feature {i} : properties invalide")
    return geom, dict(properties or {})


def parse_geojson(content: Source) -> Iterator[tuple[BaseGeometry, dict]]:
    # ponytail: GeoJSON décodé en une str (1 copie au lieu de 2) ; un scanner sur mmap si un
    # import le justifie
    try:
        text = (
            content.read_text(encoding="utf-8-sig")
            if isinstance(content, Path)
            else content.decode("utf-8-sig")
        )
    except UnicodeDecodeError as exc:
        raise IngestionParseError("encodage invalide, attendu UTF-8") from exc
    meta: dict = {}
    crs_first = True
    transform = None
    try:
        for i, feature in enumerate(_iter_geojson_features(text, meta)):
            if i == 0:
                crs_first = "crs" in meta
                transform = _geojson_crs_transform(meta.get("crs"))
            yield _geojson_feature(i, feature, transform)
        # Entités déjà rendues sans le CRS déclaré plus loin : refus plutôt que des
        # coordonnées projetées (petites, donc dans les bornes) lues comme des degrés.
        if not crs_first and _geojson_crs_transform(meta.get("crs")) is not None:
            raise IngestionParseError(
                "membre « crs » placé après « features » : déplacez-le avant « features » "
                "pour que la reprojection vers EPSG:4326 s'applique"
            )
    except json.JSONDecodeError as exc:
        raise IngestionParseError(f"JSON invalide : {exc}") from exc
    except RecursionError as exc:  # T03 : le décodeur JSON et shape() sont récursifs
        raise IngestionParseError(_JSON_TOO_DEEP) from exc


def parse_csv_latlon(
    content: Source,
    mode: GeometryMode,
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    # DATA-17 : séparateur deviné sur la tête du fichier (sniff_delimiter ne lit que la
    # 1re ligne), puis lecture ligne à ligne ; un octet non UTF-8 n'est vu qu'en le lisant.
    delimiter = sniff_delimiter(_head(content, 65536).decode("utf-8-sig", errors="ignore"))
    try:
        with _open_text(content) as stream:
            yield from _parse_csv_rows(csv.DictReader(stream, delimiter=delimiter), mode)
    except UnicodeDecodeError as exc:
        raise IngestionParseError("encodage invalide, attendu UTF-8") from exc


def _parse_csv_rows(
    reader: csv.DictReader, mode: GeometryMode
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    try:
        fieldnames = [unsanitize_cell(f) for f in reader.fieldnames or []]
        reader.fieldnames = fieldnames
    except csv.Error as exc:
        raise IngestionParseError("en-tête CSV invalide ou mal formé") from exc
    effective_mode = _resolve_latlon_mode_from_fields(mode, fieldnames)
    if effective_mode.kind == "latlon" and (
        effective_mode.lat_field not in fieldnames or effective_mode.lon_field not in fieldnames
    ):
        raise IngestionParseError(
            f"colonnes '{effective_mode.lat_field}'/'{effective_mode.lon_field}' absentes du CSV"
        )
    i = 0
    row_iter = iter(reader)
    while True:
        try:
            row = next(row_iter)
        except StopIteration:
            break
        except csv.Error as exc:
            raise IngestionParseError(
                f"ligne {i + 1} : champ CSV trop volumineux ou mal formé"
            ) from exc
        i += 1
        try:
            yield extract_geometry({k: unsanitize_cell(v) for k, v in row.items()}, effective_mode)
        except IngestionParseError as exc:
            raise IngestionParseError(f"ligne {i} : {exc}") from exc


def parse_jsonlines(
    content: Source,
    mode: GeometryMode,
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    """Une ligne = un objet JSON. Valeurs imbriquées (dict/list) sérialisées
    en JSON compact plutôt que déposées telles quelles (sinon un repr()
    Python implicite via str() en aval, pas du JSON valide) ; collision
    réservée (id/tenant_id/geom) renommée avec le préfixe "jsonl", même
    patron que parse_kml/parse_gml (GAP-29). Auto-détection lat/lon (mode
    "latlon" sans lat_field/lon_field, cas envoyé par le shell) résolue
    contre les clés (déjà renommées) du premier objet JSON valide rencontré
    — revue finale GAP-29, C1 : avant ce correctif, le mode brut était passé
    tel quel à extract_geometry, qui échouait systématiquement
    ("lat/lon invalide ('None', 'None')") sur ce chemin, le plus courant en
    pratique."""
    try:
        with _open_text(content) as stream:
            yield from _parse_jsonlines_rows(stream, mode)
    except UnicodeDecodeError as exc:
        raise IngestionParseError("encodage invalide, attendu UTF-8") from exc


def _parse_jsonlines_rows(
    stream: IO[str], mode: GeometryMode
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    effective_mode: GeometryMode | None = None
    for i, line in enumerate(stream, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise IngestionParseError(f"ligne {i} : chaque ligne doit être un objet JSON")
            # Le ré-encodage est aussi récursif, et sa marge de pile n'est pas celle du
            # décodage (Python 3.14 : loads passe, dumps déborde) : même garde pour les deux.
            row = {
                k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                for k, v in row.items()
            }
        except json.JSONDecodeError as exc:
            raise IngestionParseError(f"ligne {i} : JSON invalide ({exc})") from exc
        except RecursionError as exc:
            raise IngestionParseError(f"ligne {i} : {_JSON_TOO_DEEP}") from exc
        row = _rename_reserved_property_keys(row, "jsonl")
        if effective_mode is None:
            effective_mode = _resolve_latlon_mode_from_fields(mode, list(row.keys()))
        try:
            yield extract_geometry(row, effective_mode)
        except IngestionParseError as exc:
            raise IngestionParseError(f"ligne {i} : {exc}") from exc


def read_jsonlines_header_fields(content: bytes, sample_lines: int = 20) -> list[str]:
    """Union des clés des N premières lignes non vides — jamais tout le
    fichier (utilisé par POST /uploads/inspect uniquement ; le job d'import
    réel, parse_jsonlines, traite lui la totalité des lignes).

    Applique `_rename_reserved_property_keys` à chaque ligne échantillonnée,
    comme parse_jsonlines le fait déjà — sans quoi le sélecteur de champ de
    l'UI pouvait proposer une clé brute (« geom », « id »…) que le parseur
    réel a déjà renommée en jsonl_geom/jsonl_id au moment où
    extract_geometry s'exécute, faisant échouer le choix de l'utilisateur
    avec un « valeur manquante » incompréhensible (revue finale GAP-29,
    I1). Ne délègue PAS à parse_jsonlines (qui traite tout le fichier) :
    l'échantillonnage à `sample_lines` reste un choix de perf documenté et
    distinct, propre à cette fonction d'inspection."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise IngestionParseError("encodage invalide, attendu UTF-8") from exc
    fields: dict[str, None] = {}
    seen = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise IngestionParseError(f"JSON invalide dans l'échantillon : {exc}") from exc
        except RecursionError as exc:
            raise IngestionParseError(_JSON_TOO_DEEP) from exc
        if isinstance(row, dict):
            row = _rename_reserved_property_keys(row, "jsonl")
            for key in row:
                fields.setdefault(key, None)
        seen += 1
        if seen >= sample_lines:
            break
    return list(fields.keys())
