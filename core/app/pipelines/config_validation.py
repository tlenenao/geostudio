# SPDX-License-Identifier: Apache-2.0
"""Registers the real per-op node validators for kind="pipeline" configs
(see app.configs.pipeline_validation for why this indirection exists).
Imported for its side effect by app.main, the only layer allowed to know
about both app.pipelines and app.configs — mirrors
app.collections.dataset_validation exactly.

Boundary decision (design SP-15a, Global Constraints): only param SHAPE
(Pydantic) and referenced-collection existence/permission are checked here,
at save time. Bounded SQL expressions (filter.expr, derive.expr,
aggregate.metrics values) and transform.join.on column existence are only
checked at execution time (app.pipelines.expr_validation / runtime) — a bad
expression fails the run clearly, it never blocks saving the pipeline."""

from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.collections import repository as collections_repo
from app.configs.pipeline_validation import register_pipeline_node_validator, validate_node
from app.configs.schemas import PipelineNode
from app.configs.secret_usage import assert_secrets_usable, register_secret_usage_checker
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.pipelines import subpipelines
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.contracts import (
    BINARY_OPS,
    OP_PARAMS,
    REMOVED_OPS,
    blocked_experimental_ops,
    experimental_refusal,
    removed_ops,
    removed_refusal,
)
from app.pipelines.ops.subpipeline import OP as SUB_PIPELINE_OP
from app.secrets import repository as secrets_repo
from app.sharing.authorization import can
from app.users.models import User

_COLLECTION_PARAM_FIELD = {
    "reader.collection": "collectionId",
    "transform.join": "withCollectionId",
    "transform.intersection": "withCollectionId",
    "transform.countWithin": "withCollectionId",
    "transform.merge": "withCollectionId",
    "transform.detectChanges": "withCollectionId",
    "transform.mergeChildren": "withCollectionId",
    "transform.snapToLayer": "withCollectionId",
    "writer.collection": "collectionId",
    "writer.dataset": "collectionId",
} | {op: "withCollectionId" for op in BINARY_OPS}  # ops binaires des modules de voie FME
_WRITE_OPS = {"writer.collection", "writer.dataset"}


def _validate_params(node: PipelineNode) -> BaseModel:
    model = OP_PARAMS.get(node.op)
    if model is None:
        raise ApiError(422, ErrorCode.UNKNOWN_OP, f"unknown op '{node.op}'")
    try:
        return model.model_validate(node.params)
    except Exception as exc:  # pydantic.ValidationError, reported verbatim
        raise ApiError(422, ErrorCode.INVALID_PIPELINE_NODE, f"{node.op}: {exc}") from exc


def _require_readable_collection(session: Session, *, user: User, collection_id: str) -> None:
    collection = collections_repo.get_collection(
        session,
        tenant_id=user.tenant_id,
        collection_id=collection_id,
    )
    if collection is None:
        raise ApiError(
            422, ErrorCode.COLLECTION_NOT_FOUND, f"collection '{collection_id}' not found"
        )
    readable = can(
        session,
        user_id=user.id,
        action="read",
        item=collections_repo.get_access_facts(collection),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    )
    if not readable:
        # Same message as not-found: don't leak collection existence.
        raise ApiError(
            422, ErrorCode.COLLECTION_NOT_FOUND, f"collection '{collection_id}' not found"
        )


def _require_writable_collection(session: Session, *, user: User, collection_id: str) -> None:
    collection = collections_repo.get_collection(
        session,
        tenant_id=user.tenant_id,
        collection_id=collection_id,
    )
    if collection is None:
        raise ApiError(
            422, ErrorCode.COLLECTION_NOT_FOUND, f"collection '{collection_id}' not found"
        )
    writable = can(
        session,
        user_id=user.id,
        action="write",
        item=collections_repo.get_access_facts(collection),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    )
    if not writable or not collection.editable:
        raise ApiError(
            422,
            ErrorCode.COLLECTION_IS_NOT_WRITABLE,
            f"collection '{collection_id}' is not writable",
        )


def _secret_names(params: BaseModel) -> list[str | None]:
    """Valeurs des champs de params marqués `format: secret-name` dans leur schéma."""
    return [
        getattr(params, name)
        for name, f in type(params).model_fields.items()
        if isinstance(f.json_schema_extra, dict)
        and f.json_schema_extra.get("format") == "secret-name"
    ]


def _secret_usable(session: Session, user: User, name: str) -> bool:
    secret = secrets_repo.get_secret_by_name(session, tenant_id=user.tenant_id, name=name)
    return secret is None or secrets_repo.can_use_secret(session, user, secret)


register_secret_usage_checker(_secret_usable)


def _validate_node(session: Session, node: PipelineNode, edges: list[Any], user: User) -> None:
    if removed := removed_ops([node.op]):
        raise ApiError(422, ErrorCode.REMOVED_OP, removed_refusal(removed))
    if blocked := blocked_experimental_ops([node.op]):
        raise ApiError(422, ErrorCode.EXPERIMENTAL_OP_DISABLED, experimental_refusal(blocked))
    params = _validate_params(node)
    # REV-331 : l'exécution se fait sous l'identité du propriétaire — l'éditeur qui écrit
    # doit lui-même pouvoir utiliser le secret.
    assert_secrets_usable(session, user, _secret_names(params))
    field = _COLLECTION_PARAM_FIELD.get(node.op)
    has_secondary_edge = any(e.to == node.id and e.role == "secondary" for e in edges)

    if node.op in BINARY_OPS:
        has_primary_edge = any(e.to == node.id and e.role != "secondary" for e in edges)
        if not has_primary_edge:
            raise ApiError(
                422,
                ErrorCode.REQUIRES_A_PRIMARY_INPUT_EDGE,
                f"{node.op}: requires a primary input edge",
            )
        # BINARY_OPS ⊂ _COLLECTION_PARAM_FIELD (union ci-dessus) : la clé existe.
        collection_id = getattr(params, _COLLECTION_PARAM_FIELD[node.op])
        if has_secondary_edge and collection_id is not None:
            raise ApiError(
                422,
                ErrorCode.CANNOT_HAVE_BOTH_AND_A_SECONDARY_INPUT_EDGE,
                f"{node.op}: cannot have both '{field}' and a secondary input edge",
            )
        if not has_secondary_edge and collection_id is None:
            raise ApiError(
                422,
                ErrorCode.REQUIRES_EITHER_OR_A_SECONDARY_INPUT_EDGE,
                f"{node.op}: requires either '{field}' or a secondary input edge",
            )
        if collection_id is not None:
            _require_readable_collection(session, user=user, collection_id=collection_id)
        return

    if has_secondary_edge:
        raise ApiError(
            422,
            ErrorCode.DOES_NOT_ACCEPT_A_SECONDARY_INPUT_EDGE,
            f"{node.op}: does not accept a secondary input edge",
        )

    if field is None:
        return
    collection_id = getattr(params, field)
    if node.op in _WRITE_OPS:
        _require_writable_collection(session, user=user, collection_id=collection_id)
    else:
        _require_readable_collection(session, user=user, collection_id=collection_id)


def _validate_sub_pipeline(
    session: Session, node: PipelineNode, edges: list[Any], user: User
) -> None:
    """DATA-20 : l'auteur doit lire le pipeline enfant à la version figée, et chaque nœud
    enfant est revalidé sous SON identité (collections, secrets) — c'est elle qui s'exécute."""
    _validate_node(session, node, edges, user)
    try:
        child = subpipelines.resolve_child(session, node, tenant_id=user.tenant_id, user=user)
        subpipelines.child_ports(child, node.id)
    except PipelineRuntimeError as exc:
        raise ApiError(422, ErrorCode.INVALID_PIPELINE_NODE, str(exc)) from exc
    for child_node in child.nodes:
        if child_node.kind == "transform":
            validate_node(session, child_node, child.edges, user)


# Les op supprimées (DATA-08) passent aussi par _validate_node : refus nommant le remplacement
# plutôt que le générique « unknown op ».
for _op in (*OP_PARAMS, *REMOVED_OPS):
    register_pipeline_node_validator(_op, _validate_node)
register_pipeline_node_validator(SUB_PIPELINE_OP, _validate_sub_pipeline)
