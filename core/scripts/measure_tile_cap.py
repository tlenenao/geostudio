# SPDX-License-Identifier: Apache-2.0
"""REV-412 : mesure rejouable du plafond MAX_TILE_FEATURES (5000 entités par tuile).

Pour chaque zoom, parcourt TOUTES les tuiles couvrant le semis (France, graine fixe de
measure_tiles) et rejoue la décision de la route GET .../tiles/{z}/{x}/{y}.mvt avec ses propres
requêtes SQL : sonde bornée, puis agrégation (`point_count` sommé) si 0 < agg_max_zoom >= z et
sonde > plafond, sinon tuile brute plafonnée (min(sonde, plafond) entités, tronquée au-delà).
« rendered » = entités représentées par les tuiles ; = rows tant qu'aucune tuile n'est tronquée.

    cd core && DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5451/gis_test \\
      uv run python scripts/measure_tile_cap.py --rows 50000,500000 --zooms 5,7,8,10
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from app.collections.introspection import ColumnInfo, TableInfo  # noqa: E402
from app.features.tiles import (  # noqa: E402
    MAX_TILE_FEATURES,
    MVT_BUFFER,
    MVT_EXTENT,
    agg_cell_size,
    build_agg_mvt_sql,
    build_probe_sql,
)

TABLE = "bench_tile_cap_pts"
BBOX = (-4.8, 42.3, 8.2, 51.1)  # emprise du semis de measure_tiles._seed
MVT_TAIL = "SELECT ST_AsMVT(q, :layer, :extent, 'geom') FROM q WHERE q.geom IS NOT NULL"
SUM_TAIL = "SELECT coalesce(sum(point_count), 0) FROM q WHERE q.geom IS NOT NULL"


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _info(table: str) -> TableInfo:
    return TableInfo(
        table_name=table,
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=[ColumnInfo(name="id", type="integer", required=False)],
    )


def tiles_covering(bbox: tuple[float, float, float, float], z: int) -> list[tuple[int, int]]:
    from scripts.measure_tiles import _xy

    x0, y1 = _xy(bbox[0], bbox[1], z)  # sud-ouest : y le plus grand
    x1, y0 = _xy(bbox[2], bbox[3], z)
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def seed(engine, rows: int, table: str = TABLE) -> None:
    """Semis de measure_tiles + index GiST (une collection réelle en porte un)."""
    from scripts.measure_tiles import _seed

    _seed(engine, rows, table=table)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE INDEX ON {table} USING gist (geom)"))
        conn.execute(text(f"ANALYZE {table}"))


def measure(conn, rows: int, *, zooms=(5, 8), agg_max_zoom: int = 7, table: str = TABLE) -> dict:
    info = _info(table)
    probe = text(build_probe_sql(_q, info))
    agg_sql = build_agg_mvt_sql(_q, info)
    if MVT_TAIL not in agg_sql:  # la requête de la route a changé : la mesure serait fausse
        raise RuntimeError("build_agg_mvt_sql ne finit plus par ST_AsMVT : mesure à revoir")
    agg = text(agg_sql.replace(MVT_TAIL, SUM_TAIL))
    report: dict = {"rows": rows, "max_features": MAX_TILE_FEATURES, "zooms": {}}
    for z in zooms:
        r = {"tiles": 0, "aggregated": 0, "truncated": 0, "rendered": 0, "max_tile": 0}
        for x, y in tiles_covering(BBOX, z):
            p = {"z": z, "x": x, "y": y, "srid": 4326, "max_features": MAX_TILE_FEATURES}
            n = conn.execute(probe, p).scalar()
            if n == 0:
                continue
            r["tiles"] += 1
            if 0 < agg_max_zoom >= z and n > MAX_TILE_FEATURES:
                r["aggregated"] += 1
                p |= {"layer": "l", "extent": MVT_EXTENT, "buffer": MVT_BUFFER}
                r["rendered"] += int(conn.execute(agg, p | {"cell": agg_cell_size(z)}).scalar())
            else:
                shown = min(n, MAX_TILE_FEATURES)
                r["truncated"] += n > MAX_TILE_FEATURES
                r["rendered"] += shown
                r["max_tile"] = max(r["max_tile"], shown)
        report["zooms"][z] = r
    return report


def main(argv: list[str] | None = None) -> int:
    from app.db import make_engine

    p = argparse.ArgumentParser()
    p.add_argument("--rows", default="50000,500000")
    p.add_argument("--zooms", default="5,7,8,10")
    p.add_argument("--agg-max-zoom", type=int, default=7)
    a = p.parse_args(argv)
    engine = make_engine(os.environ["DATABASE_URL"])
    zooms = tuple(map(int, a.zooms.split(",")))
    print("| entités | zoom | tuiles | agrégées | tronquées | entités représentées |")
    print("|---|---|---|---|---|---|")
    try:
        for rows in map(int, a.rows.split(",")):
            seed(engine, rows)
            with engine.connect() as conn:
                rep = measure(conn, rows, zooms=zooms, agg_max_zoom=a.agg_max_zoom)
            for z, r in rep["zooms"].items():
                print(
                    f"| {rows} | {z} | {r['tiles']} | {r['aggregated']} | {r['truncated']} "
                    f"| {r['rendered']} ({100 * r['rendered'] / rows:.1f} %) |"
                )
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
