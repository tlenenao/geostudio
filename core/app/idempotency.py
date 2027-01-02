# SPDX-License-Identifier: Apache-2.0
"""Z04 : clés d'idempotence des écritures REST sensibles (import, export, partage).

En-tête `Idempotency-Key` (draft-ietf-httpapi-idempotency-key-header) : un client qui rejoue une
requête après une coupure retrouve le résultat d'origine (`Idempotent-Replay: true`) au lieu de
créer un second job ou un second lien. La clé est réservée dans la transaction de l'écriture :
tout échec annule aussi la réservation. Même clé pour une autre requête : 422. Clé propre à
(tenant, acteur, portée) : jamais le résultat d'autrui. Généralise `collect_client_ops` (L8),
qui reste propre à la collecte (portée collection, FK en cascade).
Pas de FK vers `users` : l'acteur reste lisible après anonymisation (RGPD, comme L8)."""

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Response
from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.clock import utcnow
from app.db import Base
from app.error_codes import ErrorCode
from app.errors import ApiError

RETENTION_DAYS = 30
HEADER = "Idempotency-Key"
_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("tenant_id", "actor_id", "scope", "key", name="uq_idempotency_keys_key"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    actor_id: Mapped[str] = mapped_column(String, nullable=False)
    scope: Mapped[str] = mapped_column(String, nullable=False)  # route : upload | export | ...
    key: Mapped[str] = mapped_column(String, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


def parse_key(raw: str | None) -> str | None:
    """Valide l'en-tête `Idempotency-Key` ; absent = pas d'idempotence."""
    if raw is None:
        return None
    if not _KEY_RE.match(raw):
        raise ApiError(400, ErrorCode.INVALID_IDEMPOTENCY_KEY, "invalid Idempotency-Key")
    return raw


def fingerprint(request: object) -> str:
    """Empreinte d'une requête JSON-sérialisable, indépendante de l'ordre des clés."""
    return hashlib.sha256(json.dumps(request, sort_keys=True, default=str).encode()).hexdigest()


def reused() -> ApiError:
    return ApiError(
        422, ErrorCode.IDEMPOTENCY_KEY_REUSED, "Idempotency-Key already used for another request"
    )


def check_replay(stored: str | None, request_fp: str) -> None:
    """Invariant de tout rejeu : même clé + autre demande = 422, jamais un succès sans écriture.
    `stored` NULL : ligne antérieure à l'empreinte, rejouée telle quelle (purge à 30 j)."""
    if stored is not None and stored != request_fp:
        raise reused()


def begin(
    session: Session,
    *,
    tenant_id: str,
    actor_id: str,
    scope: str,
    raw_key: str | None,
    request: object,
) -> tuple[IdempotencyKey | None, dict[str, Any] | None]:
    """`(None, None)` sans clé ; `(ligne, None)` : à exécuter puis `record` ; `(ligne, résultat)` :
    rejeu, l'appelant n'écrit rien. `request` (JSON-sérialisable) est l'empreinte de la requête.

    Course : la contrainte unique tranche (la perdante attend la fin de la gagnante puis relit) ;
    si la gagnante annule, la perdante réussit son insertion."""
    key = parse_key(raw_key)
    if key is None:
        return None, None
    fp = fingerprint(request)
    row = IdempotencyKey(
        tenant_id=tenant_id, actor_id=actor_id, scope=scope, key=key, fingerprint=fp
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        existing = session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.tenant_id == tenant_id,
                IdempotencyKey.actor_id == actor_id,
                IdempotencyKey.scope == scope,
                IdempotencyKey.key == key,
            )
        ).scalar_one()
        session.refresh(existing)
        check_replay(existing.fingerprint, fp)
        if existing.result is None:  # réservation sans résultat : ne peut pas être committée
            raise ApiError(
                409, ErrorCode.IDEMPOTENT_OPERATION_IN_PROGRESS, "idempotent operation in progress"
            ) from None
        return existing, existing.result
    return row, None


def record(session: Session, row: IdempotencyKey | None, result: dict[str, Any]) -> None:
    """Fixe le résultat à rejouer (avant tout commit intermédiaire de la route)."""
    if row is not None:
        row.result = result
        session.flush()


def release(session: Session, row: IdempotencyKey | None) -> None:
    """Libère la clé d'une opération qui n'a pas abouti malgré un commit (file indisponible)."""
    if row is not None:
        session.delete(row)
        session.flush()


def mark_replay(response: Response) -> None:
    response.headers["Idempotent-Replay"] = "true"


def purge_expired(session: Session, *, now: datetime | None = None) -> int:
    cutoff = (now or datetime.now(UTC)).replace(tzinfo=None) - timedelta(days=RETENTION_DAYS)
    stmt = delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff)
    res = session.execute(stmt.execution_options(synchronize_session=False))
    return int(getattr(res, "rowcount", 0) or 0)
