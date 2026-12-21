# SPDX-License-Identifier: Apache-2.0
"""AUD-095 (jumelle) : l'emprise de GET /collections est bornée, isolée par table, en CRS84."""

import pytest
from sqlalchemy import text

import app.collections.extent as extent
from app.collections.extent import WORLD, bounded_table_extent, table_extents
from app.collections.introspection import ColumnInfo, TableInfo


def _info(name: str, srid: int = 4326) -> TableInfo:
    return TableInfo(
        table_name=name,
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=srid,
        columns=[ColumnInfo(name="id", type="integer", required=True)],
    )


@pytest.fixture
def tables(pg_session_factory):
    with pg_session_factory() as s:
        for n, srid, pt in (("ext_a", 4326, (2, 3)), ("ext_l93", 2154, (700000, 6600000))):
            s.execute(text(f"DROP TABLE IF EXISTS {n}"))
            s.execute(
                text(f"CREATE TABLE {n} (id serial PRIMARY KEY, geom geometry(Point, {srid}))")
            )
            s.execute(
                text(f"INSERT INTO {n} (geom) VALUES (ST_SetSRID(ST_MakePoint(:x, :y), {srid}))"),
                {"x": pt[0], "y": pt[1]},
            )
        s.commit()
    yield
    with pg_session_factory() as s:
        for n in ("ext_a", "ext_l93", "ext_slow"):
            s.execute(text(f"DROP TABLE IF EXISTS {n}"))
        s.commit()


@pytest.mark.postgis
def test_extents_are_crs84_even_for_projected_tables(tables, pg_session_factory):
    with pg_session_factory() as s:
        out = table_extents(s, [_info("ext_a"), _info("ext_l93", 2154)])
        assert out["ext_a"] == [2.0, 3.0, 2.0, 3.0]
        x, y = out["ext_l93"][0], out["ext_l93"][1]
        assert 2 < x < 4 and 45 < y < 50  # Lambert-93 -> degrés
        assert bounded_table_extent(s, _info("ext_l93", 2154)) == pytest.approx(out["ext_l93"])


@pytest.mark.postgis
def test_broken_table_does_not_cost_the_other_extents(tables, pg_session_factory):
    with pg_session_factory() as s:
        out = table_extents(s, [_info("ext_a"), _info("ext_missing"), _info("ext_l93", 2154)])
        assert out["ext_a"] == [2.0, 3.0, 2.0, 3.0]
        assert "ext_missing" not in out  # erreur SQL hors délai : pas d'emprise (pas le monde)
        assert bounded_table_extent(s, _info("ext_missing")) is None
        assert "ext_l93" in out
        assert s.scalar(text("SELECT 1")) == 1  # transaction saine


@pytest.mark.postgis
def test_timeout_falls_back_to_world_and_restores_the_delay(
    tables, pg_session_factory, monkeypatch
):
    with pg_session_factory() as s:
        s.execute(text("DROP TABLE IF EXISTS ext_slow"))
        s.execute(text("CREATE TABLE ext_slow (id serial PRIMARY KEY, geom geometry(Point, 4326))"))
        s.execute(
            text(
                "INSERT INTO ext_slow (geom) SELECT ST_SetSRID(ST_MakePoint(i % 90, i % 45), 4326) "
                "FROM generate_series(1, 400000) i"
            )
        )
        s.commit()
        before = s.scalar(text("SELECT current_setting('statement_timeout')"))
        monkeypatch.setattr(extent, "EXTENT_STATEMENT_TIMEOUT_MS", 1)
        assert bounded_table_extent(s, _info("ext_slow")) == WORLD
        assert table_extents(s, [_info("ext_slow")]) == {"ext_slow": WORLD}
        assert s.scalar(text("SELECT 1")) == 1
        assert s.scalar(text("SELECT current_setting('statement_timeout')")) == before


@pytest.mark.postgis
def test_page_budget_is_shared_not_per_table(tables, pg_session_factory, monkeypatch):
    """Horloge factice (+1 s par lecture, budget 3 s) : la requête groupée échoue (table
    cassée), le repli consomme le reste du budget, les tables suivantes reçoivent le monde
    sans requête supplémentaire."""
    clock = iter(range(100))
    monkeypatch.setattr(extent.time, "monotonic", lambda: float(next(clock)))
    with pg_session_factory() as s:
        out = table_extents(s, [_info("ext_missing"), _info("ext_a"), _info("ext_l93", 2154)])
    assert out == {"ext_a": WORLD, "ext_l93": WORLD}


def test_detail_extent_and_crs_use_the_same_srid():
    """Détail : la bbox est calculée avec `Collection.srid`, celui du storageCrs annoncé (liste
    idem), pas avec le SRID introspecté."""
    from types import SimpleNamespace

    from app.collections.routes import _extent_and_crs

    seen = {}

    def provider(session, info, tenant_id):
        seen["srid"] = info.srid
        return [0.0, 0.0, 1.0, 1.0]

    col = SimpleNamespace(id="c", table_name="t", tenant_id="t1", geometry_column="geom", srid=2154)
    out = _extent_and_crs(None, col, lambda s, t: _info(t, 4326), provider)
    assert seen["srid"] == 2154
    assert "2154" in out["storageCrs"]
