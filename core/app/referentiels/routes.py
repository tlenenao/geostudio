# SPDX-License-Identifier: Apache-2.0
"""POST /v1/referentiels/communes (UX-16)."""

from collections.abc import Callable

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user, is_external_basemaps_enabled
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding.egress import EgressBlockedError
from app.input_model import InputModel
from app.referentiels.service import fetch_geojson, load_communes
from app.roles.guards import RequirePrivilege
from app.roles.privileges import Privilege
from app.users.models import User

router = APIRouter(prefix="/referentiels", tags=["referentiels"])


class CommunesLoadBody(InputModel):
    departement: str = Field(min_length=2, max_length=3)


class ReferentielLoaded(BaseModel):
    collectionId: str
    itemId: str | None
    itemResourceType: str | None = None  # "map" ou "dataset" : éditeur à ouvrir (REV-282b)


def get_communes_fetcher() -> Callable[[str], bytes]:  # surchargé en test
    return fetch_geojson


@router.post(
    "/communes",
    response_model=ReferentielLoaded,
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
)
def load_communes_route(
    body: CommunesLoadBody,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    fetch: Callable[[str], bytes] = Depends(get_communes_fetcher),
) -> ReferentielLoaded:
    # Déploiement souverain : aucune sortie vers data.geopf.fr.
    if not is_external_basemaps_enabled():
        raise ApiError(
            409, ErrorCode.CONFLICT, "Référentiels externes désactivés sur cette instance"
        )
    try:
        result = load_communes(
            session,
            tenant_id=user.tenant_id,
            user_id=user.id,
            departement=body.departement,
            fetch=fetch,
        )
    except (
        httpx.HTTPError,
        EgressBlockedError,
    ) as exc:  # un blocage d'egress n'est pas un HTTPError
        raise ApiError(502, ErrorCode.BAD_GATEWAY, "Géoplateforme injoignable") from exc
    return ReferentielLoaded(
        collectionId=result.collection_id,
        itemId=result.item_id,
        itemResourceType=result.item_resource_type,
    )
