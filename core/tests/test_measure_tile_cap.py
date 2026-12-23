# SPDX-License-Identifier: Apache-2.0
"""REV-412 : le plafond de 5000 entités par tuile, mesuré à 50k et 500k entités (PostGIS réel).

Mêmes requêtes SQL que la route (sonde bornée, agrégation `point_count`, plafond) : à un zoom
agrégé, AUCUNE entité n'est perdue et 500k se distingue de 50k d'un facteur 10 exact ; au-delà
de CORE_TILE_AGG_MAX_ZOOM, le plafond tronque les tuiles denses (limite mesurée, signalée par
X-Tile-Truncated)."""

import pytest
from sqlalchemy import text

from app.features.tiles import MAX_TILE_FEATURES
from scripts.measure_tile_cap import TABLE, measure, seed

pytestmark = pytest.mark.postgis


@pytest.fixture(scope="module")
def reports(pg_engine):
    out = {}
    try:
        for rows in (50_000, 500_000):
            seed(pg_engine, rows)
            with pg_engine.connect() as conn:
                out[rows] = measure(conn, rows, zooms=(5, 8), agg_max_zoom=7)
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
    return out


@pytest.mark.parametrize("rows", [50_000, 500_000])
def test_aggregated_zoom_loses_no_entity(reports, rows):
    z5 = reports[rows]["zooms"][5]
    assert z5["truncated"] == 0 and z5["rendered"] == rows


def test_density_at_z5_distinguishes_50k_from_500k_by_ten(reports):
    assert reports[500_000]["zooms"][5]["rendered"] == 10 * reports[50_000]["zooms"][5]["rendered"]


def test_cap_truncates_dense_raw_tiles_above_the_aggregation_zoom(reports):
    """Limite connue, mesurée : à z8 (non agrégé), 500k sature des tuiles à 5000, 50k jamais."""
    assert reports[50_000]["zooms"][8]["truncated"] == 0
    # >= : un point posé sur l'arête de deux tuiles brutes est dans les deux enveloppes (&&).
    assert reports[50_000]["zooms"][8]["rendered"] >= 50_000
    z8 = reports[500_000]["zooms"][8]
    assert z8["truncated"] > 0 and z8["max_tile"] == MAX_TILE_FEATURES
    assert z8["rendered"] < 500_000
