# SPDX-License-Identifier: Apache-2.0
"""Intégrité du journal d'audit (AUD-092) : maintenance explicite, scellement et vérification.

`audit_log` est append-only (trigger `audit_log_guard`, migration 0120). Deux exceptions,
toutes deux explicites :
- `audit_maintenance(session)` : rétention, purge de tenant, effacement RGPD du payload ;
- le scellement (`seal`) : pose `chain_seq`/`prev_hash`/`hash` sur des lignes qui n'en ont pas.

Le scellement vit HORS du chemin d'écriture (tâche périodique, ou à la demande avant un
export/une vérification) : un verrou par tenant tenu pendant toute la transaction d'une
requête aurait créé des interblocages avec les verrous de ligne des autres écritures."""

import hashlib
import itertools
import json
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.audit.models import AuditLog

SEAL_BATCH = 1000


@contextmanager
def audit_maintenance(session: Session) -> Iterator[None]:
    """Autorise UPDATE/DELETE sur `audit_log` dans la transaction courante, le temps du bloc."""
    session.execute(text("SELECT set_config('app.audit_maintenance', 'on', true)"))
    try:
        yield
    finally:
        session.flush()
        session.execute(text("SELECT set_config('app.audit_maintenance', 'off', true)"))


def digest(seq: int, prev_hash: str, row: AuditLog) -> str:
    created = row.created_at.replace(tzinfo=None).isoformat(timespec="microseconds")
    material = [
        seq,
        prev_hash,
        row.tenant_id,
        row.actor_id,
        row.actor_kind,
        row.action,
        row.object_type,
        row.object_id,
        created,
    ]
    return hashlib.sha256(json.dumps(material, separators=(",", ":")).encode()).hexdigest()


def seal(session: Session, tenant_id: str, *, limit: int = SEAL_BATCH) -> int:
    """Chaîne les lignes non scellées du tenant (ordre d'id). Retourne le nombre scellé."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"audit-seal:{tenant_id}"}
    )
    head = session.execute(
        select(AuditLog.chain_seq, AuditLog.hash)
        .where(AuditLog.tenant_id == tenant_id, AuditLog.hash.is_not(None))
        .order_by(AuditLog.chain_seq.desc())
        .limit(1)
    ).first()
    seq, prev = (head[0], head[1]) if head else (0, "")
    rows = session.scalars(
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id, AuditLog.hash.is_(None))
        .order_by(AuditLog.id)
        .limit(limit)
    ).all()
    for row in rows:
        seq += 1
        row.chain_seq = seq
        row.prev_hash = prev
        row.hash = prev = digest(seq, prev, row)
    session.flush()
    return len(rows)


def seal_all(session: Session, tenant_id: str) -> int:
    total = 0
    while n := seal(session, tenant_id):
        total += n
    return total


def head(session: Session, tenant_id: str) -> tuple[int, str] | None:
    row = session.execute(
        select(AuditLog.chain_seq, AuditLog.hash)
        .where(AuditLog.tenant_id == tenant_id, AuditLog.hash.is_not(None))
        .order_by(AuditLog.chain_seq.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def rows_from_archive(records: Iterable[dict[str, Any]]) -> list[AuditLog]:
    """Lignes d'une archive de rétention (`retention.row_to_dict`), en objets non attachés."""
    return [
        AuditLog(
            id=r["id"],
            tenant_id=r["tenantId"],
            actor_id=r["actorId"],
            actor_kind=r["actorKind"],
            action=r["action"],
            object_type=r["objectType"],
            object_id=r["objectId"],
            payload=r.get("payload"),
            request_id=r.get("requestId"),  # absent des archives d'avant REV-430
            ip=r.get("ip"),
            created_at=datetime.fromisoformat(r["createdAt"]),
            chain_seq=r["chainSeq"],
            prev_hash=r["prevHash"],
            hash=r["hash"],
        )
        for r in records
    ]


def verify(
    session: Session,
    tenant_id: str,
    *,
    archived: Iterable[AuditLog] | None = None,
    anchor: tuple[int, str] | None = None,
) -> dict[str, Any]:
    """Recalcule la chaîne. Sans `archived`, la 1re ligne conservée sert d'ancre (la rétention
    retire les plus anciennes). Avec `archived` (archives de rétention, cf. `rows_from_archive`),
    archive puis base forment une seule chaîne qui doit partir de seq 1 (Z03).
    `anchor` = (seq, hash) d'une tête relevée antérieurement et conservée HORS de la base :
    seul moyen de détecter une suppression de la queue ou une réécriture complète de la chaîne
    (le hachage n'est pas une signature). `anchorOk` vaut None si l'ancre précède la 1re ligne
    parcourue (non vérifiable)."""
    stmt = (
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id, AuditLog.hash.is_not(None))
        .order_by(AuditLog.chain_seq)
        .execution_options(yield_per=1000)
    )
    rows: Iterable[AuditLog] = session.scalars(stmt)
    if archived is not None:
        first_db = session.scalar(
            select(func.min(AuditLog.chain_seq)).where(
                AuditLog.tenant_id == tenant_id, AuditLog.hash.is_not(None)
            )
        )
        # Une passe de rétention dont la suppression a échoué laisse archive et base se chevaucher,
        # et sa reprise réécrit les mêmes seq sous une autre clé : archives qui se chevauchent.
        # Seuls les doublons identiques (seq, hash) sont fusionnés ; un doublon divergent reste et
        # casse la chaîne au parcours.
        unique = {
            (r.chain_seq, r.hash): r
            for r in archived
            if first_db is None or (r.chain_seq or 0) < first_db
        }
        old = sorted(unique.values(), key=lambda r: r.chain_seq or 0)
        rows = itertools.chain(old, rows)
    checked, first_seq, last_seq, prev = 0, None, None, None
    broken: int | None = None
    anchor_hash: str | None = None
    for row in rows:
        seq = row.chain_seq or 0
        if prev is None:
            first_seq = seq
            if archived is not None and (seq != 1 or row.prev_hash != ""):
                broken = seq
                break
        elif seq != (last_seq or 0) + 1 or row.prev_hash != prev:
            broken = seq
            break
        if digest(seq, row.prev_hash or "", row) != row.hash:
            broken = seq
            break
        if anchor is not None and seq == anchor[0]:
            anchor_hash = row.hash
        checked, last_seq, prev = checked + 1, seq, row.hash
    anchor_ok: bool | None = None
    if anchor is not None and broken is None:
        if first_seq is not None and anchor[0] < first_seq:
            anchor_ok = None
        else:
            anchor_ok = anchor_hash == anchor[1]
    unsealed = session.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.tenant_id == tenant_id, AuditLog.hash.is_(None))
    )
    return {
        "ok": broken is None,
        "checked": checked,
        "lastSeq": last_seq,
        "headHash": prev,
        "brokenAtSeq": broken,
        "unsealed": unsealed or 0,
        "anchorOk": anchor_ok,
    }
