# SPDX-License-Identifier: Apache-2.0
"""Types de widget acceptés à l'écriture d'une config (REV-278a) : les types
natifs du shell (liste `builtin_widget_types.json`, tenue en parité avec le
registre React par shell/src/builder/widgets/builtinWidgetTypes.test.ts) ou
l'id d'une extension activée du tenant (l'id sous lequel le shell enregistre
un widget d'extension)."""

import json
import logging
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configs.document_validation import document_warnings, widget_nodes
from app.configs.repository import ConfigRead
from app.configs.schemas import BuilderConfig
from app.configs.widget_props import extension_props_model
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.extensions.models import Extension
from app.settings import get_settings

_logger = logging.getLogger(__name__)

BUILTIN_WIDGET_TYPES: frozenset[str] = frozenset(
    json.loads((Path(__file__).parent / "builtin_widget_types.json").read_text(encoding="utf-8"))
)

# REV-323 A : widgets d'exemple du SDK, enregistrés par le shell en mode d'auth
# « mock » seulement (dev/E2E) — le cœur les accepte dans ce même mode.
EXAMPLE_WIDGET_TYPES: frozenset[str] = frozenset({"example.counter", "example.counter-wc"})


def enabled_extension_props(
    session: Session, tenant_id: str, ids: set[str] | None = None
) -> dict[str, list[dict]]:
    query = select(Extension.id, Extension.props).where(
        Extension.tenant_id == tenant_id, Extension.enabled.is_(True)
    )
    if ids is not None:
        query = query.where(Extension.id.in_(ids))
    return {ext_id: props for ext_id, props in session.execute(query).all()}


def widget_type_errors(session: Session, config: BuilderConfig, *, tenant_id: str) -> list[str]:
    layouts = ([config.layout] if config.layout else []) + [p.layout for p in config.pages]
    nodes = widget_nodes([lay.model_dump() for lay in layouts])
    known = BUILTIN_WIDGET_TYPES
    if get_settings().core_auth_mode == "mock":
        known = known | EXAMPLE_WIDGET_TYPES
    unknown = [n for n in nodes if n["widget"] not in known]
    if not unknown:
        return []
    registered = enabled_extension_props(session, tenant_id, {n["widget"] for n in unknown})
    errors = [
        f"widget '{n.get('id') or '<sans id>'}': unknown widget type '{n['widget']}'"
        for n in unknown
        if n["widget"] not in registered
    ]
    # SHELL-10 / D6 : props des widgets d'extension typées par leur manifeste.
    for n in unknown:
        if n["widget"] in registered:
            try:
                extension_props_model(n["widget"], registered[n["widget"]]).model_validate(
                    n.get("props") or {}
                )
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
