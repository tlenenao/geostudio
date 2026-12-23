# SPDX-License-Identifier: Apache-2.0
"""Tâche procrastinate (SP-15a) : charge le Pipeline sauvegardé, l'exécute
via app.pipelines.runtime, met à jour le statut du run. Toute erreur marque
le run "failed", jamais de run bloqué en queued/running ("zombie", même
critère d'acceptation que SP-6a/run_ingestion_task). Tourne dans le worker
dédié `etl-worker` (file `etl`), un sous-processus jetable par run (AUD-029,
app.pipelines.isolation ; cf. app.jobs pour la raison de import_paths)."""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Protocol

import duckdb
from fastapi import HTTPException
from sqlalchemy.orm import Session, sessionmaker

from app.audit.writer import write_audit
from app.auth.dependency import is_etl_enabled, is_read_only_mode
from app.configs import repository as configs_repo
from app.configs.pipeline_params import apply_params, resolve_params
from app.configs.schemas import PipelinePayload, PipelineRetryPolicy
from app.db import request_scoped_session
from app.items.models import Item
from app.job_errors import public_error
from app.jobs import app
from app.jobs.common import notify_best_effort, resolve_owner_user
from app.jobs.common import session_factory as _session_factory
from app.jobs.enqueue import enqueue
from app.pipelines import checkpoints, isolation
from app.pipelines import repository as pipelines_repo
from app.pipelines.errors import (
    PipelineCancelledError,
    PipelineRuntimeError,
    PipelineTerminatedError,
)
from app.pipelines.reader_state import ReaderState
from app.pipelines.runtime import (
    _run_timeout_s,
    access_facts,
    run_pipeline,
)
from app.pipelines.runtime_common import NodeStat
from app.pipelines.subpipelines import expand_subpipelines
from app.quotas.service import QuotaExceededError
from app.settings import get_settings
from app.users.models import User

logger = logging.getLogger(__name__)


def _get_pipeline_payload(session: Session, *, item_id: str) -> PipelinePayload:
    config = configs_repo.get_config_by_item(session, item_id)
    if config is None or config.config.kind != "pipeline":
        raise ValueError(f"pipeline item '{item_id}' not found")
    payload = config.config.pipeline
    assert payload is not None
    return payload


def _acting_user(session: Session, *, tenant_id: str, item_id: str) -> User:
    # Le run s'exécute en arrière-plan, sans session HTTP authentifiée — on
    # ré-évalue les permissions (design §7 "double vérification") avec
    # l'identité du PROPRIÉTAIRE du pipeline, jamais un contournement admin
    # implicite : si le propriétaire a perdu l'accès à une collection depuis
    # la sauvegarde, le run échoue proprement (cf. _require_readable/
    # writable_collection dans app.pipelines.runtime).
    #
    # SP-43 Tâche 6 : corps migré vers app.jobs.common.resolve_owner_user
    # (identique) ; ce thin wrapper reconvertit son LookupError générique en
    # ValueError, pour ne changer aucun comportement observable des
    # appelants existants (run_pipeline_task attrape (PipelineRuntimeError,
    # ValueError) explicitement).
    try:
        return resolve_owner_user(session, tenant_id=tenant_id, item_id=item_id)
    except LookupError as exc:
        raise ValueError(str(exc)) from exc


def _owner_and_title(session: Session, *, tenant_id: str, item_id: str) -> tuple[str, str]:
    from sqlalchemy import select

    from app.items.models import Item

    row = session.execute(
        select(Item.owner_id, Item.title).where(Item.id == item_id, Item.tenant_id == tenant_id)
    ).one()
    return row.owner_id, row.title


def _schedule_enabled(session: Session, item_id: str) -> bool:
    cfg = configs_repo.get_config_by_item(session, item_id)
    pipeline = cfg.config.pipeline if cfg is not None else None
    policy = pipeline.refreshPolicy if pipeline is not None else None
    return policy is not None and policy.enabled


def _should_notify_success(
    session_factory: sessionmaker[Session], *, tenant_id: str, item_id: str, run_id: str
) -> bool:
    """AUD-084 : seuls les runs PLANIFIÉS taisent leurs succès (sauf rétablissement
    après échec) ; un run manuel, webhook ou déclencheur reste toujours notifié."""
    try:
        with request_scoped_session(session_factory) as session:
            if not pipelines_repo.is_scheduled_run(session, tenant_id=tenant_id, run_id=run_id):
                return True
            return pipelines_repo.previous_run_failed(session, item_id=item_id, run_id=run_id)
    except Exception:  # best-effort, comme _notify : dans le doute, notifier
        logger.exception("pipeline run : échec de la lecture du run précédent")
        return True


def _notify(
    session_factory: sessionmaker[Session],
    *,
    tenant_id: str,
    item_id: str,
    status: str,
    error: str | None = None,
) -> None:
    """Écrit la notification in-app de fin de run — best-effort, jamais
    bloquant : son propre bloc try/except, séparé de celui qui commite
    mark_succeeded/mark_failed, pour qu'un échec ici ne fasse jamais
    rollback d'un changement de statut de run déjà réussi (même patron que
    app.ingestion.tasks._notify, SP-39/Tâche 4).

    SP-43 Tâche 6 : l'écriture proprement dite (session isolée, commit,
    avaler toute exception) est désormais déléguée à
    app.jobs.common.notify_best_effort — cette fonction ne garde que la
    résolution owner+titre propre au domaine pipeline (_owner_and_title),
    elle-même protégée par son propre try/except best-effort."""
    try:
        with request_scoped_session(session_factory) as session:
            owner_id, title = _owner_and_title(session, tenant_id=tenant_id, item_id=item_id)
    except Exception:
        logger.exception("pipeline run : échec de la résolution du destinataire de notification")
        return
    # Revue L5 I7 : l'échec qui ouvre le coupe-circuit le dit, une seule fois.
    if status == "failure":
        try:
            with request_scoped_session(session_factory) as session:
                if _schedule_enabled(session, item_id) and pipelines_repo.circuit_just_opened(
                    session, item_id=item_id
                ):
                    error = (
                        f"{error} — planification suspendue après "
                        f"{pipelines_repo.CIRCUIT_BREAKER_FAILURES} échecs consécutifs ; "
                        "un run manuel réussi la rétablit"
                    )
        except Exception:  # best-effort : la notification d'échec part quand même
            logger.exception("pipeline run : lecture du coupe-circuit échouée")
    notify_best_effort(
        session_factory,
        tenant_id=tenant_id,
        recipient_user_id=owner_id,
        kind="pipeline",
        status=status,
        item_id=item_id,
        item_resource_type="pipeline",
        item_title=title,
        error=error,
    )


_MAX_RETRY_DELAY_S = 6 * 3600


def _flag_resumable(
    factory: sessionmaker[Session], run_id: str, root_id: str | None, tenant_id: str
) -> None:
    """Échec définitif : signale à l'API (autre conteneur) que des points de
    reprise existent côté worker, pour proposer « Reprendre »."""
    if root_id is None:
        return
    try:
        if checkpoints.exists(tenant_id, root_id):
            with request_scoped_session(factory) as session:
                pipelines_repo.set_resumable(session, run_id=run_id, value=True)
    except Exception:
        logger.exception("pipeline run %s : drapeau resumable non posé", run_id)


def _clear_resumable(factory: sessionmaker[Session], root_ids: list[str]) -> None:
    try:
        with request_scoped_session(factory) as session:
            pipelines_repo.clear_resumable_for_roots(session, root_ids)
    except Exception:
        logger.exception("pipeline : drapeau resumable non retiré")


def _schedule_retry(
    factory: sessionmaker[Session],
    *,
    run_id: str,
    tenant_id: str,
    policy: PipelineRetryPolicy | None,
    attempt: int,
    error: str,
) -> bool:
    """F5 : si la politique `retry` le permet, passe le run en `retrying` et
    programme la reprise. Écriture validée AVANT defer (piège n°14) : un defer
    perdu est rattrapé par le balayage (`requeue_overdue_retries`)."""
    if policy is None or attempt > policy.max:
        return False
    delay = policy.delaySeconds * (2 ** (attempt - 1) if policy.backoff == "exponential" else 1)
    delay = min(delay, _MAX_RETRY_DELAY_S)
    try:
        with request_scoped_session(factory) as session:
            due = pipelines_repo.mark_retrying(
                session, run_id=run_id, error=error, delay_seconds=delay
            )
    except Exception:
        logger.exception("pipeline run %s : passage en reprise impossible", run_id)
        return False
    if due is None:  # annulé entre-temps : l'annulation suit son cours
        return False
    # Échec : la ligne `retrying` est reprise par run_pipeline_sweep_task (piège n°14).
    enqueue(
        run_pipeline_task,
        best_effort=True,
        schedule_in={"seconds": delay},
        run_id=run_id,
        tenant_id=tenant_id,
    )
    return True


def _s3_client_from_env() -> Any:
    from app.ingestion.storage import make_s3_client

    return make_s3_client(
        endpoint_url=get_settings().required("s3_endpoint_url"),
        access_key=get_settings().required("s3_access_key"),
        secret_key=get_settings().required("s3_secret_key"),
    )


def _analytics_base_uri() -> str:
    override = get_settings().s3_cdc_bucket_base_uri  # test seam, local-disk fixtures
    if override:
        return override
    bucket = get_settings().s3_cdc_bucket
    return f"s3://{bucket}/cdc"


_HEARTBEAT_SECONDS = 60


@contextmanager
def _heartbeat(session_factory: sessionmaker[Session], run_id: str) -> Iterator[None]:
    """AUD-026 : thread de battement de cœur pendant l'exécution du run. Un
    battement échoué est seulement journalisé (pire cas : ancien comportement)."""
    stop = threading.Event()

    def _beat() -> None:
        while True:  # premier battement dès le départ, puis un par période
            try:
                with request_scoped_session(session_factory) as s:
                    pipelines_repo.touch_heartbeat(s, run_id=run_id)
            except Exception:
                logger.warning("heartbeat run %s échoué", run_id, exc_info=True)
            if stop.wait(_HEARTBEAT_SECONDS):
                return

    threading.Thread(target=_beat, daemon=True, name=f"hb-{run_id}").start()
    try:
        yield
    finally:
        stop.set()


def _make_progress_callback(
    session_factory: sessionmaker[Session],
    *,
    run_id: str,
    tenant_id: str,
) -> Callable[[NodeStat], None]:
    def _on_node_complete(stat: NodeStat) -> None:
        with request_scoped_session(session_factory) as s:
            pipelines_repo.append_node_stat(
                s,
                tenant_id=tenant_id,
                run_id=run_id,
                node_id=stat.nodeId,
                stat=stat.to_dict(),
            )

    return _on_node_complete


class RunTracker(Protocol):
    """Seam introduit pour découpler run_pipeline_task de
    app.pipelines.repository (Postgres) — un futur sidecar desktop (design
    2026-09-17 §4, suivi de run en mémoire, sans Postgres) fournira sa
    propre implémentation sans dupliquer app.pipelines.runtime.run_pipeline."""

    def mark_running(self) -> bool:
        """True si le run a été pris en charge (queued -> running) ; False s'il
        n'est plus prenable (annulé, terminé, inconnu) : l'appelant ne doit
        alors rien exécuter (REV-275 c)."""
        ...

    def mark_succeeded(self, node_stats: dict[str, Any]) -> None: ...
    def mark_failed(self, error: str, failed_node_id: str | None = None) -> None: ...
    def mark_cancelled(self) -> None: ...
    def is_cancel_requested(self) -> bool: ...


class PostgresRunTracker:
    """Implémentation par défaut, utilisée par le worker procrastinate —
    une transaction courte par transition de statut, comme l'ancien code
    inline (jamais une transaction partagée pour tout le run), sauf
    `mark_running` : celle-ci partageait auparavant la transaction de
    `get_run` (deux commits au lieu d'un après ce refactor, même état
    final en base, comportement observable inchangé)."""

    def __init__(
        self, session_factory: sessionmaker[Session], *, run_id: str, tenant_id: str
    ) -> None:
        self._session_factory = session_factory
        self._run_id = run_id
        # Non utilisé par les 3 méthodes ci-dessous (pipelines_repo.mark_*
        # filtre seulement par run_id, déjà le cas avant ce chantier, aucune
        # régression) : conservé comme contrat pressenti pour une future
        # implémentation en mémoire côté sidecar desktop, qui en aura
        # probablement besoin pour scoper son état — pas un filtre de
        # sécurité actif ici.
        self._tenant_id = tenant_id

    def mark_running(self) -> bool:
        with request_scoped_session(self._session_factory) as session:
            return pipelines_repo.mark_running(session, run_id=self._run_id)

    def mark_succeeded(self, node_stats: dict[str, Any]) -> None:
        with request_scoped_session(self._session_factory) as session:
            pipelines_repo.mark_succeeded(session, run_id=self._run_id, node_stats=node_stats)

    def mark_failed(self, error: str, failed_node_id: str | None = None) -> None:
        with request_scoped_session(self._session_factory) as session:
            pipelines_repo.mark_failed(
                session, run_id=self._run_id, error=error, failed_node_id=failed_node_id
            )

    def mark_cancelled(self) -> None:
        with request_scoped_session(self._session_factory) as session:
            pipelines_repo.mark_cancelled(session, run_id=self._run_id)

    def is_cancel_requested(self) -> bool:
        with request_scoped_session(self._session_factory) as session:
            return pipelines_repo.is_cancel_requested(session, run_id=self._run_id)


def _run_pipeline_body(run_id: str, tenant_id: str) -> None:
    factory = _session_factory()
    tracker: RunTracker = PostgresRunTracker(factory, run_id=run_id, tenant_id=tenant_id)
    # Toujours lié avant le premier bloc protégé : si get_run/mark_running
    # lève avant l'affectation réelle (ci-dessous), les handlers `except`
    # doivent pouvoir le lire sans UnboundLocalError (même piège que
    # app.ingestion.tasks._notify, trouvé en revue de la Tâche 4, SP-39) —
    # None encode "item inconnu", donc pas de notification best-effort
    # possible dans ce cas (le statut du run est déjà marqué "failed" par
    # ailleurs, la garantie best-effort porte sur la notification, pas sur
    # le statut du run).
    item_id: str | None = None
    retry_policy: PipelineRetryPolicy | None = None
    attempt = 1
    root_id: str | None = None

    try:
        with request_scoped_session(factory) as session:
            run = pipelines_repo.get_run(session, tenant_id=tenant_id, run_id=run_id)
            if run is None:
                logger.error("pipeline run %s introuvable (tenant %s)", run_id, tenant_id)
                return
            if run.status == "cancelled":  # annulé avant sa prise en charge (t03b-009)
                return
            pipeline_item_id = run.pipeline_item_id
            run_params = dict(run.params or {})
            attempt = run.attempt
            # Racine des points de reprise : le run lui-même (reprise auto) ou le
            # run dont celui-ci reprend le travail (reprise manuelle).
            root_id = run.resume_of or run.id
        # `item_id` n'est affecté qu'APRÈS tracker.mark_running(), pas avant —
        # comme dans le code original où pipelines_repo.mark_running(...)
        # précédait `item_id = run.pipeline_item_id` dans le même bloc `with`.
        # Affecter `item_id` avant l'appel changerait un comportement
        # observable : si mark_running() lève, `item_id` resterait lié et les
        # handlers `except` écriraient une notification que le code original
        # n'écrivait jamais dans ce cas — régression couverte par
        # test_early_failure_before_item_id_bound_does_not_crash
        # (tests/test_pipeline_jobs.py), qui vérifie précisément l'absence de
        # cette notification.
        if not tracker.mark_running():  # annulé entre get_run et ici (REV-275 c) : rien à exécuter
            logger.info("pipeline run %s non démarré : plus en file (annulé entre-temps)", run_id)
            return
        item_id = pipeline_item_id

        with request_scoped_session(factory) as session:
            payload = _get_pipeline_payload(session, item_id=item_id)
            # Re-résolution idempotente : couvre les runs planifiés (cron, sans
            # params) qui retombent sur les défauts ; un paramètre requis sans
            # valeur échoue ici avec un message clair.
            payload = apply_params(payload, resolve_params(payload.parameters, run_params))
            user = _acting_user(session, tenant_id=tenant_id, item_id=item_id)
            # DATA-20 : avant l'empreinte de reprise — elle couvre ainsi les nœuds enfants, et
            # la lecture du pipeline enfant est revérifiée sous l'identité du propriétaire.
            payload = expand_subpipelines(session, payload, tenant_id=tenant_id, user=user)
            # Garde d'exécution (revue finale FME, I1) : une config stockée avant la garde de
            # validation peut combiner retry.max > 0 et un writer non rejouable — jamais de
            # retry automatique dans ce cas (la reprise manuelle est refusée par le service).
            retry_policy = None if payload.append_writers() else payload.retry
            checkpoint = (
                checkpoints.Checkpoint(
                    tenant_id,
                    root_id,
                    checkpoints.config_fingerprint(
                        payload,
                        access_facts(session, payload, tenant_id=tenant_id, user=user),
                    ),
                )
                if payload.retry is not None
                else None
            )
            reader_state = ReaderState(
                pipelines_repo.get_reader_states(
                    session, tenant_id=tenant_id, pipeline_item_id=item_id
                )
            )
            with _heartbeat(factory, run_id):
                stats = run_pipeline(
                    session,
                    payload=payload,
                    tenant_id=tenant_id,
                    user=user,
                    endpoint_url=get_settings().required("s3_endpoint_url"),
                    access_key=get_settings().required("s3_access_key"),
                    secret_key=get_settings().required("s3_secret_key"),
                    base_uri=_analytics_base_uri(),
                    s3_client=_s3_client_from_env(),
                    exports_bucket=get_settings().s3_exports_bucket,
                    on_node_complete=_make_progress_callback(
                        factory, run_id=run_id, tenant_id=tenant_id
                    ),
                    on_progress=_make_progress_callback(
                        factory, run_id=run_id, tenant_id=tenant_id
                    ),
                    should_cancel=tracker.is_cancel_requested,
                    run_id=run_id,
                    reader_state=reader_state,
                    checkpoint=checkpoint,
                )
            # F4 : le curseur n'avance qu'ici, run réussi (jamais sur échec).
            if reader_state.pending:
                pipelines_repo.upsert_reader_states(
                    session,
                    tenant_id=tenant_id,
                    pipeline_item_id=item_id,
                    cursors=reader_state.pending,
                )
            # Revue finale L1b (I1) : statut `succeeded` dans la transaction des données —
            # sinon un échec entre les deux commits rejouait (retry ou reprise) un `append`
            # déjà écrit. Après ce commit, plus rien ne doit faire échouer le run.
            pipelines_repo.mark_succeeded(
                session, run_id=run_id, node_stats={s.nodeId: s.to_dict() for s in stats}
            )
        try:
            checkpoints.discard(tenant_id, root_id)  # run réussi : plus rien à reprendre
            if checkpoint is not None:
                _clear_resumable(factory, [root_id])
        except Exception:  # noqa: BLE001 — nettoyage best-effort (purge par rétention)
            logger.warning("pipeline run %s : nettoyage des reprises impossible", run_id)
        assert item_id is not None  # affecté ci-dessus, jamais atteint sinon (cf. return/raise)
        # AUD-084 : un pipeline planifié toutes les 5 min ne notifie plus chaque succès —
        # seulement le rétablissement après un échec (les échecs restent tous notifiés).
        if _should_notify_success(factory, tenant_id=tenant_id, item_id=item_id, run_id=run_id):
            _notify(factory, tenant_id=tenant_id, item_id=item_id, status="success")
    except PipelineCancelledError:
        tracker.mark_cancelled()
    # REV-288a : un quota atteint est un refus métier (message destiné à
    # l'utilisateur), même traitement que l'ingestion (ingestion/tasks.py).
    except (PipelineRuntimeError, ValueError, QuotaExceededError) as exc:
        if (
            isinstance(exc, PipelineRuntimeError)
            and not isinstance(exc, PipelineTerminatedError)
            and _schedule_retry(
                factory,
                run_id=run_id,
                tenant_id=tenant_id,
                policy=retry_policy,
                attempt=attempt,
                error=str(exc),
            )
        ):
            return
        tracker.mark_failed(str(exc), getattr(exc, "node_id", None))
        _flag_resumable(factory, run_id, root_id, tenant_id)
        if item_id is not None:
            _notify(
                factory,
                tenant_id=tenant_id,
                item_id=item_id,
                status="failure",
                error=str(exc),
            )
        else:
            logger.info("pipeline run %s : notification ignorée (item inconnu)", run_id)
    except (MemoryError, duckdb.OutOfMemoryException) as exc:
        # AUD-029 : plafond CORE_ETL_RUN_MEMORY_MB atteint hors DuckDB (pandas, Shapely).
        # La trace garde les frames (donc les gros objets) vivantes : on la lâche pour que
        # l'écriture du statut, qui alloue, passe sous le plafond.
        exc.__traceback__ = None
        limit = isolation.run_memory_mb()
        bound = f"limite {limit} Mo" if limit else "limite DuckDB ou du conteneur atteinte"
        msg = f"mémoire du run épuisée ({bound})"
        tracker.mark_failed(msg)
        _flag_resumable(factory, run_id, root_id, tenant_id)
        if item_id is not None:
            _notify(factory, tenant_id=tenant_id, item_id=item_id, status="failure", error=msg)
    except Exception as exc:  # toute erreur inattendue finit "failed", jamais zombie
        logger.exception("pipeline run %s : erreur inattendue", run_id)
        # refus de privilège (HTTPException, detail rédigé par le cœur) : lisible
        msg = public_error(exc, user_errors=(HTTPException,))  # AUD-100
        if _schedule_retry(
            factory,
            run_id=run_id,
            tenant_id=tenant_id,
            policy=retry_policy,
            attempt=attempt,
            error=msg,
        ):
            return
        tracker.mark_failed(msg)
        _flag_resumable(factory, run_id, root_id, tenant_id)
        if item_id is not None:
            _notify(
                factory,
                tenant_id=tenant_id,
                item_id=item_id,
                status="failure",
                error=msg,
            )
        else:
            logger.info("pipeline run %s : notification ignorée (item inconnu)", run_id)


@app.task(queue="etl")
def run_pipeline_task(run_id: str, tenant_id: str) -> None:
    """AUD-029 : superviseur. Le run s'exécute dans un sous-processus jetable
    (app.pipelines.isolation) : échéance dure (CORE_PIPELINES_RUN_TIMEOUT_S +
    CORE_ETL_KILL_GRACE_S), plafond mémoire (CORE_ETL_RUN_MEMORY_MB), annulation
    forcée si l'enfant ne s'arrête pas dans le délai de grâce. Un enfant tué ou mort
    sans statut final est clos ici — jamais de run zombie."""
    if isolation.isolation_mode() == "inline":
        _run_pipeline_body(run_id, tenant_id)
        return
    factory = _session_factory()
    tracker = PostgresRunTracker(factory, run_id=run_id, tenant_id=tenant_id)
    outcome = isolation.run_in_subprocess(
        _run_pipeline_child,
        (run_id, tenant_id),
        timeout_s=_run_timeout_s() + isolation.kill_grace_s(),
        memory_mb=isolation.run_memory_mb(),
        should_abort=tracker.is_cancel_requested,
        abort_grace_s=isolation.kill_grace_s(),
    )
    if outcome.reason != "ok":
        logger.warning(
            "pipeline run %s : sous-processus %s (code %s)",
            run_id,
            outcome.reason,
            outcome.exitcode,
        )
        _close_unfinished_run(factory, tracker, run_id=run_id, tenant_id=tenant_id, outcome=outcome)


def _run_pipeline_child(run_id: str, tenant_id: str) -> None:
    """Point d'entrée de l'enfant `spawn` : ouvre le connecteur procrastinate (les
    reprises `_schedule_retry` y défèrent) puis exécute le corps du run."""
    from app.jobs import open_sync_defer

    with open_sync_defer():
        _run_pipeline_body(run_id, tenant_id)


_STILL_ACTIVE = ("pending", "queued", "running", "cancel_requested")


def _kill_message(outcome: isolation.Outcome) -> str:
    if outcome.reason == "timeout":
        return (
            f"durée maximale du run dépassée ({_run_timeout_s():.0f} s) : processus du run arrêté"
        )
    if outcome.reason == "memory":
        limit = isolation.run_memory_mb()
        bound = f"limite {limit} Mo" if limit else "processus tué par le système"
        return f"mémoire du run épuisée ({bound}) : processus du run arrêté"
    return f"processus du run terminé anormalement (code {outcome.exitcode})"


def _close_unfinished_run(
    factory: sessionmaker[Session],
    tracker: RunTracker,
    *,
    run_id: str,
    tenant_id: str,
    outcome: isolation.Outcome,
) -> None:
    """Clôt un run que l'enfant n'a pas pu clore.

    - timeout : échec définitif, sans retry automatique (sémantique de
      `PipelineTerminatedError`).
    - memory/error : échec sans retry automatique, un OOM rejoué sur la même entrée se
      reproduit ; `resumable` est posé si des points de reprise existent, « Reprendre »
      repart des nœuds déjà terminés.
    - aborted (annulation demandée, enfant bloqué) : `cancelled`.
    """
    with request_scoped_session(factory) as session:
        run = pipelines_repo.get_run(session, tenant_id=tenant_id, run_id=run_id)
        if run is None or run.status not in _STILL_ACTIVE:
            return  # l'enfant a écrit un statut final (ou planifié une reprise) avant de mourir
        item_id = run.pipeline_item_id
        root_id = run.resume_of or run.id
    if outcome.reason == "aborted":
        tracker.mark_cancelled()
        return
    error = _kill_message(outcome)
    tracker.mark_failed(error)
    _flag_resumable(factory, run_id, root_id, tenant_id)
    _notify(factory, tenant_id=tenant_id, item_id=item_id, status="failure", error=error)


@app.periodic(cron="*/5 * * * *")
@app.task(queue="etl", queueing_lock="run_pipeline_sweep_task")
def run_pipeline_sweep_task(timestamp: int) -> None:
    if is_read_only_mode():
        logger.info("mode lecture seule : balayage de planification de pipelines ignoré")
        return
    if not is_etl_enabled():
        return
    factory = _session_factory()
    with request_scoped_session(factory) as session:
        # F5 : reprises dont le defer a été perdu (piège n°14), puis purge des
        # points de reprise expirés (best-effort, disque local du worker).
        overdue = pipelines_repo.requeue_overdue_retries(session)
        session.commit()
        for overdue_run_id, overdue_tenant_id in overdue:
            # Échec : la file est indisponible pour toutes les lignes ; les restantes
            # reviennent après `grace_seconds` (piège n°14).
            if not enqueue(
                run_pipeline_task,
                best_effort=True,
                attempts=1,
                run_id=overdue_run_id,
                tenant_id=overdue_tenant_id,
            ):
                break
        try:
            expired = checkpoints.purge_expired()
            if expired:  # plus de points de reprise : ne plus proposer « Reprendre »
                pipelines_repo.clear_resumable_for_roots(session, [r for _, r in expired])
                session.commit()
        except Exception:
            logger.exception("purge des points de reprise échouée")
        pipelines_repo.reclaim_stuck_runs(session)
        session.commit()  # sinon le rollback d'un PipelineRunActive annule la reprise
        due = pipelines_repo.list_due_pipelines(session)
        for item_id, tenant_id in due:
            try:
                run = pipelines_repo.create_run_unless_active(
                    session, tenant_id=tenant_id, pipeline_item_id=item_id
                )
            except pipelines_repo.PipelineRunActive:
                # REV-310 : un run (ex. déclenchement manuel) est apparu depuis le
                # calcul « dû » ; le prochain balayage re-décidera.
                session.rollback()
                continue
            # c03-003 : même trace que run_pipeline_service ; acteur = propriétaire
            # (identité sous laquelle le run s'exécutera), actor_kind="schedule".
            owner = session.get(Item, item_id)
            write_audit(
                session,
                tenant_id=tenant_id,
                actor_id=owner.owner_id if owner else None,
                actor_kind="schedule",
                action="pipeline.run",
                object_type="pipeline_run",
                object_id=run.id,
                payload={"pipelineItemId": item_id},
            )
            # Commit avant de déférer, même raison que routes.py/mcp/tools.py
            # (create_run puis defer) : un worker pourrait ramasser la tâche
            # avant que la ligne pipeline_runs ne soit visible autrement. À
            # l'intérieur de la boucle car chaque run doit être visible avant
            # SON propre defer, pas seulement le dernier de la file.
            session.commit()
            if not enqueue(run_pipeline_task, best_effort=True, run_id=run.id, tenant_id=tenant_id):
                # AUD-025 : run non orphelin (sinon `pending` + 409 jusqu'au balayage).
                logger.error("defer du run planifié %s échoué", run.id)
                pipelines_repo.mark_failed_if_queued(
                    session,
                    run_id=run.id,
                    error="mise en file impossible : file de jobs indisponible",
                )
                session.commit()
