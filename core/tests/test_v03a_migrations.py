# SPDX-License-Identifier: Apache-2.0
"""Migration 0200 (v0.3-A, D14) rejouée pour de vrai sur une base NON vide, dans les deux
sens (piège n°8). Base jetable, jamais le schéma partagé."""

import json

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_l8_migrations import _insert
from tests.test_l8_migrations import migrate as migrate  # noqa: F401  (fixture)
from tests.test_l8_migrations import throwaway_url as throwaway_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.postgis

PIPELINE = {
    "pipeline": {
        "nodes": [
            {
                "id": "r",
                "kind": "reader",
                "op": "reader.collection",
                "params": {"collectionId": "c"},
            },
            {
                "id": "s",
                "kind": "transform",
                "op": "transform.simplify",
                "params": {"tolerance": 0.01},
            },
            {
                "id": "j",
                "kind": "transform",
                "op": "transform.spatialJoin",
                "params": {"predicate": "dwithin", "distance": 0.1},
            },
            {
                "id": "b",
                "kind": "transform",
                "op": "transform.buffer",
                "params": {"distance": 5, "unit": "meters"},
            },
            {"id": "b2", "kind": "transform", "op": "transform.buffer", "params": {"distance": 5}},
            {"id": "k", "kind": "transform", "op": "transform.chop", "params": {"maxVertices": 50}},
            {
                "id": "n",
                "kind": "transform",
                "op": "transform.neighborFinder",
                "params": {"count": 1, "unit": "meters"},
            },
        ],
        "edges": [],
    }
}
APP = {"widgets": [{"op": "transform.simplify", "params": {}}]}


def _seed(conn) -> None:
    _insert(conn, "tenants", id="t1", slug="t1", name="T")
    _insert(conn, "roles", id="r1", tenant_id="t1", name="r")
    _insert(conn, "users", id="u1", tenant_id="t1", oidc_sub="s1", username="u1", role_id="r1")
    for item in ("i1", "i2"):
        _insert(conn, "items", id=item, tenant_id="t1", owner_id="u1")
    _insert(conn, "configs", id="cfg1", tenant_id="t1", kind="pipeline", item_id="i1")
    _insert(conn, "configs", id="cfg2", tenant_id="t1", kind="app", item_id="i2")
    for cid, version, data in [("cfg1", 1, PIPELINE), ("cfg1", 2, PIPELINE), ("cfg2", 1, APP)]:
        _insert(
            conn,
            "config_revisions",
            tenant_id="t1",
            config_id=cid,
            version=version,
            data=json.dumps(data),
        )


def _doc(conn, cid: str, version: int) -> dict:
    data = conn.execute(
        sa.text("SELECT data FROM config_revisions WHERE config_id = :c AND version = :v"),
        {"c": cid, "v": version},
    ).scalar_one()
    return data if isinstance(data, dict) else json.loads(data)


def _nodes(conn, cid: str, version: int) -> dict:
    return {n["id"]: n["params"] for n in _doc(conn, cid, version)["pipeline"]["nodes"]}


def test_0200_pins_native_on_stored_pipelines_and_downgrade_restores(migrate):
    cfg, engine = migrate
    command.upgrade(cfg, "0200-1")  # tête précédente, quelle qu'elle soit
    with engine.begin() as conn:
        _seed(conn)
    command.upgrade(cfg, "0200")
    with engine.connect() as conn:
        for version in (1, 2):  # toutes les révisions : un rollback de config reste fidèle
            n = _nodes(conn, "cfg1", version)
            assert n["s"] == {"tolerance": 0.01, "unit": "native"}
            assert n["j"]["unit"] == "native"
            assert n["k"]["unit"] == "native"
            assert n["n"]["unit"] == "meters"  # clé déjà présente : intouchée
            # buffer : défaut meters depuis AUD-005, intouché
            assert n["b"] == {"distance": 5, "unit": "meters"}
            assert n["b2"] == {"distance": 5}
            assert "unit" not in n["r"]
        assert _doc(conn, "cfg2", 1) == APP
    command.downgrade(cfg, "0200-1")
    with engine.connect() as conn:
        n = _nodes(conn, "cfg1", 1)
        assert n["s"] == {"tolerance": 0.01}
        assert "unit" not in n["j"] and "unit" not in n["k"] and "unit" not in n["n"]
        assert n["b"] == {"distance": 5, "unit": "meters"}
        assert _doc(conn, "cfg2", 1) == APP


def test_0200_op_list_names_real_unit_carrying_ops():
    """Garde contre une faute de frappe : chaque op figée par 0200 porte bien `unit`, et
    toute op qui portait `unit` à l'écriture de 0200 est figée (sauf buffer, déjà meters)."""
    import importlib.util
    from pathlib import Path

    from app.pipelines.ops.contracts import OPERATIONS

    versions = Path(__file__).resolve().parent.parent / "alembic" / "versions"
    path = versions / "0200_pipeline_distance_units.py"
    spec = importlib.util.spec_from_file_location("m0200", path)
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with_unit = {
        op
        for op, c in OPERATIONS.items()
        if c.params_schema is not None and "unit" in c.params_schema.model_fields
    }
    assert m.DISTANCE_OPS <= with_unit
    assert "transform.buffer" not in m.DISTANCE_OPS
