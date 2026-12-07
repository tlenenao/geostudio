# SPDX-License-Identifier: Apache-2.0
"""Emprise spatiale d'une collection (description OGC). Dans app.collections
(pas app.features) : consommé par collections.routes, qui ne peut pas
importer vers le haut. L'appelant pose rls_scope() si l'emprise doit être
bornée au tenant."""

from contextlib import ExitStack

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.collections.introspection import TableInfo
from app.sharing.geo_limits import geo_source
from app.sql_ident import quote_ident


def table_extent(session: Session, info: TableInfo) -> list[float] | None:
    if info.geometry_column is None:
        return None
    g = quote_ident(session, info.geometry_column)
    # Sous limite géographique : emprise de la géométrie DÉCOUPÉE (aucune autre colonne lue).
    with geo_source(session, info, columns=()) as src:
        box = session.execute(
            text(
                f"SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) "
                f"FROM (SELECT ST_Extent({g}) AS e FROM {src}) s WHERE e IS NOT NULL"
            )
        ).one_or_none()
    return [box[0], box[1], box[2], box[3]] if box else None


def table_extents(session: Session, infos) -> dict[str, list[float]]:
    """Emprises de plusieurs tables en UNE requête (liste /collections : pas de N+1). `infos` :
    objets portant `table_name`, `geometry_column`, `srid` (TableInfo ou Collection) ; même
    calcul que `table_extent`, géométrie découpée sous limite géographique."""
    infos = [i for i in infos if i.geometry_column]
    if not infos:
        return {}
    with ExitStack() as stack:
        parts = []
        for k, info in enumerate(infos):
            src = stack.enter_context(geo_source(session, info, columns=()))
            g = quote_ident(session, info.geometry_column)
            parts.append(f"SELECT {k} AS k, ST_Extent({g}) AS e FROM {src}")
        rows = session.execute(
            text(
                "SELECT k, ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) "
                f"FROM ({' UNION ALL '.join(parts)}) s WHERE e IS NOT NULL"
            )
        ).all()
    return {infos[r[0]].table_name: [r[1], r[2], r[3], r[4]] for r in rows}
