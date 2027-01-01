# SPDX-License-Identifier: Apache-2.0
"""Livraison de l'outbox (ARC4-F6, ADR 0027) : signature HMAC-SHA256, egress gardé (la
session et la garde SSRF d'`app.alerts.egress`, épinglage DNS compris ; une
redirection n'est jamais suivie et compte comme un échec, AUD-169), retries
exponentiels ; événement abandonné après 24 h ou sur refus de son contenu ; destination
désactivée (événements gardés) seulement après une panne d'au moins 24 h + notification de
son créateur. Appelée par le balayage périodique (`app.webhooks.jobs`)."""

import json
import logging
import time
from collections.abc import Callable
from datetime import timedelta

import requests
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.alerts.egress import EgressBlockedError, build_guarded_session
from app.audit.writer import write_audit
from app.clock import naive_utcnow
from app.collections import repository as collections_repo
from app.items import repository as items_repo
from app.notifications import repository as notifications_repo
from app.outbox.models import OutboundWebhook, OutboxEvent
from app.secrets import repository as secrets_repo
from app.sharing.emit_filter import creator_can_read
from app.users.models import User
from app.webhook_signing import sign_v1, signature_headers

logger = logging.getLogger(__name__)

MAX_CONSECUTIVE_FAILURES = 5
_BACKOFF_BASE_S = 30
_BACKOFF_CAP_S = 3600
_TIMEOUT_S = 10
# Lot réservé à la fois ; le bail doit couvrir le pire cas du lot (BATCH_SIZE x _TIMEOUT_S).
BATCH_SIZE = 10
LEASE_S = 300
SWEEP_BUDGET_S = 45  # le balayage tourne chaque minute
OUTBOX_RETENTION_DAYS = 30
MAX_EVENT_AGE = timedelta(hours=24)
# 4xx propres au CONTENU de l'événement (le rejouer ne changera rien) : l'événement échoue
# seul, sans compter contre la destination (AUD-170). Les autres 4xx (401/403/404/410… :
# configuration de la destination, corrigeable) suivent le chemin des retries.
_EVENT_REJECTED_STATUSES = frozenset({400, 409, 413, 415, 422})

Poster = Callable[[str, bytes, dict], None]


class DeliveryError(Exception):
    """Livraison impossible (jamais propagée : transformée en échec d'outbox)."""


sign = sign_v1  # nom historique conservé


def _http_post(url: str, body: bytes, headers: dict) -> None:
    try:
        # stream + close : seul le statut compte, le corps (non borné) n'est jamais lu (#392).
        resp = build_guarded_session().post(
            url,
            data=body,
            headers=headers,
            timeout=_TIMEOUT_S,
            allow_redirects=False,
            stream=True,
        )
        resp.close()
        if 300 <= resp.status_code < 400:  # AUD-169 : jamais suivie, jamais « delivered »
            raise requests.HTTPError(f"redirection refusée ({resp.status_code})", response=resp)
        resp.raise_for_status()
    except EgressBlockedError as exc:
        raise DeliveryError(f"egress bloqué : {exc}") from exc
    except requests.RequestException as exc:
        raise DeliveryError(f"livraison échouée : {exc}") from exc


def _http_status(exc: BaseException) -> int | None:
    """Code HTTP d'un échec de `_http_post`, porté par la requests.HTTPError d'origine."""
    response = getattr(exc.__cause__, "response", None)
    return getattr(response, "status_code", None)


def _creator_still_reads(session: Session, event: OutboxEvent, hook: OutboundWebhook) -> bool:
    """P5 réévalué à la livraison : le créateur a pu perdre la lecture de l'objet depuis
    l'émission. `item.deleted` : l'objet n'existe plus, le filtre de l'émission fait foi."""
    if event.event_type == "item.deleted":
        return True
    payload = event.payload or {}
    item_id = payload.get("itemId") or payload.get("pipelineItemId")
    if item_id:
        facts = items_repo.get_access_facts(session, tenant_id=hook.tenant_id, item_id=item_id)
        return creator_can_read(session, facts)(hook)
    if collection_id := payload.get("collectionId"):
        col = collections_repo.get_collection(
            session, tenant_id=hook.tenant_id, collection_id=collection_id
        )
        facts = collections_repo.get_access_facts(col) if col is not None else None
        table = (
            col.table_name if col is not None and event.event_type == "feature.changed" else None
        )
        return creator_can_read(session, facts, "collection", table_name=table)(hook)
    return True


def _previous_key(session: Session, hook: OutboundWebhook, owner: User) -> str | None:
    """Ancien secret encore dans sa fenêtre de grâce (X04) ; inutilisable = ignoré (la
    livraison signée par le secret courant n'est jamais bloquée par lui)."""
    expires = hook.previous_secret_expires_at
    if not hook.previous_secret_name or expires is None or expires <= naive_utcnow():
        return None
    try:
        prev = secrets_repo.get_secret_payload(
            session, tenant_id=hook.tenant_id, name=hook.previous_secret_name, user=owner
        )
    except Exception:  # noqa: BLE001 — déchiffrement impossible : traité comme absent
        prev = None
    if prev is None or prev.kind != "bearer_token":
        logger.warning("webhook %s : secret précédent inutilisable, ignoré", hook.id)
        return None
    return prev.token


def deliver_one(
    session: Session, event: OutboxEvent, hook: OutboundWebhook, *, post: Poster = _http_post
) -> bool:
    """Livre `event` ; met à jour l'outbox et le compteur d'échecs de `hook`."""
    if not _creator_still_reads(session, event, hook):
        # Abandon sans nouvel essai ni échec compté contre la destination.
        event.status = "forbidden"
        event.last_error = "abandonné : le créateur du webhook ne peut plus lire l'objet"
        session.flush()
        return False
    try:
        owner = session.get(User, hook.created_by)
        secret = (
            secrets_repo.get_secret_payload(
                session, tenant_id=hook.tenant_id, name=hook.secret_name, user=owner
            )
            if owner is not None and owner.is_active  # revue SP-L2 I3, SEC-05
            else None
        )
        if secret is None or secret.kind != "bearer_token":
            raise DeliveryError(f"secret de signature '{hook.secret_name}' inutilisable")
        previous_key = _previous_key(session, hook, owner) if owner is not None else None
        body = json.dumps(event.payload, separators=(",", ":"), sort_keys=True).encode()
        post(
            hook.url,
            body,
            {
                "Content-Type": "application/json",
                "X-GeoStudio-Event": event.event_type,
                "X-GeoStudio-Delivery": event.id,
                # v1 inchangée + v2 horodatée (+ ancien secret pendant une rotation, X04)
                **signature_headers(body, secret.token, previous_key=previous_key),
            },
        )
    except Exception as exc:  # noqa: BLE001 — DeliveryError ou imprévu (déchiffrement…) : l'échec reste sur CETTE destination
        if not isinstance(exc, DeliveryError):
            logger.exception("livraison %s : échec inattendu", event.id)
        now = naive_utcnow()
        event.attempts += 1
        event.last_error = str(exc)[:500]
        event.next_attempt_at = now + timedelta(
            seconds=min(_BACKOFF_BASE_S * 2 ** (event.attempts - 1), _BACKOFF_CAP_S)
        )
        if _http_status(exc) in _EVENT_REJECTED_STATUSES:
            event.status = "failed"  # contenu refusé : le rejouer ne changera rien (AUD-170)
            session.flush()
            return False
        expired = event.created_at is not None and now - event.created_at >= MAX_EVENT_AGE
        if expired:  # AUD-170 : plus de retries indéfinis
            event.status = "failed"
            event.last_error = f"abandonné après 24 h d'échecs : {event.last_error}"[:500]
        # Verrou de ligne : deux balayages livrant la même destination ne perdent pas
        # d'incrément (lecture fraîche sous FOR UPDATE, relâché au commit de l'appelant).
        session.refresh(hook, with_for_update=True)
        if not hook.enabled:  # désactivée entre-temps par un autre balayage
            session.flush()
            return False
        hook.consecutive_failures += 1
        # AUD-085 : une panne courte (5 échecs en ~7 min) ne désactive plus la
        # destination ; seule une panne qui dure (un événement en échec depuis 24 h).
        if hook.consecutive_failures >= MAX_CONSECUTIVE_FAILURES and expired:
            _disable(session, hook, reason=str(exc)[:500])
        session.flush()
        return False
    event.status = "delivered"
    event.attempts += 1
    event.last_error = None
    event.delivered_at = naive_utcnow()
    session.refresh(hook, with_for_update=True)
    hook.consecutive_failures = 0
    session.flush()
    return True


def _disable(session: Session, hook: OutboundWebhook, *, reason: str) -> None:
    hook.enabled = False
    hook.disabled_reason = reason
    # AUD-085 : les événements pending sont GARDÉS ; ils repartent à la réactivation.
    notifications_repo.create_notification(
        session,
        tenant_id=hook.tenant_id,
        recipient_user_id=hook.created_by,
        kind="webhook_disabled",
        status="failure",
        item_id=None,
        item_resource_type=None,
        item_title=hook.url,
        error_message=reason,
    )
    write_audit(
        session,
        tenant_id=hook.tenant_id,
        actor_id=None,
        actor_kind="system",
        action="webhook.disabled",
        object_type="outbound_webhook",
        object_id=hook.id,
        payload={
            "url": hook.url,
            "consecutiveFailures": hook.consecutive_failures,
            "reason": reason,
        },
    )
    logger.warning("webhook %s désactivé après %s échecs", hook.id, hook.consecutive_failures)


def _claim(session: Session, limit: int) -> list[str]:
    """Réserve jusqu'à `limit` événements dus en repoussant leur échéance d'un bail
    (`UPDATE … WHERE id IN (SELECT … FOR UPDATE SKIP LOCKED) RETURNING`), puis
    commit : un balayage concurrent ne les voit plus dus, sans qu'aucun verrou ne
    soit tenu pendant les appels HTTP. Tourniquet par tenant (rang dans le tenant
    d'abord) : un backlog d'un tenant n'affame pas les autres (I6)."""
    now = naive_utcnow()
    due = (
        OutboxEvent.status == "pending",
        OutboxEvent.next_attempt_at <= now,
    )
    ranked = (
        select(
            OutboxEvent.id,
            func.row_number()
            .over(partition_by=OutboxEvent.tenant_id, order_by=OutboxEvent.next_attempt_at)
            .label("rn"),
        )
        .join(OutboundWebhook, OutboundWebhook.id == OutboxEvent.webhook_id)
        .where(*due, OutboundWebhook.enabled.is_(True))
        .subquery()
    )
    # Les conditions « dû » sont répétées sur la requête verrouillante : Postgres les
    # réévalue sur la version courante d'une ligne réservée entre-temps par un autre.
    locked = (
        select(OutboxEvent.id)
        .join(ranked, ranked.c.id == OutboxEvent.id)
        .where(*due)
        .order_by(ranked.c.rn, OutboxEvent.next_attempt_at)
        .limit(limit)
        .with_for_update(skip_locked=True, of=OutboxEvent)
    )
    ids = list(
        session.scalars(
            update(OutboxEvent)
            .where(OutboxEvent.id.in_(locked))
            .values(next_attempt_at=now + timedelta(seconds=LEASE_S))
            .returning(OutboxEvent.id)
            .execution_options(synchronize_session=False)
        )
    )
    session.commit()
    return ids


def deliver_due(
    session: Session,
    *,
    post: Poster = _http_post,
    limit: int = BATCH_SIZE,
    budget_s: float = SWEEP_BUDGET_S,
) -> int:
    """Livre les événements dus par lots réservés (`_claim`) jusqu'à épuisement ou
    jusqu'au budget de temps du balayage ; commit après chaque événement. Livraison
    « au moins une fois » : un worker mort en plein lot laisse ses réservations
    expirer (bail) et un balayage suivant les relivre. Retourne le nombre livré."""
    delivered = 0
    deadline = time.monotonic() + budget_s
    while True:
        ids = _claim(session, limit)
        for event_id in ids:
            try:
                event = session.get(OutboxEvent, event_id, populate_existing=True)
                if event is None or event.status != "pending":
                    continue
                hook = session.get(OutboundWebhook, event.webhook_id)
                if hook is None or not hook.enabled:  # désactivée : bail laissé expirer
                    continue
                ok = deliver_one(session, event, hook, post=post)
                session.commit()
                delivered += ok
            except Exception:  # noqa: BLE001
                # AUD-168 : destination supprimée pendant la livraison (ligne disparue) ou
                # toute erreur de base sur CET événement : abandonné pour ce balayage (son
                # bail expire, un balayage suivant le reprend) sans priver les autres
                # événements du lot ni les purges du balayage.
                session.rollback()
                logger.exception("livraison %s : mise à jour de l'outbox impossible", event_id)
        if len(ids) < limit or time.monotonic() >= deadline:
            return delivered


def purge_outbox(session: Session) -> int:
    """Rétention : supprime toute ligne de plus de OUTBOX_RETENTION_DAYS, `pending`
    comprises (AUD-170) : seule une destination désactivée depuis plus longtemps en garde
    encore. Une destination réactivée avant ce délai reçoit ses événements gardés, même
    vieux de plus de MAX_EVENT_AGE (l'âge n'abandonne qu'un événement en échec)."""
    res = session.execute(
        delete(OutboxEvent).where(
            OutboxEvent.created_at < naive_utcnow() - timedelta(days=OUTBOX_RETENTION_DAYS),
        )
    )
    session.commit()
    return int(res.rowcount)  # type: ignore[attr-defined]
