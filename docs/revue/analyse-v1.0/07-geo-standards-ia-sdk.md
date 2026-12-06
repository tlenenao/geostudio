# 07 — Moteur géo, standards ouverts, interopérabilité, IA/MCP, SDK/extensions

Analyste : domaine 07, 2026-12-06, branche `analyse-v1.0` (@ `5bb44ab8`, v0.2.0). Lecture seule, aucune
suite lancée. Sources relues : `audit-2026-10-16/99-synthese.md`, `100-*`, `102-*`,
`concurrents/oss-geo.md`, `concurrents/tendances-ia.md`, spec `2026-10-19-couloir-c4-reliquats-specs-courtes.md`.

## 1. État des lieux mesuré

| Mesure | Valeur | Preuve |
|---|---|---|
| Code des surfaces du domaine (Python) | mcp 3 358 l. / 25 fichiers ; copilot 1 425 ; ows 1 552 ; raster 1 308 ; tileset3d 932 ; webhooks 929 ; stac 822 ; routing 535 ; dcat 397 ; extensions 340 | `wc -l core/app/<module>` |
| Classes de conformité déclarées | Features 1 (core, geojson), 2 (crs), 3 (filter, queryables, cql2-text basic/advanced-comparison/spatial/temporal), 4 (CRUD) ; Tiles 1 + TMS 2.0 (si `CORE_OWS_ENABLED`) ; Records 1 ; STAC API 1.0.0 (core, collections, ogcapi-features, item-search) | `core/app/features/routes.py:111-126,168-174`, `records/serializers.py:7-15`, `stac/serializers.py:9-15` |
| Services OWS | WMS 1.3.0 + 1.1.1 (GetMap/GetFeatureInfo/GetLegendGraphic), WMTS 1.0.0, WFS 2.0 lecture (3 opérations, 1 typeName) | `ows/wms_routes.py:272-283`, `ows/routes.py:162,219` |
| Validation de conformité externe | **0** : aucun TeamEngine/CITE, aucun validateur STAC, aucune SHACL DCAT-AP, XSD seulement pour les SLD et le WMS | grep `teamengine|ets-ogcapi|pystac|stac-validator` = 0 ; `xmlschema` dans `test_ows_wms.py`, `test_styles.py` |
| Surfaces géo derrière un flag **éteint par défaut** | 8 : OWS (WFS+Tiles), WMS/WMTS, raster, tileset3d, terrain3d, export, appexport, pipelines | `.env.example:233,308,318,328,333,374` ; `docker-compose.yml:404-414` ; `main.py:634-655` |
| OpenAPI committée | 179 chemins / 225 opérations, toutes taguées, `bearerAuth` présent, `info.version = 0.1.0` ; **absents** : `/v1/ows/*`, `/v1/tileMatrixSets`, `/v1/raster`, `/v1/pipelines` | `core/openapi.json` (lecture python) |
| Ruptures annoncées 0.1 → 0.2 | ≈ 10 « breaking » d'API (If-Match 428, PoW, ordre Tiles, STAC strict, crossFilter MCP, secrets blob/SMTP, `transform.qgis`…) | `CHANGELOG.md:12-40,149-195,346,464-472` |
| MCP | 44 outils (≈ 20 % des 225 opérations REST), 1 resource (`schema://app-config`), 2 prompts, annotations dérivées du registre | `docs/guides/mcp-outils.md` (généré) ; `mcp/tools/__init__.py:66` ; `mcp/tools/discovery.py:43,52` ; `mcp/tools/write_tools.py:46-71` |
| Copilote | 9 outils allowlistés, 6 itérations max, résultats d'outil tronqués à 8 000 car., pas de streaming, fournisseurs `openai`(-compatible) + `fake` | `copilot/tools_allowlist.py:14-26` ; `copilot/routes.py:33,53,311` ; `copilot/llm_provider.py:162-169` |
| Éval copilote hors ligne | 29 cas (19 SQL, 10 CEL) qui valident des **réponses scriptées** contre les garde-fous ; aucune tâche agentique bout-en-bout | `core/evals/copilot/cases.jsonl` ; `core/scripts/copilot_eval.py:1-50` |
| Webhooks sortants | 4 types d'événements : `item.created`, `item.updated`, `pipeline.run.finished`, `submission.pending` | `outbox/emit.py:18-23` |
| SDK | contrat DOM v1 (`SDK_VERSION = 1`), 7 lignes d'API React interne, exemple `examples/external-widget/` (manifest + `sdk.d.ts`), aucun paquet npm publié | `shell/src/builder/wc/WcHost.tsx:7,41-58` ; `shell/src/builder/sdk.ts` |
| Formats d'export de données | csv, xlsx, geojson, gpkg — **ni GeoParquet, ni FlatGeobuf, ni PMTiles** (alors que le lac est déjà en GeoParquet) | `dataexport/jobs.py:91,126` ; `analytics/export.py:37-43,124-163` |

Vérification des AUD connus (piège n°12) : **fermés dans le code** : AUD-041 (queryables + cql2-text),
042 (Tiles déclaré si monté), 043 (STAC `extra="forbid"`, `stac/routes.py:307`), 044 (`links`/`numberMatched`,
`collections/routes.py:643-649`), 045 (GetLegendGraphic + 1.1.1), 046 (tags + `securitySchemes`, mais version
figée), 048 (Records + ISO 19139, `records/`). **Toujours vrais** : AUD-056 côté MVT (aucun cache serveur),
AUD-091 côté MCP (scopes ignorés), AUD-108 (pas de sandbox, assumé `configs/extension_permissions.py:2-4`),
AUD-143 (PMTiles/FlatGeobuf export, FeatureServer), spec 0181 index déclaratifs (aucune table
`collection_indexes`, dernière migration `0180`).

## 2. Forces à préserver

1. **Une seule porte de lecture** (RLS + masquage GAP-22 + limites géographiques) réutilisée par MVT, OGC Tiles (délégation sans 2e SQL, `ows/routes.py:388-400`), WMS, WFS, STAC : rare chez les concurrents.
2. **OGC API Features Part 4 (écriture) + CQL2 paramétré** (`features/cql2.py`, aucune interpolation) : GeoServer ne l'implémente pas.
3. **MCP intégré au cœur, sous `can()`, audité avec origine/tour et hash d'arguments** (`mcp/tools/harness.py:67-93`), annotations read-only/destructive dérivées d'un registre unique.
4. **Copilote à écriture confirmée par jeton HMAC lié aux arguments** (`copilot/confirm_token.py:2-28`) et brouillons SQL/CEL jamais exécutés.
5. **Chaîne standards complète en Apache-2.0** : Features/Tiles/Records/STAC/DCAT-AP/ISO 19139/WMS/WMTS/WFS + BAN Géoplateforme + Valhalla, sans GeoServer.

## 3. Constats (classés valeur/effort)

| id | type | constat | preuve | impact | effort | v1.0 |
|---|---|---|---|---|---|---|
| GEO-01 | améliorer | **Conformité auto-déclarée, jamais testée** : 20+ classes OGC/STAC annoncées sans TeamEngine (ets-ogcapi-features10, ets-ogcapi-tiles10, WMS 1.3), sans validateur STAC ni SHACL DCAT-AP. Une classe annoncée et non conforme est pire qu'une classe absente (clients qui cassent). | `features/routes.py:111-126` ; grep CITE/pystac = 0 | critique | M | bloquant |
| GEO-02 | améliorer | **Le contrat public n'est pas publié en entier** : l'OpenAPI committée est générée flags éteints, donc WFS/Tiles/WMS/raster/pipelines n'ont aucun contrat documenté ; `info.version` reste `0.1.0` à la v0.2.0. Impossible de geler ce qui n'est pas décrit. | `core/openapi.json` (179 chemins, `/v1/ows/*` absent, version 0.1.0) | critique | S | bloquant |
| GEO-03 | enrichir | **Aucune politique de stabilité d'API** (ni ADR de versionnage, ni en-têtes `Deprecation`/`Sunset`, ni diff OpenAPI en CI) alors que 0.2.0 a cassé ≈ 10 points du contrat `/v1`. Poser `oasdiff breaking` en CI + ADR « contrat 1.0 ». | grep `Sunset|Deprecation:` = 0 dans `core/app` ; `docs/adr/` sans ADR de versionnage ; `CHANGELOG.md:12-195` | critique | S | bloquant |
| GEO-04 | enrichir | **Documents déclaratifs sans `schemaVersion` ni migrateur** (AppConfig, MapConfig, Dataset, Pipeline…). C'est LE contrat produit (règle d'archi n°2, généré par MCP/IA) : sans version, toute évolution post-1.0 casse les configs stockées et les agents. | grep `schemaVersion` = 0 dans `core/app` et `shell/src` | critique | M | bloquant |
| GEO-05 | améliorer | **MCP : scopes OAuth collectés mais jamais appliqués** ; un agent externe a tous les droits de l'utilisateur, y compris `set_sharing` (publication publique), `delete_secret`, `save_app_config`, sans confirmation (la confirmation HMAC n'existe que pour le copilote). Clés d'API de service inutilisables sur `/mcp` (JWT RS256 Keycloak seulement). AUD-091 côté MCP toujours ouvert. | `mcp/auth.py:33-46` (scopes stockés), aucun usage de `.scopes` dans `mcp/` ; `write_tools.py:46-48` | fort | M | bloquant |
| GEO-06 | améliorer | **Pas de cache serveur des tuiles MVT** : chaque tuile est recalculée (ETag/304 calculé *après* génération : économise la bande passante, pas le CPU) ; AUD-056 fermé seulement pour le proxy TiTiler. Face à GeoWebCache, c'est le premier écart de crédibilité perf. | `features/tiles.py:484-497` ; `100-reliquats-partiels.md` (056) | fort | M | bloquant |
| GEO-07 | améliorer | **Mesures de tuiles périmées** : l'échantillon par `hashtextextended` (AUD-055, 2026-10-18) remplace l'index scan sur PK mesuré à 4,9 ms (2026-10-16) ; le tri porte désormais sur toutes les lignes de l'enveloppe. Aucune mesure après le changement. | `features/tiles.py:121-139` ; `git log` 6d3ce8c6 vs `docs/revue/2026-10-16-mesures-rev283-1e6.md:10-12` | fort | S | bloquant |
| GEO-08 | améliorer | **Index d'attribut déclaratifs (spec 0181) non faits** : tout filtre CQL2/`/items` sur un champ non indexé = seq scan, borné par `statement_timeout` 15 s → erreurs à 10^6 lignes plutôt que lenteur. | spec `2026-10-19-couloir-c4…:31-38` ; `features/routes.py:108` (`READ_STATEMENT_TIMEOUT_MS`) ; aucune migration 0181 | fort | M | souhaitable |
| GEO-09 | enrichir | **Export GeoParquet / FlatGeobuf absent** alors que le lac est déjà en GeoParquet et que DuckDB/GDAL sont là : quick win d'interopérabilité (DuckDB `COPY … FORMAT PARQUET`, GDAL `FlatGeobuf`). | `dataexport/jobs.py:91,126` ; `analytics/export.py:37-43` | fort | S | souhaitable |
| GEO-10 | améliorer | **STAC détourné** : chaque entité vectorielle devient un Item STAC sans asset (`"assets": {}`), et les rasters COG hébergés (le cas d'usage naturel de STAC) n'apparaissent pas dans STAC. Un client STAC (QGIS, pystac, stac-browser) ne peut rien télécharger. | `stac/serializers.py:146-152` ; grep `raster|cog` dans `stac/` = 0 | fort | M | bloquant |
| GEO-11 | améliorer | **Surfaces de standards éteintes par défaut** (WFS/Tiles/WMS/WMTS/raster) : une instance « par défaut » n'est pas interopérable avec QGIS/ArcGIS Pro en WMS/WFS ; le choix « défaut sûr » doit devenir « défaut interopérable lecture, gardé par `can()` ». | `.env.example:328,333,374` ; `main.py:640-650` | fort | S | souhaitable |
| GEO-12 | améliorer | **Rendu WMS minimal** : Pillow sans antialiasing ni étiquettes, 2 000 entités/couche, 6 000/requête, troncature silencieuse au-delà. Acceptable pour « voir dans QGIS », pas pour remplacer GeoServer/QGIS Server en cartographie publiée. Le dire (frontière documentée) plutôt que le laisser supposer. | `ows/render.py:1-16` ; `ows/wms_routes.py:41-42,217-238` | moyen | S (doc) / L (moteur) | souhaitable |
| GEO-13 | enrichir | **Évaluation IA non agentique** : 29 cas qui valident des réponses scriptées contre les validateurs ; rien ne mesure qu'un agent réussit une tâche (« crée une app de saisie sur la collection X et partage-la au groupe Y ») ni la régression entre fournisseurs/modèles. Sans cela, « IA opérable » n'est pas une promesse vérifiable. | `core/evals/copilot/cases.jsonl` (29 l.) ; `copilot_eval.py:1-12` | fort | M | bloquant |
| GEO-14 | enrichir | **Schémas JSON des documents non exposés aux agents** : seule `schema://app-config` est une resource MCP ; MapConfig, Dataset, Pipeline, AlertRule, ReportSchedule n'ont pas de schéma lisible par l'agent, qui doit deviner puis essuyer des 422. | `mcp/tools/__init__.py:66` ; `schemas_routes.py:9-10` (une seule route) | fort | S | bloquant |
| GEO-15 | enrichir | **Parité MCP ≈ 20 %** : pas d'outil d'écriture d'entités (alors que Part 4 existe en REST), pas d'import/création de collection, pas d'export, pas de recherche STAC, pas de rendu de carte. Un agent ne peut pas boucler « données → carte → app » seul. | `docs/guides/mcp-outils.md` (44 outils) vs 225 opérations | fort | M | souhaitable |
| GEO-16 | enrichir | **Rendu de carte statique comme outil MCP** (`render_map` → PNG) : le moteur existe déjà (WMS GetMap Pillow, worker d'export) ; donne aux agents multimodaux la boucle « vérifier visuellement » — outil phare d'Esri Location Platform MCP. | `ows/render.py` ; `tendances-ia.md:14,55` | moyen | S | souhaitable |
| GEO-17 | améliorer | **Copilote sous-exploité** : 9 outils sur 44, monté seulement sur App Builder, SQL Lab et requête visuelle ; absent de l'éditeur de carte (symbologie, couches) et de l'éditeur de pipeline (NL → graphe, le plus fort levier face à FME). | `tools_allowlist.py:14-26` ; `shell/src/pages/{AppBuilderPage,SqlLabPage,VisualQueryWizardPage}.tsx` | fort | M | souhaitable |
| GEO-18 | améliorer | **Fournisseur LLM unique (openai-compatible)** : pas de client natif Anthropic/Mistral ni d'Ollama dédié ; tool-calling et erreurs dépendent des quirks de chaque endpoint « compatible ». AUD-106/149 partiellement. | `copilot/llm_provider.py:67-169` | moyen | M | souhaitable |
| GEO-19 | améliorer | **Copilote sans streaming** : jusqu'à 6 allers-retours LLM avant toute réponse visible ; latence perçue élevée. | `copilot/routes.py:33,311` ; grep `stream` = 0 | moyen | M | souhaitable |
| GEO-20 | améliorer | **SDK : pas de sandbox** : le custom element est inséré dans le DOM principal avec la session utilisateur, y compris sur `/embed`, `/sites`, `/public`. Pour ouvrir le SDK aux tiers (D5 « préversion »), il faut un mode iframe sandbox + `postMessage` (contrat v2) ; garder le mode in-DOM pour les extensions « de confiance ». | `WcHost.tsx:20-58` ; `extension_permissions.py:2-4` | fort | L | bloquant (si SDK ouvert en 1.0) / post-1.0 sinon |
| GEO-21 | enrichir | **SDK non distribué** : pas de paquet npm `@geostudio/sdk` (types + helpers Lit), seulement un `sdk.d.ts` d'exemple ; `shell/src/builder/sdk.ts` est l'API React interne. Un tiers ne peut pas dépendre d'une version. | `examples/external-widget/` ; `shell/src/builder/sdk.ts` (7 l.) | moyen | M | souhaitable |
| GEO-22 | enrichir | **Webhooks pauvres en événements** : 4 types, ni `item.deleted`/`item.published`, ni événement de changement d'entité (alors que le CDC existe), ni `alert.fired`. L'intégration sortante repose sur le sondage `/changes`. | `outbox/emit.py:18-23` | moyen | S | souhaitable |
| GEO-23 | optimiser | **Martin : service sans usage produit, connecté en propriétaire** (contourne RLS et masquage), auto-publication par défaut (aucune table configurée), exposé à tout rôle portant `settings.instance.manage` — que l'Administrateur **de tenant** possède. En multi-tenant, fuite inter-tenants possible ; en mono-tenant, contournement du masquage. Supprimer (ou réserver à un rôle d'instance). | `martin-config.yaml:8-14` ; `admin_tools/routes.py:50,105` ; `roles/privileges.py:76-97` ; `features/tiles.py:4` ; auto-publication = (nv) runtime | fort | S | bloquant |
| GEO-24 | améliorer | Lien `service-desc` du landing OGC typé `openapi+json;version=3.0` alors que le document est en 3.1.0 (un validateur CITE le relève). | `features/routes.py:144-148` ; commentaire `:113-114` ; `openapi.json` = 3.1.0 | faible | S | bloquant (avec GEO-01) |
| GEO-25 | enrichir | **cql2-json non supporté** (`filter-lang` ≠ `cql2-text` → 400), alors que STAC API filter et les clients JS l'utilisent ; STAC figé en 1.0.0 (1.1 disponible). | `features/routes.py:474-483` ; `stac/serializers.py:9` | moyen | M | souhaitable |
| GEO-26 | enrichir | **Un seul TMS (WebMercatorQuad)** : pas de grille WorldCRS84Quad ni Lambert-93 ; limite pour les SIG publics français (Géoplateforme, INSPIRE). | `ows/routes.py:42-43` ; `ows/wms.py:28` | moyen | M | post-1.0 |
| GEO-27 | enrichir | **PMTiles (export/hébergement statique)** absent : bloque l'export d'app autoporté sans serveur de tuiles et l'hébergement S3 pur ; levier coût fort. | `tendances-ia.md:51` ; grep `pmtiles` = 0 | moyen | M | post-1.0 |
| GEO-28 | enrichir | **WFS 2.0 lecture seule, 1 typeName** ; pas de WFS-T. Décision cohérente (écriture = OGC API Part 4, ADR 0018) : à **geler explicitement** comme frontière plutôt qu'à combler. | `ows/routes.py:162,219` | faible | S (doc) | souhaitable |
| GEO-29 | enrichir | **OGC API Processes absent** : les ~120 op de pipeline et le widget Analyse ne sont pas invocables par un client standard ; un mapping Processes ↔ `OPERATIONS` est naturel (registre déjà schématisé). | `pipelines/analysis_routes.py` ; `oss-geo.md:29` | moyen | L | post-1.0 |

## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine

| # | Porte go/no-go mesurable |
|---|---|
| P1 | **CITE vert** : TeamEngine `ets-ogcapi-features10` (+ Part 2/3 si déclarées), `ets-ogcapi-tiles10`, WMS 1.3.0 passent à 0 échec en CI sur une stack de référence ; toute classe non testée est retirée de `/conformance`. STAC : `stac-api-validator` 0 erreur ; DCAT-AP : SHACL 0 violation ; ISO 19139 : XSD 0 erreur, sur le seed de démo. |
| P2 | **Contrat gelé et outillé** : OpenAPI générée avec **tous** les flags allumés, versionnée `1.0.0`, `oasdiff breaking` bloquant en CI contre la 1.0 ; ADR de stabilité (SemVer, dépréciation ≥ 1 mineure avec `Deprecation`/`Sunset`). |
| P3 | **Documents versionnés** : chaque document déclaratif porte `schemaVersion` ; migrateur montant testé sur un corpus de configs 0.2 ; JSON Schema de chaque kind publié (REST + resource MCP). |
| P4 | **Tuiles à l'échelle** : à 10^6 entités, p95 < 250 ms tuile froide z0–z14 et < 30 ms tuile en cache, 50 req/s soutenues sans 503, mesure rejouable committée. |
| P5 | **IA opérable prouvée** : banc agentique ≥ 30 tâches bout-en-bout (données → carte → app → partage) ≥ 85 % de réussite sur 2 fournisseurs ; 100 % des écritures MCP auditées ; écritures destructives d'agents externes soumises à un scope `mcp:write` explicite. |
| P6 | **SDK** : soit gelé « préversion » hors contrat 1.0, soit mode iframe sandbox dont un test E2E de falsification prouve qu'une extension ne lit ni le jeton ni l'API hors `postMessage`. |

## 5. Ce qu'il faut supprimer ou geler avant 1.0

- **Supprimer Martin** (service, `martin-config.yaml`, entrée `/admin/martin`) : aucun usage produit, contournement RLS (GEO-23).
- **Retirer de `/conformance`** toute classe non validée par CITE à la date du gel (GEO-01) ; ne pas annoncer `temporal-functions`/`advanced-comparison-operators` sans test ETS.
- **Geler comme frontières documentées** : WFS = lecture seule (pas de WFS-T), WMS = rendu « aperçu » sans étiquettes, pas de FeatureServer (D10), pas de WCS. Les écrire dans un ADR « périmètre OGC 1.0 ».
- **Geler hors contrat 1.0** : contrat DOM SDK v1 (préversion), `create_sidecar_app`/desktop, op `experimental`, `/admin/titiler` brut.
- **Contrat 1.0 minimal à stabiliser** : `/v1/` Features (1/2/3/4) + Tiles + Records + STAC + DCAT + WMS/WMTS/WFS lecture, `/v1/items`, `/v1/configs` (avec `schemaVersion`), clés d'API, webhooks (format + signature v2), outils MCP en lecture + écritures annotées. Tout le reste reste marqué « interne ».

## 6. Questions produit pour Tanguy

1. **SDK en 1.0** : ouvert aux tiers (exige sandbox iframe, GEO-20, L) ou laissé en préversion hors contrat ?
2. **Défaut des standards** : allumer WFS/Tiles/WMS en lecture par défaut (GEO-11) — gardés par `can()`, donc rien de public sans partage public ?
3. **MCP pour agents externes** : écriture autorisée par défaut, ou scope `mcp:write` à consentir explicitement par l'utilisateur à l'enregistrement du client OAuth (GEO-05) ?
4. **Positionnement IA** : faire du copilote de **pipeline** (NL → graphe ETL) l'outil phare 1.0 face à FME, ou rester sur App Builder ? Le banc agentique (P5) en dépend.
5. **Certification OGC formelle** (marque « OGC Certified », payante) ou seulement « passe la CITE » auto-déclaré ?
6. **Fournisseurs LLM** : client natif pour lequel en premier (Anthropic, Mistral pour la souveraineté, Ollama local) ?
