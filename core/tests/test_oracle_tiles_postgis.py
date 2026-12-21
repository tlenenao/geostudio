# SPDX-License-Identifier: Apache-2.0
"""DATA-09/QDC-03 : oracle des tuiles MVT. Référence : formule XYZ Web Mercator en
Python. (1) une tuile brute non tronquée contient exactement les points de son
emprise ; (2) la somme des `point_count` d'une tuile agrégée est ce même nombre."""

import math
import random

import pytest
from sqlalchemy import text

from tests.test_features_tiles_postgis import _decode_cells, _pb, pg_app  # noqa: F401

pytestmark = pytest.mark.postgis

ORACLE_FEATURES = ("features-ogc-api-tuiles-vectorielles-mvt-servies-par-le-cur-avec-rls",)


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    n = 2**z

    def lat(yy: int) -> float:
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))

    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def _feature_count(mvt: bytes) -> int:
    return sum(1 for f, layer in _pb(mvt) for lf, _ in _pb(layer) if lf == 2)


def _seed(Session, rng: random.Random, n: int) -> list[tuple[float, float]]:
    pts = [(rng.uniform(-30, 30), rng.uniform(-60, 60)) for _ in range(n)]
    with Session() as s:
        for lon, lat in pts:
            s.execute(
                text(
                    "INSERT INTO demo_incidents (titre, geom) "
                    "VALUES ('p', ST_SetSRID(ST_MakePoint(:x, :y), 4326))"
                ),
                {"x": lon, "y": lat},
            )
        s.commit()
    return pts


def _inside(pts, b, eps=1e-6) -> int | None:
    """Nombre de points strictement dans l'emprise ; None si un point frôle un bord
    (sémantique de bord hors du périmètre de l'oracle)."""
    w, s, e, n = b
    count = 0
    for lon, lat in pts:
        near = min(abs(lon - w), abs(lon - e), abs(lat - s), abs(lat - n)) < eps
        if near:
            return None
        count += w < lon < e and s < lat < n
    return count


def test_raw_tiles_hold_exactly_the_points_of_their_extent(pg_app, monkeypatch):  # noqa: F811
    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 1_000_000)
    rng = random.Random(20261206)
    pts = _seed(Session, rng, 400)
    checked = 0
    for _ in range(25):
        z = rng.randint(1, 6)
        x, y = rng.randrange(2**z), rng.randrange(2**z)
        expected = _inside(pts, tile_bounds(z, x, y))
        if expected is None:
            continue
        r = client.get(f"/v1/collections/demo_incidents/tiles/{z}/{x}/{y}.mvt")
        got = 0 if r.status_code == 204 else _feature_count(r.content)
        assert got == expected, (z, x, y)
        checked += 1
    assert checked >= 15


def test_aggregated_cells_sum_to_the_points_of_the_tile(pg_app, monkeypatch):  # noqa: F811
    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 2)
    rng = random.Random(7)
    pts = _seed(Session, rng, 300)
    checked = 0
    for _ in range(20):
        z = rng.randint(0, 4)
        x, y = rng.randrange(2**z), rng.randrange(2**z)
        expected = _inside(pts, tile_bounds(z, x, y))
        if expected is None or expected <= 2:
            continue
        r = client.get(f"/v1/collections/demo_incidents/tiles/{z}/{x}/{y}.mvt")
        assert r.headers.get("X-Tile-Aggregated") == "true", (z, x, y)
        assert sum(c[0] for c in _decode_cells(r.content)) == expected, (z, x, y)
        checked += 1
    assert checked >= 5
