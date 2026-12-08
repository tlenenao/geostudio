# SPDX-License-Identifier: Apache-2.0
"""GEO-07 : briques pures de la mesure rejouable des tuiles (porte P4)."""

import pytest

from scripts.measure_tiles import expect_cache, gate, percentile, tiles_around


def test_percentile_nearest_rank():
    v = [float(i) for i in range(1, 101)]
    assert (
        percentile(v, 0.95) == 95.0
        and percentile(v, 0.5) == 50.0
        and percentile([3.0], 0.95) == 3.0
    )


def test_tiles_around_paris_at_z5_contains_the_tile_of_paris_and_stays_in_range():
    tiles = tiles_around(2.35, 48.85, 5)
    assert (5, 16, 11) in tiles and len(tiles) == 9
    assert all(0 <= x < 32 and 0 <= y < 32 for _z, x, y in tiles)
    assert tiles_around(2.35, 48.85, 0) == [(0, 0, 0)]


def test_gate_names_each_violation():
    ok = {
        "cold_p95": 200.0,
        "warm_p95": 10.0,
        "throughput": {"rps": 50.0, "errors_503": 0, "errors_other": 0},
    }
    assert gate(ok) == []
    bad = {
        "cold_p95": 300.0,
        "warm_p95": 40.0,
        "throughput": {"rps": 30.0, "errors_503": 2, "errors_other": 1},
    }
    v = " ".join(gate(bad))
    for needle in ("froide", "cache", "req/s", "503", "erreurs"):
        assert needle in v


def test_expect_cache_refuses_a_measure_that_is_not_what_it_claims():
    expect_cache("hit", "hit", "warm")
    expect_cache("miss", "miss", "cold")
    for want, got in (("hit", "bypass"), ("miss", "hit"), ("hit", None)):
        with pytest.raises(RuntimeError, match="mesure invalide"):
            expect_cache(want, got, "x")
