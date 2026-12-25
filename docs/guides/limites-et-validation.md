# Limites et validation des entrées

> REV-447, ASVS V2.1.1, V2.1.2, V2.1.3, V2.3.2. État du code au 2026-12-23. Les valeurs notées
> `app.module.NOM` = N, `CORE_…` = N et la table du limiteur sont relues dans le code par
> `core/tests/test_asvs_documents.py`. Toutes les variables `CORE_*` et leurs défauts :
> `docs/reference/variables-environnement.md`.

## Structures attendues

- **Corps et paramètres des routes** : modèles pydantic, publiés dans `core/openapi.json` (formes,
  types, énumérations, bornes). Un corps non conforme rend `422` au format RFC 7807
  (`core/app/errors.py`). Les documents de configuration (cartes, apps, tableaux de bord, jeux de
  données, pipelines) refusent les clés inconnues (`core/app/configs/schemas.py`) ; la
  généralisation de ce refus à tous les schémas d'entrée est suivie par REV-449.
- **Entités d'une collection** : validées contre le schéma de la table, au même point d'entrée pour
  REST, MCP, pipelines et import (`validate_for_write`, `core/app/features/validation.py`) :
  Feature GeoJSON obligatoire, propriété inconnue ou réservée refusée (`unknown_property`), type de
  chaque valeur vérifié, géométrie obligatoire si le formulaire l'exige.
- **Filtres CQL2** : longueur au plus `app.features.cql2.MAX_FILTER_LEN` = 100000 caractères,
  profondeur au plus `app.features.cql2.MAX_DEPTH` = 32, liste `IN` d'au plus
  `app.features.cql2.MAX_IN_ITEMS` = 1000 valeurs ; compilés en SQL paramétré.
- **Pagination OGC API Features** : `limit` au plus `app.features.routes.MAX_LIMIT` = 1000,
  `offset` au plus `app.features.routes.MAX_OFFSET` = 100000.

## Cohérences croisées et règles métier

- **Validateurs de modèle** (`model_validator`) sur les documents de configuration : bornes de zoom
  ordonnées, opérateur de filtre cohérent avec sa valeur, métrique de jeu de données complète,
  expression cron valide, identifiants de page non vides (`core/app/configs/schemas.py`).
- **Domaines et sous-types** d'une collection : chaque valeur doit appartenir au domaine déclaré du
  champ ; vérifiés à la déclaration (`check_domain_config`) et à l'écriture
  (`core/app/collections/domains.py`).
- **Règles d'attribut CEL** (`constraint`, `calculation`, `batch`) : une règle `constraint` violée
  rend une erreur par champ ; les règles `batch` ne s'évaluent qu'en job
  (`core/app/features/cel_rules.py`).
- **Relations** : clé étrangère et parent vérifiés avant écriture
  (`core/app/relations/`, appelées par `core/app/features/routes.py`).
- **Concurrence** : `If-Match` sur l'écriture d'une entité ou d'un document ; une version périmée
  rend `412`.
- **Champs sensibles** : un lecteur masqué ne peut ni lire ni écraser une colonne sensible (règle
  détaillée dans `docs/securite/matrice-autorisation.md`).

## Limites par utilisateur : le limiteur

Fenêtre de `app.ratelimit.limiter.WINDOW_SECONDS` = 60 secondes, comptée par appelant vérifié
(sujet du jeton, ou IP tant que le jeton n'est pas validé ; un /64 en IPv6) : glissante et propre à
chaque réplica avec `CORE_RATELIMIT_BACKEND` `memory` (défaut), fixe et partagée entre réplicas
avec `postgres`. Dépassement : `429`. Source : `core/app/ratelimit/limiter.py`.

| Groupe | Requêtes / 60 s | Routes |
|---|---|---|
| `sql` | 10 | SQL Lab |
| `analytics` | 120 | agrégats, profils, exports d'agrégat, analyses spatiales, aperçus de pipeline |
| `llm` | 120 | copilote et `/mcp` (un tour ≈ 4 requêtes) |
| `jobs` | 15 | création de jobs d'export |
| `harvest` | 10 | écritures et lancements de moissonnage |
| `collections_empty` | 5 | création de collection vide ou cible de pipeline (DDL) |
| `webhook-trigger` | 30 | déclenchement de pipeline par webhook (par IP) |
| `share-link` | 60 | résolution d'un lien de partage (par IP, réglable par `CORE_RATELIMIT_SHARE_LINK_PER_MIN`) |
| `share-link-frame` | 60 | politique d'intégration d'un lien (par IP) |
| `geocode` | 60 | géocodage unitaire, inverse et par lot |
| `referentiels` | 5 | imports depuis la Géoplateforme |
| `public-submit` | 20 | soumission publique anonyme, kit et défi (par IP) |
| `ogc-read` | 600 | WMS/WFS, tuiles raster et terrain |
| `discovery` | 120 | STAC, DCAT, Records |
| `tiles` | 3000 | tuiles vecteur du cœur |
| `zonal` | 10 | statistiques zonales raster |
| `routing` | 100 | appels au moteur d'itinéraire (REST, MCP, pipelines) |
| `config-read` | 300 | lecture de la config d'un item, authentifiée ou publique |

Les autres routes ne sont bornées que par le limiteur Traefik par IP (100 requêtes/s en moyenne)
et par les délais ci-dessous. Une soumission publique est aussi bornée en volume par jeton de
formulaire (`CORE_PUBLIC_SUBMIT_TOKEN_HOURLY_LIMIT` = 1000 soumissions acceptées par heure) et
par IP (100 requêtes par heure, `core/app/public_submit/service.py`).

## Limites par tenant : les quotas

Les quotas comptent items, collections, utilisateurs, stockage et runs de pipeline actifs par
tenant (`core/app/quotas/service.py`). Création au-delà : `409 quota_exceeded`, comptage
sérialisé par verrou consultatif (pas de dépassement par deux créations simultanées). Valeurs :
variables `CORE_QUOTA_MAX_ITEMS_PER_TENANT`, `CORE_QUOTA_MAX_COLLECTIONS_PER_TENANT`,
`CORE_QUOTA_MAX_STORAGE_BYTES_PER_TENANT`, `CORE_QUOTA_MAX_USERS_PER_TENANT`,
`CORE_QUOTA_MAX_ACTIVE_RUNS_PER_TENANT` (vide = illimité), surchargées par tenant depuis
*Administration → Usage* (`PUT /v1/admin/usage/limits`, privilège `admin.quotas.manage`).

**Décision (2026-12-23, à valider)** : `CORE_QUOTAS_ENABLED` reste **éteint par défaut**. GeoStudio
1.0 se déploie en une instance dédiée par organisation : le tenant unique est l'instance, et ses
bornes réelles sont les plafonds d'instance ci-dessous et la capacité de l'hôte. L'exploitant qui
héberge plusieurs équipes ou veut un garde-fou de stockage active les quotas et fixe les valeurs.

## Limites d'instance

| Domaine | Limite | Défaut |
|---|---|---|
| Import de fichier | `CORE_UPLOAD_MAX_BYTES` | `CORE_UPLOAD_MAX_BYTES` = 536870912 (512 Mio) |
| Export d'entités | `CORE_EXPORT_ITEMS_MAX`, `CORE_EXPORT_SYNC_MAX` | `CORE_EXPORT_ITEMS_MAX` = 100000 entités |
| Requête SQL d'API | `CORE_DB_API_STATEMENT_TIMEOUT_MS` | `CORE_DB_API_STATEMENT_TIMEOUT_MS` = 60000 ms |
| Transaction inactive | `CORE_DB_API_IDLE_TX_TIMEOUT_MS` | `CORE_DB_API_IDLE_TX_TIMEOUT_MS` = 300000 ms |
| DuckDB (agrégats, SQL Lab) | `CORE_DUCKDB_MEMORY_LIMIT`, `CORE_DUCKDB_STATEMENT_TIMEOUT_S` | 512 Mo, 30 s |
| Analyse spatiale | `CORE_ANALYSIS_MAX_FEATURES` | `CORE_ANALYSIS_MAX_FEATURES` = 100000 entités |
| Analyse affichée | entités rendues, durée | `app.pipelines.analysis.EPHEMERAL_MAX_FEATURES` = 5000, durée d'un aperçu de pipeline |
| Analyse enregistrée | durée | `app.pipelines.analysis.COLLECTION_TIMEOUT_S` = 300 s ; au-delà, passer par un pipeline |
| Regroupement par proximité | points, paires de voisins | `app.pipelines.ops.proximity.MAX_CLUSTER_POINTS` = 50000, `app.pipelines.ops.proximity.MAX_CLUSTER_PAIRS` = 5000000 |
| Plus proche voisin | `maxDistance` | 1 000 km ; une grande distance entre deux jeux denses atteint la limite de durée |
| Isochrones | entités de départ | `app.pipelines.ops.routing.MAX_ROWS` = 500, `app.pipelines.ops.routing.PREVIEW_ROWS` = 5 à l'aperçu |
| Sélection sur la carte | entités | 1 000 (`shell/src/map/mapSelection.ts`) |
| Filtre d'une analyse | caractères par filtre | `app.pipelines.analysis.MAX_FILTER_LENGTH` = 65536 |
| Agrégats et analyses simultanés | par tenant et par réplica | `app.analytics.aggregate._TENANT_SLOTS` = 4, attente de 10 s puis `429` |
| Aperçu de pipeline | `CORE_PIPELINES_PREVIEW_TIMEOUT_S` | 30 s |
| Run de pipeline | `CORE_PIPELINES_RUN_TIMEOUT_S` | 6 h |
| Connecteur de pipeline | `CORE_PIPELINES_CONNECTOR_MAX_ROWS` | `CORE_PIPELINES_CONNECTOR_MAX_ROWS` = 1000000 lignes |
| Appel HTTP de pipeline | `CORE_PIPELINES_HTTP_CALL_MAX_RESPONSE_BYTES` | `CORE_PIPELINES_HTTP_CALL_MAX_RESPONSE_BYTES` = 5242880 (5 Mio) |
| Moissonnage | `CORE_HARVEST_MAX_RESPONSE_BYTES` | `CORE_HARVEST_MAX_RESPONSE_BYTES` = 10485760 (10 Mio) |
| Itinéraire | points par itinéraire, réponse | `app.routing.client.MAX_ROUTE_POINTS` = 20, `app.routing.client.MAX_RESPONSE_BYTES` = 5242880 |
| Statistiques zonales | GeoJSON d'entrée | `app.raster.service.MAX_GEOJSON_BYTES` = 2000000 |

Les tailles de téléversement par fonction sont détaillées dans `docs/guides/televersements.md`.
