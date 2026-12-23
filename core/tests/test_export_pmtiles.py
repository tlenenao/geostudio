# SPDX-License-Identifier: Apache-2.0
"""E06 : export PMTiles (tuiles vectorielles MVT, driver GDAL) d'une collection."""

import geopandas as gpd
import pyogrio
import pytest

from app.analytics.export import (
    EXPORT_MEDIA_TYPES,
    NoGeometryToTileError,
    export_job_max,
    features_to_format,
    features_to_pmtiles,
)
from app.features.routes import EXPORT_FORMATS_ITEMS
from app.harvest.routes import _EXPORT_FORMATS_ITEMS
from tests.test_dataexport_routes import _add_items, starter  # noqa: F401
from tests.test_features_export_routes import _as, _register
from tests.test_features_export_routes import env as _env

env = _env

FEATURES = [
    {
        "type": "Feature",
        "properties": {"nom": "A", "n": 1},
        "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
    },
    {"type": "Feature", "properties": {"nom": "B", "n": 2}, "geometry": None},
]


def test_pmtiles_reads_back_as_vector_tiles(tmp_path):
    data = features_to_pmtiles(FEATURES)
    assert data[:7] == b"PMTiles"
    path = tmp_path / "out.pmtiles"
    path.write_bytes(data)
    assert pyogrio.list_layers(path)[0][0] == "features"
    frame = gpd.read_file(path, engine="pyogrio")
    assert list(frame["nom"]) == ["A"]  # la géométrie nulle n'a pas de tuile


@pytest.mark.parametrize(
    "features",
    [[], [FEATURES[1]]],
    ids=["empty", "only-null-geometry"],
)
def test_pmtiles_without_geometry_is_a_user_error(features):
    with pytest.raises(NoGeometryToTileError):
        features_to_pmtiles(features)


def test_pmtiles_is_routed_and_bounded():
    assert "pmtiles" in EXPORT_FORMATS_ITEMS and "pmtiles" in _EXPORT_FORMATS_ITEMS
    assert EXPORT_MEDIA_TYPES["pmtiles"] == "application/vnd.pmtiles"
    assert features_to_format(FEATURES, format="pmtiles")[:7] == b"PMTiles"
    assert export_job_max("pmtiles") == 200_000


def test_pmtiles_export_of_a_collection_is_always_asynchronous(env, starter):  # noqa: F811
    """Tuilage lent (~1 s / 1 000 entités) : jamais dans la requête HTTP."""
    app, client, admin, _r, _p, tenant_id, _S = env
    col = _register(app, client, admin, public=True)
    _as(app, admin)
    _add_items(client, col["id"], 1)
    resp = client.get(f"/v1/collections/{col['id']}/export/items?format=pmtiles")
    assert resp.status_code == 202
    assert starter == [(resp.json()["jobId"], tenant_id)]


def test_pmtiles_export_of_an_empty_selection_is_422(env, starter):  # noqa: F811
    app, client, admin, *_ = env
    col = _register(app, client, admin, public=True)
    _as(app, admin)
    resp = client.get(f"/v1/collections/{col['id']}/export/items?format=pmtiles")
    assert resp.status_code == 422
    assert resp.json()["errors"][0]["code"] == "no_geometry"
    assert not starter
