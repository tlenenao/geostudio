# Runbook — restauration à un instant donné (PITR, option)

Par défaut (D9) GeoStudio fait un `pg_dump` chiffré par jour : **RPO 24 h**. Pour descendre à
quelques minutes, activer l'archivage continu du WAL. Option assumée comme telle : non activée
par l'installeur. Son drill (O04) tourne chaque semaine à côté de celui de la sauvegarde
quotidienne (`restore-drill.yml`, job `pitr`) : `scripts/replay/pitr-drill.sh` rejoue la §2
ci-dessous sur un projet compose jetable (images `edge`, clé age jetable) et échoue si une rangée
écrite après T survit ou si une rangée antérieure manque (`PITR_DRILL_FALSIFY=1` : cible après
la dernière rangée, le drill doit échouer).

Ce que fait la surcouche `deploy/pitr/docker-compose.pitr.yml` :

- `postgis` archive chaque segment WAL **en clair** dans le volume `pg-wal-archive`, de façon
  atomique (copie `.tmp`, fsync, renommage) ;
- `pg-wal-ship` (image de sauvegarde : l'image postgis n'embarque pas `age`) le compresse et le
  **chiffre avec `BACKUP_AGE_RECIPIENT`** — la clé de la sauvegarde quotidienne — dans
  `pg-wal-archive/enc/`, supprime le clair (il vit moins d'une minute, sur le même disque que
  `pg-data`, lui-même en clair), puis copie `enc/` vers `BACKUP_S3_BUCKET/pitr/` si `BACKUP_S3_*`
  est configuré (`mc mirror` **sans** `--remove` : une archive locale vidée ou recréée n'efface
  jamais le bucket) ;
- `deploy/pitr/base-backup.sh` (cron de l'hôte) prend une sauvegarde de base chiffrée et applique
  la rétention.

### Surveillance : ce qui alerte réellement

| Panne | Sans profil `observability` | Avec |
|---|---|---|
| Volume au-delà de `PG_WAL_ARCHIVE_MAX_USE_PERCENT` (80 %) | `pg-wal-ship` unhealthy + webhook | + `ops-pitr-archive` (échec d'`archive_command` une fois plein) |
| Hors site en échec | `pg-wal-ship` unhealthy après 10 min + webhook | + `ops-pitr-archive` après 15 min |
| Base quotidienne manquée (cron en échec ou absent) | `pg-wal-ship` unhealthy après 26 h + webhook | + `ops-pitr-archive` |
| **`pg-wal-ship` lui-même** arrêté, en boucle (destinataire absent ou révoqué), OOM | `postgis` **unhealthy** dès qu'un segment en clair a plus de 10 min ; **aucune notification** | `ops-pitr-archive` après 15 min |

Le webhook est `BACKUP_ALERT_WEBHOOK_URL`, une fois par cause (une nouvelle cause réalerte).
Sans base, une grâce de 26 h court depuis la mise en service de `pg-wal-ship` : pas d'alerte à
l'installation. Un `postgis` unhealthy n'envoie rien tout seul, mais `docker compose up` refuse
alors de démarrer les services qui l'attendent healthy (montée de version, redéploiement) :
réparer `pg-wal-ship` d'abord. **Sans le profil `observability`, un `pg-wal-ship` mort n'est
notifié par personne** : activer le profil, ou surveiller `docker compose ps --filter
health=unhealthy` depuis l'outil de supervision de l'hôte.

## 1. Activer

1. Ajouter la surcouche à `COMPOSE_FILE` dans `.env` (en fin de valeur, séparateur `:`) :
   `COMPOSE_FILE=<valeur actuelle>:deploy/pitr/docker-compose.pitr.yml`.
   `scripts/install.sh` conserve cette entrée lorsqu'on le relance (réparation, changement
   d'entrée réseau) : seules la base, `docker-compose.prod.yml` et `deploy/ingress/*` sont gérées
   par lui ; une entrée dont le fichier n'existe plus est retirée avec un avertissement.
2. `BACKUP_AGE_RECIPIENT` doit être défini (l'installeur le génère) : sans lui, `pg-wal-ship`
   refuse de démarrer, le clair s'accumule et `postgis` passe unhealthy (voir le tableau).
3. `docker compose up -d postgis pg-wal-ship` (redémarrage de Postgres, quelques secondes). Avec
   le profil `observability`, `postgres-exporter` porte déjà la requête de fraîcheur de la règle
   `ops-pitr-archive` (montée par la base : elle rend 0 tant que l'archive n'existe pas).
4. Vérifier : `docker compose exec postgis psql -U gis -c "SELECT archived_count, failed_count, last_archived_wal FROM pg_stat_archiver"` — `archived_count` croît, `failed_count` reste à 0 ;
   `docker compose exec pg-wal-ship ls /wal-archive/enc` montre des `*.gz.age`.
5. Première sauvegarde de base, puis cron quotidien de l'hôte :
   ```bash
   deploy/pitr/base-backup.sh
   # crontab -e :
   0 2 * * * cd /chemin/du/depot && deploy/pitr/base-backup.sh >>/var/log/geostudio-pitr.log 2>&1
   ```

### Rétention et volume attendu

Après chaque sauvegarde de base, `wal-ship.sh commit-base` garde la dernière base antérieure à
*maintenant − `PG_WAL_ARCHIVE_RETENTION_DAYS`* (défaut 7) et toutes les suivantes, supprime les
plus anciennes et les segments antérieurs au segment de départ de la plus ancienne gardée (nom de
la base : `base-<horodatage>-<segment WAL>.tar.gz.age` ; même règle que `pg_archivecleanup`, sans
la timeline). La copie hors site suit, nommément (`mc rm` des seuls fichiers purgés en local ;
un `mc rm` en échec laisse le fichier hors site, à purger à la main ou par une règle de cycle
de vie du bucket plus longue que la rétention). Fenêtre de restauration garantie :
les `PG_WAL_ARCHIVE_RETENTION_DAYS` derniers jours.

Débit : `archive_timeout=900` force jusqu'à 96 segments de 16 Mo par jour dès qu'il y a la moindre
écriture (≈ 1,5 Go/j avant compression) ; au repos, un segment basculé se compresse à quelques
dizaines de Ko (mesuré : 17–93 Ko), un segment plein d'écritures réelles beaucoup moins bien.
Prévoir `(WAL compressé par jour + taille de la base / jour de rétention) × (rétention + 1 j)` ;
sur une instance `mini` peu écrite, quelques centaines de Mo à quelques Go pour 7 jours, plus une
sauvegarde de base (≈ taille de `pg-data` compressée) par jour gardé. Le volume vit sur le même
disque que `pg-data` (40 Go en `mini`) : un disque plein arrête l'archivage puis Postgres — d'où
l'alerte à 80 %.

### Données personnelles (RGPD)

Les WAL contiennent toutes les écritures, y compris les colonnes masquées (GAP-22) et les données
ensuite effacées. Un effacement (anonymisation, `purge_tenant`) n'est effectif dans l'archive PITR,
locale et hors site, qu'**après la rétention** (`PG_WAL_ARCHIVE_RETENTION_DAYS` + le délai jusqu'à
la base suivante) — même garantie que l'archive quotidienne, plus courte si la rétention l'est. Le
chiffrement age protège l'archive au repos et hors site ; la clé privée ne doit pas vivre sur
l'hôte.

## 2. Restaurer à l'instant T

Exercé de bout en bout chaque semaine par `scripts/replay/pitr-drill.sh` (base, écritures,
restauration à T depuis l'archive chiffrée seule, rangées après T absentes ; ≈ 10 s de
restauration sur une base vide) ; le chemin de la clé privée est celui de votre coffre.

1. `docker compose stop core worker cdc-worker pg-wal-ship postgis`.
2. Déchiffrer les WAL et la base la plus récente antérieure à T (`ls` de `enc/`) dans
   `pg-wal-archive/restore/` (place requise : la taille décompressée) :
   ```bash
   docker compose run --rm --no-deps --user 0 -v /chemin/cle-age.txt:/key:ro --entrypoint bash pg-wal-ship -c '
     set -euo pipefail; mkdir -p /wal-archive/restore
     for f in /wal-archive/enc/*.gz.age; do n=${f##*/}; case $n in base-*) continue;; esac
       age -d -i /key "$f" | gunzip > /wal-archive/restore/${n%.gz.age}; done
     age -d -i /key /wal-archive/enc/base-AAAAMMJJTHHMMSSZ-<segment>.tar.gz.age | gunzip > /wal-archive/restore/base.tar'
   ```
3. Repartir d'un répertoire de données vide restauré depuis cette base (les segments encore en
   clair à la racine du volume, pas encore expédiés au moment de l'incident, servent en second) :
   ```bash
   docker compose run --rm --no-deps --entrypoint bash postgis -c '
     set -e; D=/var/lib/postgresql/data
     rm -rf $D/* && tar -xf /wal-archive/restore/base.tar -C $D &&
     chown -R postgres:postgres $D && chmod 700 $D && touch $D/recovery.signal &&
     printf "%s\n" "restore_command = '\''cp /wal-archive/restore/%f %p 2>/dev/null || cp /wal-archive/%f %p'\''" \
       "recovery_target_time = '\''AAAA-MM-JJ HH:MM:SS+00'\''" \
       "recovery_target_action = '\''promote'\''" >> $D/postgresql.auto.conf'
   ```
4. `docker compose up -d postgis` puis suivre `docker compose logs -f postgis` jusqu'à
   « recovery stopping before … » puis « database system is ready to accept connections »
   (les `cp: cannot stat` du `restore_command` sont attendus : fin du WAL disponible).
5. Retirer le clair et les réglages de restauration :
   `docker compose run --rm --no-deps --user 0 --entrypoint rm pg-wal-ship -rf /wal-archive/restore`,
   puis supprimer les trois lignes ajoutées à `postgresql.auto.conf` (inertes hors restauration).
6. **Slot CDC** : `pg_basebackup` n'emporte pas `pg_replslot` ; le slot `geostudio_cdc_slot`
   n'existe plus. Au démarrage, `cdc-worker` le recrée et reconstruit le lac (AUD-012,
   `app.cdc.main._rebuild_lake_if_slot_unusable`) : vérifier `docker compose logs cdc-worker`.
7. `docker compose up -d`, vérifier comme après une montée de version (`alembic current`), puis
   prendre **tout de suite** une sauvegarde de base (`deploy/pitr/base-backup.sh`) : la promotion
   ouvre une nouvelle timeline.

MinIO et Keycloak ne sont pas concernés : ils restent au dernier état (fichiers déposés après T
présents mais non référencés). Pour un retour cohérent de tout, restaurer l'archive quotidienne
(`2026-07-24-restauration-sauvegardes.md`).
