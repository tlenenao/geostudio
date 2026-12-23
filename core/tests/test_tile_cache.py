# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : la clé du cache de tuiles couvre TOUT ce qui détermine les octets visibles."""

import functools
from dataclasses import replace

import pytest

from app.collections.introspection import ColumnInfo, TableInfo
from app.features import tile_cache as tc

INFO = TableInfo(
    table_name="t",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="id", type="integer", required=False),
        ColumnInfo(name="salary", type="integer", required=False),
    ],
)
MASKED_INFO = replace(INFO, columns=INFO.columns[:1])
BASE = dict(
    tenant_id="t1", collection_id="c", version=7, masked=False, info=INFO, geo_limits=None,
    z=5, x=16, y=11, bin=None, stat="count", field=None, bins=16, agg_max_zoom=7, max_features=5000,
)  # fmt: skip


def key(**over):
    return tc.tile_cache_key(**{**BASE, **over})


@pytest.mark.parametrize(
    "over",
    [
        {"tenant_id": "t2"},
        {"version": 8},
        {"masked": True},
        {"info": MASKED_INFO},
        {"geo_limits": {"t": [{"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [0, 1], [0, 0]]]}]}},  # noqa: E501
        {"geo_limits": {"t": []}},  # anonyme sur collection limitée : rien de visible
        {"z": 6}, {"x": 17}, {"y": 12},
        {"bin": "hex"}, {"stat": "sum", "field": "salary"}, {"bins": 32},
        {"agg_max_zoom": 0}, {"max_features": 100},
        {"collection_id": "c2"},
    ],
)  # fmt: skip
def test_each_visibility_factor_changes_the_key(over):
    assert key(**over) != key()


def test_limits_on_another_table_do_not_change_the_key():
    assert key(geo_limits={"other": [{"type": "Point", "coordinates": [0, 0]}]}) == key()
    assert key(geo_limits={}) == key()


def test_scope_geo_limits_reads_the_partial_and_fails_closed_otherwise():
    def scope(session, tenant_id, *, masked=False, geo_limits=None):
        yield

    limits = {"t": []}
    assert tc.scope_geo_limits(functools.partial(scope, geo_limits=limits)) == (True, limits)
    assert tc.scope_geo_limits(functools.partial(scope, geo_limits=None)) == (True, None)
    assert tc.scope_geo_limits(scope) == (False, None)  # scope inconnu : cache contourné


def _tile(n: int) -> tc.CachedTile:
    return tc.CachedTile(b"x" * n, False, False)


def test_store_is_bounded_in_bytes_and_lru(monkeypatch):
    # budget = exactement 2 tuiles de 5 octets (surcoût par entrée inclus)
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", str(2 * tc._cost(_tile(5))))
    tc.clear()
    tc.put("a", _tile(5))
    tc.put("b", _tile(5))
    assert tc.get("a") is not None  # a devient le plus récent
    tc.put("c", _tile(5))
    assert tc.get("b") is None and tc.get("a") is not None and tc.get("c") is not None
    tc.put("big", _tile(10_000))
    assert tc.get("big") is None  # plus gros que le budget : jamais stocké
    assert tc.get("a") is not None  # et n'a rien évincé
    tc.clear()


def test_store_is_bounded_in_entries(monkeypatch):
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", str(10**9))
    monkeypatch.setattr(tc, "MAX_ENTRIES", 3)
    tc.clear()
    for k in "abcd":
        tc.put(k, _tile(0))  # tuiles vides : le budget en octets ne mord pas
    assert tc.get("a") is None and all(tc.get(k) is not None for k in "bcd")
    tc.clear()


def test_replacing_a_key_does_not_leak_bytes(monkeypatch):
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", str(2 * tc._cost(_tile(5))))
    tc.clear()
    for _ in range(10):
        tc.put("a", _tile(5))
    tc.put("b", _tile(5))
    assert tc.get("a") is not None and tc.get("b") is not None
    tc.clear()


def test_zero_budget_disables(monkeypatch):
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "0")
    tc.clear()
    assert not tc.enabled()
    tc.put("a", _tile(1))
    assert tc.get("a") is None


def test_shared_tier_failure_degrades_to_a_miss_never_an_error(monkeypatch):
    """REV-494 : la table partagée absente ou en panne ne fait jamais échouer une tuile."""
    from unittest.mock import MagicMock

    from sqlalchemy.exc import OperationalError

    monkeypatch.setenv("CORE_TILE_CACHE_SHARED_BYTES", str(10**6))
    tc.clear()
    session = MagicMock()
    session.execute.side_effect = OperationalError("SELECT", {}, Exception("down"))
    assert tc.get("absent", session=session) is None
    tc.put("k", _tile(5), session=session, tenant_id="t1")  # ne lève pas
    assert tc.get("k", session=session) == _tile(5)  # L1 garde la tuile


def test_shared_tier_disabled_by_default_issues_no_sql(monkeypatch):
    from unittest.mock import MagicMock

    tc.clear()
    session = MagicMock()
    tc.put("k", _tile(5), session=session, tenant_id="t1")
    assert tc.get("other", session=session) is None
    session.execute.assert_not_called()
