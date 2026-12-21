# 01 — Cœur backend (architecture, code, base de données, jobs)

Analyse du 2026-12-06 sur `analyse-v1.0` (= v0.2.0, `5bb44ab8`). Mesures faites avec des commandes
légères (wc, grep, AST, lecture). Aucune suite de tests lancée. Les items déjà connus sont cités
par leur id et revérifiés dans le code.

## 1. État des lieux mesuré

| Mesure | Valeur | Source |
|---|---|---|
| Code `core/app` | 81 520 lignes, 468 fichiers `.py`, 59 paquets + 20 modules racine | `find app -name '*.py'` |
| Poids de `app/pipelines` | **20 776 lignes (25 % du cœur)**, dont `ops/` 11 463 | idem |
| Tests `core/tests` | 630 fichiers, 134 490 lignes ; **164 seulement** touchent PostGIS | `grep -l postgis tests` |
| Seuil de couverture | 85 % | `core/.coverage-threshold` |
| Migrations Alembic | 90 fichiers (`0001` → `0180`, numérotation à trous) ; ~40 fichiers de test de migration | `alembic/versions`, `tests/test_migration*` |
| Routes | 274 décorateurs de route, 56 `APIRouter` ; **179 chemins / 225 opérations** dans `openapi.json` committé | `core/openapi.json` |
| Contrat de couches | 61 couches empilées en ordre total + 62 exemptions `ignore_imports` + 1 contrat « feuilles » | `core/pyproject.toml:327-594` |
| mypy | strict sur 19 cibles ; reste de `app/` au cliquet : 79 fichiers, **394 erreurs** gelées | `ci.yml:162,180`, `.mypy-baseline.json` |
| Dette marquée | 0 `TODO/FIXME/HACK`, **59 `ponytail:`**, 103 `type: ignore`, 112 `noqa` | grep |
| Références de tickets dans le code | 1 625 (`AUD-`, `REV-`, `SP-`, `ARC-`…) ; 4 786 lignes de commentaire `#` | grep |
| Config | **284 lectures `os.environ`, 114 variables distinctes**, aucun objet `Settings` central | grep |
| Flags de capacité | 14 `CORE_*_ENABLED` | grep |
| Dépendances Python directes | 49 (dont Snowflake, BigQuery, MSSQL, Oracle, Databricks, Mongo, RabbitMQ, Playwright) | `pyproject.toml` |
| Jobs | 45 tâches procrastinate, 30 périodiques, 18 balayages de reprise, 17 tables métier avec `status` | grep |
| Fonctions > 180 lignes | 10 ; la plus grosse est `create_app` (**559 lignes**) | AST |
| Version du paquet | `pyproject.toml:3` = **0.1.0**, `openapi.json` `info.version` = 0.1.0, `shell/package.json` = 0.1.0 ; release = v0.2.0 | vérifié |

**Les 15 plus gros fichiers `.py`**

| Lignes | Fichier | Lignes | Fichier |
|---|---|---|---|
| 1795 | `app/pipelines/runtime.py` | 1021 | `app/pipelines/compiler.py` |
| 1785 | `app/pipelines/ops/raster2.py` | 990 | `app/pipelines/connector_runtime.py` |
| 1371 | `app/features/routes.py` | 975 | `app/analytics/aggregate.py` |
| 1359 | `app/pipelines/ops/messaging.py` | 957 | `app/pipelines/ops/cloudfiles.py` |
| 1214 | `app/collections/routes.py` | 874 | `app/items/repository.py` |
| 1132 | `app/pipelines/ops/readers2.py` | 847 | `app/pipelines/ops/contracts.py` |
| 1088 | `app/ingestion/parsers.py` | 826 | `app/pipelines/ops/attrs.py` |
| 1071 | `app/pipelines/ops/geom2.py` | | (+ `main.py` 806) |

## 2. Forces à préserver

- Une seule porte d'autorisation `can()`/`decide()` (`app/sharing/authorization.py:33,101`) et la RLS PostGIS avec `statement_timeout` posé dans le scope (`app/features/rls.py:47-55`).
- Les migrations sont sûres en exploitation : verrou consultatif pour N réplicas, `lock_timeout`/`statement_timeout`, garde contre les downgrades destructifs (`alembic/env.py:62-90`, `app/migration_guard.py`), `test_migrations_populated.py`. AUD-188 à 192 sont **fermés dans le code** (REV-377 à 381 vérifiés).
- Le contrat de couches est outillé en CI, avec le cliquet mypy par fichier (AUD-125).
- Les erreurs sont centralisées en RFC 7807 : 7 gestionnaires dans `main.py:323-450`, et le 422 ne recopie jamais `input`/`ctx`.
- La dette est explicite : 0 `TODO` perdu, 59 `ponytail:` qui nomment chacun leur plafond (c'est un registre exploitable, cf. CORE-08).

## 3. Constats

Classés par valeur/effort (les plus rentables en premier).

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| CORE-01 | améliorer | **La table de jobs n'est jamais purgée.** Aucune purge de `procrastinate_jobs`/`procrastinate_events` (ni `remove_old_jobs`, ni `DELETE`). Avec 30 tâches périodiques, dont 3 chaque minute et 10 toutes les 5 min, cela fait environ 8 000 jobs par jour, soit environ 3 M lignes par an plus les événements. Les jauges OTel font un `GROUP BY` sur toute la table à chaque export. | grep vide sur `remove_old_jobs\|DELETE FROM procrastinate` ; `app/observability.py:242-243` (ponytail l'admet) ; crons via `grep periodic(cron=` | fort | S | bloquant |
| CORE-02 | améliorer | **Le contrat OpenAPI publié omet environ 50 routes** : celles de pipelines (15), export, appexport, ows/wms, tileset3d, terrain3d, raster et admin_tools. Elles ne sont montées que si leur flag est allumé (`main.py:634-655`) et `export_openapi.py` exporte flags éteints. `openapi.json` contient donc 0 chemin `/v1/pipelines`, et les types TS générés du shell ne couvrent pas ces surfaces. | `core/app/main.py:634-655` ; `core/openapi.json` (0 chemin pour `/v1/pipelines`, `/v1/export`, `/v1/raster`…) ; `scripts/export_openapi.py` | fort | S | bloquant |
| CORE-03 | améliorer | **Le `code` d'erreur « stable » ne l'est pas** : c'est un slug du texte `detail` (`error_code()`). Reformuler un message, ou y interpoler un identifiant, change le code, et les messages en français donnent des codes tronqués (`defer.py:22`, « File de jobs indisponible… »). Le `type` vaut toujours `about:blank`. Il n'existe aucun catalogue de codes, alors que c'est un contrat client en 1.0. | `app/i18n_core.py:161-163` ; `app/main.py:365-384` ; `app/jobs/defer.py:22` | fort | M | bloquant |
| CORE-04 | améliorer | **Repli silencieux sur une base SQLite en mémoire.** Si `DATABASE_URL` est absente, l'API démarre sur SQLite `:memory:` et y fait `create_all` (`init_db`). Pas d'échec rapide, contrairement à la clé maîtresse ou au mode mock. | `app/main.py:252` ; `app/jobs/engine.py:36` ; `app/db.py:187-188` | fort | S | bloquant |
| CORE-05 | optimiser | **Le harnais de test SQLite a fui dans le code de production.** 19 branches `dialect.name` sautent en SQLite la recherche, la publication, la DDL, la chaîne d'audit, le verrou de pipeline et les quotas. `retry_on_sqlite_row_corruption` est appelée 11 fois dans tenants/roles/users. `db.py` porte 60 lignes de verrou de curseur. Conséquence : environ 74 % des fichiers de test ne passent pas par le vrai chemin Postgres (piège SP-43). | `app/db.py:16-80,191`, `app/collections/publication.py:24,35,51`, `app/audit/chain.py:27`, `app/pipelines/repository.py:96-97`, `app/items/repository.py:486,693` | fort | L | souhaitable |
| CORE-06 | améliorer | **La configuration est éclatée** : 284 `os.environ` pour 114 variables, relues à chaque appel (ex. `rls.py:53` à chaque scope RLS). Pas de schéma typé ni de validation au démarrage, sauf 5 gardes ad hoc (`main.py:246-251`). C'est la source de la classe de défaut n°2 (variable non câblée). | `grep -rn os.environ app` ; `app/features/rls.py:53` | fort | M | bloquant |
| CORE-07 | optimiser | **49 dépendances obligatoires.** L'image du cœur embarque les pilotes Snowflake, BigQuery, MSSQL, Oracle, Databricks, Mongo, RabbitMQ, ainsi que Playwright, s3fs/adlfs/gcsfs, alors que 32 op sont expérimentales et éteintes par défaut (lot 9). Cela pèse sur la surface CVE, la licence et la taille de l'image. Il faudrait des extras `[connectors]`, avec un import paresseux déjà en place pour la plupart. | `core/pyproject.toml` (`dependencies`) ; `app/pipelines/ops/contracts.py:769` | moyen | M | souhaitable |
| CORE-08 | améliorer | **L'état par processus contredit la HA multi-réplicas (ARC-32).** Le registre anti-rejeu de la preuve de travail est en mémoire, donc un défi est rejouable une fois par réplica. S'y ajoutent les baux SSE (plafond = N × 200), les points de reprise de pipeline sur le disque local du worker, et les caches tuiles/géocodage/WMS par processus. | `app/collect/pow.py:9-11,23`, `app/notifications/stream.py:34-37`, `app/pipelines/checkpoints.py:17-18`, `app/ows/wms_routes.py:51` | moyen | M | souhaitable (pow : bloquant si HA annoncée) |
| CORE-09 | optimiser | **Le câblage de prod passe par `dependency_overrides`** (outil de test FastAPI) : 16 overrides dans `create_app`. La fabrique S3 est dupliquée **14 fois** (`get_s3_client`/`s3_client_from_env`), en partie redéfinie par les overrides. | `app/main.py:660-700` ; `app/{quotas,collections,ingestion,instance,attachments}/routes.py`, `app/{pipelines,compliance,raster,appexport,terrain3d,dataexport,tileset3d,export}/jobs.py` | moyen | M | souhaitable |
| CORE-10 | optimiser | **`create_app` fait 559 lignes**, `main.py` 806. Les middlewares de taille de corps sont aiguillés par regex de chemin (`main.py:109-140`), et chaque nouvelle route sensible demande d'y penser. À découper en `app/bootstrap/{errors,middleware,wiring}.py`. | `app/main.py:245-804` (AST) | moyen | S | souhaitable |
| CORE-11 | optimiser | **Le contrat de couches a 61 couches en ordre total** : chaque module peut importer tout ce qui est en dessous de lui, et 62 exemptions s'y ajoutent. Il interdit peu, alors qu'il devrait séparer le socle, les domaines et les surfaces. `app.jobs` (`__init__`, `common`, `recovery`) n'y figure toujours pas (reliquat L12 **toujours vrai** : `jobs/common.py:30-33` importe `Item`, `User`, notifications). | `core/pyproject.toml:327-594` ; `app/jobs/common.py:29-33` | moyen | M | souhaitable |
| CORE-12 | optimiser | **4 idiomes de mise en file coexistent** : `.defer()` brut (environ 17 sites, dont des routes : `geocoding/routes.py:148`, `compliance/routes.py:103`), `defer_resilient` (12), `after_commit`, et l'outbox des webhooks. Chaque domaine a aussi sa table de statut (17) et son balayage (18). Un seul `enqueue()` et une machine d'états partagée réduiraient la surface du piège n°14. | `grep '\.defer('` ; `app/jobs/defer.py` ; `app/jobs/after_commit.py` ; `app/outbox/` | moyen | L | post-1.0 (idiome unique : souhaitable) |
| CORE-13 | améliorer | **Le cœur utilise des attributs privés de procrastinate** (`connector._pool`, `_pool_args`). Toute montée de version peut casser le `.defer()` des routes. | `app/jobs/__init__.py:118-133` | moyen | S | souhaitable |
| CORE-14 | améliorer | **Aucun `statement_timeout` hors scope RLS.** Il n'est posé ni sur le rôle Postgres (`docker-compose.yml:42-52`), ni sur l'engine. Pas non plus d'`idle_in_transaction_session_timeout`. Catalogue, audit, balayages et purge peuvent donc tenir une connexion PgBouncer (pool 50) sans borne. | `app/features/rls.py:53` seul site ; `docker-compose.yml:42-66` | moyen | S | bloquant |
| CORE-15 | améliorer | **Versions incohérentes** : `pyproject` en 0.1.0, ainsi que `openapi.json` et le shell, alors que la release est v0.2.0. La porte de release ne vérifie que `.env.example` (`release.yml:29`). Deux sources de version coexistent : `GEOSTUDIO_VERSION` et `pyproject` (`main.py:206,277,291`). | `core/pyproject.toml:3` ; `core/openapi.json` info ; `b6d4953f --stat` | faible | S | bloquant |
| CORE-16 | enrichir | **Pas de politique de compatibilité d'API** : 0 opération `deprecated`, aucun en-tête `Deprecation`/`Sunset`. La porte CI ne fait que régénérer les types TS (`ci.yml:326-335`), sans détection de rupture (oasdiff contre le dernier tag). La spec SP-57b a explicitement renvoyé cette politique à plus tard. Il faut aussi trancher l'absence de version de `/mcp`. | `ci.yml:326-335` ; `docs/superpowers/specs/2026-09-06-sp57b-…:335-337` | fort | M | bloquant |
| CORE-17 | optimiser | **Le module `pipelines` (25 % du cœur) porte des noms d'accrétion** : `geom2`, `raster2`, `readers2`, `dbio2`, `reliquats.py` (538 lignes). Les 1 976 lignes de `qgis_algorithms.{json,py}` sont livrées dans l'image alors que leur seul consommateur est un script (`scripts/fme_coverage_cli.py:211`). | `ls app/pipelines/ops` ; grep `qgis_algorithms` | moyen | S (QGIS) / M (renommage) | souhaitable |
| CORE-18 | améliorer | **Des commentaires-récits sont périmés.** La docstring de `HourlyLimiter` dit « en mémoire de process, pas de partage entre répliques » alors que `bind()` partage via `rate_limit_counters` (REV-396), et `service.py:106` répète l'affirmation fausse. 1 625 références de tickets dans le code ont la même dérive potentielle (piège n°12 transposé au code). | `app/public_submit/service.py:41-43` vs `:56-58,106` | faible | M | souhaitable |
| CORE-19 | améliorer | **Le cliquet mypy gèle 394 erreurs** dans 79 fichiers : le strict ne couvre que 19 cibles, dont aucun domaine métier (items, collections, features, pipelines). | `.mypy-baseline.json` ; `ci.yml:162,180` | moyen | L | souhaitable (cible : baseline ≤ 100) |
| CORE-20 | optimiser | **44 copies de `_utcnow`/`_now`** produisent des datetimes naïfs (`replace(tzinfo=None)`). C'est une duplication triviale et un risque de fuseau, déjà payé avec REV-280g. | `grep 'def _utcnow'` (44) ; `app/public_submit/service.py:113` | faible | S | souhaitable |
| CORE-21 | optimiser | **10 fonctions de plus de 180 lignes** : `parse_xlsform` 302, `write_rows` 255, `evaluate_alert_task` 247, `run_import` 217, `purge_tenant` 200, et les `register()` MCP de 196 à 255 lignes. Elles sont difficiles à tester par branche. | AST : `xlsform/parser.py:383`, `pipelines/collection_writer.py:345`, `alerts/jobs.py:370`, `ingestion/importer.py:374` | faible | M | post-1.0 |
| CORE-22 | améliorer | **Le géocodage synchrone bloque un fil de travail** : 500 adresses prennent environ 15 s, alors que la variante par lot asynchrone existe (`/v1/geocode/jobs`). | `app/geocoding/routes.py:73` | faible | S | souhaitable (déprécier la voie sync) |
| CORE-23 | améliorer | Des balayages par processus, admis dans des `ponytail:`, ont un plafond sans alerte : file d'embedding affamée (`items/jobs.py:55`), worker gelé non clos (`pipelines/repository.py:441`), orphelin après échec du commit (`pipelines/runtime.py:1789`). | lignes citées | faible | S chacun | post-1.0 |
| CORE-24 | optimiser | **Faut-il fusionner les migrations avant la 1.0 ?** 90 révisions et environ 40 tests dédiés, mais des instances v0.1/v0.2 existent déjà : une fusion destructive est exclue. Il faut plutôt une **révision de base `1.0`** pour les nouvelles installations (schéma figé, sans les migrations antérieures), une chaîne historique conservée pour les mises à jour, et un plancher de mise à jour (≥ v0.2.0). | `alembic/versions` (90) ; `tests/test_migration_*` | moyen | M | souhaitable |
| CORE-25 | améliorer | **N+1 et index** : pas de nouvelle preuve ; SP-49, P31 et AUD-099 ont traité les cas connus (index `audit_log`/`configs`, balayages en une requête). Reste ouvert le `CollectionIndex` déclaratif (spec 0181) et `collection_writer` sans index de clés métier au-delà d'environ 1 M lignes. | `app/pipelines/collection_writer.py:256` ; `100-reliquats-partiels.md` (AUD-099) | moyen | M | souhaitable (nv pour N+1 résiduels) |

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

1. **Contrat d'API complet et gardé** : `openapi.json` exporté avec **tous** les flags allumés couvre 100 % des routes `/v1`. Un job CI oasdiff contre le dernier tag échoue sur toute rupture non marquée `deprecated`. Chaque erreur 4xx/5xx porte un `code` issu d'un catalogue énuméré, testé, indépendant du texte.
2. **Démarrage strict** : l'absence ou l'invalidité d'une variable obligatoire fait échouer le démarrage (0 repli SQLite hors tests). La config est lue une seule fois dans un objet typé, et `test_deployability` vérifie que 100 % des variables y sont déclarées.
3. **Bornes base de données** : un `statement_timeout` et un `idle_in_transaction_session_timeout` sont posés au niveau rôle ou connexion, pour tout le cœur. `procrastinate_jobs` + `procrastinate_events` restent sous 30 jours de rétention, mesurés sur une stack qui tourne depuis 7 jours.
4. **Tests sur le vrai moteur** : 0 branche `dialect.name == "sqlite"` dans `app/`, et la CI exécute la suite contre PostGIS (aucun skip `postgis` silencieux).
5. **Dette typée bornée** : la baseline mypy est ≤ 100 erreurs, `--strict` couvre items/collections/features/sharing, et aucune fonction ne dépasse 200 lignes.
6. **Version unique** : `pyproject`, `openapi.json`, le shell et le chart Helm portent la même version que le tag, vérifiée par la porte de release.

## 5. Ce qu'il faut supprimer ou geler avant 1.0

- **Supprimer** `app/pipelines/ops/qgis_algorithms.{json,py}` (à déplacer sous `scripts/` ou `docs/` s'il faut garder l'historique FME).
- **Supprimer** le repli `sqlite+pysqlite:///:memory:` de `main.py:252` et `jobs/engine.py:36`, ainsi que `retry_on_sqlite_row_corruption` et le verrou de curseur de `db.py` une fois les tests passés sur PostGIS.
- **Sortir en extras** les pilotes des 32 op expérimentales, ou les retirer de la 1.0 si aucun rejeu réel n'a lieu avant (lot 9).
- **Geler et déprécier** la voie synchrone de géocodage par lot (`geocoding/routes.py:73`) au profit de `/v1/geocode/jobs`.
- **Renommer ou fusionner** `geom2`/`raster2`/`readers2`/`dbio2`/`reliquats` avant que ces noms n'entrent dans un contrat d'extension.
- **Purger** les références de tickets des docstrings où elles servent de récit, et garder seulement celles qui pointent vers une décision (ADR).

## 6. Questions produit pour Tanguy

1. **Contrat 1.0 et flags** : les routes derrière flag (pipelines, export, raster, OWS…) font-elles partie du contrat stable 1.0, ou sont-elles marquées `x-experimental` dans l'OpenAPI ?
2. **Fenêtre de compatibilité** : combien de temps une route `deprecated` vit-elle en 1.x (6 mois ? une version mineure ?) ? Le MCP (`/mcp`, hors `/v1`) entre-t-il dans ce contrat ?
3. **HA annoncée en 1.0 ?** Si oui, CORE-08 (anti-rejeu de la preuve de travail, points de reprise, baux SSE) devient bloquant ; sinon, il faut documenter « mono-réplica supporté ».
4. **Plancher de mise à jour** : une 1.0 accepte-t-elle une mise à jour directe depuis v0.1.0, ou exige-t-elle ≥ v0.2.0 (ce qui conditionne la révision de base de CORE-24) ?
5. **Connecteurs propriétaires** (Snowflake, Oracle, BigQuery…) : sont-ils dans l'image par défaut de la 1.0, ou dans une image « connecteurs » séparée ?
