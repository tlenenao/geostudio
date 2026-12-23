# SPDX-License-Identifier: Apache-2.0
"""Validation et application d'un PATCH de collection (pièces jointes, champs
sensibles, domaines, règles, emprise temporelle) : service sans HTTP."""

from typing import Any

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as repo
from app.collections.access import _may_see_sensitive
from app.collections.ddl import sync_masked_role_grants
from app.collections.domains import check_domain_config, check_rules_config
from app.collections.introspection import Introspector, TableNotFound, UnsupportedTable
from app.collections.models import Collection
from app.collections.schemas import AttachmentFieldSpec, CollectionPatch
from app.collections.sharing import require_collection_share
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.users.models import User


def _reject_attachment_field_collisions(
    session: Session,
    col: Collection,
    attachment_fields: list[AttachmentFieldSpec],
    introspect: Introspector,
) -> None:
    # SP-42/F-coeur-contenu-03 : AttachmentFieldSpec.key n'était validé ni
    # contre les colonnes SQL réelles ni (ici, côté DB) contre pk_column/
    # tenant_id/geometry_column — table_info_to_schema (schema_json.py)
    # concatène colonnes introspectées et attachmentFields sans
    # dédoublonnage, donc GET /collections/{id}/schema pouvait exposer deux
    # champs du même nom (l'un "string", l'autre "attachment"). Le
    # dédoublonnage ENTRE attachmentFields eux-mêmes est déjà couvert par
    # CollectionPatch._reject_duplicate_attachment_field_keys (schemas.py,
    # sans DB) ; ceci couvre la collision avec une colonne réelle, qui a
    # besoin de l'introspecteur.
    if not attachment_fields:
        return
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        # Table backing disparue/mutée : rien à valider contre — même
        # discipline que get_extent_provider/get_collection_schema, qui ne
        # font pas planter la requête pour cette raison ailleurs dans ce
        # module. patch_collection continue normalement (l'écriture des
        # autres champs ne doit pas dépendre de la table backing).
        return
    reserved = {info.pk_column, "tenant_id", info.geometry_column} | {c.name for c in info.columns}
    collisions = sorted({spec.key for spec in attachment_fields if spec.key in reserved})
    if collisions:
        joined = ", ".join(collisions)
        raise ApiError(
            422,
            ErrorCode.ATTACHMENTFIELDS_KEY_S_COLLIDE_WITH_AN_EXISTING_COLUMN,
            f"attachmentFields key(s) collide with an existing column: {joined}",
        )


def _reject_invalid_sensitive_fields(
    session: Session,
    col: Collection,
    sensitive_fields: list[str],
    introspect: Introspector,
) -> None:
    if not sensitive_fields:
        return
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    valid = {c.name for c in info.columns} - {info.pk_column, "tenant_id", info.geometry_column}
    unknown = sorted(set(sensitive_fields) - valid)
    if unknown:
        raise ApiError(
            422,
            ErrorCode.SENSITIVEFIELDS_MUST_BE_REAL_NON_RESERVED_COLUMN_S,
            f"sensitiveFields must be real, non-reserved column(s): {', '.join(unknown)}",
        )


def _relations_touching(session: Session, col: Collection) -> list[Any]:
    """Relations (ARC-21) où `col` est parent, enfant ou association — SQL direct : app.relations
    est au-dessus de app.collections (contrat de couches)."""
    return list(
        session.execute(
            text(
                "SELECT name, parent_collection_id, child_collection_id, link_collection_id, "
                "parent_key, child_key, link_parent_key, link_child_key "
                "FROM collection_relations WHERE tenant_id = :t AND "
                "(parent_collection_id = :c OR child_collection_id = :c OR link_collection_id = :c)"
            ),
            {"t": col.tenant_id, "c": col.id},
        ).mappings()
    )


def _reject_sensitive_relation_keys(
    session: Session, col: Collection, sensitive_fields: list[str]
) -> None:
    """AUD-164 : `create_relation` refuse une clé sensible ; le PATCH des `sensitiveFields` ne
    doit pas la rendre sensible après coup (la relation lirait alors une colonne masquée)."""
    used: dict[str, str] = {}
    for r in _relations_touching(session, col):
        if r["parent_collection_id"] == col.id:
            used[r["parent_key"]] = r["name"]
        if r["child_collection_id"] == col.id:
            used[r["child_key"]] = r["name"]
        if r["link_collection_id"] == col.id:
            used[r["link_parent_key"]] = r["name"]
            used[r["link_child_key"]] = r["name"]
    clash = sorted((f, used[f]) for f in set(sensitive_fields) if f in used)
    if clash:
        joined = ", ".join(f"'{f}' (relation '{n}')" for f, n in clash)
        raise ApiError(
            409,
            ErrorCode.SENSITIVEFIELDS_WOULD_HIDE_RELATION_KEY_S_REMOVE_IT_FIRST,
            f"sensitiveFields would hide relation key(s): {joined}; remove it first",
        )


def _dump_domain(dom: BaseModel) -> dict[str, Any]:
    return {k: v for k, v in dom.model_dump().items() if v is not None}


def _reject_invalid_domains(
    session: Session,
    col: Collection,
    field_domains: dict[str, Any],
    subtypes: dict[str, Any],
    introspect: Introspector,
) -> None:
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    if problems := check_domain_config(info, field_domains, subtypes):
        raise ApiError(422, ErrorCode.INVALID_FIELD_DOMAINS, "; ".join(problems))


def _reject_invalid_rules(
    session: Session, col: Collection, rules: list[Any], introspect: Introspector
) -> None:
    try:
        info = introspect(session, col.table_name)
    except (TableNotFound, UnsupportedTable):
        return
    if problems := check_rules_config(info, rules):
        raise ApiError(422, ErrorCode.INVALID_ATTRIBUTE_RULES, "; ".join(problems))


def apply_collection_patch(
    session: Session, user: User, col: Collection, body: CollectionPatch, introspect: Introspector
) -> None:
    """Applique `body` à `col` (droit d'écriture déjà vérifié par l'appelant) : gardes de
    publication et de champs sensibles, validations, écriture, embedding, audit."""
    if body.isPublic is not None and body.isPublic != col.is_public:
        require_collection_share(session, user, col)  # même garde que PUT /sharing
        require_privilege(session, user, Privilege.ITEMS_PUBLISH.value)  # ARC-07
    if body.attachmentFields is not None:
        _reject_attachment_field_collisions(session, col, body.attachmentFields, introspect)
    if (
        body.sensitiveFields is not None
        and body.sensitiveFields != col.sensitive_fields
        and not _may_see_sensitive(session, user, col)
    ):
        raise ApiError(
            403,
            ErrorCode.DATA_VIEW_SENSITIVE_OR_ADMIN_COLLECTIONS_MANAGE_REQUIRED_FOR_SEN,
            "data.view_sensitive or admin.collections.manage required for sensitiveFields",
        )
    if body.sensitiveFields is not None:
        _reject_invalid_sensitive_fields(session, col, body.sensitiveFields, introspect)
        _reject_sensitive_relation_keys(session, col, body.sensitiveFields)  # AUD-164
    new_domains = (
        {k: _dump_domain(v) for k, v in body.fieldDomains.items()}
        if body.fieldDomains is not None
        else None
    )
    new_subtypes = None
    if "subtypes" in body.model_fields_set:  # null explicite = effacer
        new_subtypes = (
            {
                "field": body.subtypes.field,
                "items": [
                    {
                        "value": i.value,
                        "label": i.label,
                        "defaults": i.defaults,
                        "domains": {k: _dump_domain(v) for k, v in i.domains.items()},
                    }
                    for i in body.subtypes.items
                ],
            }
            if body.subtypes
            else {}
        )
    if new_domains is not None or new_subtypes is not None:
        _reject_invalid_domains(
            session,
            col,
            col.field_domains if new_domains is None else new_domains,
            col.subtypes if new_subtypes is None else new_subtypes,
            introspect,
        )
    new_rules = None
    if body.attributeRules is not None:
        new_rules = [r.model_dump(exclude_none=True) for r in body.attributeRules]
        _reject_invalid_rules(session, col, new_rules, introspect)
    eff_start = (
        body.temporalStart if "temporalStart" in body.model_fields_set else col.temporal_start
    )
    eff_end = body.temporalEnd if "temporalEnd" in body.model_fields_set else col.temporal_end
    if eff_start and eff_end and eff_end < eff_start:
        raise ApiError(
            422,
            ErrorCode.TEMPORALEND_MUST_NOT_PRECEDE_TEMPORALSTART,
            "temporalEnd must not precede temporalStart",
        )
    text_changed = (body.title is not None and body.title != col.title) or (
        body.description is not None and body.description != col.description
    )
    for attr, value in (
        ("title", body.title),
        ("description", body.description),
        ("is_public", body.isPublic),
        ("editable", body.editable),
        ("geometry_required", body.geometryRequired),
        ("ows_enabled", body.owsEnabled),
        ("offline_enabled", body.offlineEnabled),
        ("license", body.license),
        ("license_uri", body.licenseUri),
        ("producer", body.producer),
        ("contact", body.contact),
        ("update_frequency", body.updateFrequency),
        ("lineage", body.lineage),
        ("language", body.language),
        ("version", body.version),
        ("inspire_theme", body.inspireTheme),
    ):
        if value is not None:
            setattr(col, attr, value)
    # temporalStart/temporalEnd sont typés date | None sans représentation
    # "vide" non-None distincte : la boucle générique ci-dessus ne peut pas
    # distinguer "champ omis" de "champ explicitement mis à null" (les deux
    # valent None côté Python). model_fields_set permet de savoir si la clé
    # était présente dans le JSON de la requête, même avec une valeur null,
    # ce qui permet d'effacer une emprise temporelle déjà déclarée (SP-41,
    # correctif de revue finale).
    if "temporalStart" in body.model_fields_set:
        col.temporal_start = body.temporalStart
    if "temporalEnd" in body.model_fields_set:
        col.temporal_end = body.temporalEnd
    if body.keywords is not None:
        col.keywords = body.keywords
    if body.attachmentFields is not None:
        col.attachment_fields = [f.model_dump(exclude_none=True) for f in body.attachmentFields]
    if new_domains is not None:
        col.field_domains = new_domains
    if new_subtypes is not None:
        col.subtypes = new_subtypes
    if new_rules is not None:
        col.attribute_rules = new_rules
    if body.sensitiveFields is not None:
        sync_masked_role_grants(session, col.table_name, body.sensitiveFields)
        col.sensitive_fields = body.sensitiveFields
    session.flush()
    if text_changed:
        repo.enqueue_embedding(session, col.id, user.tenant_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.update",
        object_type="collection",
        object_id=col.id,
        payload=body.model_dump(exclude_none=True, mode="json"),
    )
