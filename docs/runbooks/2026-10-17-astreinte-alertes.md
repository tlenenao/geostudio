# Runbook — astreinte : que faire quand une alerte sonne (AUD-039)

Chaque règle de `deploy/observability/grafana/provisioning/alerting/rules.yaml`
porte une annotation `runbook_url` qui pointe vers la section de même nom
ci-dessous (`core/tests/test_deployability.py` vérifie que les deux restent
alignés). Commandes écrites pour le compose ; en Helm, remplacer
`docker compose exec <service>` par `kubectl exec deploy/<release>-geostudio-<service>`.

## Recevoir les alertes

`scripts/install.sh` exige un webhook d'alerte (`INSTALL_ALERT_WEBHOOK_URL`) et l'écrit dans
`GRAFANA_ALERT_WEBHOOK_URL` **et** `BACKUP_ALERT_WEBHOOK_URL`. Sans lui (installation manuelle,
ou `INSTALL_NO_ALERT_WEBHOOK=1`), Grafana livre à `http://127.0.0.1:1/...` : **personne n'est prévenu**.
Régler
une URL de webhook (Slack, Mattermost, Teams, ntfy, un relais e-mail…) puis
`docker compose --profile observability up -d otel-lgtm`. Vérifier la chaîne de bout en bout
(règle → politique → contact point → canal) avec `scripts/replay/alert-drill.sh` :

- sans argument : Grafana jetable (image et provisioning d'alerte du compose) et puits webhook
  local ; une règle sonde toujours en alerte (label `slo`) doit atteindre le webhook en moins de
  180 s, délai écrit dans `.replay-results/alert-drill/result.json` ; `ALERT_DRILL_FALSIFY=1`
  (webhook injoignable) doit échouer ;
- `ALERT_DRILL_STACK=1` depuis le dossier de la stack : la même sonde est injectée dans
  `otel-lgtm` vers le **vrai** canal, puis retirée après 120 s (`ALERT_DRILL_HOLD_S`). Constater
  la réception de `alert-drill-probe` dans le canal.

Grafana 13 refuse tout POST d'alerte sur son Alertmanager interne (400, R07) : seule une règle
sonde prouve la chaîne. `scripts/ci/cold-install.sh` fait la même chose sur une installation à
froid.

**Délai mesuré** (O10, 2026-12-23, `grafana/otel-lgtm:0.42.0`, Grafana 13.3.2, Docker Desktop) :
61 s, 59 s, 59 s entre la création de la règle et la réception par le webhook. Il comprend
l'évaluation de la règle (toutes les 10 s) et le `group_wait` de 30 s de la politique par défaut ;
pour une règle réelle, ajouter son `for` (fenêtre de 2 à 10 min selon la règle).

Les règles sont en `noDataState: Alerting` (une métrique qui disparaît — service arrêté,
export OTLP coupé — sonne comme une panne, ce qu'elle est), sauf les deux latences
(`slo-api-features-latency-p95`, `slo-core-tiles-latency-p95`), en `KeepLast` : la série d'une
route naît à son premier appel, donc après **chaque redémarrage de `core`** (montée de version,
redéploiement, OOM) comme sur une instance neuve, elle est absente tant que personne n'a appelé
`/items` ou affiché une carte en tuiles. En `Alerting`, les deux sonneraient 5 min après chaque
redémarrage, la nuit comprise. `KeepLast` garde l'état d'avant (Normal après un redémarrage ou
sur une instance neuve) ; la panne réelle de `core` est couverte par `ops-service-up` (sonde
`/health`) et `slo-api-5xx-rate`. Sans trafic, `histogram_quantile(…) > bool <seuil>` vaut 0
(NaN comparé = faux) : jamais d'alerte.

**Attendu en développement** : sans `OTEL_EXPORTER_OTLP_ENDPOINT` dans `.env`
(le défaut du compose de base), `core` et les workers n'exportent aucune
métrique. Les quatre règles nourries par eux (`slo-jobs-backlog`,
`slo-api-5xx-rate`, `ops-jobs-failed` et `ops-jobs-oldest-age`) passent alors
en NoData, donc en alerte, dès que le profil `observability` tourne. Régler
`OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-lgtm:4318` puis
`docker compose up -d core worker etl-worker cdc-worker` pour les faire taire.

## slo-api-features-latency-p95

**Sens** : P95 des routes `/v1/collections/{cid}/items*` > 200 ms sur 5 min.

1. Tableau de bord « GeoStudio — Cœur » : la latence monte-t-elle sur une
   seule collection (requête lourde, bbox géante) ou partout ?
2. Partout : `docker compose exec postgis psql -U gis -c "SELECT pid, now()-query_start AS d, state, left(query,120) FROM pg_stat_activity WHERE state <> 'idle' ORDER BY d DESC LIMIT 10"`
   — une requête longue ou un verrou ? `pg_cancel_backend(pid)` si besoin.
3. Vérifier la saturation de pgbouncer (`docker compose logs --tail 100 pgbouncer`)
   et le CPU de `core` (`docker stats`).

## slo-core-tiles-latency-p95

**Sens** : P95 des tuiles `/v1/collections/{cid}/tiles/{z}/{x}/{y}.mvt` > 250 ms sur 5 min.

1. Tuiles servies par `GET /v1/collections/{id}/tiles/{z}/{x}/{y}.mvt` (ST_AsMVT sous
   RLS) : vérifier `CORE_DB_STATEMENT_TIMEOUT_MS`, le plafond de 5000 lignes et les index
   spatiaux ; `docker compose logs --tail 200 core` pour repérer la collection lente.
2. Index spatial manquant sur la table d'une collection importée :
   `\d+ <table>` dans psql, `CREATE INDEX ... USING gist (geom)` si absent.
3. Postgres saturé : mêmes vérifications que la section précédente.

## slo-jobs-backlog

**Sens** : plus de jobs `todo`+`doing` que le seuil, depuis 5 min. Aucune
donnée = alerte (cœur arrêté ou export OTLP coupé).

1. `docker compose ps worker export-worker` : workers vivants et `healthy` ?
2. `docker compose logs --tail 200 worker` : erreurs de connexion, OOM
   (`docker inspect $(docker compose ps -q worker) --format '{{.State.OOMKilled}}'`) ?
3. Vue d'état d'instance (Administration → Infrastructure) : quelle file
   grossit ? Une file `export` qui grossit avec le profil `export` éteint
   est attendue : allumer le profil ou ne pas proposer l'export.
4. Charge légitime : `docker compose up -d --scale worker=2`.

## slo-api-5xx-rate

**Sens** : plus de 1 % de réponses 5xx sur 5 min. Aucune donnée = alerte.

1. `docker compose logs --since 10m core | grep '"level": "ERROR"'` — chaque
   500 porte un `request_id` (aussi renvoyé au client dans l'en-tête
   `X-Request-ID` et le corps `requestId`) : le rechercher dans Loki
   (`{service_name="geostudio-core"} |= "<id>"`) puis ouvrir la trace.
2. 503 `identity provider unreachable` en série : Keycloak est tombé
   (`docker compose ps keycloak`).
3. Erreurs base (`OperationalError`) : Postgres/pgbouncer, voir ci-dessus.

## ops-cdc-slot-inactive

**Sens** : aucun process ne tient le slot de réplication `geostudio_cdc_slot`
depuis 10 min. Le lac n'est plus alimenté et Postgres conserve tout le WAL
depuis la dernière confirmation.

1. `docker compose ps cdc-worker` puis `docker compose logs --tail 200 cdc-worker`.
2. Redémarrer : `docker compose up -d cdc-worker`. Le worker reprend au
   dernier LSN confirmé, sans perte.
3. En échec répété (message malformé, bucket S3 manquant), corriger la
   cause avant que `ops-cdc-slot-wal` ne sonne à son tour.

## ops-cdc-slot-wal

**Sens** : le slot retient plus de 3 Gio de WAL. À 4 Gio (`PG_MAX_SLOT_WAL_KEEP_SIZE`),
Postgres **invalide le slot** : le disque est protégé, mais les changements non consommés
manquent au lac (recharger les collections concernées après reprise du `cdc-worker`).

1. Traiter d'abord `ops-cdc-slot-inactive` si elle sonne aussi.
2. Slot actif mais en retard : le worker n'écrit pas assez vite (S3 lent ?
   `docker compose logs cdc-worker`).
3. **Dernier recours**, si le disque va saturer avant la reprise :
   `docker compose stop cdc-worker` puis
   `docker compose exec postgis psql -U gis -c "SELECT pg_drop_replication_slot('geostudio_cdc_slot')"`.
   Le WAL est libéré immédiatement. Le worker recrée le slot au démarrage,
   mais **les changements intervenus entre-temps manquent au lac** : le
   noter et prévoir de recharger les collections concernées.

## ops-jobs-failed

**Sens** : au moins un nouveau job a échoué dans la dernière heure
(variation sur 1 h de la jauge `geostudio_jobs_failed`, qui compte les
échecs des dernières 24 h par file).

1. Repérer les jobs : `docker compose exec postgis psql -U gis -c "SELECT j.id, j.queue_name, j.task_name, e.at FROM procrastinate_jobs j JOIN procrastinate_events e ON e.job_id = j.id AND e.type = 'failed' WHERE e.at > now() - interval '24 hours' ORDER BY e.at DESC LIMIT 20"`.
2. Logs du worker à l'heure de l'échec (`docker compose logs --since 24h worker`).
3. La plupart des échecs sont aussi visibles par l'utilisateur concerné
   (import, export, pipeline en « échec » dans l'interface) : relancer
   depuis l'interface une fois la cause corrigée. L'alerte se résout seule
   environ 1 h après le dernier échec.

## ops-jobs-oldest-age

**Sens** : un job exigible attend un worker depuis plus de 30 min.

1. La file concernée (label `queue`) a-t-elle un consommateur ? `worker`
   écoute toutes les files sauf `export`, réservée à `export-worker`
   (profil `export`).
2. Worker vivant mais bloqué sur un job long : la sonde
   `scripts.healthcheck_worker_stalled` le signale (`docker compose ps`
   → `unhealthy`) ; `docker compose restart worker`.

## ops-service-up

**Sens** : la cible du label `target` ne répond plus depuis 2 min (`up` d'une cible scrapée
à 0, ou sonde HTTP interne hors 2xx : `http://core:8200/health`, `http://shell:8300/`, MinIO).

Non sondés ici (pas de port HTTP) : `worker` est vu par `ops-jobs-oldest-age` et
`slo-jobs-backlog` (jobs qui attendent), `cdc-worker` par `ops-cdc-slot-inactive` (slot non
tenu) ; tous deux ont aussi un healthcheck Docker (`docker compose ps`). Une alerte résolue
redevient Normal moins d'une minute après le retour du service (`last_over_time[1m]`).

1. `docker compose ps` : le conteneur est-il `unhealthy`, en redémarrage, absent ?
2. `docker compose logs --tail 200 <service>` ; pour `core`, une migration en échec au
   démarrage ou une base injoignable (`/health` vérifie la base) ?
3. OOM : `docker inspect <conteneur> --format '{{.State.OOMKilled}}'` → relever le
   `*_MEM_LIMIT` concerné (guide de déploiement, « Dimensionnement »).

## ops-pitr-archive

**Sens** (option PITR seulement, `deploy/pitr/`) : vu depuis Postgres, donc même quand
`pg-wal-ship` est mort, au moins un des trois depuis 5 min :
- aucun passage complet de `pg-wal-ship` (chiffrement + copie hors site) depuis 15 min
  (`pg_pitr_ship_age`) ;
- aucune sauvegarde de base depuis 26 h (`pg_pitr_base_age` ; sans base, compté depuis la mise
  en service de `pg-wal-ship`) ;
- `archive_command` en échec (`pg_stat_archiver_failed_count`, volume plein le plus souvent).

1. `docker compose ps pg-wal-ship postgis` puis `docker compose logs --tail 100 pg-wal-ship` :
   arrêté, en boucle (`BACKUP_AGE_RECIPIENT` absent ou révoqué), OOM, hors site en échec ?
2. Base manquée : `tail /var/log/geostudio-pitr.log` (cron de l'hôte) ; relancer
   `deploy/pitr/base-backup.sh`.
3. Archivage en échec : `docker compose exec postgis df -h /wal-archive` et
   `SELECT * FROM pg_stat_archiver` ; procédure complète :
   `docs/runbooks/2026-12-06-pitr-archivage-wal.md`.
