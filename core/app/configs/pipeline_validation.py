# SPDX-License-Identifier: Apache-2.0
"""Registry hook so app.configs can validate kind="pipeline" payloads without
importing app.pipelines (forbidden by the layered-architecture contract:
app.pipelines sits above app.configs). Structural graph checks (DAG
acyclic, linear+join topology — feasibility study §4.1 mitigation D1) live
here: they need no knowledge of the op catalogue. Per-node checks (op
exists, params match its manifest, collectionId exists/readable/writable)
are registered by app.pipelines.config_validation, imported for its side
effect by app.main — the only layer allowed to know about both. Mirrors
app.configs.dataset_validation exactly."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.configs.schemas import BuilderConfig, PipelineEdge, PipelineNode
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.users.models import User

NodeValidator = Callable[[Session, PipelineNode, list[PipelineEdge], User], None]

_node_validators: dict[str, NodeValidator] = {}


def register_pipeline_node_validator(op: str, validator: NodeValidator) -> None:
    _node_validators[op] = validator


def _check_topology(nodes: list[PipelineNode], edges: list[PipelineEdge]) -> None:
    primary_count: dict[str, int] = {}
    secondary_count: dict[str, int] = {}
    for edge in edges:
        bucket = secondary_count if edge.role == "secondary" else primary_count
        bucket[edge.to] = bucket.get(edge.to, 0) + 1
    for node_id, count in primary_count.items():
        if count > 1:
            raise ApiError(
                422,
                ErrorCode.NODE_HAS_MORE_THAN_ONE_INCOMING_EDGE_LINEAR_JOIN_TOPOLOGY_ONLY_S,
                f"node '{node_id}' has more than one incoming edge "
                "(linear+join topology only, SP-15a MVP)",
            )
    for node_id, count in secondary_count.items():
        if count > 1:
            raise ApiError(
                422,
                ErrorCode.NODE_HAS_MORE_THAN_ONE_SECONDARY_INCOMING_EDGE,
                f"node '{node_id}' has more than one secondary incoming edge",
            )

    # j06-002 : sans ces gardes, run_pipeline plantait sur un `assert` muet
    # après avoir déjà lu les sources.
    kind_by_id = {n.id: n.kind for n in nodes}
    for edge in edges:
        if kind_by_id.get(edge.to) == "reader":
            raise ApiError(
                422,
                ErrorCode.NODE_IS_A_READER_AND_CANNOT_HAVE_AN_INCOMING_EDGE,
                f"node '{edge.to}' is a reader and cannot have an incoming edge",
            )
        if kind_by_id.get(edge.from_) == "writer":
            raise ApiError(
                422,
                ErrorCode.NODE_IS_A_WRITER_AND_CANNOT_HAVE_AN_OUTGOING_EDGE,
                f"node '{edge.from_}' is a writer and cannot have an outgoing edge",
            )
        if edge.role == "secondary" and kind_by_id.get(edge.to) == "writer":
            raise ApiError(
                422,
                ErrorCode.NODE_IS_A_WRITER_AND_ACCEPTS_NO_SECONDARY_INPUT,
                f"node '{edge.to}' is a writer and accepts no secondary input",
            )
    has_incoming = {e.to for e in edges}
    for node in nodes:
        if node.kind != "reader" and node.id not in has_incoming:
            raise ApiError(
                422,
                ErrorCode.NODE_HAS_NO_INCOMING_EDGE,
                f"node '{node.id}' ({node.op}) has no incoming edge",
            )


def _check_acyclic(nodes: list[PipelineNode], edges: list[PipelineEdge]) -> None:
    adjacency: dict[str, list[str]] = {n.id: [] for n in nodes}
    for edge in edges:
        adjacency[edge.from_].append(edge.to)

    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n.id: WHITE for n in nodes}

    def visit(node_id: str) -> bool:
        color[node_id] = GRAY
        for neighbor in adjacency[node_id]:
            if color[neighbor] == GRAY:
                return True
            if color[neighbor] == WHITE and visit(neighbor):
                return True
        color[node_id] = BLACK
        return False

    if any(color[n.id] == WHITE and visit(n.id) for n in nodes):
        raise ApiError(
            422, ErrorCode.PIPELINE_GRAPH_MUST_BE_ACYCLIC, "pipeline graph must be acyclic"
        )


MIN_SCHEDULE_INTERVAL_MINUTES = 5


def _check_min_interval(cron: str) -> None:
    """AUD-084 : écriture seulement — une config déjà enregistrée reste lisible. 20 occurrences
    échantillonnées : un cron irrégulier (`0,1 * * * *`) a un écart minimal sous son pas moyen."""
    import croniter

    it = croniter.croniter(cron, datetime(2026, 1, 5, tzinfo=UTC))
    ticks = [it.get_next(datetime) for _ in range(20)]
    gap = min(b - a for a, b in zip(ticks, ticks[1:], strict=False))
    if gap < timedelta(minutes=MIN_SCHEDULE_INTERVAL_MINUTES):
        raise ApiError(
            422,
            ErrorCode.PLANIFICATION_TROP_FR_QUENTE_INTERVALLE_MINIMAL_MINUTES_LE_BALAY,
            f"planification trop fréquente : intervalle minimal "
            f"{MIN_SCHEDULE_INTERVAL_MINUTES} minutes (le balayage tourne toutes les 5 minutes)",
        )


def validate_pipeline_payload(session: Session, config: BuilderConfig, *, user: User) -> None:
    if config.kind != "pipeline":
        return
    payload = config.pipeline
    assert payload is not None  # guaranteed by BuilderConfig._require_kind_payload

    policy = payload.refreshPolicy
    if policy is not None and len(policy.cron.split()) != 5:
        # j06b-012 : le balayage ne tourne que toutes les 5 min, un cron à
        # 6 champs (secondes) n'aurait aucun sens. Écriture seulement.
        raise ApiError(
            422,
            ErrorCode.CRON_MUST_HAVE_EXACTLY_5_FIELDS,
            f"cron must have exactly 5 fields: {policy.cron!r}",
        )
    if policy is not None and policy.enabled:
        # revue L5 : une planification désactivée ne tourne pas, son cron reste enregistrable.
        _check_min_interval(policy.cron)
    _check_acyclic(payload.nodes, payload.edges)
    _check_topology(payload.nodes, payload.edges)

    for node in payload.nodes:
        validate_node(session, node, payload.edges, user)


def validate_node(
    session: Session, node: PipelineNode, edges: list[PipelineEdge], user: User
) -> None:
    validator = _node_validators.get(node.op)
    if validator is None:
        raise ApiError(422, ErrorCode.UNKNOWN_OP, f"unknown op '{node.op}'")
    validator(session, node, edges, user)
