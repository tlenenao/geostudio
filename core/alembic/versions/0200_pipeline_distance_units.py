# SPDX-License-Identifier: Apache-2.0
"""v0.3-A (DATA-01, D14) : fige unit='native' sur les nœuds de pipeline déjà stockés.

Depuis cette révision, toute distance d'op vaut `meters` par défaut. Les pipelines
enregistrés avant gardent leur sens (unités du CRS) : la clé `unit: "native"` est posée
sur chaque nœud concerné, dans TOUTES les révisions (un rollback de config doit rester
fidèle). `transform.buffer` est exclu : son défaut est déjà `meters` depuis AUD-005.
Downgrade : la clé est retirée — un nœud créé en `meters` après l'upgrade redevient
natif (perte assumée, cf. CHANGELOG).

Revision ID: 0200
Revises: 0163
"""

import json

import sqlalchemy as sa

from alembic import op

revision = "0200"
down_revision = "0163"  # = `uv run alembic heads` au moment de l'écriture
branch_labels = None
depends_on = None

# Liste figée (une migration ne lit pas le registre vivant) : op qui portent `unit` au
# moment de 0200, hors `transform.buffer`.
DISTANCE_OPS = frozenset(
    {
        "transform.simplify",
        "transform.roundCoordinates",
        "transform.snapToLayer",
        "transform.densify",
        "transform.spatialJoin",
        "transform.neighborFinder",
        "transform.cleanAreaGapsOverlaps",
        "transform.amalgamateAreas",
        "transform.chop",
    }
)


def _rewrite(change) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT r.id, r.data FROM config_revisions r "
            "JOIN configs c ON c.id = r.config_id WHERE c.kind = 'pipeline'"
        )
    ).all()
    update = sa.text("UPDATE config_revisions SET data = :d WHERE id = :i").bindparams(
        sa.bindparam("d", type_=sa.JSON)
    )
    for rid, data in rows:
        doc = data if isinstance(data, dict) else json.loads(data)
        if not isinstance(doc, dict):
            continue
        nodes = (doc.get("pipeline") or {}).get("nodes") or []
        touched = False
        for node in nodes:
            if (
                isinstance(node, dict)
                and node.get("op") in DISTANCE_OPS
                and isinstance(node.get("params"), dict)
            ):
                touched |= change(node["params"])
        if touched:
            bind.execute(update, {"d": doc, "i": rid})


def _pin(params: dict) -> bool:
    if "unit" in params:
        return False
    params["unit"] = "native"
    return True


def _unpin(params: dict) -> bool:
    return params.pop("unit", None) is not None


def upgrade() -> None:
    _rewrite(_pin)


def downgrade() -> None:
    _rewrite(_unpin)
