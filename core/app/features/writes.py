# SPDX-License-Identifier: Apache-2.0
"""Service d'écriture des entités (ARC-04 If-Match, ARC-15 journal, GAP-27 limites
géographiques), partagé REST <-> MCP <-> soumission publique."""

from types import ModuleType
from typing import Any

from fastapi import Response
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.attachments import repository as attachments_repo
from app.attachments.routes import get_attachments_bucket
from app.audit.writer import write_audit
from app.collections.access import get_readable_collection
from app.collections.domains import with_attribute_rules
from app.collections.introspection import Introspector, TableInfo, hide_sensitive_columns
from app.collections.models import Collection
from app.collections.repository import get_access_facts
from app.collections.sensitive import may_read_sensitive, unmask_for_owner
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.etag import feature_etag, if_match_satisfied
from app.features.params import _validation_error
from app.features.rls import RlsScope
from app.features.validation import validate_for_write
from app.history import service as history
from app.sharing.authorization import can
from app.users.models import User


def _require_target(
    session: Session, repo: ModuleType, view_info: TableInfo, fid: str | int, if_match: str | None
) -> None:
    """Préconditions d'une écriture sur une entité existante : verrou, 404 si absente, puis
    ARC-04 `If-Match` optionnel (ETag de la même vue que GET) : 412 si périmé. À appeler dans le
    scope RLS, AVANT tout effet de bord, relations comprises (#440)."""
    repo.lock_feature(session, view_info, fid=fid)
    current = repo.get_feature(session, view_info, fid=fid)
    if current is None:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    if if_match is not None and not if_match_satisfied(if_match, feature_etag(current)):
        raise ApiError(
            412,
            ErrorCode.PRECONDITION_FAILED_THE_FEATURE_CHANGED_SINCE_IT_WAS_READ,
            "precondition failed: the feature changed since it was read",
        )


def _set_etag(
    response: Response, session: Session, repo: ModuleType, view_info: TableInfo, fid: str | int
) -> None:
    feature = repo.get_feature(session, view_info, fid=str(fid))
    if feature is not None:
        response.headers["ETag"] = feature_etag(feature)


def _integrity_error(exc: IntegrityError) -> ApiError:
    """23502 (valeur obligatoire absente) n'est pas un conflit avec une ligne existante (#434)."""
    if getattr(exc.orig, "sqlstate", None) == "23502":
        return ApiError(
            422, ErrorCode.VALIDATION_FAILED, "a required column has no value and no default"
        )
    return ApiError(
        409,
        ErrorCode.FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW,
        "feature conflicts with an existing row",
    )


def _raise_if_outside_geo_limit(exc: DBAPIError) -> None:
    """WITH CHECK de la policy `geo_limit` (GAP-27) : SQLSTATE 42501 sur une
    écriture dont la géométrie sort de la limite de l'appelant → 403 explicite."""
    if getattr(exc.orig, "sqlstate", None) == "42501":
        raise ApiError(
            403,
            ErrorCode.OUTSIDE_GEO_LIMIT_GEOMETRY_IS_OUTSIDE_YOUR_GEOGRAPHIC_LIMIT,
            "outside_geo_limit: geometry is outside your geographic limit",
        ) from exc


def _get_writable(session: Session, user: User, collection_id: str) -> Collection:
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
    if not col.editable:
        raise ApiError(403, ErrorCode.COLLECTION_IS_NOT_EDITABLE, "collection is not editable")
    return col


def _snapshot(
    session: Session, repo: ModuleType, info: TableInfo, fid: str | int
) -> dict[str, Any] | None:
    """Instantané du journal ARC-15. À appeler HORS `rls(...)` : rôle propriétaire, donc
    géométrie complète (jamais découpée par `geo_source` sous une limite géographique) ;
    l'appelant n'y lit que la ligne qu'il vient d'écrire (ou va écrire) sous RLS."""
    return history.snapshot(repo.get_feature(session, info, fid=str(fid)))


def insert_feature_core(
    session: Session,
    user: User,
    col: Collection,
    payload: dict[str, Any],
    *,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    relations: Any,
    response: Response | None = None,
    audit_extra: dict[str, Any] | None = None,
) -> Any:
    """Écriture d'une entité partagée REST <-> MCP (GEO-15) : validation, relations, insertion
    sous RLS, journal ARC-15 (donc webhook `feature.changed`), compteur, audit. L'idempotence
    (L8) et l'en-tête `Location` restent à la route."""
    info = with_attribute_rules(introspect(session, col.table_name), col)
    full_info = info  # journal ARC-15 : instantané complet (masqué à la lecture), comme PUT/DELETE
    # GAP-22 : comme le PUT, un éditeur masqué ne voit ni n'écrit les colonnes sensibles
    # (refusées à la validation) ; l'ETag est calculé sur sa vue, celle que compare If-Match.
    if not may_read_sensitive(session, user, col):
        info = hide_sensitive_columns(info, col.sensitive_fields)
    if errors := validate_for_write(info, payload):
        raise _validation_error(errors)
    relations.check_write(session, user, col, payload.get("properties") or {}, None, rls)
    try:
        with rls(session, col.tenant_id):
            fid = repo.insert_feature(
                session,
                info,
                properties=payload.get("properties") or {},
                geometry=payload.get("geometry"),
            )
            if response is not None:
                _set_etag(response, session, repo, info, fid)
        after = _snapshot(session, repo, full_info, fid)
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    except DBAPIError as exc:
        _raise_if_outside_geo_limit(exc)
        raise
    history.record_change(  # ARC-15 : même transaction que l'écriture
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=str(fid),
        op="create",
        before=None,
        after=after,
        actor_id=user.id,
    )
    session.execute(
        text("UPDATE collections SET feature_count = feature_count + 1 WHERE id = :id"),
        {"id": col.id},
    )
    # REV-016 : aligné sur col.tenant_id — même patron que les write_audit voisins.
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.create",
        object_type="feature",
        object_id=str(fid),
        payload={"collection": col.id, "fid": str(fid), **(audit_extra or {})},
    )
    return fid


def replace_feature_core(
    col: Collection,
    fid: str,
    payload: dict[str, Any],
    response: Response,
    if_match: str | None,
    user: User,
    session: Session,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    masked: bool,
    op: str,
    relations: Any,
) -> None:
    masked = unmask_for_owner(masked, user, col)
    # GAP-22 : le PUT remplace tout — sans ça, un utilisateur masqué mettrait à
    # NULL les colonnes sensibles qu'il n'a jamais vues. Retirées de `info`,
    # elles ne sont ni validées ni écrites (donc conservées en base).
    info = with_attribute_rules(introspect(session, col.table_name), col)
    full_info = info  # journal ARC-15 : instantanés complets (masqués à la lecture)
    # Vue de l'ETag = celle de GET /items/{fid} (masquage inclus).
    view_info = hide_sensitive_columns(info, col.sensitive_fields) if masked else info
    # Même chose pour un lecteur autorisé (propriétaire, REV-276) : une colonne
    # sensible absente du corps est conservée, pas remise à NULL.
    sent = payload.get("properties") or {}
    info = hide_sensitive_columns(
        info, [f for f in col.sensitive_fields if masked or f not in sent]
    )
    if errors := validate_for_write(info, payload, update=True):
        raise _validation_error(errors)
    relations.check_write(session, user, col, sent, fid, rls)
    with rls(session, col.tenant_id):
        _require_target(session, repo, view_info, fid, if_match)
    relations.before_update(session, user, col, fid, sent, rls)  # AUD-166 : parent_key changé
    try:
        before = _snapshot(session, repo, full_info, fid)
        with rls(session, col.tenant_id):
            ok = repo.replace_feature(
                session,
                info,
                fid=fid,
                properties=payload.get("properties") or {},
                geometry=payload.get("geometry"),
            )
            if ok:
                _set_etag(response, session, repo, view_info, fid)
        if ok:
            after = _snapshot(session, repo, full_info, fid)
    except IntegrityError as exc:
        # Même réponse qu'à la création : une collision avec une ligne cachée par une
        # limite géographique est indiscernable d'une collision avec une ligne visible.
        raise _integrity_error(exc) from exc
    except DBAPIError as exc:
        _raise_if_outside_geo_limit(exc)
        raise
    if not ok:
        raise ApiError(404, ErrorCode.FEATURE_NOT_FOUND, "feature not found")
    history.record_change(
        session,
        tenant_id=col.tenant_id,
        collection_id=col.id,
        fid=fid,
        op=op,
        before=before,
        after=after,
        actor_id=user.id,
    )
    write_audit(
        session,
        tenant_id=col.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="feature.update" if op == "update" else "feature.restore",
        object_type="feature",
        object_id=fid,
        payload={"collection": col.id, "fid": fid},
    )


def delete_feature_core(
    session: Session,
    user: User,
    col: Collection,
    fid: str,
    if_match: str | None,
    introspect: Introspector,
    repo: ModuleType,
    rls: RlsScope,
    masked: bool,
    relations: Any,
    s3: Any,
    *,
    check: bool = False,
) -> None:
    """DELETE /collections/{id}/items/{fid}, partagé avec l'outil MCP `delete_feature`.
    `check=True` : vérifie seulement (404/412 sous RLS), sans cascade ni suppression."""
    masked = unmask_for_owner(masked, user, col)
    info = introspect(session, col.table_name)
    view_info = hide_sensitive_columns(info, col.sensitive_fields) if masked else info
    with rls(session, col.tenant_id):
        _require_target(session, repo, view_info, fid, if_match)
    if check:
        return
    relations.before_delete(session, user, col, fid, rls, s3)  # ARC-21 : restrict / cascade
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
