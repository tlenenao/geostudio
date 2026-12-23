# SPDX-License-Identifier: Apache-2.0
"""Routes d'écriture OGC API Features Part 4 (POST/PUT/DELETE, restauration d'une
version) : minces, la logique vit dans app.features.writes."""

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.attachments import repository as attachments_repo
from app.attachments.routes import get_attachments_bucket, get_s3_client
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collect import repository as collect_ops
from app.collections.deps import get_introspector
from app.collections.introspection import hide_sensitive_columns
from app.collections.sensitive import unmask_for_owner
from app.configs.geo_limits_dep import get_request_geo_limits
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.deps import (
    get_features_repo,
    get_masked_for_user,
    get_relation_hooks,
    get_rls_scope,
)
from app.features.writes import (
    _enforce_if_match,
    _get_writable,
    _snapshot,
    insert_feature_core,
    replace_feature_core,
)
from app.history import service as history
from app.sharing.geo_limits import refuse_if_geo_limited

router = APIRouter()


@router.post("/collections/{collection_id}/items", status_code=201)
def create_feature(
    collection_id: str,
    payload: dict,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None),
    x_gs_offline_created_at: str | None = Header(default=None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    relations=Depends(get_relation_hooks),
):
    col = _get_writable(session, user, collection_id)
    # L8 : rejeu d'une saisie hors-ligne. Réservé AVANT la validation (un rejeu ne doit pas
    # être refusé par un schéma qui a évolué depuis) et dans la même transaction que
    # l'écriture : tout échec ultérieur annule aussi la réservation.
    op_key = collect_ops.parse_key(idempotency_key)
    claimed = None
    if op_key:
        claimed, replay = collect_ops.claim(
            session,
            tenant_id=col.tenant_id,
            collection_id=col.id,
            actor_id=user.id,
            kind="feature",
            client_op_id=op_key,
        )
        if replay:
            fid = (claimed.result or {}).get("fid")
            if fid is None:  # réservation sans résultat : ne peut pas être committée
                raise ApiError(
                    409,
                    ErrorCode.IDEMPOTENT_OPERATION_IN_PROGRESS,
                    "idempotent operation in progress",
                )
            response.status_code = 200
            response.headers["Idempotent-Replay"] = "true"
            response.headers["Location"] = str(
                request.url_for("get_single_feature", collection_id=col.id, fid=str(fid))
            )
            return {"id": fid}
    audit_extra: dict = {}
    if op_key:
        audit_extra["clientOpId"] = op_key
    if x_gs_offline_created_at:  # informatif, jamais fiable (horodatage client)
        audit_extra["offline"] = {"createdAt": x_gs_offline_created_at[:40]}
    fid = insert_feature_core(
        session,
        user,
        col,
        payload,
        introspect=introspect,
        repo=repo,
        rls=rls,
        relations=relations,
        response=response,
        audit_extra=audit_extra,
    )
    if claimed is not None:
        collect_ops.record_result(session, claimed, {"fid": fid})
    response.headers["Location"] = str(
        request.url_for("get_single_feature", collection_id=col.id, fid=str(fid))
    )
    return {"id": fid}


@router.put("/collections/{collection_id}/items/{fid}", status_code=204)
def put_feature(
    collection_id: str,
    fid: str,
    payload: dict,
    response: Response,
    if_match: str | None = Header(default=None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
    relations=Depends(get_relation_hooks),
):
    col = _get_writable(session, user, collection_id)
    replace_feature_core(
        col,
        fid,
        payload,
        response,
        if_match,
        user,
        session,
        introspect,
        repo,
        rls,
        masked,
        "update",
        relations,
    )


@router.post(
    "/collections/{collection_id}/items/{fid}/history/{version_id}/restore", status_code=204
)
def restore_feature_version(
    collection_id: str,
    fid: str,
    version_id: int,
    response: Response,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    masked: bool = Depends(get_masked_for_user),
    geo_limits=Depends(get_request_geo_limits),
    relations=Depends(get_relation_hooks),
):
    """ARC-15 : ré-applique l'état APRÈS d'une version (écriture normale : droit
    d'écriture, validation, RLS ; journalisée `restore`). Une suppression n'est pas
    restaurable (409) : la PK ne peut pas être ré-imposée."""
    col = _get_writable(session, user, collection_id)
    # Fail-closed, comme la lecture du journal : une version n'est pas découpée.
    refuse_if_geo_limited(geo_limits, col.table_name, path="entity restore")
    version = history.get_version(
        session, tenant_id=col.tenant_id, collection_id=col.id, fid=fid, version_id=version_id
    )
    if version is None:
        raise ApiError(404, ErrorCode.VERSION_NOT_FOUND, "version not found")
    if version.after is None:
        raise ApiError(
            409, ErrorCode.A_DELETION_CANNOT_BE_RESTORED, "a deletion cannot be restored"
        )
    hidden = (
        frozenset() if not unmask_for_owner(masked, user, col) else frozenset(col.sensitive_fields)
    )
    target = history.mask_snapshot(version.after, hidden) or {}
    # Seules les colonnes écrivables aujourd'hui : ni `unsupported` (lecture seule), ni
    # réservées, ni supprimées depuis la version.
    info = introspect(session, col.table_name)
    reserved = {info.pk_column, "tenant_id", info.geometry_column}
    writable = {c.name for c in info.columns if c.type != "unsupported" and c.name not in reserved}
    payload = {
        "type": "Feature",
        "properties": {k: v for k, v in (target.get("properties") or {}).items() if k in writable},
        "geometry": target.get("geometry"),
    }
    replace_feature_core(
        col,
        fid,
        payload,
        response,
        None,
        user,
        session,
        introspect,
        repo,
        rls,
        masked,
        "restore",
        relations,
    )


@router.delete("/collections/{collection_id}/items/{fid}", status_code=204)
def remove_feature(
    collection_id: str,
    fid: str,
    if_match: str | None = Header(default=None),
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
    s3=Depends(get_s3_client),
    masked: bool = Depends(get_masked_for_user),
    relations=Depends(get_relation_hooks),
):
    col = _get_writable(session, user, collection_id)
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    view_info = hide_sensitive_columns(info, col.sensitive_fields) if masked else info
    relations.before_delete(session, user, col, fid, rls, s3)  # ARC-21 : restrict / cascade
    with rls(session, col.tenant_id):
        _enforce_if_match(session, repo, view_info, fid, if_match)
    before = _snapshot(session, repo, info, fid)
    with rls(session, col.tenant_id):
        ok = repo.delete_feature(session, info, fid=fid)
    if not ok:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    history.record_change(
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
        op="delete",
        before=before,
        after=None,
        actor_id=user.id,
    )
    session.execute(
        text("UPDATE collections SET feature_count = feature_count - 1 WHERE id = :id"),
        {"id": col.id},
    )
    attachments_repo.delete_all_for_feature(
        session,
        s3,
        get_attachments_bucket(),
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
    )
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.delete",
        object_type="feature",
        object_id=fid,
        payload={"collection": col.id, "fid": fid},
    )
