# 06 — Déploiement, exploitation, observabilité, CI/CD, release

Analyste SRE/plateforme, 2026-12-06, branche `analyse-v1.0` (= v0.2.0 @ `5bb44ab8`). Commandes
légères seulement (lecture, grep, `gh run list`) : aucune stack levée, aucun build. `(nv)` = non vérifié.

## 1. État des lieux mesuré

| Mesure | Valeur | Preuve |
|---|---|---|
| Services compose de base | 18 déclarés : 13 par défaut (dont 2 init busybox), 5 derrière un profil (`appexport`, `export`, `routing`, `observability` ×2) | `docker-compose.yml` (parse YAML) |
| Overlay prod | +3 services (`docker-socket-proxy`, `tunnel` Tailscale, `backup`) → 16 conteneurs longue durée sans profil | `docker-compose.prod.yml:378,392,412` |
| Services construits depuis les sources dans le compose « essai » | 9 (postgis, **minio depuis Go**, titiler, core ×4, shell, appexport) | `docker-compose.yml` `build:` |
| Plafonds mémoire par défaut (services bornés, hors profils) | ≈ 10,5 Go (postgis 2g, worker 2g, cdc 2g, core 1,5g, keycloak 1,5g, titiler 1g, minio 0,5g) + 5 services non bornés ; VM Proxmox par défaut 8 Go / 40 Go | `docker-compose.yml:890` et suiv. ; `deploy/proxmox/terraform/variables.tf:61,67` |
| Variables `.env.example` | 123 variables, 671 lignes | `.env.example` |
| Workflows GitHub | 11 (1562 lignes) ; `ci.yml` = 14 jobs, timeouts posés partout | `.github/workflows/` |
| Durée CI (30 derniers runs `ci.yml`) | 17 à 32 min (médiane ≈ 21 min) ; 16/30 rouges (14 sur PR Dependabot, 2 sur `dev`) | `gh run list --workflow ci.yml` |
| Drill de restauration hebdo | **5 échecs planifiés consécutifs** (02/11 → 30/11), dernier vert = dispatch manuel du 30/10 | `gh run list --workflow restore-drill.yml` |
| Releases GitHub | **0** objet Release (`gh release list` vide) ; 5 tags `v0.2.0*` | `gh release list`, `git tag` |
| Filets statiques de déploiement | `test_deployability.py` 2944 lignes / 139 tests ; `test_helm_chart.py` 21 tests (skip si `helm` absent) ; `test_install_script.py` (faux `docker`) | `core/tests/` |
| Migrations Alembic | 91 révisions ; CI = `upgrade head` + `downgrade base` sur base vide + `test_migrations_populated.py` | `ci.yml:15-47` |
| Runbooks | 14 (restauration, montée de version, HA bornée/réelle, astreinte, rotation…) | `docs/runbooks/` |
| Alertes Grafana provisionnées | 8 règles + 1 règle TEST ; 3 en `noDataState: OK` | `deploy/observability/grafana/provisioning/alerting/rules.yaml:29,56,263` |

État des items connus (revérifiés dans le code) :

| Id | Énoncé d'origine | Toujours vrai ? |
|---|---|---|
| AUD-016 | Liveness worker Helm sur `get_stalled_jobs(3600)` | **Corrigé** (battement, 300 s) ; mais voir OPS-14 |
| AUD-017 | Regex SLO Features périmée depuis `/v1` | **Corrigé** (`http_target=~"/v1/collections/.*/items.*"`, `rules.yaml:17`) |
| AUD-018 | 5 alertes SLO en `noDataState: OK` | **Partiel** : 2 SLO restent en `OK` (`rules.yaml:29,56`) |
| AUD-031 | Dimensionnement incompatible avec la VM 8 Go | **Partiel** : plafonds réglables, mais somme par défaut > 8 Go |
| AUD-032 | Aucune HA ni PITR de la base | **Vrai** : sauvegarde = `pg_dump` quotidien (`deploy/backup/backup.sh:57`), standby uniquement en runbook |
| AUD-033 | Pas de mise à jour sans interruption | **Vrai** et assumé (`docs/runbooks/2026-10-17-montee-de-version.md:9-11`) |
| AUD-034 | Helm sans sauvegarde, chart non publié | **Vrai** : aucun `CronJob`, aucun `helm push` (`helm-chart.yml`, `release.yml`) |
| AUD-036/038/040 | Logs OTLP, persistance otel-lgtm, request-id/tenant | **Corrigés** (`core/app/observability.py:42-77,151`, volume `otel-lgtm-data`) |
| AUD-112 / REV-392 | Images tierces sans digest | **Vrai pour les images tierces du compose** (keycloak, traefik, pgbouncer, martin, tailscale, busybox, otel-lgtm…) ; bases des Dockerfile épinglées |
| AUD-113 / AUD-177 | Cosign jamais exécuté sur vraie release | **Exécuté** : `release.yml` vert le 2026-12-05 avec `check_published_images.py --verify-signatures` ; vérification côté installeur opt-in seulement |
| REV-164 | Reconnexion OIDC après restauration non prouvée | **Prouvée une fois** (dispatch 30/10), le drill planifié est rouge depuis |
| REV-400 | Push CI limité à `main` | **Faux dans CLAUDE.md** : revert `33f021e1`, `ci.yml:4-5` déclenche toujours sur `[main, dev]` |

## 2. Forces à préserver

- Filet de câblage exceptionnel : `test_deployability.py` (139 tests) attrape la classe « livré ≠ câblé » (piège n°2).
- Chaîne de release signée : 9 images multi-arch, cosign keyless par digest, SBOM CycloneDX attesté, porte de complétude authentifiée (`_build-and-push.yml:127-215`, `release.yml:222-258`).
- Sauvegarde chiffrée `age` en flux, contrôle d'espace, sonde de fraîcheur 26 h, drill destructif sur stack jetable avec reconnexion OIDC réelle et RTO mesuré (129 s).
- HA du cœur réellement outillée (limiteur partagé, élection `cdc-worker`, PDB Helm, hook de migration `pre-upgrade`) avec bascule scriptée et RPO/RTO publiés.
- Observabilité corrélée (X-Request-ID, `tenant_id` sur span, logs OTLP) et alertes d'exploitation CDC/jobs.

## 3. Constats

Classés par valeur/effort (les premiers d'abord).

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| OPS-01 | améliorer | **La seule voie de production supportée impose Tailscale.** L'overlay prod retire tout port de Traefik et ne termine pas TLS ; l'installeur demande `TS_AUTHKEY` et démarre `tunnel` + `funnel` dans tous les cas. Le README dit « Tailscale en option » : faux. Une collectivité derrière son reverse-proxy ou avec un DNS + Let's Encrypt n'a pas de chemin outillé. | `docker-compose.prod.yml:3-6,370,392-411` ; `scripts/install.sh:311-324,378-379` ; `README.md:114-116` | critique | M | bloquant |
| OPS-02 | améliorer | **Une installation par défaut n'a aucune sauvegarde.** `backup.sh` refuse de tourner sans `BACKUP_AGE_RECIPIENT`, que l'installeur ne génère pas (il l'affiche en « prochaine étape »). `BACKUP_ALERT_WEBHOOK_URL` est vide par défaut : l'échec quotidien n'alerte personne, seule la sonde Docker passe `unhealthy` après 26 h. | `deploy/backup/backup.sh:33-35` ; `scripts/install.sh:408,592-595` ; `docker-compose.prod.yml:437,444-449` | critique | S | bloquant |
| OPS-03 | améliorer | **Le drill de restauration hebdo est rouge depuis 5 semaines sans que personne le voie.** Cause : `drill.sh` sur `main` attendait 7 buckets, `backup.sh` en lit 8 (correctif `9b4ead3f` resté sur `dev` jusqu'au merge du 05/12). Un compteur codé en dur + un cron sur `main` seulement + aucune notification = la « restauration prouvée » ne l'était plus. | `scripts/replay/drill.sh:98` ; log du run du 30/11 : `backup.sh : 8 buckets lus (7 attendus)` ; `restore-drill.yml:8-11` | fort | S | bloquant |
| OPS-04 | améliorer | **« Essayer en cinq minutes » compile 9 images**, dont MinIO depuis les sources Go et le shell (npm). Le compose de base n'a aucune `image:` publiée pour les services maison. Temps réel non mesuré, plausiblement 15 à 30 min sur un poste moyen `(nv)`. | `README.md:72-80` ; `docker-compose.yml` (9 `build:`) | fort | S | bloquant |
| OPS-05 | améliorer | **Aucune Release GitHub** : `docker-compose.digests.yml` (ADR 0014) et les SBOM ne vivent que comme artefacts de workflow (rétention limitée). `docs/supply-chain.md` parle d'un « fichier joint à la release » qui n'existe pas. L'installeur n'utilise pas le compose épinglé par digest, et la vérification cosign reste opt-in. | `gh release list` (vide) ; `release.yml:261-284` ; `docs/supply-chain.md:9,38` ; `scripts/install.sh:538-544` | fort | S | bloquant |
| OPS-06 | améliorer | **L'installeur n'est jamais exécuté pour de vrai en CI.** `test_install_script.py` utilise un faux `docker`, et `stack-smoke` lève le compose de dev en `CORE_AUTH_MODE=mock`, sans overlay prod ni Keycloak. Le chemin réel « images publiées + install.sh + OIDC » n'a aucune porte automatisée. | `core/tests/test_install_script.py:5,166` ; `ci.yml:419-451` | fort | M | bloquant |
| OPS-07 | enrichir | **Pas de test de montée de version N-1 → N** : la CI migre une base vide, pas une base peuplée par les images de la release précédente. Rien ne prouve que v0.2.0 → v1.0 (91 révisions, ruptures listées dans le CHANGELOG) passe sans perte. | `ci.yml:15-47` ; `CHANGELOG.md:12` | fort | M | bloquant |
| OPS-08 | améliorer | **RPO = 24 h, pas de PITR** (AUD-032 toujours vrai) : sauvegarde = un `pg_dump` par jour. Le standby Postgres n'existe que dans un runbook (bascule manuelle 5 à 15 min), sans template compose ni Helm. | `deploy/backup/backup.sh:57-58` ; `deploy/backup/entrypoint.sh:4` ; `docs/runbooks/2026-10-14-haute-disponibilite-reelle.md:56-62` | fort | L | souhaitable (archivage WAL vers S3 via `wal-g`/`pgBackRest` en compose = 1.0 ; CloudNativePG en Helm = post-1.0) |
| OPS-09 | optimiser | **Mode « mini » possible et non outillé.** Par défaut tournent `titiler` (alors que `CORE_RASTER_ENABLED=false`), `martin` (plus sur le chemin produit depuis SP-24, utilisé seulement par `/admin/martin`, connecté en propriétaire des tables) et `pgbouncer`. Un profil cœur à 5 conteneurs (postgis, core+worker, shell, minio, keycloak) diviserait la RAM par deux environ `(nv)`. | `docker-compose.yml:128-140,183,416` ; `core/app/features/tiles.py:4` ; `.env.example:374` | fort | M | souhaitable |
| OPS-10 | améliorer | **Les alertes partent dans le vide par défaut.** Le point de contact Grafana pointe sur `http://127.0.0.1:1/...-not-configured` si `GRAFANA_ALERT_WEBHOOK_URL` est vide, et l'installeur ne pose pas la question. Une instance « surveillée » ne prévient personne. | `docker-compose.yml:976` ; `deploy/observability/grafana/provisioning/alerting/contactpoints.yaml:9` ; `scripts/install.sh` (aucune occurrence) | fort | S | bloquant |
| OPS-11 | améliorer | **Le SLO Martin mesure un service sorti du chemin produit**, et 2 SLO restent en `noDataState: OK` (AUD-018 partiel) : `core` arrêté = latence Features « OK ». Il manque le SLO qui compte (latence des tuiles servies par le cœur, `ST_AsMVT`) et une alerte de disponibilité (`up == 0`). | `rules.yaml:29,36-56` | fort | S | bloquant |
| OPS-12 | améliorer | **Dimensionnement par défaut > VM par défaut** (AUD-031 partiel) : ≈ 10,5 Go de plafonds pour 8 Go, et `max_slot_wal_keep_size=10GB` sur un disque de 40 Go qui porte aussi `pg-data`, `minio-data` et les archives de sauvegarde locales. Pas de profil de taille (S/M/L) documenté. | `docker-compose.yml:52,890` ; `deploy/proxmox/terraform/variables.tf:61,67` | moyen | S | bloquant |
| OPS-13 | améliorer | **Helm incomplet pour une 1.0** (AUD-034 vrai) : chart non publié (pas d'OCI/`gh-pages`), aucun `CronJob` de sauvegarde, Postgres/MinIO/Keycloak/TiTiler externes sans recette, CSP/HSTS absents (AUD-030 `(nv)`). | `deploy/helm/geostudio/Chart.yaml` ; `templates/` (aucun CronJob) ; `values.yaml:4` | moyen | M | souhaitable (publier le chart et documenter « externes requis » ; sauvegarde K8s post-1.0) |
| OPS-14 | améliorer | **Liveness du worker couplée à la base et aux autres réplicas.** La sonde échoue si la base est injoignable, ou si un job est bloqué sur *n'importe quel* worker. Une panne Postgres ou un worker tué par OOM déclenche donc des redémarrages en cascade de tous les workers sains. | `core/scripts/healthcheck_worker_stalled.py:40-53` ; `deploy/helm/geostudio/templates/worker.yaml:39-50` | moyen | S | souhaitable |
| OPS-15 | améliorer | **Keycloak partage la base `gis` et le rôle propriétaire du cœur.** La montée de version de Keycloak migre son schéma dans la base applicative ; restaurer le cœur restaure aussi l'IdP, et les deux sont indissociables (pas de restauration par composant). | `docker-compose.yml:1070-1073` | moyen | M | souhaitable |
| OPS-16 | améliorer | **Retour arrière = restauration avec perte** : les migrations sont appliquées au démarrage de `core`, sans garde N-1 (pas de schéma « expand/contract »). Assumé par le runbook, mais incompatible avec une promesse de mise à jour sans perte. | `docs/runbooks/2026-10-17-montee-de-version.md:63-81` | moyen | L | post-1.0 (1.0 = sauvegarde automatique pré-montée + test N-1, cf. OPS-07) |
| OPS-17 | optimiser | **Pas de commande de mise à jour.** La montée de version = `sed` sur `.env`, puis `pull`, `up`, relance d'`install.sh` si le realm change. Un `scripts/upgrade.sh` (sauvegarde forcée, vérification cosign, `alembic current`, fumée) rendrait la procédure reproductible. | `docs/runbooks/2026-10-17-montee-de-version.md:44-55` | moyen | S | bloquant |
| OPS-18 | améliorer | **Images tierces du compose non épinglées par digest** (REV-392 partiel, ADR 0014 point 3 ne couvre que les bases) : keycloak, traefik, pgbouncer, martin, tailscale, busybox, otel-lgtm, postgres-exporter, valhalla, docker-socket-proxy. | `docker-compose.yml` (images tierces sans `@sha256`) ; `grep @sha256` = 0 dans les compose | moyen | S | souhaitable |
| OPS-19 | améliorer | **Trivy reste informatif** (`exit-code 0`) sur la release : une CVE critique n'arrête pas une 1.0. | `_build-and-push.yml:153-169` | moyen | S | souhaitable |
| OPS-20 | optimiser | **CI : 21 min médiane, 1 run sur 2 rouge** (Dependabot surtout). `push` + `pull_request` sur `dev` exécutent deux fois chaque SHA (REV-400 non tranchée) ; les workflows desktop (spike compris) tournent à chaque changement de `core/app/pipelines/**`. | `ci.yml:4-6` ; `desktop-etl-spike.yml:3-10` ; `gh run list` | moyen | S | souhaitable |
| OPS-21 | améliorer | **Le drill teste le compose de dev construit depuis les sources**, pas les images publiées de la release : la restauration d'une vraie instance installée n'est jamais rejouée. | `scripts/replay/drill.sh:3,44` (`build`) | moyen | S | souhaitable |
| OPS-22 | améliorer | **Pas de sauvegarde ni de restauration par tenant ou par item** (AUD-141 vrai) ; les effacements RGPD ne sont pas rejoués après restauration (AUD-121 `(nv)` dans ce lot). | `deploy/backup/restore.sh` | moyen | M | post-1.0 |
| OPS-23 | améliorer | **Dérive documentaire ops** (piège n°12) : CLAUDE.md affirme que le push CI est limité à `main` (faux, revert `33f021e1`) ; ADR 0014 dit « jamais exécutés sur un vrai run », « point 3 reste à faire » (faux depuis le 05/12) ; le runbook de montée de version dit `CDC_WORKER_MEM_LIMIT` à 0 (le compose met 2g). | `CLAUDE.md` (§ Livré, V6) ; `ci.yml:4-5` ; `docs/adr/0014-supply-chain-cosign-digests.md:3` ; `docs/runbooks/2026-10-17-montee-de-version.md:39` vs `docker-compose.yml:890` | faible | S | souhaitable |
| OPS-24 | optimiser | **desktop-etl (Tauri) : Windows seul, icône provisoire, ni signature ni installeur publié**, 3 workflows CI dont un spike encore actif. Aucun utilisateur ne peut l'obtenir. | `desktop-etl/README.md:3,23-27` ; `.github/workflows/desktop-etl-*.yml` | faible | S (gel) | post-1.0 (geler, cf. §5) |
| OPS-25 | enrichir | **Pas d'image « tout-en-un » de démonstration** (un seul `docker run` avec auth `mock` locale, données d'exemple) pour l'évaluation. Le mode mock est déjà refusé hors `development`, la frontière existe. | `README.md:72-107` | moyen | M | souhaitable |

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

| # | Porte go/no-go | Mesure |
|---|---|---|
| G1 | **Installation en 15 min sur machine vierge, sans dépendance à un fournisseur** | Job CI hebdo (et sur tag) : VM Ubuntu vierge → `curl … install.sh` (images publiées, aucun `build`) avec **deux** modes d'entrée (DNS + ACME *ou* reverse-proxy existant ; Tailscale en option réelle) → login OIDC réel → création de carte. Chronométré < 15 min, 8 Go RAM suffisent. |
| G2 | **Sauvegarde active par défaut, restauration prouvée chaque semaine sur les images de la release** | L'installeur génère la clé `age` (privée affichée une fois) ; drill hebdo sur images publiées, vert 4 semaines d'affilée avant le tag ; un échec notifie (issue GitHub ou webhook). RTO publié ≤ 15 min, RPO ≤ 24 h (≤ 15 min si archivage WAL retenu). |
| G3 | **Montée de version N-1 → N sans perte, prouvée** | Job CI : installer la release précédente, semer un jeu de données de référence (collections, configs, pipelines, lac), lancer `scripts/upgrade.sh` vers le candidat, comparer comptages et sommes de contrôle à 100 %, puis `alembic current` = tête. |
| G4 | **Surveillance qui alerte vraiment** | Profil `observability` proposé par défaut à l'installation ; point de contact obligatoire, ou alerte visible dans l'UI admin ; règle de disponibilité `up==0` ; zéro règle SLO en `noDataState: OK` ; SLO tuiles du cœur ; alerte injectée de test reçue pendant le job G1. |
| G5 | **Release reproductible et vérifiable** | Release GitHub avec notes, `docker-compose.digests.yml`, SBOM et chart Helm (OCI) en assets ; l'installeur consomme le compose épinglé et vérifie cosign par défaut ; Trivy bloquant sur les CVE critiques corrigeables. |

## 5. Ce qu'il faut supprimer ou geler avant 1.0

- **Martin** : retirer du compose par défaut (profil `admin-tools` ou suppression). Il n'est plus sur le chemin produit, il se connecte en propriétaire des tables, et il porte un SLO qui ne mesure plus rien d'utile.
- **TiTiler par défaut** : le mettre derrière un profil `raster`, aligné sur `CORE_RASTER_ENABLED=false`.
- **desktop-etl** : geler hors 1.0. Supprimer `desktop-etl-spike.yml` et ne garder la construction/WebDriver qu'en `workflow_dispatch`. Pas de promesse produit tant qu'il manque signature, installeur et identité visuelle.
- **Règle d'alerte « TEST — preuve que le pipeline fonctionne »** dans les règles de production : la remplacer par une alerte injectée pendant le test G4.
- **Compteurs codés en dur dans les scripts de vérification** (`drill.sh:98`) : les dériver de la liste unique des buckets.
- **Doublon de déclenchement CI sur `dev`** (REV-400) : à trancher.

## 6. Questions produit pour Tanguy

1. **Entrée réseau de production** : la 1.0 supporte-t-elle officiellement « DNS public + Let's Encrypt » et « derrière un reverse-proxy existant », Tailscale devenant une option ? (Recommandé : oui, sinon l'adoption par une DSI est bloquée.)
2. **RPO cible de la 1.0** : 24 h (pg_dump quotidien, état actuel) suffit-il, ou faut-il l'archivage WAL/PITR (≤ 15 min) dans le compose ?
3. **Mode « mini »** (5 conteneurs, ~4 Go) comme cible d'installation par défaut, avec les capacités lourdes (raster, export, lac/CDC, routage) en profils ? Le lac CDC fait-il partie du cœur minimal ?
4. **Keycloak** : rester dans la base `gis`, ou passer à une base dédiée (restauration et montées de version découplées) ? Faut-il documenter un IdP OIDC externe (Entra, ProConnect) comme alternative légère à Keycloak ?
5. **Helm en 1.0** : canal supporté (publié, avec garanties) ou « préversion communautaire » ?
6. **desktop-etl** : confirmer le gel hors 1.0.
