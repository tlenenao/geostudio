# SPDX-License-Identifier: Apache-2.0
"""Types de widget acceptés à l'écriture d'une config (REV-278a) : les types
natifs du shell (clés de `builtin_widget_capabilities.json`, tenues en parité avec le
registre React par shell/src/builder/widgets/builtinWidgetTypes.test.ts) ou
l'id d'une extension activée du tenant (l'id sous lequel le shell enregistre
un widget d'extension)."""

import logging

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configs.component_manifests import load_capabilities, manifest_v1_to_v2, native_manifests
from app.configs.document_validation import document_warnings, widget_nodes
from app.configs.repository import ConfigRead
from app.configs.schemas import BuilderConfig
from app.configs.widget_props import WIDGET_PROPS, extension_props_model
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions.manifest import ComponentManifest
from app.extensions.models import Extension
from app.settings import get_settings

_logger = logging.getLogger(__name__)

BUILTIN_WIDGET_TYPES: frozenset[str] = frozenset(load_capabilities())

# REV-323 A : widgets d'exemple du SDK, enregistrés par le shell en mode d'auth
# « mock » seulement (dev/E2E) — le cœur les accepte dans ce même mode.
EXAMPLE_WIDGET_TYPES: frozenset[str] = frozenset({"example.counter", "example.counter-wc"})


# (modèle de props, manifeste v2) ; modèle None = exemple SDK non typé, manifeste None = extension
# héritée dont l'adaptation v2 échoue (spec C0 § 4) : type connu, validé, mais non publié.
WidgetEntry = tuple[type[BaseModel] | None, ComponentManifest | None]


def widget_catalog(
    session: Session, tenant_id: str, ids: set[str] | None = None
) -> dict[str, WidgetEntry]:
    """Catalogue unique (ADR 0042, spec C0 § 5) : natifs, exemples SDK en mode `mock`, extensions
    activées du tenant (v1 adaptées en v2). `ids` restreint les extensions lues (validation)."""
    catalog: dict[str, WidgetEntry] = {
        t: (WIDGET_PROPS[t], m) for t, m in native_manifests().items()
    }
    if get_settings().core_auth_mode == "mock":
        catalog |= {t: (None, None) for t in EXAMPLE_WIDGET_TYPES}
    if ids is not None and ids <= catalog.keys():
        return catalog
    query = select(Extension).where(Extension.tenant_id == tenant_id, Extension.enabled.is_(True))
    if ids is not None:
        query = query.where(Extension.id.in_(ids))
    for ext in session.scalars(query):
        if ext.id in catalog:  # un natif ou un exemple prime, comme avant
            continue
        try:
            manifest: ComponentManifest | None = manifest_v1_to_v2(ext)
        except ValidationError:
            # Sans valeurs ni trace (la ligne peut porter des données d'auteur).
            _logger.warning(
                "extension %s (tenant %s): v2 manifest adaptation failed", ext.id, tenant_id
            )
            manifest = None
        catalog[ext.id] = (extension_props_model(ext.id, ext.props or []), manifest)
    return catalog


def widget_type_errors(session: Session, config: BuilderConfig, *, tenant_id: str) -> list[str]:
    layouts = ([config.layout] if config.layout else []) + [p.layout for p in config.pages]
    nodes = widget_nodes([lay.model_dump() for lay in layouts])
    catalog = widget_catalog(session, tenant_id, {n["widget"] for n in nodes})
    errors = [
        f"widget '{n.get('id') or '<sans id>'}': unknown widget type '{n['widget']}'"
        for n in nodes
        if n["widget"] not in catalog
    ]
    # SHELL-10 / D6 : props des widgets d'extension typées par leur manifeste. Les props natives
    # sont validées par document_validation (widget_props_errors), pas ici (pas de doublon).
    for n in nodes:
        model = catalog.get(n["widget"], (None, None))[0]
        if model is None or n["widget"] in WIDGET_PROPS:
            continue
        try:
            model.model_validate(n.get("props") or {})
        except ValidationError as exc:
            name = n.get("id") or n["widget"]
            errors += [
                f"widget '{name}' props.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
                for e in exc.errors()
            ]
    return errors


def validate_widget_types(session: Session, config: BuilderConfig, *, tenant_id: str) -> None:
    errs = widget_type_errors(session, config, tenant_id=tenant_id)
    if errs:
        raise ApiError(422, ErrorCode.INVALID_WIDGET_CONFIG, "; ".join(errs))


def with_warnings(session: Session, read: ConfigRead, *, tenant_id: str) -> ConfigRead:
    """`ConfigRead` enrichi de ce qu'une écriture refuserait aujourd'hui
    (REV-278/305) ; la lecture, elle, n'est jamais refusée."""
    try:
        warnings = document_warnings(read.config) + widget_type_errors(
            session, read.config, tenant_id=tenant_id
        )
    except Exception:
        # REV-305 : le calcul des avertissements ne doit jamais empêcher une
        # lecture. Si le calcul échoue, retourner la config sans avertissements.
        _logger.warning("failed to compute config warnings", exc_info=True)
        warnings = []
    return read.model_copy(update={"warnings": warnings})
