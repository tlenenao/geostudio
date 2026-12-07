# SPDX-License-Identifier: Apache-2.0
"""UX-03 : partager une app propose de partager aussi ce qu'elle affiche. Action EXPLICITE de
l'utilisateur (D13 : le partage reste strict, aucune lecture transitive) : additive, jamais de
retrait ; le public exige `items.publish` ; ce que l'acteur ne peut pas partager est sauté ;
chaque dépendance dans son savepoint, auditée."""

from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as collections_repo
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.map_widgets import map_item_ids
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.items.service import get_sharing_service, set_sharing_service
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.sharing.authorization import can
from app.sharing.schemas import GroupShare, Sharing
from app.starter.schemas import PropagatedTarget, PropagationReport, SkippedTarget
from app.users.models import User


def _dependencies(session: Session, tenant_id: str, item_id: str) -> tuple[list[str], list[str]]:
    """(items `map`/`dataset` référencés, collections référencées), ordre stable, sans doublon."""
    record = configs_repo.get_config_by_item(session, item_id)
    if record is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "item not found")
    raw = record.config.model_dump(mode="json")
    items: list[str] = list(map_item_ids(raw))
    collections: list[str] = []

    def add(bucket: list[str], value: object) -> None:
        if isinstance(value, str) and value and value not in bucket:
            bucket.append(value)

    for source in raw.get("dataSources") or []:
        if source.get("type") == "features":
            add(collections, source.get("layer"))
        add(items, source.get("datasetId"))
    for node in widget_nodes(raw):
        add(items, (node.get("props") or {}).get("datasetId"))
    for dep in list(items):
        # Pas de lecture de config hors tenant : un id étranger resterait « not_found ».
        if items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=dep) is None:
            continue
        dep_record = configs_repo.get_config_by_item(session, dep)
        if dep_record is None:
            continue
        cfg = dep_record.config
        if dep_record.kind == "map" and cfg.map is not None:
            for layer in cfg.map.layers:
                add(collections, getattr(layer, "collectionId", None))
        if dep_record.kind == "dataset" and cfg.dataset is not None:
            add(collections, cfg.dataset.collectionId)
    return items, collections


def propagate_sharing(
    session: Session,
    *,
    user: User,
    item_id: str,
    dry_run: bool = False,
    proposed: Sharing | None = None,
) -> PropagationReport:
    """`dry_run` : même calcul, mêmes écritures, puis rollback de toute la transaction — le
    rapport est exactement celui d'un vrai appel (aperçu du formulaire de partage, une seule
    source de vérité). `proposed` (dry run seulement) : partage pas encore enregistré de l'app."""
    if not dry_run:
        return _propagate(session, user=user, item_id=item_id, proposed=None)
    try:
        return _propagate(session, user=user, item_id=item_id, proposed=proposed)
    finally:
        # Abandonne aussi les callbacks after-commit enregistrés (jobs/after_commit.py).
        session.rollback()


def _propagate(
    session: Session, *, user: User, item_id: str, proposed: Sharing | None
) -> PropagationReport:
    source = get_sharing_service(session, item_id=item_id, user=user)  # lecture + partage exigés
    if proposed is not None:
        source = proposed
    can_publish = has_privilege(session, user, Privilege.ITEMS_PUBLISH.value)
    wanted = [g.groupId for g in source.groups]
    items, collections = _dependencies(session, user.tenant_id, item_id)
    shared: list[PropagatedTarget] = []
    skipped: list[SkippedTarget] = []

    for dep in items:
        if items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=dep) is None:
            skipped.append(SkippedTarget(type="item", id=dep, reason="not_found"))
            continue
        try:
            current = get_sharing_service(session, item_id=dep, user=user)
        except ApiError:  # 403/404 : l'acteur ne peut pas partager cette dépendance
            skipped.append(SkippedTarget(type="item", id=dep, reason="not_shareable"))
            continue
        publish = source.public and not current.public
        if publish and not can_publish:
            skipped.append(SkippedTarget(type="item", id=dep, reason="publish_rights_required"))
        have = {g.groupId for g in current.groups}
        groups = current.groups + [
            GroupShare(groupId=g, role="viewer") for g in wanted if g not in have
        ]
        try:
            with session.begin_nested():
                set_sharing_service(
                    session,
                    item_id=dep,
                    user=user,
                    sharing=Sharing(
                        public=current.public or (publish and can_publish), groups=groups
                    ),
                    extra_payload={"propagatedFrom": item_id},
                )
        except ApiError:
            skipped.append(SkippedTarget(type="item", id=dep, reason="not_shareable"))
            continue
        read = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=dep)
        shared.append(PropagatedTarget(type="item", id=dep, title=read.title if read else dep))

    for cid in collections:
        col = collections_repo.get_collection(session, tenant_id=user.tenant_id, collection_id=cid)
        if col is None:
            skipped.append(SkippedTarget(type="collection", id=cid, reason="not_found"))
            continue
        if not can(
            session,
            user_id=user.id,
            action="share",
            item=collections_repo.get_access_facts(col),
            kind="collection",
            actor_is_admin=user.acts_as_admin(),
        ):
            skipped.append(SkippedTarget(type="collection", id=cid, reason="not_shareable"))
            continue
        publish = source.public and not col.is_public
        if publish and not can_publish:
            skipped.append(
                SkippedTarget(type="collection", id=cid, reason="publish_rights_required")
            )
        existing = collections_repo.get_collection_sharing(
            session, tenant_id=user.tenant_id, collection_id=cid
        )
        have = {s.group_id for s in existing}
        col_groups: list[tuple[str, str, datetime | None]] = [
            (s.group_id, s.role, s.expires_at) for s in existing
        ] + [(g, "viewer", None) for g in wanted if g not in have]
        try:
            with session.begin_nested():
                if not collections_repo.set_collection_sharing(
                    session, tenant_id=user.tenant_id, collection_id=cid, groups=col_groups
                ):
                    raise ApiError(404, ErrorCode.NOT_FOUND, "group not found")
                col.is_public = col.is_public or (publish and can_publish)
                write_audit(
                    session,
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    actor_kind="user",
                    action="collection.share",
                    object_type="collection",
                    object_id=cid,
                    payload={
                        "public": col.is_public,
                        "groups": [
                            {"groupId": g, "role": r, "expiresAt": e.isoformat() if e else None}
                            for g, r, e in col_groups
                        ],
                        "propagatedFrom": item_id,
                    },
                )
        except (ApiError, SQLAlchemyError):
            skipped.append(SkippedTarget(type="collection", id=cid, reason="not_shareable"))
            continue
        shared.append(PropagatedTarget(type="collection", id=cid, title=col.title))
    return PropagationReport(shared=shared, skipped=skipped)
