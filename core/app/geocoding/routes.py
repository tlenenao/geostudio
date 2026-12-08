# SPDX-License-Identifier: Apache-2.0
"""GET /v1/geocode (REV-102) : proxy authentifié vers le fournisseur de
géocodage. Le navigateur ne parle qu'au cœur (pas de changement CSP
connect-src) ; groupe de rate limit dédié « geocode »."""

import logging

import httpx
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding import jobs as geocode_jobs
from app.geocoding.batch import MAX_BATCH, BatchBusy, BatchRow, geocode_batch
from app.geocoding.egress import EgressBlockedError
from app.geocoding.provider import Geocoder, GeocodeResult, get_geocoder
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.users.models import User

router = APIRouter(prefix="/geocode", tags=["geocoding"])


class GeocodeResponse(BaseModel):
    results: list[GeocodeResult]


@router.get("", response_model=GeocodeResponse)
def geocode(
    q: str = Query(min_length=3, max_length=200),
    limit: int = Query(default=5, ge=1, le=10),
    _user: User = Depends(get_current_user),
    geocoder: Geocoder = Depends(get_geocoder),
) -> GeocodeResponse:
    try:
        return GeocodeResponse(results=geocoder.search(q, limit))
    # Réponse amont illisible (JSON invalide, feature sans géométrie) = même
    # 502 que l'amont injoignable : jamais de 500 ni de fuite réseau interne.
    except (
        EgressBlockedError,
        httpx.HTTPError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as exc:
        raise ApiError(
            502,
            ErrorCode.LE_SERVICE_DE_G_OCODAGE_EST_INDISPONIBLE,
            "Le service de géocodage est indisponible.",
        ) from exc


class BatchRequest(BaseModel):
    addresses: list[str] = Field(min_length=1, max_length=MAX_BATCH)


class BatchResponse(BaseModel):
    results: list[BatchRow]
    found: int
    not_found: int
    errors: int


# CORE-22 : la voie synchrone occupe un fil ~15 s pour 500 adresses ; remplacée par le lot
# asynchrone avec reprise (POST /v1/geocode/jobs). Retrait prévu avec la 1.0.
_DEPRECATION_HEADERS = {
    "Deprecation": "@1796515200",  # RFC 9745 : dépréciée depuis le 2026-12-06
    "Sunset": "Thu, 01 Jul 2027 00:00:00 GMT",  # RFC 8594
    "Link": '</v1/geocode/jobs>; rel="successor-version"',
}


@router.post(
    "/batch",
    response_model=BatchResponse,
    deprecated=True,
    openapi_extra={"x-sunset": "2027-07-01"},  # même date que l'en-tête Sunset
)
def geocode_many(
    body: BatchRequest,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    geocoder: Geocoder = Depends(get_geocoder),
) -> BatchResponse:
    """Dépréciée (CORE-22) : utiliser POST /v1/geocode/jobs (jusqu'à 5000 adresses, reprise)."""
    response.headers.update(_DEPRECATION_HEADERS)
    require_privilege(session, user, Privilege.DATA_MANAGE.value)  # REV-398 : coût d'egress
    if any(not 3 <= len(a) <= 200 for a in body.addresses):
        raise ApiError(
            422,
            ErrorCode.CHAQUE_ADRESSE_DOIT_FAIRE_3_200_CARACT_RES,
            "Chaque adresse doit faire 3 à 200 caractères.",
        )
    try:
        rows = geocode_batch(geocoder, body.addresses)
    except BatchBusy:
        raise ApiError(
            429,
            ErrorCode.UN_LOT_DE_G_OCODAGE_EST_D_J_EN_COURS_R_ESSAYEZ,
            "Un lot de géocodage est déjà en cours, réessayez.",
        ) from None
    errors = sum(r.status == "erreur" for r in rows)
    if errors == len(rows):  # amont injoignable/bloqué : même 502 que GET /geocode
        raise ApiError(
            502,
            ErrorCode.LE_SERVICE_DE_G_OCODAGE_EST_INDISPONIBLE,
            "Le service de géocodage est indisponible.",
        )
    return BatchResponse(
        results=rows,
        found=sum(r.status == "trouvé" for r in rows),
        not_found=sum(r.status == "non_trouvé" for r in rows),
        errors=errors,
    )


class GeocodeJobRequest(BaseModel):
    addresses: list[str] = Field(min_length=1, max_length=geocode_jobs.MAX_JOB_ADDRESSES)


class GeocodeJobOut(BaseModel):
    id: str
    status: str
    total: int
    processed: int
    found: int
    not_found: int
    errors: int
    error: str | None = None
    results: list[BatchRow] | None = None  # présents seulement une fois le job terminé


def _job_out(job) -> GeocodeJobOut:
    rows = [BatchRow(**r) for r in job.results]
    done = job.status == "succeeded"
    return GeocodeJobOut(
        id=job.id,
        status=job.status,
        total=len(job.addresses),
        processed=len(rows),
        found=sum(r.status == "trouvé" for r in rows),
        not_found=sum(r.status == "non_trouvé" for r in rows),
        errors=sum(r.status == "erreur" for r in rows),
        error=job.error,
        results=rows if done else None,
    )


@router.post("/jobs", response_model=GeocodeJobOut, status_code=202)
def create_geocode_job(
    body: GeocodeJobRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> GeocodeJobOut:
    """Lot asynchrone avec reprise (REV-367 j) : jusqu'à 5000 adresses, progression
    par GET /geocode/jobs/{id}. Remplace le POST /batch synchrone, déprécié."""
    require_privilege(session, user, Privilege.DATA_MANAGE.value)  # REV-398
    if any(not 3 <= len(a) <= 200 for a in body.addresses):
        raise ApiError(
            422,
            ErrorCode.CHAQUE_ADRESSE_DOIT_FAIRE_3_200_CARACT_RES,
            "Chaque adresse doit faire 3 à 200 caractères.",
        )
    active = geocode_jobs.count_active_jobs(session, tenant_id=user.tenant_id, user_id=user.id)
    if active >= geocode_jobs.MAX_ACTIVE_JOBS_PER_USER:  # AUD-156
        raise ApiError(
            429,
            ErrorCode.TROP_DE_LOTS_DE_G_OCODAGE_EN_COURS_R_ESSAYEZ_PLUS_TARD,
            "Trop de lots de géocodage en cours, réessayez plus tard.",
        )
    job = geocode_jobs.create_job(
        session, tenant_id=user.tenant_id, user_id=user.id, addresses=body.addresses
    )
    out = _job_out(job)
    session.commit()  # commit avant defer ; sinon le balayage reprend le job `pending`
    try:
        geocode_jobs.run_geocode_job.defer(job_id=job.id, tenant_id=user.tenant_id)
    except Exception:
        logging.getLogger(__name__).exception("geocode job %s : defer échoué", job.id)
    return out


@router.get("/jobs/{job_id}", response_model=GeocodeJobOut)
def get_geocode_job(
    job_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> GeocodeJobOut:
    job = geocode_jobs.get_job(session, job_id, user.tenant_id)
    if job is None or job.created_by != user.id:
        raise ApiError(404, ErrorCode.JOB_DE_G_OCODAGE_INTROUVABLE, "Job de géocodage introuvable.")
    return _job_out(job)


class ReverseResponse(BaseModel):
    result: GeocodeResult | None


@router.get("/reverse", response_model=ReverseResponse)
def reverse_geocode(
    lon: float = Query(ge=-180, le=180),
    lat: float = Query(ge=-90, le=90),
    _user: User = Depends(get_current_user),
    geocoder: Geocoder = Depends(get_geocoder),
) -> ReverseResponse:
    try:
        return ReverseResponse(result=geocoder.reverse(lon, lat))
    except (
        EgressBlockedError,
        httpx.HTTPError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    ) as exc:
        raise ApiError(
            502,
            ErrorCode.LE_SERVICE_DE_G_OCODAGE_EST_INDISPONIBLE,
            "Le service de géocodage est indisponible.",
        ) from exc
