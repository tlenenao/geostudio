# SPDX-License-Identifier: Apache-2.0
"""Parcours de démarrage (v0.5-F) : jeux d'exemple, gabarits avec données, chaînage, partage."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.sharing.schemas import Sharing
from app.starter.derive import derive_dashboard
from app.starter.propagation import propagate_sharing
from app.starter.samples import list_samples, load_sample
from app.starter.schemas import (
    CreatedItem,
    DerivedDashboardRequest,
    LoadedSample,
    PropagationReport,
    SampleInfo,
    TemplateInstanceRequest,
)
from app.starter.templates import instantiate_template
from app.users.models import User

router = APIRouter()


@router.get("/samples", response_model=list[SampleInfo])
def get_samples(
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[SampleInfo]:
    return list_samples(session, user=user)


@router.post("/samples/{sample_id}/load", response_model=LoadedSample)
def post_sample_load(
    sample_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> LoadedSample:
    return load_sample(session, user=user, sample_id=sample_id)


@router.post("/templates/{template_id}/instances", response_model=CreatedItem, status_code=201)
def post_template_instance(
    template_id: str,
    body: TemplateInstanceRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> CreatedItem:
    return instantiate_template(
        session,
        user=user,
        template_id=template_id,
        title=body.title,
        with_sample=body.withSample,
        slug=body.slug,
    )


@router.post("/items/{item_id}/derived-dashboard", response_model=CreatedItem, status_code=201)
def post_derived_dashboard(
    item_id: str,
    body: DerivedDashboardRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> CreatedItem:
    return derive_dashboard(session, user=user, map_item_id=item_id, title=body.title)


@router.post("/items/{item_id}/sharing/propagate", response_model=PropagationReport)
def post_propagate_sharing(
    item_id: str,
    proposed: Sharing | None = None,
    dry_run: Annotated[bool, Query(alias="dryRun")] = False,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> PropagationReport:
    # Re-revue v0.5-F (I-B) : `dryRun` = aperçu exact sans écriture ; le corps (partage
    # proposé, pas encore enregistré) n'est lu qu'en dry run.
    return propagate_sharing(
        session, user=user, item_id=item_id, dry_run=dry_run, proposed=proposed if dry_run else None
    )
