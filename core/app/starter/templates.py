# SPDX-License-Identifier: Apache-2.0
"""UX-05 : instancier un gabarit, avec ses données d'exemple si demandé (une seule requête)."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.configs.builder_templates import build_config_from_template, template_ids, template_sample
from app.configs.service import create_config_service
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.starter.samples import load_sample
from app.starter.schemas import CreatedItem
from app.users.models import User


def instantiate_template(
    session: Session,
    *,
    user: User,
    template_id: str,
    title: str,
    with_sample: bool,
    slug: str | None,
) -> CreatedItem:
    if template_id not in template_ids():
        raise ApiError(404, ErrorCode.NOT_FOUND, f"gabarit inconnu : {template_id}")
    bindings: dict[str, str] = {}
    sample_maps: dict[str, str] | None = None
    sample = template_sample(template_id) if with_sample else None
    if with_sample and sample is None:
        raise ApiError(
            422, ErrorCode.UNPROCESSABLE_CONTENT, "ce gabarit n'a pas de données d'exemple"
        )
    if sample is not None:
        wanted = set(sample.get("collections", {}).values()) | set(sample.get("maps", []))
        loaded = {sid: load_sample(session, user=user, sample_id=sid) for sid in sorted(wanted)}
        bindings = {
            slug_: loaded[sid].collectionId for slug_, sid in sample.get("collections", {}).items()
        }
        sample_maps = {sid: ls.mapItemId for sid, ls in loaded.items() if ls.mapItemId}
    try:
        config = build_config_from_template(template_id, bindings, sample_maps=sample_maps)
    except (KeyError, ValueError) as exc:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, str(exc)) from exc
    created = create_config_service(
        session, config, title=title, user=user, slug=slug if config.kind == "site" else None
    )
    for action, object_type, object_id in (
        ("config.create", "config", created.config.id),
        ("item.create", "item", created.item.id),
    ):
        write_audit(
            session,
            tenant_id=user.tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action=action,
            object_type=object_type,
            object_id=object_id,
            payload={
                "title": title,
                "kind": config.kind,
                "template": template_id,
                "withSample": with_sample,
            },
        )
    return CreatedItem(itemId=created.item.id, kind=config.kind)
