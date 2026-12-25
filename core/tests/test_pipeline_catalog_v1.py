# SPDX-License-Identifier: Apache-2.0
"""DATA P6 : catalogue 1.0 sans zone grise ; palette « Essentiels » cohérente."""

from app.pipelines.ops import contracts


def test_no_experimental_op_in_1_0():
    assert contracts.EXPERIMENTAL_OPS == frozenset()
    assert not [op for op, c in contracts.OPERATIONS.items() if c.experimental]


def test_raw_catalog_size_is_measured():
    # 150 à la base du couloir − 11 supprimées ; + 3 rétablies (E05 : terrain, rééchantillonnage,
    # vectorisation raster) + 1 (E05 : MNT par triangulation GEOS, transform.demGenerator)
    # + transform.subPipeline (DATA-20, P13)
    # + transform.nearest et transform.cluster (analyse spatiale liée à la carte).
    assert len(contracts.OPERATIONS) == 147


def test_essentials_exist_cover_each_kind_and_are_flagged():
    assert contracts.ESSENTIAL_OPS <= contracts.OPERATIONS.keys()
    kinds = {contracts.OP_KINDS[op] for op in contracts.ESSENTIAL_OPS}
    assert kinds == {"reader", "transform", "writer"}
    assert 12 <= len(contracts.ESSENTIAL_OPS) <= 20
    catalog = contracts.ops_catalog()
    assert contracts.ESSENTIAL_OPS <= catalog.keys()
    assert all(catalog[op]["essential"] for op in contracts.ESSENTIAL_OPS)
    assert catalog["transform.triangulate"]["essential"] is False
