# SPDX-License-Identifier: Apache-2.0
"""Emprise spatiale d'une collection (description OGC). Dans app.collections
(pas app.features) : consommé par collections.routes, qui ne peut pas
importer vers le haut. L'appelant pose rls_scope() si l'emprise doit être
bornée au tenant."""

import time
from collections.abc import Callable
from contextlib import ExitStack

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.collections.introspection import TableInfo
from app.sharing.geo_limits import geo_source
from app.sql_ident import quote_ident

# AUD-095 (jumelle de stac/extent.py) : GET /collections est lisible en anonyme et calcule un
# ST_Extent par collection ; dépassement ou table cassée = repli sur l'emprise monde.
EXTENT_STATEMENT_TIMEOUT_MS = 3_000
EXTENT_PAGE_BUDGET_S = 10.0  # budget total du repli table par table d'une page
WORLD = [-180.0, -90.0, 180.0, 90.0]


def _box_cols(srid: int | None) -> str:
    """Colonnes xmin,ymin,xmax,ymax en CRS84 d'une box2d `e` (OGC Features : extent.spatial)."""
    if not srid or srid == 4326:
        return "ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)"
    g = f"ST_Transform(ST_SetSRID(e::geometry, {int(srid)}), 4326)"
    return f"ST_XMin({g}), ST_YMin({g}), ST_XMax({g}), ST_YMax({g})"


def _bounded[T](session: Session, fn: Callable[[], T]) -> T:
    """`fn` dans un SAVEPOINT avec statement_timeout local ; lève DBAPIError (la transaction
    reste saine, le délai d'origine est restitué)."""
    with session.begin_nested():
        previous = session.scalar(text("SELECT current_setting('statement_timeout')"))
        session.execute(
            text("SELECT set_config('statement_timeout', :ms, true)"),
            {"ms": str(EXTENT_STATEMENT_TIMEOUT_MS)},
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


def bounded_table_extent(session: Session, info: TableInfo) -> list[float] | None:
    """`table_extent` borné dans le temps ; délai ou erreur SQL : emprise monde."""
    if info.geometry_column is None:
        return None
    try:
        return _bounded(session, lambda: table_extent(session, info))
    except DBAPIError:
        return WORLD


def table_extents(session: Session, infos) -> dict[str, list[float]]:
    """Emprises de plusieurs tables (liste /collections : pas de N+1), en CRS84, bornées dans
    le temps. `infos` : objets portant `table_name`, `geometry_column`, `srid`. Une seule
    requête ; si elle échoue (délai, table cassée), repli table par table : la table fautive
    reçoit l'emprise monde sans faire perdre celles des autres. Même calcul que `table_extent`
    (géométrie découpée sous limite géographique)."""
    infos = [i for i in infos if i.geometry_column]
    if not infos:
        return {}
    try:
        return _bounded(session, lambda: _union(session, infos))
    except DBAPIError:
        pass
    out: dict[str, list[float]] = {}
    deadline = time.monotonic() + EXTENT_PAGE_BUDGET_S
    for info in infos:
        if time.monotonic() > deadline:
            out[info.table_name] = WORLD
            continue
        box = bounded_table_extent(session, info)
        if box:
            out[info.table_name] = box
    return out


def _union(session: Session, infos: list) -> dict[str, list[float]]:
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
