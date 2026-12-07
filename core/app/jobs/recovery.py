# SPDX-License-Identifier: Apache-2.0
"""AUD-028 : reprise des jobs procrastinate dont le worker est mort (OOM, SIGKILL,
nœud perdu). procrastinate 3.9 élague le worker sans battement au démarrage suivant
(worker_id -> NULL) mais ne termine jamais son job : il reste 'doing' et son `lock`
(cdc_compaction, run_snapshot_cycle…) bloque toute la file. Ici, le job est terminé en
'failed' (verrou libéré) ; les lignes métier sont reprises par les balayages de domaine
existants (runs, imports, exports…). Toutes les files sont couvertes (`etl` et `export`
comprises), même si la tâche elle-même tourne sur `maintenance`."""

import logging

from procrastinate.jobs import Status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.jobs import app
from app.settings import get_settings

logger = logging.getLogger(__name__)

# > stalled_worker_timeout de procrastinate (30 s) et < seuil de la sonde (300 s).
# ponytail: un worker dont la boucle d'événements est bloquée plus de 120 s (tâche async
# CPU) voit son job terminé alors qu'il tourne encore ; la sonde (300 s) le signale.
# Un job sans worker (worker_id NULL, élagué au démarrage d'un autre worker après 30 s
# sans battement) est repris sans délai : c'est le cas nominal du worker mort, mais
# aussi celui d'une boucle gelée plus de 30 s pendant ce démarrage (revue finale L1b,
# M1). Les tâches du dépôt sont synchrones (fil dédié) : le battement n'en dépend pas.
STALLED_HEARTBEAT_S = 120


async def recover_stalled_jobs(
    job_manager, *, seconds_since_heartbeat: float = STALLED_HEARTBEAT_S
) -> list[int]:
    recovered = []
    for job in await job_manager.get_stalled_jobs(seconds_since_heartbeat=seconds_since_heartbeat):
        try:
            await job_manager.finish_job_by_id_async(job.id, status=Status.FAILED, delete_job=False)
        except Exception:  # noqa: BLE001 — terminé entre-temps (plus 'doing') : rien à faire
            logger.warning("job %s : reprise impossible (déjà terminé ?)", job.id, exc_info=True)
            continue
        logger.warning(
            "job %s (%s, verrou %s) d'un worker sans battement terminé en échec",
            job.id,
            job.task_name,
            job.lock,
        )
        recovered.append(job.id)
    return recovered


@app.periodic(cron="* * * * *")
@app.task(queue="maintenance", queueing_lock="recover_stalled_jobs_task")
async def recover_stalled_jobs_task(timestamp: int) -> None:
    await recover_stalled_jobs(app.job_manager)


# CORE-01 : rétention de la file. Requête maison plutôt que builtin_tasks.remove_old_jobs
# (procrastinate 3.9) : la sienne n'a pas de LIMIT (3 M lignes en une transaction au premier
# passage). Les événements suivent en CASCADE ; procrastinate_periodic_defers.job_id passe à
# NULL par le trigger BEFORE DELETE de procrastinate (vérifié en 3.9.0, la FK ne bloque pas).
# Le dernier job de chaque file est gardé : les jauges OTel listent les files présentes
# dans la table (observability._JOBS_GAUGES_SQL).
_PURGE_FINISHED_JOBS_SQL = text(
    "DELETE FROM procrastinate_jobs WHERE id IN ("
    " SELECT j.id FROM procrastinate_jobs j"
    " WHERE j.status IN ('succeeded', 'failed', 'cancelled', 'aborted')"
    " AND NOT EXISTS (SELECT 1 FROM procrastinate_events e"
    "   WHERE e.job_id = j.id AND e.at >= now() - make_interval(days => :days))"
    " AND j.id NOT IN (SELECT DISTINCT ON (queue_name) id FROM procrastinate_jobs"
    "   ORDER BY queue_name, id DESC)"
    " ORDER BY j.id LIMIT :batch)"
)


def jobs_retention_days() -> int:
    """`CORE_JOBS_RETENTION_DAYS` (défaut 30) ; 0 désactive la purge."""
    return get_settings().core_jobs_retention_days


def purge_finished_jobs(
    session: Session, *, days: int, batch: int = 10_000, max_batches: int = 100
) -> int:
    """Supprime par lots committés les jobs terminés dont le dernier événement a plus de
    `days` jours. Renvoie le nombre de jobs supprimés.
    ponytail: 1 M lignes au plus par passe quotidienne ; un arriéré plus gros se résorbe
    en quelques jours (augmenter max_batches si besoin)."""
    if days <= 0:
        return 0
    total = 0
    for _ in range(max_batches):
        result = session.execute(_PURGE_FINISHED_JOBS_SQL, {"days": days, "batch": batch})
        deleted = result.rowcount  # type: ignore[attr-defined]
        session.commit()
        total += deleted
        if deleted < batch:
            break
    return total


@app.periodic(cron="7 4 * * *")
@app.task(queue="maintenance", queueing_lock="purge_finished_jobs_task")
def purge_finished_jobs_task(timestamp: int) -> None:
    from app.jobs.engine import session_factory

    with session_factory()() as session:
        purged = purge_finished_jobs(session, days=jobs_retention_days())
    if purged:
        logger.info("%d job(s) procrastinate terminé(s) purgé(s)", purged)
