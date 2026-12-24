# SPDX-License-Identifier: Apache-2.0
"""Module de voie « sous-pipeline » (DATA-20, REV-540) : `transform.subPipeline`, le
transformer réutilisable (custom transformer FME, `ref()` dbt).

L'op n'est jamais exécutée telle quelle : `app.pipelines.subpipelines.expand_subpipelines`
remplace le nœud par les transformations du pipeline enfant AVANT la préparation du run ou de
l'aperçu. `execute` ne sert que de garde-fou si un chemin oubliait cette expansion.

Agrégé par app.pipelines.ops.contracts.LANE_MODULES ; ne jamais importer contracts/runtime/
registries au niveau module (cycle d'import)."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.operation_contract import OperationContract

OP = "transform.subPipeline"


class TransformSubPipelineParams(BaseModel):
    """Insère les transformations d'un autre pipeline (transformer réutilisable) à une
    version figée. Le pipeline enfant a un seul lecteur (son entrée, remplacée par le flux
    amont) et un seul écrivain (sa sortie, jamais exécuté) ; `parameters` lie ses paramètres
    de run.

    Droits : l'auteur du pipeline parent doit pouvoir lire le pipeline enfant à
    l'enregistrement, le propriétaire à chaque exécution ; les nœuds enfants s'exécutent sous
    l'identité du parent (collections, secrets). Imbrication bornée (MAX_DEPTH)."""

    pipelineId: str = Field(..., min_length=1)
    version: int = Field(..., ge=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


def execute_sub_pipeline(
    conn: Any, *, input_view: str, view_name: str, params: dict[str, Any]
) -> None:
    raise PipelineRuntimeError(f"{OP} : sous-pipeline non développé (expansion manquante)")


CONTRACTS: list[OperationContract] = [
    OperationContract(
        op=OP,
        kind="transform",
        params_schema=TransformSubPipelineParams,
        engine="duckdb",
        engine_license="MIT (DuckDB)",
        execute=execute_sub_pipeline,
    )
]
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}
