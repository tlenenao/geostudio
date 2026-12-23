# SPDX-License-Identifier: Apache-2.0
"""Module de voie E — messagerie : `writer.email` (SMTP) et `writer.rabbitmq` (AMQPS).
Plan : docs/archive/v0/superpowers/plans/2026-10-15-fme-fermeture-108-planned.md.

Retirés en v0.6 (DATA-08, aucun rejeu possible contre le vrai service) : Slack, Trello, Service
Bus, Azure Queue, SNS, Kinesis et `transform.mcpCall`.

Règles communes :
- Un writer a un effet de bord irréversible : jamais d'aperçu (`preview_pipeline` refuse un
  nœud writer). L'audit est commité AVANT l'envoi dans une session courte SÉPARÉE (commiter la
  session du run casserait sa transaction).
- Livraison au moins une fois : un run repris/rejoué renvoie les messages déjà partis (aucun
  point de reprise par message). Le dédoublonnage est délégué au broker (`messageIdColumn`
  RabbitMQ) : les identifiants viennent des données, donc sont identiques d'un rejeu à l'autre.
- Annulation (`should_cancel`) vérifiée avant chaque message ; plafond de messages, débit
  (`ratePerSecond`) ; échec = le nœud échoue en disant combien sont partis.
- Réseau : secret du coffre via l'identité de l'utilisateur du run. AMQP : connexion épinglée
  sur l'IP validée par la garde d'egress, TLS obligatoire.
- Masquage GAP-22 : les colonnes masquées sont retirées par les readers amont (`reader.collection`
  → `hide_sensitive_columns`) ; ces ops ne lisent que des colonnes de la vue d'entrée (les
  colonnes géométrie ne sont jamais envoyées).
- Pas de nouveau kind de secret : SMTP → `smtp` ; RabbitMQ → `basic_auth` dont `baseUrl`
  (`https://hôte:port`) désigne l'hôte AMQP.

Ne jamais importer contracts/runtime/registries au niveau module (cycle d'import)."""

import contextlib
import json
import re
import smtplib
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit

from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.pipelines.errors import PipelineCancelledError, PipelineRuntimeError
from app.pipelines.ops.operation_contract import OperationContract
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User

CONTRACTS: list[OperationContract] = []
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}

_MAX_MESSAGE_BYTES = 256 * 1024


# --------------------------------------------------------------------------- briques communes


class _WriterParams(BaseModel):
    secretName: str = Field(..., json_schema_extra={"format": "secret-name"})
    maxMessages: int = Field(1000, ge=1, le=10000, description="Plafond de messages par run")
    payloadColumns: list[str] | None = Field(
        None,
        max_length=200,
        description="Colonnes du message JSON (défaut : toutes sauf géométrie)",
    )
    ratePerSecond: float = Field(10, gt=0, le=1000, description="Débit maximal (messages/s)")

    def extra_columns(self) -> list[str]:
        """Colonnes lues en plus du corps (destinataire, identifiant…)."""
        return []

    def needed_columns(self) -> list[str]:
        return [*(self.payloadColumns or []), *self.extra_columns()]

    def select_columns(self) -> list[str] | None:
        return None if self.payloadColumns is None else list(dict.fromkeys(self.needed_columns()))


def _secret(
    session: Session, tenant_id: str, user: User, op: str, name: str, kinds: tuple[str, ...]
):
    from app.pipelines.connector_runtime import PostgresSecretResolver

    try:
        payload = PostgresSecretResolver(session, tenant_id, user).get(name)
    except KeyError:
        raise PipelineRuntimeError(f"{op}: secret '{name}' not found") from None
    if payload.kind not in kinds:
        raise PipelineRuntimeError(
            f"{op}: secret has kind '{payload.kind}', expected {' or '.join(kinds)}"
        )
    return payload


def _audit(
    session: Session, *, tenant_id: str, user: User, op: str, obj: str, payload: dict[str, Any]
) -> None:
    """Audit commité AVANT l'effet, dans une session courte séparée (cf. dbio)."""
    with Session(session.get_bind()) as audit_session:
        write_audit(
            audit_session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="pipeline.external_write",
            object_type="connector_secret",
            object_id=obj,
            payload={"op": op, **payload},
        )
        audit_session.commit()


def _fetch_rows(
    conn: DuckDBPyConnection,
    view: str,
    limit: int,
    op: str,
    needed: list[str],
    only: list[str] | None = None,
) -> list[dict[str, Any]]:
    desc = conn.execute(f"SELECT * FROM {_qi(view)} LIMIT 0").description
    types = {d[0]: d[1] for d in desc}
    if missing := [c for c in needed if c not in types]:
        raise PipelineRuntimeError(f"{op}: column(s) not found in input: {missing}")
    keep = [c for c in (only or types) if c in types and types[c].id != "geometry"]
    if not keep:
        raise PipelineRuntimeError(f"{op}: no sendable (non-geometry) column in input")
    # DATA-02 : `view` est déjà triée par le runtime (ordre hérité d'un transform.sort, sinon
    # clé stable : contrat needs_order) — sinon octets du fichier, ordre des messages ou
    # dernière mise à jour gagnante dépendraient de l'ordre physique. LIMIT conserve l'ordre.
    cur = conn.execute(
        f"SELECT {', '.join(_qi(c) for c in keep)} FROM {_qi(view)} LIMIT {limit + 1}"
    )
    rows = [dict(zip(keep, r, strict=True)) for r in cur.fetchall()]
    if len(rows) > limit:
        raise PipelineRuntimeError(f"{op}: plafond de {limit} messages dépassé")
    return rows


def _row_json(row: dict[str, Any], columns: list[str] | None = None) -> str:
    data = {k: row[k] for k in (columns or row)}
    body = json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":"))
    if len(body.encode()) > _MAX_MESSAGE_BYTES:
        raise PipelineRuntimeError("message larger than the 256 KiB cap")
    return body


def _text(row: dict[str, Any], column: str) -> str:
    v = row.get(column)
    if v is None:
        raise PipelineRuntimeError(f"column '{column}' is NULL")
    return str(v)


def _run_writer(
    op: str,
    model: type[_WriterParams],
    kinds: tuple[str, ...],
    open_sender: Callable[[Any, Any], Any],
    session: Session,
    conn: DuckDBPyConnection,
    *,
    node,
    view_by_node: dict[str, Any],
    tenant_id: str,
    user: User,
    should_cancel: Callable[[], bool] | None = None,
    **_extra: Any,
):
    from app.pipelines.runtime import NodeStat

    p = model.model_validate(node.params)
    payload = _secret(session, tenant_id, user, op, p.secretName, kinds)
    rows = _fetch_rows(
        conn,
        view_by_node[node.id],
        p.maxMessages,
        op,
        p.needed_columns(),
        only=p.select_columns(),
    )
    if not rows:
        return NodeStat(node.id, op, 0, {"sent": 0})
    sender_cm = open_sender(p, payload)  # valide portée du secret/egress AVANT l'audit
    with sender_cm as send:
        _audit(
            session,
            tenant_id=tenant_id,
            user=user,
            op=op,
            obj=p.secretName,
            payload={"messages": len(rows)},
        )
        sent = 0
        for i, row in enumerate(rows):
            if should_cancel is not None and should_cancel():
                raise PipelineCancelledError(f"{op}: cancelled after {sent} message(s) sent")
            try:
                send(row, i)
            except (PipelineRuntimeError, OSError, smtplib.SMTPException, ValueError) as exc:
                raise PipelineRuntimeError(
                    f"{op}: message {i + 1}/{len(rows)} failed after {sent} sent "
                    f"(a rerun resends them, at-least-once): {exc}"
                ) from exc
            sent += 1
            if sent < len(rows):
                time.sleep(1.0 / p.ratePerSecond)
    return NodeStat(node.id, op, sent, {"sent": sent})


def _register_writer(op: str, model, kinds, open_sender, *, engine: str, license_: str) -> None:
    def writer(session: Session, conn: DuckDBPyConnection, **kw):
        return _run_writer(op, model, kinds, open_sender, session, conn, **kw)

    WRITERS[op] = writer
    CONTRACTS.append(
        OperationContract(
            op=op,
            kind="writer",
            params_schema=model,
            engine=engine,
            engine_license=license_,
        )
    )


# --------------------------------------------------------------------------- Emailer

_EMAIL_RE = re.compile(r"^[^@\s<>,;\"']+@[^@\s<>,;\"']+\.[^@\s<>,;\"']+$")


class WriterEmailParams(_WriterParams):
    """Envoie un e-mail par ligne via un secret SMTP du coffre (TLS obligatoire hors
    localhost) : le destinataire vient de `toColumn`, le corps de `bodyColumn` (sinon la ligne
    en JSON). `allowedRecipientDomains` borne les domaines destinataires. Livraison au moins
    une fois : un rejeu renvoie les e-mails déjà partis. Aucun aperçu."""

    toColumn: str = Field(..., min_length=1)
    subject: str = Field(..., min_length=1, max_length=200)
    bodyColumn: str | None = None
    allowedRecipientDomains: list[str] | None = Field(None, max_length=50)
    maxMessages: int = Field(100, ge=1, le=1000, description="Plafond de messages par run")
    ratePerSecond: float = Field(5, gt=0, le=50)

    def extra_columns(self) -> list[str]:
        return [self.toColumn, *([self.bodyColumn] if self.bodyColumn else [])]

    @model_validator(mode="after")
    def _single_line_subject(self):
        if "\n" in self.subject or "\r" in self.subject:
            raise ValueError("subject: une seule ligne")
        return self


def _open_email(p: WriterEmailParams, payload):
    from app.secrets.schemas import smtp_tls_violation
    from app.secrets.smtp_send import smtp_connection

    if violation := smtp_tls_violation(payload):
        raise PipelineRuntimeError(f"writer.email: secret '{p.secretName}' : {violation}")
    domains = {d.lower() for d in (p.allowedRecipientDomains or [])}
    from app.pipelines import egress
    from app.secrets.schemas import smtp_local_exempt

    host = payload.host.lower()
    if not smtp_local_exempt(host):  # même exemption que smtp_tls_violation (dev seulement)
        try:  # ponytail: pas d'épinglage IP (smtplib/STARTTLS lie le nom) ; résidu TOCTOU assumé
            egress.assert_egress_allowed(f"http://[{host}]" if ":" in host else f"http://{host}")
        except egress.EgressBlockedError as exc:
            raise PipelineRuntimeError(f"writer.email: egress blocked: {exc}") from exc

    @contextmanager
    def cm() -> Iterator[Callable[..., Any]]:
        try:
            with smtp_connection(payload) as smtp:

                def send(row: dict[str, Any], i: int) -> None:
                    to = _text(row, p.toColumn).strip()
                    if not _EMAIL_RE.match(to):
                        raise PipelineRuntimeError(f"invalid recipient address on row {i + 1}")
                    if domains and to.rsplit("@", 1)[1].lower() not in domains:
                        raise PipelineRuntimeError(
                            f"recipient domain not allowed on row {i + 1} (allowedRecipientDomains)"
                        )
                    msg = EmailMessage()
                    msg["Subject"] = p.subject
                    msg["From"] = payload.fromAddress
                    msg["To"] = to
                    msg.set_content(
                        _text(row, p.bodyColumn)
                        if p.bodyColumn
                        else _row_json(row, p.payloadColumns)
                    )
                    smtp.send_message(msg)

                yield send
        except (smtplib.SMTPException, OSError) as exc:
            raise PipelineRuntimeError(f"writer.email: SMTP failure: {exc}") from exc

    return cm()


_register_writer(
    "writer.email",
    WriterEmailParams,
    ("smtp",),
    _open_email,
    engine="python",
    license_="PSF-2.0 (smtplib, stdlib) ; SMTP partagé avec app.alerts via app.secrets.smtp_send",
)


# --------------------------------------------------------------------------- RabbitMQ (AMQP)


def _amqp_connection(op: str, payload, *, host: str, port: int, vhost: str):
    """Connexion AMQPS (TLS obligatoire, certificat vérifié) épinglée sur l'IP validée par la garde
    d'egress. `baseUrl` du secret = `https://hôte:port` : désigne l'hôte AMQP auquel il est lié."""
    import ssl

    import pika

    from app.pipelines import egress

    scope = urlsplit(getattr(payload, "baseUrl", None) or "")
    if (scope.hostname or "").lower() != host.lower() or (scope.port or 5671) != port:
        raise PipelineRuntimeError(
            f"{op}: secret baseUrl must be 'https://{host}:{port}' (set it on the secret)"
        )
    try:
        ip = egress.assert_egress_allowed(f"http://[{host}]" if ":" in host else f"http://{host}")
    except egress.EgressBlockedError as exc:
        raise PipelineRuntimeError(f"{op}: egress blocked: {exc}") from exc
    params = pika.ConnectionParameters(
        host=str(ip) if ip else host,
        port=port,
        virtual_host=vhost,
        credentials=pika.PlainCredentials(payload.username, payload.password),
        ssl_options=pika.SSLOptions(ssl.create_default_context(), server_hostname=host),
        socket_timeout=10,
        blocked_connection_timeout=30,
        connection_attempts=1,
        heartbeat=30,
    )
    try:
        return pika.BlockingConnection(params)
    except Exception as exc:  # AMQPError, OSError, ssl.SSLError
        raise PipelineRuntimeError(f"{op}: AMQP connection failed: {type(exc).__name__}") from exc


class _AmqpBase(BaseModel):
    host: str = Field(..., pattern=r"^[A-Za-z0-9.-]{1,253}$")
    port: int = Field(5671, ge=1, le=65535)
    vhost: str = Field("/", min_length=1, max_length=200)


class WriterRabbitMqParams(_WriterParams, _AmqpBase):
    """Publie un message RabbitMQ (AMQP 0-9-1 sur TLS) par ligne (corps = ligne JSON, persistant,
    confirmation de l'éditeur, `mandatory` : un message non routé fait échouer le nœud) vers
    `exchange`/`routingKey`. Secret basic_auth dont le baseUrl est `https://<hôte>:<port>`.
    `messageIdColumn` renseigne la propriété AMQP message_id (dédoublonnage côté consommateur lors
    d'un rejeu). Aucun aperçu."""

    exchange: str = Field("", max_length=255)
    routingKey: str = Field(..., min_length=1, max_length=255)
    messageIdColumn: str | None = None
    ratePerSecond: float = Field(100, gt=0, le=1000)

    def extra_columns(self) -> list[str]:
        return [self.messageIdColumn] if self.messageIdColumn else []


def _open_rabbitmq_writer(p: WriterRabbitMqParams, payload):
    import pika

    op = "writer.rabbitmq"

    @contextmanager
    def cm() -> Iterator[Callable[..., Any]]:
        conn = _amqp_connection(op, payload, host=p.host, port=p.port, vhost=p.vhost)
        try:
            ch = conn.channel()
            ch.confirm_delivery()

            def send(row: dict[str, Any], i: int) -> None:
                props = pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=2,
                    message_id=_text(row, p.messageIdColumn)[:255] if p.messageIdColumn else None,
                )
                try:
                    ch.basic_publish(
                        p.exchange,
                        p.routingKey,
                        _row_json(row, p.payloadColumns).encode(),
                        props,
                        mandatory=True,
                    )
                except pika.exceptions.AMQPError as exc:
                    raise PipelineRuntimeError(f"publish refused: {type(exc).__name__}") from exc

            yield send
        finally:
            with contextlib.suppress(Exception):
                conn.close()

    return cm()


_register_writer(
    "writer.rabbitmq",
    WriterRabbitMqParams,
    ("basic_auth",),
    _open_rabbitmq_writer,
    engine="python",
    license_="BSD-3-Clause (pika, client AMQP)",
)
