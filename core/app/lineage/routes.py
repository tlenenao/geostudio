# SPDX-License-Identifier: Apache-2.0
"""GET /v1/{items|collections}/{id}/impact|lineage (ARC4-F15) — lecture seule, filtrée
par ce que l'utilisateur peut lire ; un objet illisible est indistinguable d'un absent.
+ GET …/dependencies et POST …/dependencies/fixes (DEPS, D13b)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependency import forbid_api_key, get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.input_model import InputModel
from app.lineage import dependencies, service
from app.lineage.service import NodeKey
from app.users.models import User

router = APIRouter()


class NodeRead(BaseModel):
    type: Literal["item", "collection"]
    id: str
    title: str
    resourceType: str


class DependentRead(NodeRead):
    depth: int  # 1 = dépendant direct
    direct: bool


class ImpactRead(BaseModel):
    target: NodeRead
    dependents: list[DependentRead]
    hiddenCount: int  # dépendants illisibles : comptés, jamais nommés


class LineageNodeRead(NodeRead):
    direction: Literal["upstream", "downstream"]


class NodeRef(BaseModel):
    type: Literal["item", "collection"]
    id: str


class EdgeRead(BaseModel):
    from_: NodeRef = Field(alias="from")  # « from utilise to »
    to: NodeRef

    model_config = {"populate_by_name": True}


class LineageRead(BaseModel):
    target: NodeRead
    nodes: list[LineageNodeRead]
    edges: list[EdgeRead]
    hiddenCount: int


class AudienceRead(BaseModel):
    type: Literal["group", "tenant", "anonymous"]
    id: str | None = None  # groupe
    name: str | None = None


class FixRead(BaseModel):
    id: str
    kind: Literal["grant", "remove_reference"]
    broader: bool  # le correctif ouvre plus large que l'audience (collection publique = anonyme)
    allowed: bool
    reason: Literal["share_required", "publish_rights_required", "write_required"] | None


class IssueRead(BaseModel):
    id: str
    code: Literal["missing_access", "unavailable_reference"]
    consumer: NodeRef
    dependency: NodeRead | None  # null pour une référence indisponible (jamais de titre)
    ref: str | None  # id brut, seulement pour une référence indisponible
    audience: AudienceRead | None
    ownerName: str | None
    fix: FixRead | None


class DependencyReportRead(LineageRead):
    sharingChecked: bool  # faux : l'acteur ne gère pas le partage, audiences non calculées
    # dépendances de rendu atteintes, seules contrôlées pour l'audience (le reste de l'amont non)
    renderedDependencies: list[NodeRef]
    truncated: bool  # analyse arrêtée à la profondeur 5 (différent d'une référence indisponible)
    issues: list[IssueRead]


class FixRequest(InputModel):
    fixIds: list[str] = Field(min_length=1, max_length=100)


class SkippedFixRead(BaseModel):
    fixId: str
    reason: Literal[
        "not_offered",
        "share_required",
        "publish_rights_required",
        "write_required",
        "broader_not_allowed",  # MCP sans allowBroader seulement ; jamais émis par REST
        "rejected",
    ]


class FixResultRead(BaseModel):
    applied: list[str]
    skipped: list[SkippedFixRead]


def _resolve(session: Session, user: User, key: NodeKey) -> service.Graph:
    graph = service.build_graph(session, tenant_id=user.tenant_id)
    if key not in graph.titles or key not in service.visible_nodes(session, user, {key}):
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    return graph


@router.get("/items/{item_id}/impact", response_model=ImpactRead)
def item_impact(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    key: NodeKey = ("item", item_id)
    return service.impact(session, user, key, graph=_resolve(session, user, key))


@router.get("/items/{item_id}/lineage", response_model=LineageRead)
def item_lineage(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    key: NodeKey = ("item", item_id)
    return service.lineage(session, user, key, graph=_resolve(session, user, key))


@router.get("/collections/{collection_id}/impact", response_model=ImpactRead)
def collection_impact(
    collection_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    key: NodeKey = ("collection", collection_id)
    return service.impact(session, user, key, graph=_resolve(session, user, key))


@router.get("/collections/{collection_id}/lineage", response_model=LineageRead)
def collection_lineage(
    collection_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    key: NodeKey = ("collection", collection_id)
    return service.lineage(session, user, key, graph=_resolve(session, user, key))


@router.get("/items/{item_id}/dependencies", response_model=DependencyReportRead)
def item_dependencies(
    item_id: str,
    audience: Literal["anonymous"] | None = Query(
        None,
        description="REV-500 : simule la seule audience anonyme (« et si je publiais ? »), "
        "sans rien écrire ; les correctifs restent ceux de l'état réel.",
    ),
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    """DEPS (D13b) : lignage + incohérences de dépendances + correctifs proposés à l'acteur."""
    key: NodeKey = ("item", item_id)
    return dependencies.dependency_report(
        session,
        user,
        key,
        graph=_resolve(session, user, key),
        simulate_anonymous=audience == "anonymous",
    )


@router.post(
    "/items/{item_id}/dependencies/fixes",
    response_model=FixResultRead,
    dependencies=[Depends(forbid_api_key)],  # session interactive, comme les liens de partage
)
def item_dependency_fixes(
    item_id: str,
    body: FixRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> dict:
    """Applique les correctifs encore proposés, sous les droits de l'acteur (jamais de retrait)."""
    key: NodeKey = ("item", item_id)
    graph = _resolve(session, user, key)
    return dependencies.apply_fixes(session, user, item_id, body.fixIds, graph=graph)
