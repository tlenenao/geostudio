# SPDX-License-Identifier: Apache-2.0
from sqlalchemy.orm import Session

from app.audit.context import audit_extra
from app.audit.models import AuditLog
from app.observability import current_client_ip, current_request_id


def write_audit(
    session: Session,
    *,
    tenant_id: str,
    actor_id: str | None,
    actor_kind: str,
    action: str,
    object_type: str,
    object_id: str,
    payload: dict | None = None,
    record_ip: bool = True,
) -> None:
    session.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_kind=actor_kind,
            action=action,
            object_type=object_type,
            object_id=object_id,
            # Le payload explicite prime sur le contexte ambiant (AUD-103).
            request_id=current_request_id(),  # REV-430
            ip=current_client_ip() if record_ip else None,
            payload={**(audit_extra.get() or {}), **(payload or {})},
        )
    )
    session.flush()
