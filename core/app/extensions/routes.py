# SPDX-License-Identifier: Apache-2.0
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions import repository as repo
from app.extensions.schemas import (
    ExtensionCreate,
    ExtensionPatch,
    capability_errors,
    effective_isolation,
    is_valid_integrity,
    module_origin,
    trusted_extension_origins,
)
from app.roles.guards import RequirePrivilege, has_privilege
from app.roles.privileges import Privilege
from app.tenants.repository import get_or_create_default_tenant

router = APIRouter()


def _require_trust(isolation: str | None, module_url: str) -> None:
    if isolation == "trusted" and module_origin(module_url) not in trusted_extension_origins():
        raise ApiError(
            422,
            ErrorCode.EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED,
            "isolation 'trusted' requires the module origin in "
            "CORE_EXTENSIONS_TRUSTED_ORIGINS (D6)",
        )


def _extension_json(ext) -> dict:
    return {
        "id": ext.id,
        "tag": ext.tag,
        "label": ext.label,
        "moduleUrl": ext.module_url,
        "props": ext.props,
        "events": ext.events,
        "actions": ext.actions,
        "defaultSize": ext.default_size,
        "permissions": ext.permissions,
        "sdkVersion": ext.sdk_version,
        "integrity": ext.integrity,
        "connectHosts": ext.connect_hosts,
        "imgHosts": ext.img_hosts,
        "isolation": effective_isolation(ext),
        "enabled": ext.enabled,
        "composable": ext.composable,
        "capabilities": ext.capabilities,
    }


@router.post(
    "/extensions",
    status_code=201,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))],
)
def register_extension(
    body: ExtensionCreate,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    if repo.get_extension(session, tenant_id=user.tenant_id, extension_id=body.id):
        raise ApiError(409, ErrorCode.EXTENSION_ALREADY_REGISTERED, "extension already registered")
    _require_trust(body.isolation, body.moduleUrl)
    ext = repo.create_extension(
        session,
        tenant_id=user.tenant_id,
        owner_id=user.id,
        id=body.id,
        tag=body.tag,
        label=body.label,
        module_url=body.moduleUrl,
        props=[p.model_dump() for p in body.props],
        events=body.events,
        actions=body.actions,
        default_size=body.defaultSize.model_dump(),
        permissions=body.permissions.model_dump(),
        sdk_version=body.sdkVersion,
        integrity=body.integrity,
        connect_hosts=body.connectHosts,
        img_hosts=body.imgHosts,
        isolation=body.isolation,
        capabilities=body.capabilities.model_dump() if body.capabilities else None,
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="extension.create",
        object_type="extension",
        object_id=ext.id,
        payload={"moduleUrl": ext.module_url, "isolation": ext.isolation},
    )
    return _extension_json(ext)


@router.patch(
    "/extensions/{extension_id}",
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))],
)
def patch_extension(
    extension_id: str,
    body: ExtensionPatch,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    ext = repo.get_extension(session, tenant_id=user.tenant_id, extension_id=extension_id)
    if not ext:
        raise ApiError(404, ErrorCode.EXTENSION_NOT_FOUND, "extension not found")
    loads_new_code = body.enabled is True or "moduleUrl" in body.model_fields_set
    if loads_new_code and not (body.integrity or is_valid_integrity(ext.integrity)):
        # SEC-09 : une extension héritée sans SRI (ou à SRI invalide, revue T14 m5) ne peut ni
        # être réactivée ni changer de module (jumelle, revue finale sec).
        raise ApiError(
            422,
            ErrorCode.EXTENSION_INTEGRITY_REQUIRED,
            "integrity is required to enable an extension or change its module (SEC-09)",
        )
    fields = body.model_dump(exclude_unset=True)
    # SEC-12 (DAST) : null explicite sur une colonne NOT NULL sans défaut -> 422, pas 500.
    required = (
        "tag",
        "label",
        "moduleUrl",
        "props",
        "defaultSize",
        "permissions",
        "enabled",
        "isolation",
        "composable",
    )
    if nulls := [k for k in required if k in fields and fields[k] is None]:
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, f"null not allowed: {', '.join(nulls)}")
    if body.capabilities is not None:
        # Forme complète en base (exclude_unset tronquerait les valeurs par défaut imbriquées).
        fields["capabilities"] = body.capabilities.model_dump()
    # P08 : capacités v2 cohérentes avec l'état FINAL (contrat, noms déclarés), comme à la création.
    final: dict[str, Any] = {
        "sdkVersion": ext.sdk_version,
        "events": ext.events,
        "actions": ext.actions,
        "capabilities": ext.capabilities,
    }
    final.update({k: fields[k] for k in final if k in fields})
    if final["sdkVersion"] is None:
        final["sdkVersion"] = 1
    if error := capability_errors(
        final["sdkVersion"], final["events"], final["actions"], final["capabilities"]
    ):
        raise ApiError(422, ErrorCode.VALIDATION_FAILED, error)
    # D6 : trusted (demandé ou conservé) exige l'origine du module (nouvelle ou actuelle) dans
    # l'allowlist opérateur ; déplacer un module trusted hors de l'allowlist est aussi refusé.
    # Une édition qui ne touche ni l'un ni l'autre reste permise même si l'opérateur a retiré sa
    # confiance (l'isolation effective est alors déjà sandbox) ; un `moduleUrl` renvoyé inchangé
    # (éditeur JSON du manifeste) n'est pas un changement (revue finale m1).
    if "isolation" in fields or ("moduleUrl" in fields and body.moduleUrl != ext.module_url):
        _require_trust(body.isolation or ext.isolation, body.moduleUrl or ext.module_url)
    if "defaultSize" in fields:
        fields["default_size"] = fields.pop("defaultSize")
    if "moduleUrl" in fields:
        fields["module_url"] = fields.pop("moduleUrl")
    for api_name, column in (
        ("sdkVersion", "sdk_version"),
        ("connectHosts", "connect_hosts"),
        ("imgHosts", "img_hosts"),
    ):
        if api_name in fields:
            fields[column] = fields.pop(api_name)
    # null explicite = valeur par défaut des colonnes NOT NULL (jamais NULL en base).
    for column, default in (("sdk_version", 1), ("connect_hosts", []), ("img_hosts", [])):
        if column in fields and fields[column] is None:
            fields[column] = default
    repo.update_extension(session, ext, **fields)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="extension.update",
        object_type="extension",
        object_id=ext.id,
        payload={"fields": list(fields), "isolation": ext.isolation},
    )
    return _extension_json(ext)


@router.delete(
    "/extensions/{extension_id}",
    status_code=204,
    dependencies=[Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))],
)
def delete_extension(
    extension_id: str,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> None:
    ext = repo.get_extension(session, tenant_id=user.tenant_id, extension_id=extension_id)
    if not ext:
        raise ApiError(404, ErrorCode.EXTENSION_NOT_FOUND, "extension not found")
    repo.delete_extension(session, ext)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="extension.delete",
        object_type="extension",
        object_id=extension_id,
        payload={"moduleUrl": ext.module_url},
    )


@router.get("/extensions")
def list_extensions(
    all: bool = False,
    user=Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
):
    tenant_id = user.tenant_id if user else get_or_create_default_tenant(session).id
    include_disabled = bool(
        user and all and has_privilege(session, user, Privilege.ADMIN_EXTENSIONS_MANAGE.value)
    )
    exts = repo.list_extensions(session, tenant_id=tenant_id, include_disabled=include_disabled)
    return {"extensions": [_extension_json(e) for e in exts]}
