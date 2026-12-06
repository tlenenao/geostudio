# Runbook — restauration à un instant donné (PITR, option)

Par défaut (D9) GeoStudio fait un `pg_dump` chiffré par jour : **RPO 24 h**. Pour descendre à
quelques minutes, activer l'archivage continu du WAL. Option assumée comme telle : non activée
par l'installeur, non couverte par le drill hebdomadaire.

## 1. Activer

1. Ajouter la surcouche à `COMPOSE_FILE` dans `.env` (en fin de valeur, séparateur `:`) :
   `COMPOSE_FILE=<valeur actuelle>:deploy/pitr/docker-compose.pitr.yml`
2. `docker compose up -d postgis` (redémarrage de Postgres, quelques secondes).
3. Vérifier : `docker compose exec postgis psql -U gis -c "SELECT archived_count, failed_count, last_archived_wal FROM pg_stat_archiver"` — `archived_count` croît, `failed_count` reste à 0.
4. Prendre la **sauvegarde de base** (à refaire chaque semaine, par cron de l'hôte) :
   `docker compose exec postgis pg_basebackup -U gis -D /wal-archive/base-$(date +%F) -Ft -z -X none`

Le volume `pg-wal-archive` vit sur le même disque que `pg-data` : le copier hors machine
(`docker run --rm -v <projet>_pg-wal-archive:/a:ro -v /mnt/offsite:/o busybox cp -a /a/. /o/`)
sinon le PITR ne protège pas d'une perte de disque. Purge des segments antérieurs à la plus
ancienne base conservée : `docker compose exec postgis pg_archivecleanup /wal-archive <premier segment de la base>`.

## 2. Restaurer à l'instant T

1. `docker compose stop core worker cdc-worker postgis`.
2. Repartir d'un répertoire de données vide restauré depuis la base la plus récente antérieure à T :
   ```bash
   docker compose run --rm --no-deps --entrypoint bash postgis -c '
     rm -rf /var/lib/postgresql/data/* &&
     tar -xzf /wal-archive/base-AAAA-MM-JJ/base.tar.gz -C /var/lib/postgresql/data &&
     touch /var/lib/postgresql/data/recovery.signal &&
     printf "%s\n" "restore_command = '\''cp /wal-archive/%f %p'\''" \
       "recovery_target_time = '\''AAAA-MM-JJ HH:MM:SS+00'\''" \
       "recovery_target_action = '\''promote'\''" >> /var/lib/postgresql/data/postgresql.auto.conf'
   ```
3. `docker compose up -d postgis` puis suivre `docker compose logs -f postgis` jusqu'à
   « database system is ready to accept connections ».
4. **Slot CDC** : il revient dans l'état de T ; redémarrer `cdc-worker`, puis recharger les
   collections modifiées après T si le lac doit refléter la base (comme après `ops-cdc-slot-wal`).
5. `docker compose up -d` et vérifier comme après une montée de version (`alembic current`).

MinIO et Keycloak ne sont pas concernés : ils restent au dernier état (fichiers déposés après T
présents mais non référencés). Pour un retour cohérent de tout, restaurer l'archive quotidienne
(`2026-07-24-restauration-sauvegardes.md`).
