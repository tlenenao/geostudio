# SPDX-License-Identifier: Apache-2.0
"""DATA-07/08 : transform.geocode contre Nominatim, transform.route/isochrone contre Valhalla,
tous deux chargés avec l'extrait OSM de Monaco (scripts/ci/real-services.sh up geo)."""

import pytest

from app.pipelines.connector_runtime import PostgresSecretResolver
from app.pipelines.ops import routing
from app.pipelines.ops.geocode import execute_geocode
from app.settings import reset_settings
from tests.realservice.conftest import real_url

pytestmark = pytest.mark.realservice


def test_geocode_finds_a_monaco_address(duck, loopback_egress, monkeypatch):
    url = real_url("nominatim")
    monkeypatch.setenv("CORE_GEOCODING_PROVIDER", "nominatim")
    monkeypatch.setenv("CORE_GEOCODING_URL", url.rstrip("/") + "/search")
    monkeypatch.setenv("CORE_GEOCODING_EGRESS_ALLOWLIST", "localhost")
    reset_settings()
    monkeypatch.setattr("app.pipelines.ops.geocode._PER_SECOND", 50.0)
    duck.execute(
        "CREATE TABLE inp AS SELECT * FROM (VALUES (1, 'Place du Casino, Monaco')) t(id, adresse)"
    )
    execute_geocode(duck, input_view="inp", view_name="out", params={"addressColumns": ["adresse"]})
    status, lon, lat, label = duck.execute(
        "SELECT geocode_status, ST_X(geometry), ST_Y(geometry), geocode_label FROM out"
    ).fetchone()
    assert status == "trouvé"
    assert label and "Monaco" in label
    assert 7.40 < lon < 7.44 and 43.72 < lat < 43.76


@pytest.fixture()
def monaco_points(duck, monkeypatch, rs_session, rs_tenant, rs_user):
    monkeypatch.setenv("CORE_ROUTING_URL", real_url("valhalla"))
    reset_settings()
    duck.execute(
        "CREATE TABLE pts AS SELECT 1 AS id, ST_Point(7.4197, 43.7311) AS geometry, "
        "7.4280 AS dlon, 43.7397 AS dlat"
    )
    return PostgresSecretResolver(rs_session, rs_tenant.id, rs_user)


def test_route_against_valhalla(duck, monaco_points):
    routing.execute_route(
        duck,
        input_view="pts",
        view_name="r",
        params={"destLonColumn": "dlon", "destLatColumn": "dlat"},
        secret_resolver=monaco_points,
        input_srid=4326,
    )
    km, gtype = duck.execute(
        "SELECT route_distance_km, ST_GeometryType(geometry) FROM r"
    ).fetchone()
    assert 0.5 < km < 5 and gtype == "LINESTRING"


def test_isochrone_against_valhalla(duck, monaco_points):
    routing.execute_isochrone(
        duck,
        input_view="pts",
        view_name="i",
        params={"minutes": [5]},
        secret_resolver=monaco_points,
        input_srid=4326,
    )
    n, gtype, area = duck.execute(
        "SELECT count(*), any_value(ST_GeometryType(geometry)), sum(ST_Area(geometry)) "
        "FROM i WHERE contour_minutes = 5"
    ).fetchone()
    assert n == 1 and gtype in ("POLYGON", "MULTIPOLYGON") and area > 0
