# SPDX-License-Identifier: Apache-2.0
"""Briques communes de l'exécution d'un pipeline (découpées de app.pipelines.runtime, Q01) :
statistique de nœud, littéral SQL, erreur métier d'un nœud, points de reprise.
Réexportées par app.pipelines.runtime (chemin d'import historique)."""

import logging
import re
from typing import Any

import duckdb
from duckdb import DuckDBPyConnection

from app.analytics.duckdb_conn import fetch_row
from app.configs.schemas import PipelineNode
from app.pipelines.checkpoints import Checkpoint
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.expr_validation import validate_bounded_expr
from app.pipelines.ops.schemas import (
    TransformAggregateParams,
    TransformDeriveParams,
    TransformFilterParams,
    TransformH3AggregateParams,
)
from app.sql_ident import quote_ident_duckdb as _qi

# Nom historique : la configuration des journaux et leurs filtres ne changent pas.
logger = logging.getLogger("app.pipelines.runtime")


class NodeStat:
    def __init__(
        self,
        node_id: str,
        op: str,
        row_count: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.nodeId = node_id
        self.op = op
        self.rowCount = row_count
        self.extra = extra or {}  # F1/F2 : détail d'écriture, rejets, rapport qualité

    def to_dict(self) -> dict[str, Any]:
        return {"nodeId": self.nodeId, "op": self.op, "rowCount": self.rowCount, **self.extra}


def _ql(value: str) -> str:
    # Littéral SQL DuckDB (jamais un identifiant, contrairement à _qi
    # ci-dessus) — ST_Read()/COPY ... TO n'acceptent pas de paramètre lié
    # pour leur argument chemin, donc tout chemin utilisateur interpolé DOIT
    # passer par ici. Même patron que app.collections.ddl._quote_literal /
    # app.analytics.aggregate._quote_literal (duplication déjà acceptée
    # dans ce dépôt, même raisonnement que _qi lui-même).
    return "'" + value.replace("'", "''") + "'"


_WRITE_BATCH_SIZE = 2000


def _validate_node_exprs(conn: duckdb.DuckDBPyConnection, node: PipelineNode) -> None:
    if node.op == "transform.filter":
        validate_bounded_expr(conn, TransformFilterParams.model_validate(node.params).expr)
    elif node.op == "transform.derive":
        validate_bounded_expr(conn, TransformDeriveParams.model_validate(node.params).expr)
    elif node.op == "transform.aggregate":
        agg = TransformAggregateParams.model_validate(node.params)
        for metric_expr in agg.metrics.values():
            validate_bounded_expr(conn, metric_expr)
    elif node.op == "transform.h3Aggregate":
        h3 = TransformH3AggregateParams.model_validate(node.params)
        for metric_expr in h3.metrics.values():
            validate_bounded_expr(conn, metric_expr)


def _checkpoint_save(
    checkpoint: Checkpoint,
    conn: DuckDBPyConnection,
    node_id: str,
    view_name: str,
    srid: int,
    cursors: dict[str, Any] | None,
) -> None:
    """Best-effort : un disque plein ou une erreur d'écriture coûte la reprise
    de ce nœud, jamais le run. Aucun point de reprise après une publication de raster
    dans ce run (revue finale FME, I2) : l'item est annulé avec la transaction du run en
    cas d'échec, une reprise rechargerait un `raster_item_id` fantôme."""
    from app.raster.publish import RUN_PUBLISHED_KEYS

    if RUN_PUBLISHED_KEYS.get():
        return
    try:
        checkpoint.save(conn, node_id, view_name, srid, cursors)
    except Exception:  # noqa: BLE001
        logger.warning("point de reprise du nœud %s non écrit", node_id, exc_info=True)


def _node_error(node: PipelineNode, exc: Exception) -> PipelineRuntimeError:
    """j06b-007 : message métier (nœud + cause) au lieu du texte brut DuckDB
    (SQL interne, noms de vues node_*, LINE 1) ; le détail reste dans les logs."""
    logger.warning("pipeline node %s (%s) failed: %s", node.id, node.op, exc)
    cause = re.sub(r"^[\w ]+ Error:\s*", "", str(exc).splitlines()[0] if str(exc) else "")
    cause = re.sub(r"\bnode_\w+", "l'entrée du nœud", cause)
    return PipelineRuntimeError(
        f"nœud '{node.id}' ({node.op}) : {cause or 'échec de l’opération'}", node_id=node.id
    )


def _view_row_count(conn: DuckDBPyConnection, view_name: str) -> int:
    return int(fetch_row(conn, f"SELECT count(*) FROM {_qi(view_name)}")[0])
