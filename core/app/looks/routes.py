# SPDX-License-Identifier: Apache-2.0
"""Marque blanche par tenant (refonte UI, T13 ; étude d'abstraction §5, option B).

- `GET/PUT/DELETE /tenant/brand` : le document de marque du tenant de l'appelant. Lecture
  ouverte à tout utilisateur authentifié du tenant (rien de secret : la marque est affichée à
  tous) ; écriture sous `tenant.brand.manage`, auditée.
- `GET /looks/tenant-<id>.css` : CSS STATIQUE du look, public (un `<link>` n'envoie pas de
  jeton, et la page de connexion porte déjà la marque), servi en `style-src 'self'`, avec ETag.
  404 si le tenant n'a pas de marque : le shell garde alors le look par défaut.

MCP : volontairement NON exposé. L'identité visuelle d'un tenant est un réglage
d'administration rare, pas un objet que le copilote compose ; l'exposer donnerait au LLM un
levier sur l'apparence de toute l'organisation pour un gain nul.
"""

import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.looks.brand import TenantBrand, css_etag, is_safe_tenant_id, render_css
from app.looks.models import TenantBrandRow
from app.roles.guards import RequirePrivilege
from app.roles.privileges import Privilege
from app.users.models import User

logger = logging.getLogger(__name__)

router = APIRouter()


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.BRAND_NOT_FOUND, "brand not found")


@router.get("/tenant/brand", response_model=TenantBrand)
def get_tenant_brand(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    row = session.get(TenantBrandRow, user.tenant_id)
    if row is None:
        raise _not_found()
    # Réponse déjà rendue : FastAPI revaliderait le modèle, contraste compris.
    brand = TenantBrand.from_stored(row.document)
    return Response(brand.model_dump_json(by_alias=True), media_type="application/json")


@router.put(
    "/tenant/brand",
    dependencies=[Depends(RequirePrivilege(Privilege.TENANT_BRAND_MANAGE.value))],
)
def put_tenant_brand(
    body: TenantBrand,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> TenantBrand:
    document = body.model_dump(mode="json", by_alias=True)
    row = session.get(TenantBrandRow, user.tenant_id)
    if row is None:
        session.add(TenantBrandRow(tenant_id=user.tenant_id, document=document, updated_by=user.id))
    else:
        row.document = document
        row.updated_by = user.id
    session.flush()
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tenant.brand.update",
        object_type="tenant_brand",
        object_id=user.tenant_id,
        payload=document,
    )
    return body


@router.delete(
    "/tenant/brand",
    status_code=204,
    dependencies=[Depends(RequirePrivilege(Privilege.TENANT_BRAND_MANAGE.value))],
)
def delete_tenant_brand(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    row = session.get(TenantBrandRow, user.tenant_id)
    if row is None:
        raise _not_found()
    session.delete(row)
    session.flush()
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="tenant.brand.delete",
        object_type="tenant_brand",
        object_id=user.tenant_id,
    )


@router.get(
    "/looks/tenant-{tenant_id}.css",
    response_class=Response,
    responses={200: {"content": {"text/css": {"schema": {"type": "string"}}}}, 304: {}},
)
def get_tenant_look_css(
    tenant_id: str,
    request: Request,
    session: Session = Depends(get_session, scope="function"),
) -> Response:
    row = session.get(TenantBrandRow, tenant_id) if is_safe_tenant_id(tenant_id) else None
    if row is None:
        raise _not_found()
    try:
        # Revalidé à la lecture : une ligne altérée en base n'atteint jamais le CSS.
        css = render_css(tenant_id, TenantBrand.from_stored(row.document))
    except ValueError:  # ValidationError en hérite
        logger.warning("marque du tenant %s invalide : look par défaut servi", tenant_id)
        raise _not_found() from None
    etag = css_etag(css)
    headers = {"ETag": etag, "Cache-Control": "public, no-cache"}
    if_none_match = request.headers.get("if-none-match") or ""
    if any(t.strip().removeprefix("W/") in (etag, "*") for t in if_none_match.split(",")):
        return Response(status_code=304, headers=headers)
    return Response(css, media_type="text/css; charset=utf-8", headers=headers)
