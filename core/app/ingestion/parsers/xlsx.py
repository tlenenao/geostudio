# SPDX-License-Identifier: Apache-2.0
"""Classeurs XLSX (openpyxl en lecture seule) : feuilles, en-têtes, lignes."""

import datetime
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from shapely.geometry.base import BaseGeometry

from app.cell_safety import unsanitize_cell
from app.ingestion.parsers.archive import _check_zip_archive
from app.ingestion.parsers.base import (
    GeometryMode,
    IngestionParseError,
    LayerInfo,
    Source,
    _binary,
    _resolve_latlon_mode_from_fields,
    extract_geometry,
)

_XLSX_ERRORS = (zipfile.BadZipFile, InvalidFileException)


def _xlsx_cell_value(value):
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return unsanitize_cell(value)


def _xlsx_header(name: object) -> str:
    return str(unsanitize_cell(name)) if name is not None else ""


def parse_xlsx_sheet(
    content: Source,
    sheet_name: str | None,
    mode: GeometryMode,
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    with _open_workbook(content) as wb:
        yield from _parse_xlsx_rows(wb, sheet_name, mode)


def _parse_xlsx_rows(
    wb: Any, sheet_name: str | None, mode: GeometryMode
) -> Iterator[tuple[BaseGeometry | None, dict]]:
    if sheet_name is not None:
        try:
            ws = wb[sheet_name]
        except KeyError:
            raise IngestionParseError(f"feuille '{sheet_name}' introuvable") from None
    else:
        ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows_iter)
    except StopIteration:
        raise IngestionParseError("classeur XLSX vide") from None
    fieldnames = [_xlsx_header(name) for name in header_row]
    effective_mode = _resolve_latlon_mode_from_fields(mode, fieldnames)
    if effective_mode.kind == "latlon" and (
        effective_mode.lat_field not in fieldnames or effective_mode.lon_field not in fieldnames
    ):
        raise IngestionParseError(
            f"colonnes '{effective_mode.lat_field}'/'{effective_mode.lon_field}' absentes du XLSX"
        )
    for i, row in enumerate(rows_iter, start=1):
        row_dict = {
            name: _xlsx_cell_value(row[j] if j < len(row) else None)
            for j, name in enumerate(fieldnames)
        }
        try:
            yield extract_geometry(row_dict, effective_mode)
        except IngestionParseError as exc:
            raise IngestionParseError(f"ligne {i} : {exc}") from exc


def read_xlsx_header_fields(content: Source, sheet_name: str | None = None) -> list[str]:
    """Lit uniquement la première ligne (en-têtes) d'une feuille XLSX, sans
    charger tout le classeur — utilisé par POST /uploads/inspect. `sheet_name`
    précise la feuille (2e appel d'inspection après choix en selecting-layer,
    cf. Task 5) ; None lit la feuille active (comportement mono-feuille
    inchangé)."""
    with _open_workbook(content) as wb:
        if sheet_name is not None:
            try:
                ws = wb[sheet_name]
            except KeyError:
                raise IngestionParseError(f"feuille '{sheet_name}' introuvable") from None
        else:
            ws = wb.active
        try:
            header_row = next(ws.iter_rows(max_row=1, values_only=True))
        except StopIteration:
            raise IngestionParseError("classeur XLSX vide") from None
        return [_xlsx_header(name) for name in header_row]


def list_xlsx_sheets(content: Source) -> list[LayerInfo]:
    """Une entrée par feuille du classeur — même dataclass LayerInfo que
    GPKG/KML, pour réutiliser telle quelle la phase selecting-layer côté
    shell (GAP-29). geometry_type="Tabular" : une feuille Excel n'a pas de
    type de géométrie OGC, cette valeur n'est jamais interprétée ailleurs
    que par le libellé de l'option dans le sélecteur (qui n'affiche pas
    geometryType)."""
    with _open_workbook(content) as wb:
        return _list_sheets(wb)


def _list_sheets(wb: Any) -> list[LayerInfo]:
    sheets = []
    for name in wb.sheetnames:
        ws = wb[name]
        # ws.max_row peut être imprécis en mode read_only avant itération
        # complète (comportement documenté d'openpyxl) — compter par
        # itération plutôt que faire confiance à max_row, aucun volume
        # important n'est visé par ce chantier (GAP-29, anticipation
        # générique).
        row_count = sum(1 for _ in ws.iter_rows(values_only=True))
        feature_count = max(row_count - 1, 0)  # moins la ligne d'en-tête
        sheets.append(
            LayerInfo(name=str(name), feature_count=feature_count, geometry_type="Tabular")
        )
    return sheets


@contextmanager
def _open_workbook(content: Source) -> Iterator[Any]:
    """Classeur ouvert en lecture seule, fichier fermé en sortie (openpyxl refuse un
    chemin sans extension .xlsx : on lui passe toujours un flux)."""
    _check_zip_archive(content)
    with _binary(content) as f:
        try:
            wb = load_workbook(f, read_only=True, data_only=True)
        except _XLSX_ERRORS as exc:
            raise IngestionParseError(f"fichier XLSX illisible : {exc}") from exc
        try:
            yield wb
        finally:
            wb.close()
