# Flux réseau, classification des données et budgets des fonctions coûteuses

> Inventaires exigés par ASVS 5.0.0 V13.1.1, V14.1.1, V14.1.2, V14.2.4 et V15.1.3
> (REV-439, REV-427). Complété par le modèle de menace (`docs/securite/modele-de-menace.md`) et la
> matrice (`docs/securite/asvs-l2.md`). Leur complétude est gardée par
> `core/tests/test_security_flows_inventory.py` : tout réglage d'URL, d'origine ou d'allowlist
> d'egress, tout réglage de délai et tout groupe du limiteur ajoutés au cœur sans ligne ici font
> échouer la CI.

## Flux réseau

Les frontières F1 à F9 sont celles du modèle de menace. « Si indisponible » décrit le comportement
attendu quand l'autre extrémité ne répond pas. Toute sortie vers une adresse fournie par un
utilisateur ou un administrateur passe par la garde SSRF commune (`core/app/egress_guard.py:55`) :
plages internes refusées, DNS épinglé, allowlist propre au domaine quand elle est posée ; en plus,
ports limités à `CORE_EGRESS_ALLOWED_PORTS` (80 et 443 par défaut) et allowlist d'instance
`CORE_EGRESS_ALLOWLIST` appliquée à tous les domaines (REV-437).

### Entrants

| Flux | Origine → destination | Protocole, authentification | Réglages | Si indisponible |
|---|---|---|---|---|
| Navigation, API, MCP | navigateur, client MCP → Traefik → shell / cœur `/v1`, `/mcp` (F1-F3) | HTTPS ; jeton OIDC RS256 ou clé d'API ; CORS restreint | `CORE_BASE_URL`, `PUBLIC_BASE_URL`, `SHELL_BASE_URL`, `CORE_CORS_ALLOWED_ORIGINS` | — |
| Surfaces publiques (OWS, STAC, DCAT, Records, `/public`, `/embed`) | moissonneurs, SIG tiers → cœur | HTTPS, anonyme limité aux items publiés, limiteur par IP | `PUBLIC_BASE_URL` | — |
| Webhook entrant de pipeline | CI, capteur → `POST /v1/pipelines/{id}/trigger` | HTTPS, secret bearer par pipeline | — | — |
| Authentification | navigateur → Keycloak `/auth` (F4) | HTTPS, OIDC, OTP administrateur | `CORE_OIDC_JWKS_URL` (côté cœur, voir sortants) | connexion impossible ; sessions en cours valides jusqu'à expiration |
| Ingress | Internet → Traefik | ACME Let's Encrypt (`deploy/ingress/acme.yml`), proxy amont (`deploy/ingress/proxy.yml`) ou Tailscale (`deploy/ingress/tailscale.yml`) | `ACME_EMAIL` | certificat non renouvelé, à surveiller par l'opérateur |

### Internes (réseau Docker ou cluster)

| Flux | Origine → destination | Protocole, authentification | Réglages | Si indisponible |
|---|---|---|---|---|
| Base applicative | cœur, worker, etl-worker → pgbouncer → PostGIS (F5) | PostgreSQL, scram-sha-256, rôle `geostudio_app` | `DATABASE_URL` | 503 sur `/health/ready`, jobs en file |
| Réplication logique | cdc-worker → PostGIS (F6) | réplication logique, rôle `geostudio_cdc` | `CDC_DATABASE_URL` | le lac prend du retard ; reprise au LSN confirmé |
| Stockage objet | cœur, workers → MinIO/S3 ; navigateur → S3 par URL présignée | S3 signé (SigV4) | `S3_ENDPOINT_URL`, `S3_PUBLIC_ENDPOINT_URL` | import/export en erreur, jobs en échec repris |
| Rendu raster | cœur → TiTiler (proxy de tuiles, `core/app/raster/routes.py:81`) ; TiTiler → S3 | HTTP interne | `TITILER_URL` | tuiles raster en 502 |
| Boucle MCP du copilote | cœur → cœur `/mcp` (`core/app/copilot/mcp_loopback.py:57`) | HTTP, jeton de l'utilisateur | `CORE_INTERNAL_BASE_URL` | tour de copilote en erreur |
| Export imprimé | export-worker (Chromium) → shell et cœur (`core/app/export/jobs.py:152`) ; sorties filtrées | HTTP, jeton d'export HMAC | `EXPORT_CORE_INTERNAL_URL`, `CORE_EXPORT_TRUSTED_ORIGINS`, `CORE_EXPORT_EGRESS_ALLOWLIST` | job d'export en erreur explicite |
| Outils d'administration | cœur → passerelle `/admin` (redirection, `core/app/admin_tools/routes.py:77`) | cookie de session `Secure`, `SameSite=Strict` | `CORE_ADMIN_TOOLS_GATEWAY_URL` | outil d'administration injoignable |
| Télémétrie | cœur, workers → collecteur OTLP (profil `observability`) | OTLP | `OTEL_EXPORTER_OTLP_ENDPOINT` | télémétrie perdue, service non affecté (vide = coupée) |
| Keycloak ↔ sa base | Keycloak → base `keycloak` (F8) | PostgreSQL, rôle dédié | — | connexion impossible |

### Sortants (Internet ou réseau tiers)

| Flux | Origine → destination | Garde, authentification | Réglages | Si indisponible |
|---|---|---|---|---|
| JWKS et synchro d'identité | cœur → Keycloak (`core/app/jwks.py:19`, `core/app/compliance/identity_sync.py:42`) | HTTPS, client confidentiel | `CORE_OIDC_JWKS_URL` | jetons non vérifiables (401) ; synchro reportée à la minute suivante |
| Géocodage (BAN Géoplateforme par défaut) | cœur → `data.geopf.fr` (`core/app/geocoding/egress.py:15`) | garde SSRF + allowlist | `CORE_GEOCODING_URL`, `CORE_GEOCODING_EGRESS_ALLOWLIST` | 502 explicite (`core/app/geocoding/routes.py:51`) ; vide = désactivé |
| Itinéraires (Valhalla/OSRM, profil optionnel) | cœur → moteur de routage (`core/app/routing/client.py:60`) | garde SSRF, hôte de l'URL seul admis en interne | `CORE_ROUTING_URL` | 503 (`core/app/routing/routes.py:115`) |
| LLM du copilote | cœur → fournisseur (`core/app/copilot/egress.py:41`) | garde SSRF + allowlist, clé d'API au coffre | `CORE_LLM_API_URL`, `CORE_LLM_EGRESS_ALLOWLIST`, `CORE_LLM_ALLOW_PRIVATE_ENDPOINT` (fournisseur local) | tour en erreur, aucune donnée persistée |
| Plongements (recherche sémantique) | cœur → fournisseur (`core/app/search/egress.py:44`) | garde SSRF + allowlist | `CORE_EMBEDDING_API_URL`, `CORE_EMBEDDING_EGRESS_ALLOWLIST` | recherche plein texte seule |
| Moissonnage (STAC, ArcGIS, OWS, CSW, CKAN, udata, Records) | worker → catalogues tiers (`core/app/harvest/egress.py:23`) | garde SSRF + allowlist, réponse plafonnée | `CORE_HARVEST_EGRESS_ALLOWLIST` | collection moissonnée en dégradé, run en erreur |
| Connecteurs de pipeline (HTTP, SQL, S3/FTP, Mongo, AMQP…) | etl-worker → sources tierces (`core/app/pipelines/egress.py:22`) | garde SSRF + allowlist, secrets du coffre | `CORE_PIPELINES_EGRESS_ALLOWLIST` | nœud en erreur, run en échec |
| Alertes, webhooks sortants, SMTP | worker → récepteurs (`core/app/alerts/egress.py:18`, `core/app/secrets/smtp_send.py:25`) | garde SSRF + allowlist, signature HMAC | `CORE_ALERTS_EGRESS_ALLOWLIST` | outbox rejouée avec reprise |
| Fonds de carte et extensions | navigateur → fournisseurs de tuiles, origines d'extensions activées | CSP `connect-src`/`script-src`, SRI, iframe sandbox | `CORE_EXTENSIONS_TRUSTED_ORIGINS` | fond vierge ; extension non chargée |

## Classification des données

| Niveau | Données | Où |
|---|---|---|
| **Public** | items publiés et leurs métadonnées, catalogues STAC/DCAT/Records, tuiles et entités des collections publiques, pages `/public` | PostGIS, S3, réponses anonymes |
| **Interne** | métadonnées d'items privés, configurations (apps, cartes, pipelines), lignage, jobs et leurs journaux, métriques et traces OTel | PostGIS, S3, collecteur OTLP |
| **Confidentiel** | données personnelles (identifiant `sub`, courriel et nom issus du JWT, appartenance aux groupes), entités des collections privées et champs déclarés sensibles (`core/app/collections/models.py:76`), pièces jointes, journal d'audit, saisies hors ligne du navigateur (`shell/src/offline/db.ts`), contenu des tours de copilote envoyé au LLM | PostGIS, S3, IndexedDB, fournisseur LLM |
| **Secret** | clé maître du coffre, secrets du coffre (identifiants de connecteurs, SMTP, clés LLM), mots de passe des rôles PostgreSQL, secrets HMAC (liens de partage, jetons d'export, outils d'administration), clés d'API, jetons OIDC | `.env`/secret Kubernetes, coffre chiffré, mémoire du navigateur |

## Exigences par niveau

| Niveau | Accès | Chiffrement | Rétention | Journalisation |
|---|---|---|---|---|
| **Public** | anonyme en lecture, écriture sous `can()` | TLS en transit | jusqu'à dépublication | requêtes en journaux d'accès |
| **Interne** | porte unique `can()` (`core/app/sharing/authorization.py:101`), cloisonnement par `tenant_id` | TLS en transit ; au repos : responsabilité de l'hébergeur | jobs purgés après `CORE_JOBS_RETENTION_DAYS` (30 j) ; purge complète d'un tenant (`core/app/compliance/purge.py:121`) | écritures dans `audit_log` |
| **Confidentiel** | `can()` + RLS sous `rls_scope` (`core/app/features/rls.py:50`), champs sensibles masqués en lecture ; LLM désactivé par défaut | TLS en transit ; au repos : hébergeur ; URL S3 présignées de 15 à 60 min (`core/app/ingestion/storage.py:122`) | audit append-only chaîné, archivé puis supprimé après `CORE_AUDIT_RETENTION_DAYS` (0 = conservé, `core/app/compliance/jobs.py:141`) ; export et effacement RGPD ; stockage navigateur purgé à la déconnexion (écart REV-440) | `audit_log` (acteur, action, objet) ; politique de journalisation et données interdites en journaux : REV-429 |
| **Secret** | jamais renvoyé par l'API après création ; coffre lisible par le seul cœur | coffre AES-GCM (`core/app/secrets/crypto.py:44`) ; clés d'API stockées en SHA-256 (`core/app/apikeys/service.py:34`) ; jetons OIDC jamais persistés côté cœur | rotation de la clé maître (`docs/runbooks/2026-09-06-rotation-cle-secrets.md`) ; révocation immédiate des clés d'API | jamais journalisé ; scan de secrets gitleaks en CI (`.github/workflows/gitleaks.yml`) |

## Fonctions coûteuses et budgets de temps

Chaque fonction coûteuse a une borne côté serveur (délai, plafond, file) et un groupe du limiteur
(requêtes par 60 s et par appelant, `core/app/ratelimit/limiter.py:96`). Le délai client par
défaut du shell est 15 s (`shell/src/api/base.ts:22`) ; un traitement qui peut dépasser ce délai
doit être asynchrone (job en file `procrastinate`, sondage du résultat) ou porter un délai client
explicite supérieur à sa borne serveur.

| Fonction | Groupe (req/min) | Borne serveur | Délai client |
|---|---|---|---|
| SQL Lab `POST /v1/analytics/sql` | `sql` (10) | DuckDB en bac à sable : 10 s, 10 000 lignes, 512 Mo, 2 threads (`core/app/analytics/sql_sandbox.py:30`) | 15 s |
| Agrégats, profil, export d'agrégat `POST /v1/collections/{id}/aggregate\|profile\|export` | `analytics` (120) | DuckDB : `CORE_DUCKDB_STATEMENT_TIMEOUT_S` (30 s), `CORE_DUCKDB_MEMORY_LIMIT`, `CORE_DUCKDB_MAX_TEMP_SIZE` ; PostGIS : `CORE_DB_API_STATEMENT_TIMEOUT_MS` (60 s) | 65 s (agrégats et profil, `shell/src/api/base.ts`) ; export d'agrégat (blob) : 15 s, **reste** (REV-427) |
| Aperçu de pipeline `POST /v1/pipelines/{id}/preview` | `analytics` (120) | `CORE_PIPELINES_PREVIEW_TIMEOUT_S` (30 s) | 35 s (`PIPELINE_PREVIEW_TIMEOUT_MS`) |
| Exports de données et d'apps `/v1/export`, `/v1/collections/{id}/export/items`, `/v1/app-exports` | `jobs` (15) | asynchrone ; `CORE_EXPORT_SYNC_MAX`, `CORE_EXPORT_ITEMS_MAX`, `CORE_EXPORT_JOB_MAX`, `CORE_APPEXPORT_MAX_BYTES` ; job `running` repris en erreur après `CORE_EXPORT_RUNNING_TIMEOUT_MINUTES` (60 min, `core/app/job_timeouts.py:8`) | sondage |
| Exécution de pipeline | `webhook-trigger` (30) pour le déclenchement externe | asynchrone, sous-processus jetable : `CORE_PIPELINES_RUN_TIMEOUT_S` (6 h), `CORE_ETL_RUN_MEMORY_MB`, `CORE_ETL_KILL_GRACE_S` ; connecteurs : `CORE_PIPELINES_CONNECT_TIMEOUT_S`, `CORE_PIPELINES_QUERY_TIMEOUT_S`, `CORE_PIPELINES_CONNECTOR_MAX_ROWS`, `CORE_PIPELINES_BLOB_TIMEOUT_S` ; opération SQL : `CORE_SQL_EXECUTOR_TIMEOUT_S` (`core/app/pipelines/ops/database.py:25`) ; géométrie 60 s (`core/app/pipelines/ops/geometry.py:46`), raster 120 s (`core/app/pipelines/ops/raster_processing/base.py:40`) ; runs actifs par tenant : `CORE_QUOTA_MAX_ACTIVE_RUNS_PER_TENANT` | sondage |
| Rendu OWS (WMS, WFS, WMTS) et tuiles raster/terrain | `ogc-read` (600) | `CORE_DB_STATEMENT_TIMEOUT_MS` (60 s) sous `rls_scope` (`core/app/features/rls.py:53`) ; TiTiler 10 s | client SIG |
| Tuiles vecteur du cœur | `tiles` (3000) | agrégation jusqu'à `CORE_TILE_AGG_MAX_ZOOM`, cache `CORE_TILE_CACHE_BYTES`, `statement_timeout` | client cartographique |
| Lecture d'une config par item `GET /v1/configs/by-item/{id}`, `GET /v1/public/configs/by-item/{id}` | `config-read` (300) | `CORE_DB_API_STATEMENT_TIMEOUT_MS` | 15 s |
| Catalogues de découverte STAC, DCAT, Records | `discovery` (120) | `CORE_DB_API_STATEMENT_TIMEOUT_MS` ; transaction inactive coupée après `CORE_DB_API_IDLE_TX_TIMEOUT_MS` | client tiers |
| Calcul zonal `POST /v1/raster/{id}/zonal-stats` | `zonal` (10) | 20 s, 1 000 polygones, 2 calculs simultanés par process (`core/app/raster/zonal.py:22`) | 25 s (`ZONAL_TIMEOUT_MS`) |
| Conversion raster et terrain 3D | `jobs` (15) | asynchrone : `CORE_RASTER_CONVERSION_TIMEOUT_SECONDS`, `CORE_TERRAIN3D_CONVERSION_TIMEOUT_SECONDS` (900 s), plafonds de taille d'upload | sondage (5 min) |
| Géocodage `/v1/geocode`, `/batch`, `/reverse`, `/jobs` | `geocode` (60) | appel amont 10 s (`core/app/geocoding/egress.py:14`) ; lot volumineux en job asynchrone | 15 s |
| Import de référentiel `POST /v1/referentiels/*` | `referentiels` (5) | téléchargement 60 s au total, 30 s par lecture (`core/app/referentiels/service.py`), puis import dans la requête ; réessayer crée une seconde collection | 120 s (`REFERENTIEL_TIMEOUT_MS`) |
| Copilote et MCP `/v1/copilot/turn`, `/mcp` | `llm` (120) | appel LLM 30 s (`core/app/copilot/llm_provider.py:18`), tour 30 s (`core/app/copilot/routes.py:41`), `CORE_LLM_DAILY_TOKENS` | 35 s (`shell/src/api/domains/apps.ts:29`) |
| Itinéraires (REST, MCP, opérations de pipeline) | `routing` (100, par appel amont) | 15 s (`core/app/routing/client.py:37`) | 15 s |
| Moissonnage et requêtes ArcGIS en direct | `harvest` (10) | 10 s par appel amont, `CORE_HARVEST_MAX_RESPONSE_BYTES` ; moisson en job | 15 s |
| Création de collection vide | `collections_empty` (5) | DDL borné par `statement_timeout` | 15 s |
| Liens de partage et intégration `/embed` | `share-link` (60), `share-link-frame` (60) | lecture simple | 15 s |
| Soumission publique anonyme | `public-submit` (20) | preuve de travail, `CORE_PUBLIC_SUBMIT_TOKEN_HOURLY_LIMIT` par jeton | 120 s (`shell/src/api/domains/publicSubmit.ts:57`) |

Les traitements synchrones dont la borne serveur dépasse 15 s (agrégats et profil, aperçu de
pipeline, calcul zonal, import de référentiel) portent un délai client explicite, borne serveur
plus 5 s (constantes de `shell/src/api/base.ts`, gardées par `itemClient.timeouts.test.ts`). Reste
l'export d'agrégat en blob, encore au délai par défaut de 15 s (REV-427).
