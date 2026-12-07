# SPDX-License-Identifier: Apache-2.0
"""Parcours de démarrage (v0.5-F) : jeux d'exemple, gabarits avec données, chaînage, partage."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.starter.samples import list_samples, load_sample
from app.starter.schemas import LoadedSample, SampleInfo
from app.users.models import User

router = APIRouter()


@router.get("/samples", response_model=list[SampleInfo])
def get_samples(
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[SampleInfo]:
    return list_samples(session, tenant_id=user.tenant_id)


@router.post("/samples/{sample_id}/load", response_model=LoadedSample)
def post_sample_load(
    sample_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> LoadedSample:
    return load_sample(session, user=user, sample_id=sample_id)
