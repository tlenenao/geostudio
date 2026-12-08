# SPDX-License-Identifier: Apache-2.0
"""DATA-15 : les bornes d'exécution sont lisibles dans le catalogue, avant le run."""

from app.pipelines.ops import contracts
from app.pipelines.ops.contracts import OPERATIONS, op_limits, ops_catalog


def test_known_bounded_ops_expose_their_limits():
    limits = op_limits()
    assert limits["transform.neighborFinder"]["maxRowsWithoutDistance"] == 5000
    assert limits["transform.zonalStats"]["maxPolygons"] == 1000
    assert limits["transform.geocode"]["maxAddresses"] == 50_000
    assert limits["transform.route"]["maxRows"] == limits["transform.isochrone"]["maxRows"] == 500
    assert limits["transform.chop"]["maxFeatures"] == 20_000
    assert (
        limits["transform.intersector"]["maxFeatures"] == 2_000
    )  # MAX_AREA_FEATURES, pas MAX_FEATURES
    python_ops = [
        op
        for op, c in OPERATIONS.items()
        if c.execute and c.execute.__module__.endswith(".execute")
    ]
    assert python_ops and all(limits[op]["maxRows"] == 1_000_000 for op in python_ops)


def test_catalogue_carries_limits_only_when_present():
    catalog = ops_catalog()
    for op, entry in catalog.items():
        assert ("limits" in entry) == (op in op_limits())
    assert contracts  # module importé une fois (cycle d'import éventuel détecté ici)
