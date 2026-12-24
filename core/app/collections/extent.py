# SPDX-License-Identifier: Apache-2.0
"""Emprise spatiale d'une collection (description OGC). Dans app.collections
(pas app.features) : consommé par collections.routes, qui ne peut pas
importer vers le haut. L'appelant pose rls_scope() si l'emprise doit être
bornée au tenant."""

import time
from collections.abc import Callable, Iterable
from contextlib import ExitStack
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.collections.introspection import TableInfo
from app.sharing.geo_limits import geo_source
from app.sql_ident import quote_ident

# AUD-095 (jumelle de stac/extent.py) : GET /collections est lisible en anonyme et calcule un
# ST_Extent par collection. Délai dépassé = emprise monde (on ne sait pas, la donnée existe) ;
# autre erreur SQL (table cassée) = pas d'emprise. Budget de délai PARTAGÉ par toute la page.
EXTENT_STATEMENT_TIMEOUT_MS = 3_000
WORLD = [-180.0, -90.0, 180.0, 90.0]
_QUERY_CANCELED = "57014"


def _timed_out(exc: DBAPIError) -> bool:
    return getattr(exc.orig, "sqlstate", None) == _QUERY_CANCELED


# Q13 (oracle pyproj) : reprojeter les 4 coins seulement perdait jusqu'à ~22 km de données au
# nord d'une emprise Lambert-93 (bords courbes en CRS84). Bords découpés en 1024 segments :
# flèche résiduelle de quelques centimètres sur un pays.
_DENSIFY = 1024


def crs84_box_sql(box: str, srid: int) -> str:
    """SQL de la box2d `box` (SRID `srid`) densifiée puis reprojetée en EPSG:4326."""
    b = f"ST_SetSRID(({box})::geometry, {int(srid)})"
    step = f"GREATEST(ST_XMax({b}) - ST_XMin({b}), ST_YMax({b}) - ST_YMin({b}), 1e-9) / {_DENSIFY}"
    return f"ST_Transform(ST_Segmentize({b}, {step}), 4326)"


def _box_cols(srid: int | None) -> str:
    """Colonnes xmin,ymin,xmax,ymax en CRS84 d'une box2d `e` (OGC Features : extent.spatial)."""
    if not srid or srid == 4326:
        return "ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)"
    g = crs84_box_sql("e", srid)
    return f"ST_XMin({g}), ST_YMin({g}), ST_XMax({g}), ST_YMax({g})"


def _bounded[T](session: Session, fn: Callable[[], T], ms: int | None = None) -> T:
    """`fn` dans un SAVEPOINT avec statement_timeout local (`ms`, défaut
    EXTENT_STATEMENT_TIMEOUT_MS) ; lève DBAPIError (la transaction reste saine, le délai
    d'origine est restitué)."""
    with session.begin_nested():
        previous = session.scalar(text("SELECT current_setting('statement_timeout')"))
        session.execute(
            text("SELECT set_config('statement_timeout', :ms, true)"),
            {"ms": str(max(1, ms if ms is not None else EXTENT_STATEMENT_TIMEOUT_MS))},
        )
        out = fn()
        session.execute(text("SELECT set_config('statement_timeout', :v, true)"), {"v": previous})
        return out


def table_extent(session: Session, info: TableInfo) -> list[float] | None:
    if info.geometry_column is None:
        return None
    g = quote_ident(session, info.geometry_column)
    # Sous limite géographique : emprise de la géométrie DÉCOUPÉE (aucune autre colonne lue).
    with geo_source(session, info, columns=()) as src:
        box = session.execute(
            text(
                f"SELECT {_box_cols(info.srid)} "
                f"FROM (SELECT ST_Extent({g}) AS e FROM {src}) s WHERE e IS NOT NULL"
            )
        ).one_or_none()
    return [box[0], box[1], box[2], box[3]] if box else None


def bounded_table_extent(
    session: Session, info: TableInfo, ms: int | None = None
) -> list[float] | None:
    """`table_extent` borné dans le temps ; délai : emprise monde ; autre erreur SQL : None."""
    if info.geometry_column is None:
        return None
    try:
        return _bounded(session, lambda: table_extent(session, info), ms)
    except DBAPIError as exc:
        return WORLD if _timed_out(exc) else None


def table_extents(session: Session, infos: Iterable[Any]) -> dict[str, list[float]]:
    """Emprises de plusieurs tables (liste /collections : pas de N+1), en CRS84. `infos` :
    objets portant `table_name`, `geometry_column`, `srid`. Une seule requête ; si elle échoue
    sur une erreur (table cassée), repli table par table : la fautive n'a pas d'emprise sans
    faire perdre celles des autres. Pire cas borné pour toute la page : EXTENT_STATEMENT_TIMEOUT_MS
    partagés entre la requête groupée et le repli ; budget épuisé = emprise monde. Même calcul
    que `table_extent` (géométrie découpée sous limite géographique)."""
    infos = [i for i in infos if i.geometry_column]
    if not infos:
        return {}
    deadline = time.monotonic() + EXTENT_STATEMENT_TIMEOUT_MS / 1000

    def remaining_ms() -> int:
        return int((deadline - time.monotonic()) * 1000)

    try:
        return _bounded(session, lambda: _union(session, infos), remaining_ms())
    except DBAPIError as exc:
        if _timed_out(exc):
            return {i.table_name: WORLD for i in infos}
    out: dict[str, list[float]] = {}
    for info in infos:
        left = remaining_ms()
        box = WORLD if left <= 0 else bounded_table_extent(session, info, left)
        if box:
            out[info.table_name] = box
    return out


def _union(session: Session, infos: list[Any]) -> dict[str, list[float]]:
    with ExitStack() as stack:
        parts = []
        for k, info in enumerate(infos):
            src = stack.enter_context(geo_source(session, info, columns=()))
            g = quote_ident(session, info.geometry_column)
            parts.append(
                f"SELECT {k} AS k, {_box_cols(info.srid)} "
                f"FROM (SELECT ST_Extent({g}) AS e FROM {src}) s{k} WHERE e IS NOT NULL"
            )
        rows = session.execute(text(" UNION ALL ".join(parts))).all()
    return {infos[r[0]].table_name: [r[1], r[2], r[3], r[4]] for r in rows}
