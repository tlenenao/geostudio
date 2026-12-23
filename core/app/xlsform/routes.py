# SPDX-License-Identifier: Apache-2.0
"""Collecte terrain (ARC-27) : import XLSForm -> collection + App formulaire mobile, et liste
« mes saisies » (créations journalisées de l'appelant, ARC-15)."""

import json
from collections.abc import Callable

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.antivirus import scan_or_reject
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collect.kit import build_kit, if_none_match_hits
from app.collections.access import get_collection_for_read, get_readable_collection
from app.collections.deps import get_ddl_applier, get_introspector
from app.collections.domains import check_domain_config, check_rules_config, with_attribute_rules
from app.collections.provisioning import create_empty_collection
from app.collections.repository import get_access_facts
from app.collections.schemas import AttributeRule, EmptyCollectionColumn, FieldDomain
from app.collections.sensitive import masked_fields_for, may_read_sensitive
from app.configs.geo_limits_dep import get_request_geo_limits
from app.configs.service import create_config_service
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.history import service as history
from app.history.models import EntityHistory
from app.mcp.form_app import build_collect_config
from app.roles.guards import RequirePrivilege
from app.roles.privileges import Privilege
from app.sharing.authorization import can
from app.sharing.geo_limits import refuse_if_geo_limited
from app.users.models import User
from app.xlsform.parser import MAX_BYTES, XlsFormError, parse_xlsform
from app.xlsform.reimport import apply_reimport

router = APIRouter()

MAX_ENTRIES = 100


@router.post(
    "/xlsform/import",
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.DATA_MANAGE.value))],
)
async def import_xlsform(
    response: Response,
    file: UploadFile = File(...),
    collectionId: str | None = Query(default=None),  # noqa: N803
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Callable = Depends(get_introspector),
    apply_ddl: Callable = Depends(get_ddl_applier),
):
    # Même garde que POST /collections/empty (DDL) ; la création de l'App est gardée par
    # create_config_service (privilège du kind).
    content = await file.read(MAX_BYTES + 1)
    # REV-451 : avant le parseur XLSX ; socket bloquante, hors de la boucle d'événements.
    await run_in_threadpool(scan_or_reject, (content,))
    try:
        plan = parse_xlsform(content)
    except XlsFormError as exc:
        raise ApiError(422, ErrorCode.INVALID_XLSFORM, str(exc)) from exc

    if collectionId is not None:  # L8 : réimport sur une collection existante
        response.status_code = 200
        return _reimport(session, user, collectionId, plan, introspect)

    col = create_empty_collection(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        title=plan.title,
        columns=[EmptyCollectionColumn(**c) for c in plan.columns],
        geometry_type=plan.geometry_type,  # type: ignore[arg-type]
        srid=4326 if plan.geometry_type else None,
        introspect=introspect,
        apply_ddl=apply_ddl,
    )
    domains = {
        k: FieldDomain(**v).model_dump(exclude_none=True) for k, v in plan.field_domains.items()
    }
    rules = [AttributeRule(**r).model_dump(exclude_none=True) for r in plan.attribute_rules]
    info = with_attribute_rules(introspect(session, col.table_name), col)
    problems = check_domain_config(info, domains, {}) + check_rules_config(info, rules)
    if problems:
        raise ApiError(422, ErrorCode.INVALID_XLSFORM, "; ".join(problems))
    col.attachment_fields = plan.attachment_fields
    col.geometry_required = plan.geometry_required
    col.field_domains = domains
    col.attribute_rules = rules
    session.flush()

    config = build_collect_config(
        collection_id=col.id, form_fields=plan.form_fields, geometry_type=plan.geometry_type
    )
    created = create_config_service(session, config, title=plan.title, user=user)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="xlsform.import",
        object_type="collection",
        object_id=col.id,
        payload={"itemId": created.item.id, "questions": len(plan.form_fields)},
    )
    return {
        "collectionId": col.id,
        "itemId": created.item.id,
        "title": plan.title,
        "report": [r.as_dict() for r in plan.report],
    }


def _reimport(session, user, collection_id, plan, introspect):
    col = get_readable_collection(session, user, collection_id)
    if not can(
        session,
        user_id=user.id,
        action="write",
        item=get_access_facts(col),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(403, ErrorCode.WRITE_ACCESS_REQUIRED, "write access required")
    differences, problems = apply_reimport(session, col, plan, introspect)
    if problems:
        raise ApiError(422, ErrorCode.INVALID_XLSFORM, "; ".join(problems))
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="xlsform.reimport",
        object_type="collection",
        object_id=col.id,
        payload={k: len(v) for k, v in differences.items()},
    )
    return {
        "collectionId": col.id,
        "itemId": None,  # l'App existante n'est jamais écrasée
        "title": col.title,
        "report": [r.as_dict() for r in plan.report],
        "differences": differences,
    }


@router.get("/collections/{collection_id}/my-entries")
def my_entries(
    collection_id: str,
    limit: int = Query(default=20, ge=1, le=MAX_ENTRIES),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    geo_limits=Depends(get_request_geo_limits),
):
    """Saisies créées par l'appelant (journal d'entité), les plus récentes d'abord, hors
    enregistrements supprimés depuis."""
    col = get_collection_for_read(session, user, collection_id)
    refuse_if_geo_limited(geo_limits, col.table_name, path="my entries")
    deleted = select(EntityHistory.fid).where(
        EntityHistory.collection_id == col.id, EntityHistory.op == "delete"
    )
    rows = session.scalars(
        select(EntityHistory)
        .where(
            EntityHistory.tenant_id == col.tenant_id,
            EntityHistory.collection_id == col.id,
            EntityHistory.actor_id == user.id,
            EntityHistory.op == "create",
            EntityHistory.fid.not_in(deleted),
        )
        .order_by(EntityHistory.id.desc())
        .limit(limit)
    ).all()
    masked = masked_fields_for(session, user, col)
    return {
        "entries": [
            {
                "fid": r.fid,
                "at": r.created_at.replace(tzinfo=None).isoformat() + "Z",
                "properties": (history.mask_snapshot(r.after, masked) or {}).get("properties", {}),
            }
            for r in rows
        ]
    }


@router.get("/collections/{collection_id}/collect-kit")
def collect_kit(
    collection_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect: Callable = Depends(get_introspector),
):
    """Kit de collecte hors-ligne (L8) : schéma, domaines, règles, champs média typés. Droit de
    LECTURE requis ; champs sensibles masqués comme `GET .../schema` (GAP-22). L'autorisation
    d'écriture reste vérifiée à l'envoi : le client ne s'y fie jamais. ETag fort + 304."""
    col = get_collection_for_read(session, user, collection_id)
    kit = build_kit(
        session,
        col,
        introspect,
        sees_sensitive=may_read_sensitive(session, user, col),
        public=False,
    )
    headers = {"ETag": f'"{kit["etag"]}"', "Cache-Control": "private, no-cache"}
    if if_none_match_hits(request.headers.get("if-none-match"), kit["etag"]):
        return Response(status_code=304, headers=headers)
    return Response(content=json.dumps(kit), media_type="application/json", headers=headers)
