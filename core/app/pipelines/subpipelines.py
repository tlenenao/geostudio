# SPDX-License-Identifier: Apache-2.0
"""Expansion des sous-pipelines (DATA-20, REV-540).

Un nœud `transform.subPipeline` désigne un pipeline enfant à une version figée (révision
immuable de sa config). Avant la préparation d'un run ou d'un aperçu, le nœud est remplacé
par les transformations de l'enfant : le lecteur unique de l'enfant (son entrée) devient le
nœud amont du parent, son écrivain unique (sa sortie) disparaît, et sa dernière
transformation prend l'id du nœud — l'aval, l'aperçu `up_to` et les statistiques gardent le
même id. Les autres nœuds enfants deviennent `<id du nœud>__<id enfant>`.

Le graphe obtenu est un pipeline ordinaire : mêmes gardes d'exécution (collections, RLS,
secrets) sous l'identité du run parent. Les révisions étant immuables et une version
référencée devant exister à l'enregistrement, un cycle est impossible ; MAX_DEPTH borne tout
de même l'imbrication (défense en profondeur)."""

from sqlalchemy.orm import Session

from app.configs import repository as configs_repo
from app.configs.pipeline_params import PipelineParamError, apply_params, resolve_params
from app.configs.schemas import PipelineNode, PipelinePayload
from app.items import repository as items_repo
from app.pipelines.compiler import predecessor_id
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.subpipeline import OP, TransformSubPipelineParams
from app.sharing.authorization import can
from app.users.models import User

MAX_DEPTH = 3


def load_child(
    session: Session | None, *, tenant_id: str, user: User | None, pipeline_id: str, version: int
) -> PipelinePayload:
    """Révision `version` du pipeline `pipeline_id`, si `user` peut le lire (sinon même
    message qu'un pipeline absent : pas de fuite d'existence)."""
    if session is None or user is None:
        raise PipelineRuntimeError(f"{OP} : exécution hors du cœur non prise en charge")
    facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=pipeline_id)
    record = configs_repo.get_config_by_item(session, pipeline_id) if facts else None
    config = None
    if facts and record and can(session, user_id=user.id, action="read", item=facts):
        config = configs_repo.get_revision_config(session, record.id, version)
    if config is None or config.kind != "pipeline" or config.pipeline is None:
        raise PipelineRuntimeError(
            f"{OP} : pipeline enfant '{pipeline_id}' (version {version}) introuvable"
        )
    return config.pipeline


def resolve_child(
    session: Session | None,
    node: PipelineNode,
    *,
    tenant_id: str,
    user: User | None,
    depth: int = 1,
) -> PipelinePayload:
    """Pipeline enfant du nœud : chargé, paramètres liés, sous-pipelines imbriqués développés."""
    if depth > MAX_DEPTH:
        raise PipelineRuntimeError(
            f"{OP} : sous-pipelines imbriqués sur plus de {MAX_DEPTH} niveaux"
        )
    p = TransformSubPipelineParams.model_validate(node.params)
    child = load_child(
        session, tenant_id=tenant_id, user=user, pipeline_id=p.pipelineId, version=p.version
    )
    try:
        child = apply_params(child, resolve_params(child.parameters, p.parameters))
    except PipelineParamError as exc:
        raise PipelineRuntimeError(f"{OP} '{node.id}' : {exc}") from exc
    return expand_subpipelines(session, child, tenant_id=tenant_id, user=user, _depth=depth)


def child_ports(child: PipelinePayload, node_id: str) -> tuple[str, str, str]:
    """(lecteur, écrivain, dernière transformation) de l'enfant, ou refus de sa forme."""
    readers = [n.id for n in child.nodes if n.kind == "reader"]
    writers = [n.id for n in child.nodes if n.kind == "writer"]
    if len(readers) != 1 or len(writers) != 1:
        raise PipelineRuntimeError(
            f"{OP} '{node_id}' : le pipeline enfant doit avoir exactement un lecteur (entrée) "
            "et un écrivain (sortie)"
        )
    tail = predecessor_id(writers[0], child.edges)
    if tail is None or tail == readers[0]:
        raise PipelineRuntimeError(
            f"{OP} '{node_id}' : le pipeline enfant doit contenir au moins une transformation "
            "avant sa sortie"
        )
    return readers[0], writers[0], tail


def splice(parent: PipelinePayload, node: PipelineNode, child: PipelinePayload) -> PipelinePayload:
    reader, writer, tail = child_ports(child, node.id)
    upstream = predecessor_id(node.id, parent.edges)
    if upstream is None:
        raise PipelineRuntimeError(f"{OP} '{node.id}' : aucune entrée")
    rename = {n.id: f"{node.id}__{n.id}" for n in child.nodes if n.kind == "transform"}
    rename |= {tail: node.id, reader: upstream}
    nodes = [n for n in parent.nodes if n.id != node.id] + [
        n.model_copy(update={"id": rename[n.id]}) for n in child.nodes if n.kind == "transform"
    ]
    if len({n.id for n in nodes}) != len(nodes):
        raise PipelineRuntimeError(f"{OP} '{node.id}' : collision d'identifiants de nœud")
    edges = [e for e in parent.edges if e.to != node.id] + [
        e.model_copy(
            update={"id": f"{node.id}__{e.id}", "from_": rename[e.from_], "to": rename[e.to]}
        )
        for e in child.edges
        if e.to != writer
    ]
    return parent.model_copy(update={"nodes": nodes, "edges": edges})


def expand_subpipelines(
    session: Session | None,
    payload: PipelinePayload,
    *,
    tenant_id: str,
    user: User | None,
    _depth: int = 0,
) -> PipelinePayload:
    """`payload` sans nœud `transform.subPipeline` (inchangé s'il n'en a pas). Appelé APRÈS la
    résolution des paramètres du parent ; idempotent."""
    for node in [n for n in payload.nodes if n.op == OP]:
        child = resolve_child(session, node, tenant_id=tenant_id, user=user, depth=_depth + 1)
        payload = splice(payload, node, child)
    return payload
