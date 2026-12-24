# Rôles Postgres et base Keycloak dédiée (v0.4)

Constats SEC-02 et OPS-15. Code : `core/scripts/db_roles.py`, service `db-init`, `scripts/keycloak-move-db.sh`.

## Ce qui change en v0.4

Le superutilisateur `gis` (`POSTGRES_USER`) n'est plus utilisé que par `postgis`, `db-init`,
`keycloak-db-check` et `backup`. Les services applicatifs se connectent par des rôles à moindre privilège,
créés et resynchronisés à chaque démarrage par `db-init` (idempotent) :

| Rôle | Mot de passe | Droits |
|---|---|---|
| `geostudio_migrator` | `PG_MIGRATOR_PASSWORD` | propriétaire des tables de plateforme (Alembic, schéma procrastinate) ; membre de `geostudio_app`, administrateur de `gis_rls`/`gis_rls_masked` |
| `geostudio_app` | `PG_APP_PASSWORD` | runtime de `core`/`worker`/`export-worker` : NOSUPERUSER NOBYPASSRLS, DML seul sur les tables de plateforme, propriétaire des tables de collection qu'il crée et de la publication CDC |
| `geostudio_cdc` | `PG_CDC_PASSWORD` | réplication logique + lecture des seules tables de collection et du registre `collections`, BYPASSRLS (le lac matérialise tous les tenants) |
| `geostudio_monitor` | `PG_MONITOR_PASSWORD` | `pg_monitor` (postgres-exporter) |
| `keycloak` | `KC_DB_PASSWORD` | propriétaire de la base `keycloak`, aucun droit sur la base applicative |

Keycloak quitte la base `gis` pour la base `keycloak`. `scripts/install.sh` génère les cinq mots de passe.

## Matrice processus → rôle → base → privilèges (#274, revalidée le 2026-12-22)

Preuves : `core/tests/test_db_roles.py` et `core/tests/test_db_roles_runtime.py` (PostGIS réel,
installation neuve appliquée en rôle migrateur ; `test_privilege_matrix_negatives` pour les refus).

| Processus (compose) | Rôle | Base | Privilèges effectifs |
|---|---|---|---|
| `core`, `worker`, `etl-worker`, `export-worker` (runtime) | `geostudio_app` via pgbouncer | `gis` | NOSUPERUSER NOBYPASSRLS ; DML plateforme sauf `alembic_version`/`gs_procrastinate_migrations` (`SELECT` seul, REV-460) ; propriétaire des collections et de la publication ; membre `gis_rls`/`gis_rls_masked` ; `CREATE` sur `public` |
| `core` (`alembic upgrade`), `worker`/`etl-worker` (`ensure_procrastinate_schema`) avant `exec` | `geostudio_migrator`, direct | `gis` | NOSUPERUSER NOBYPASSRLS ; propriétaire des tables de plateforme ; `CORE_MIGRATION_DATABASE_URL` retirée (`env -u`) avant le processus long |
| `cdc-worker` | `geostudio_cdc`, direct | `gis` | REPLICATION BYPASSRLS ; `SELECT` sur les collections et `collections` seulement (aucune autre table de plateforme : `users`, `api_keys`, `connector_secrets`, `audit_log`… refusées, REV-461) ; ni écriture, ni DDL, ni `SET ROLE gis_rls` |
| `postgres-exporter` | `geostudio_monitor` | `postgres`, `gis` | `pg_monitor` + `geostudio_pitr_ages()` ; aucune lecture de table métier ou de plateforme |
| `keycloak` | `keycloak` | `keycloak` seule | propriétaire de sa base ; `CONNECT` refusé sur `gis` et `postgres` |
| `db-init`, `keycloak-db-check`, sauvegarde/restauration | `gis` (superutilisateur) | toutes | bootstrap, transfert de propriété, `pg_dump` des deux bases |

Bornes par rôle (`ALTER ROLE … SET`, REV-405, reposées à chaque `db-init`) : `geostudio_app`
`statement_timeout` 1 h et `idle_in_transaction_session_timeout` 15 min (le moteur de l'API les
resserre par transaction : 60 s / 5 min) ; `geostudio_migrator` et `geostudio_cdc` 15 min d'inactivité
en transaction, sans `statement_timeout` (migrations longues, walsender) ; `geostudio_monitor` 30 s / 1 min.

Le runtime ne peut pas : prendre le rôle migrateur ou CDC (`SET ROLE`), lire `pg_authid`, désactiver
la RLS ou la garde d'`audit_log`, `TRUNCATE`/`DROP` `audit_log`, créer un rôle, ouvrir la base Keycloak.

Dérogations assumées :

- **Superutilisateur** limité aux services one-shot et à la sauvegarde (`test_deployability`).
- **CDC en BYPASSRLS** : le lac matérialise tous les tenants ; lecture seule.
- **Collections hors `rls_scope`** : RLS FORCÉE depuis la migration 0330 (REV-455) ; le runtime
  propriétaire y est soumis, et les tables de plateforme portant `tenant_id` ont leur RLS. Hors
  scope, le prédicat retombe sur le tenant de l'instance `default` (ADR 0037) : le code système
  voit tout ce tenant, jamais un autre. Le migrateur (propriétaire des tables de plateforme, sans
  FORCE) garde la vue complète.
- **Garde d'`audit_log`** : le runtime peut lever `app.audit_maintenance` (rétention, purge de
  tenant, effacement RGPD s'exécutent dans son processus). La garde empêche la modification
  accidentelle ; l'altération est détectée par la chaîne de hachage, pas empêchée.
- **Fonctions SECURITY DEFINER** (`app_bump_tile_version`, `geostudio_pitr_ages`) : le runtime a
  `CREATE` sur `public`, toute fonction DEFINER doit donc figer `search_path = pg_catalog, pg_temp`
  et qualifier ses tables (migration 0311 ; avant elle, le runtime pouvait faire exécuter un
  opérateur à lui en migrateur — CVE-2018-1058). Garde : `test_definer_functions_never_resolve_names_in_a_writable_schema`.
  EXECUTE : `geostudio_pitr_ages` est retirée à PUBLIC et accordée au seul `geostudio_monitor`
  (`db_roles.py`) ; `app_bump_tile_version` (RETURNS trigger, non appelable directement) garde
  l'EXECUTE PUBLIC par défaut, exception assumée. Garde :
  `test_definer_functions_are_not_executable_by_public` (toute autre fonction DEFINER doit être
  retirée à PUBLIC).

## Montée de version depuis v0.2

1. Sauvegarde : `docker compose run --rm --no-deps --entrypoint /usr/local/bin/backup.sh backup`
   (`scripts/upgrade.sh` le fait déjà).
2. `scripts/install.sh` : génère les mots de passe manquants, lance `db-init`, détecte les données Keycloak
   restées dans `gis` (`keycloak-db-check`, sortie 3) et exécute `scripts/keycloak-move-db.sh --yes`
   avant le premier démarrage de Keycloak. Le script exporte le realm `geostudio` avec ses utilisateurs
   (`kc.sh export --users realm_file`), l'importe dans la base `keycloak` (`import --override false`),
   compare le nombre d'utilisateurs avant/après (échec sans rien supprimer si différent), puis supprime
   le volume d'export (il contient les condensats de mots de passe). Les identifiants d'utilisateur (`sub`
   OIDC) sont conservés : les comptes du cœur restent rattachés.
   Les comptes du realm `master` (console Keycloak) ne sont pas migrés : le compte `admin` est recréé
   avec `KC_PASSWORD`.
3. Vérifier une connexion réelle (shell, compte existant).
4. Facultatif : supprimer les tables Keycloak laissées dans `gis` (jamais grantées à un rôle applicatif) :
   `docker compose run --rm db-init python -m scripts.db_roles list-foreign --sql`, relire, puis exécuter
   les `DROP` en superutilisateur : `docker compose exec postgis psql -U gis -d gis`.

## Montée de version sans install.sh

À la main, avec les cinq mots de passe ajoutés au `.env` : `docker compose run --rm db-init`, puis
`docker compose run --rm keycloak-db-check` ; si le code de sortie est 3 : `scripts/keycloak-move-db.sh`
(demande confirmation ; `--yes` pour l'éviter) ; puis `docker compose up -d`.

## Helm et Postgres géré

Le chart suppose un Postgres externe et ne crée aucun rôle (pas de superutilisateur garanti chez un
fournisseur géré). Il attend, dans le Secret `secrets.existingSecret` :

- `DATABASE_URL` : `geostudio_app` (NOSUPERUSER NOBYPASSRLS, DML seul, membre de `gis_rls` et
  `gis_rls_masked`) ;
- `CORE_MIGRATION_DATABASE_URL` : `geostudio_migrator` (propriétaire des tables), lu par le Job de
  migrations et par le worker, dont `ensure_procrastinate_schema` crée le schéma procrastinate.
  **Obligatoire** dès que `DATABASE_URL` est `geostudio_app` : sans elle, le Job de migrations et le
  worker échouent (permission denied sur le DDL). Le pod `core` ne la reçoit pas (il ne migre pas) ;
- `CDC_DATABASE_URL` : `geostudio_cdc` (REPLICATION BYPASSRLS, lecture seule), connexion directe.

Le chart ne déploie ni `postgres-exporter` ni Keycloak : le rôle `geostudio_monitor` (fonction
`public.geostudio_pitr_ages()`) et le rôle/la base `keycloak` concernent l'exploitant. Avec un
superutilisateur disponible, créer les rôles une fois, avec l'image du cœur :

```bash
kubectl run db-roles --rm -it --restart=Never --image=ghcr.io/tlenenao/geostudio-core:<version> \
  --env=CORE_DB_SUPERUSER_URL=... --env=PG_APP_PASSWORD=... --env=PG_MIGRATOR_PASSWORD=... \
  --env=PG_CDC_PASSWORD=... --env=PG_MONITOR_PASSWORD=... --env=KC_DB_PASSWORD=... \
  -- python -m scripts.db_roles bootstrap
```

## Restauration

La sauvegarde contient `postgres.dump` (base `gis`) et `keycloak.dump` (base `keycloak`). Avant
`restore.sh`, la base `keycloak` et ses rôles doivent exister : `docker compose run --rm db-init`
(`restore.sh` refuse sinon). `keycloak.dump` est restauré sous le rôle `keycloak` (`--role=keycloak`).
Une archive v0.2 n'a pas `keycloak.dump` : ses données Keycloak sont dans `postgres.dump` ; lancer
`scripts/keycloak-move-db.sh` après la restauration. Les objets restaurés sans propriétaire
(`--no-owner`) reviennent au migrateur au prochain `docker compose up` (`db-init`).

## Enregistrer une table préexistante comme collection

Elle doit appartenir à `geostudio_app` : en superutilisateur,
`ALTER TABLE public.<t> OWNER TO geostudio_app;`.

## Retour arrière

Restaurer la sauvegarde faite avant la montée (étape 1) **avec le checkout de l'ancienne version**, puis
`scripts/upgrade.sh --abandon` (supprime la base `keycloak`), cf.
`docs/runbooks/2026-10-17-montee-de-version.md` § 4.

Le contrôle `keycloak-db-check` teste la ligne du realm `geostudio` (et ses utilisateurs), pas la table :
une base `keycloak` à moitié importée sort en 3 et `keycloak-move-db.sh` se rejoue sans risque.
