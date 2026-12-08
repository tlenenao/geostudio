# CLAUDE.md — guide de travail GeoStudio

Ce dépôt est développé **exclusivement par Claude** (sessions successives), piloté
par Tanguy. Ce fichier est le point d'entrée de chaque session : il dit où est la
vérité, ce qui est décidé, et comment on travaille ici.

## Ce qu'est ce projet

GeoStudio : plateforme d'applications géospatiales open-source (Apache-2.0).
Produit = le shell React (catalogue, éditeur de cartes, **builder no-code
config-driven**) + un cœur Python qui remplace progressivement GeoNode.
Fork de `gis-project` créé le 2026-07-05 pour exécuter l'« option C »
(refonte par étranglement) ; l'historique git (198 commits SP-0x) est conservé.

## Documents de référence (ordre d'autorité)

1. **`docs/vision/2026-07-04-feuille-de-route-geostudio.md`** — LA référence :
   phasage SP-1→SP-20, périmètre exact du remplacement de GeoNode (= l'interface
   `ItemClient`), modèle de données du cœur v0, **40 arbitrages tranchés (§8)**,
   jalons M1–M16. Un arbitrage ne se rediscute pas en session ; s'il doit changer,
   on met à jour ce document explicitement.
2. `docs/vision/2026-07-04-comparatif-projet-actuel-vs-vision.md` — pourquoi
   l'option C, décisions produit (§9).
3. `docs/vision/2026-07-04-plateforme-webgis-nouvelle-generation.md` — vision
   long terme.
4. `docs/vision/2026-07-09-brainstorm-geostudio-analytics-platform.md` — vision
   analytics/BI/decision support (validée, déclinée en SP-14/SP-16 et A28–A30) :
   benchmark, architecture Datasets→Widgets, personas.
5. `docs/vision/2026-08-20-revue-projet-et-plan-daction.md` — revue de projet et
   plan d'action en **vagues** (0 à 6) : c'est ce document que citent les SP-20
   à SP-27 (« vague 3 », « chantier 4.4 »).
6. `docs/superpowers/specs/` + `plans/` — chaque SP a sa spec puis son plan datés.
7. `docs/superpowers/2026-08-27-historique-execution-continu.md` — **historique
   d'exécution détaillé** (extrait de ce fichier le 2026-08-27) : ce que chaque
   revue finale a trouvé, les décisions de scope, les déviations assumées, la
   liste complète des suivis non bloquants. À lire avant de rouvrir une surface
   déjà livrée.
8. `docs/archive/` — générations dépassées ; ne pas s'en inspirer sans lire la
   note d'archive.

## Décisions figées (ne pas re-débattre)

- Produit **open-source public**, licence **Apache-2.0**, nom **GeoStudio**.
- Cœur **Python/FastAPI** = `core/` (monolithe modulaire) ; **`tenant_id` et
  `audit_log` sur toute table/écriture dès la première migration** Alembic.
- Autorisation : tables maison, **une seule porte `can(user, action, object)`**.
- Groupes de partage gérés par le cœur (pas par Keycloak). Identité : OIDC
  délégué à Keycloak, jamais de mots de passe dans le cœur.
- API d'écriture des données : **OGC API Features dans le cœur** (sous-ensemble
  utile d'abord) ; RLS PostGIS sur les données métier à partir de SP-3.
- Jobs : **procrastinate** (file Postgres, pas de broker). Fichiers : S3 présigné.
- Expressions no-code : **CEL** (spike cel-js avant SP-5, repli JSONLogic).
- Formulaires : générés depuis le schéma des collections + overrides.
- SDK public : **Web Components (Lit) + pont React interne** — pas d'ouverture
  aux tiers avant ça ; le registre React actuel reste interne.
- Client TS du shell : types générés depuis l'OpenAPI du cœur.
- MCP : module du cœur, même process, permissions de l'utilisateur, audité.
- GeoNode/Superset/Redis : **sortis (jalon M1, 2026-07-09)** — retirés du
  compose et du code ; tout code de contenu passe par le cœur.
- Post-v0.1 (SP-10/SP-11/SP-12/SP-14/SP-16/SP-17 ; A27 amendé : OTel puis Lakehouse, ordre
  SP-12/SP-14/SP-16/SP-17 ensuite à arbitrer avant leur lancement) : observabilité **OTel + profil
  `grafana/otel-lgtm`** ; lakehouse **CDC par réplication logique (worker
  maison) → GeoParquet plat** (Iceberg différé), **DuckDB côté serveur** (API
  structurée pour les widgets, SQL read-only réservé aux analystes) ; **STAC
  natif dans le cœur** + export DCAT-AP + moissonnage par référencement
  (connecteurs : STAC → **ArcGIS FS** → GetCapabilities → CSW → CKAN) ; 3D
  **deck.gl Tile3DLayer + terrain raster-dem**, impression **Playwright en
  worker**.
- Analytics (brainstorm 2026-07-09 validé) : **datasets = objets de plateforme**
  (nouveau type d'item, pipeline déclaratif + métriques CEL, A28) — SP-14
  Analytics UX (requête visuelle, contexte global temps×emprise — emprise
  opt-in par dataset, A29 —, cross-filter, SQL Lab) et SP-16 alertes & rapports
  planifiés (exports secs CSV/XLSX, A30) ; bindings CEL généralisés + variables
  typées entrent au périmètre SP-5.

## Règles d'architecture non négociables

1. **`ItemClient` (`shell/src/api/itemClient.ts`) est le sas** : le shell ne parle
   jamais à un backend de catalogue autrement qu'à travers cette interface.
2. **Tout objet de plateforme est un document déclaratif schématisé** (AppConfig,
   MapConfig, bientôt collections/formulaires) — c'est ce qui rend le MCP et la
   génération IA possibles. Pas de logique cachée hors config.
3. Apps et dashboards = **un seul runtime** `AppRenderer(config, mode)` avec modes
   edit/preview/runtime. Pas de deuxième moteur.
4. Frontières de modules du cœur outillées (lint d'imports) dès SP-1a.

## Comment on travaille

- **Workflow superpowers** : brainstorm → spec (`docs/superpowers/specs/`) → plan
  (`docs/superpowers/plans/`) → exécution TDD → E2E → review. Fichiers datés
  `YYYY-MM-DD-spX…`.
- **TDD systématique** ; chaque feature visible a sa spec E2E Playwright. La
  suite E2E complète est le filet de la migration : elle est **entièrement
  verte** depuis le 2026-09-06 (166 passed / 4 skipped / **0 failed** à cette date ; `analytics-context.spec.ts`, signalé rouge le 2026-10-17, repasse 54/54 à `retries: 0` le 2026-12-06 (couloir ETL v0.4),
  commit `a320c317`). L'échec longtemps réputé « préexistant, cause non
  investiguée » (`e2e/pipeline-builder.spec.ts`, timeout sur le bouton
  « Exécuter ») est diagnostiqué et corrigé : le test ne mockait jamais
  `GET /configs/by-item/pipe-1`, le handler générique de `mocks.ts`
  répondait une config `kind: "app"`, `getPipelineConfig` levait, React
  Query réessayait, la page restait sur « Chargement… ». **Il n'y a donc
  plus d'échec E2E « connu » à qui imputer une régression : tout rouge est
  désormais réel.**
- Exécution en **subagent-driven-development** : une revue par tâche **et** une
  revue finale de branche, systématiquement — ce ne sont pas les mêmes défauts
  (cf. `## Pièges récurrents`).
- Commits **conventional** (`feat(shell): …`, `fix(core): …`), petits, un sujet.
- Docs et messages utilisateur en **français** ; code/identifiants en anglais.
- Branche de travail : **`dev` uniquement, en local** (décision 2026-09-06,
  après la découverte qu'un `main` local resté figé depuis avant la
  réécriture d'historique de SP-45 divergeait de `origin/main` sur ~2000
  commits — un artefact sans valeur, jamais un état à préserver). Ne pas
  créer ni conserver de branche `main` locale. Promotion vers `main` = **PR
  GitHub `origin/dev` → `origin/main`** (`git push origin dev` puis
  `gh pr create --base main --head dev`), jamais un merge local suivi d'un
  push direct sur `main`. Les worktrees/branches de travail éphémères
  (`.claude/worktrees/agent-*`, branches de reprise) sont supprimés dès leur
  fusion dans `dev` — ne pas laisser le dépôt accumuler des dizaines de
  worktrees/branches orphelins (piège vécu le 2026-09-06 : 29 worktrees et
  autant de branches locales périmées retrouvés en une seule session,
  certains avec des fichiers root-owned laissés par des conteneurs Docker,
  supprimables seulement avec confirmation explicite).
- **À la clôture d'un SP** : une ligne dans `### Livré` ci-dessous, et l'entrée
  détaillée dans `docs/superpowers/2026-08-27-historique-execution-continu.md`
  (pas de récit long dans ce fichier — il est chargé à chaque session).
  **Obligatoire dans le même geste, jamais différé** : mettre à jour l'état
  des `GAP-nn` concernés dans `docs/revue/2026-09-04-analyse-gaps.md` (ouvert
  → fermé, référence à la SP), et **régénérer le bilan de fonctionnalités** —
  `cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write` —
  après avoir ajouté à `docs/revue/inventaire-fonctionnalites.jsonl` toute
  surface nouvellement livrée (route REST, outil MCP, route shell). La CI
  refuse une surface non inventoriée (`core/tests/test_feature_inventory.py`) :
  ce n'est plus une discipline, c'est une porte. La matrice datée
  `2026-09-04-matrice-fonctionnalites.md` est **gelée** et ne se met plus à jour.
  Raison (piège n°12, vécu le 2026-09-06) : ces deux documents sont restés des
  mois sans être retouchés pendant que 17 SP fermaient des dizaines de gaps
  qu'ils décrivent — le récit de `### Livré` était correct, mais ces deux
  documents-là, non consultés, avaient dérivé au point de contredire le code
  réel (`backlog.md` gardait 8 entrées `ouvert` déjà fermées). Ne pas laisser
  ces documents rejouer ce piège.

## Commandes

```bash
# shell (d'abord, car commitlint en dépend)
cd shell && npm ci
npm run test         # Vitest ; doit être entièrement vert, couverture ≥ seuil
                     # (shell/.coverage-threshold)
npm run e2e          # Playwright (VITE_AUTH_MODE=mock) ; doit être
                     # entièrement vert (voir CI sinon)
                     # e2e-oidc/ : suite séparée contre un vrai Keycloak (SP-26)
npm run build        # tsc --noEmit + vite build ; filet de taille de bundle :
                     # node scripts/check-bundle-size.mjs
                     # dist/.vite/manifest.json .bundle-size-threshold

# pre-commit (une fois par poste de travail, après npm ci)
# Note : commitlint dépend de shell/node_modules, donc cd shell && npm ci doit être exécuté d'abord
# `pip install pre-commit` échoue ici (`pip`/`pip3` absents du PATH, pas seulement
# PEP 668 externally-managed-environment).
# `uvx pre-commit` "marche" mais pose des hooks git qui pointent vers un
# binaire dans le cache uv (chemin volatile) : un `uv cache prune` casse
# alors tout commit jusqu'à réinstallation. `uv tool install` dépose un
# binaire persistant sur le PATH (~/.local/bin), hooks git stables.
uv tool install pre-commit
pre-commit install --hook-type pre-commit --hook-type commit-msg

# cœur
cd core && uv sync
uv run pytest        # doit être entièrement vert, couverture ≥ seuil
                     # (.coverage-threshold). CORE_TEST_DATABASE_URL doit
                     # pointer un postgis-test réel, sinon ~185 tests marqués
                     # postgis skippent SILENCIEUSEMENT (piège SP-43). Ce
                     # conteneur n'est PAS tracké par Alembic — après une
                     # migration qui ajoute des colonnes, ALTER TABLE manuel
                     # nécessaire, sinon échecs UndefinedColumn en cascade
                     # sans rapport avec le code sous revue (piège SP-42).
                     # 2-3 sessions concurrentes sur le même postgis-test partagé
                     # produisent des collisions (UniqueViolation, DuplicateTable)
                     # sans rapport avec le code sous revue — rejouer en isolation
                     # avant de s'imputer une régression (piège SP-49). 2 échecs
                     # INTERMITTENTS déjà documentés, à vérifier avant de
                     # s'imputer une régression : test_features_rls.py::
                     # test_scope_preserves_original_sql_error ;
                     # test_deployability.py::test_every_compose_substitution_is_documented.

# portes de qualité (mêmes invocations qu'en CI — cf. .github/workflows/ci.yml)
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py app/jobs/enqueue.py app/settings.py app/error_codes.py app/clock.py app/items app/sharing
uv run lint-imports                      # contrat de couches (40 entrées)
uv run python scripts/check_coverage.py coverage.xml .coverage-threshold   # 85
cd ../shell
npm run lint && npm run format:check
node scripts/check-coverage.mjs coverage/coverage-summary.json \
  .coverage-threshold                    # seuil = shell/.coverage-threshold ; nettoyer dist/ + dist-export/ avant
uvx pre-commit run --all-files           # 8 hooks (commitlint ne sort qu'au commit)

# régénérer la spec OpenAPI + les types TS — À FAIRE dès qu'une route ou un
# modèle change (classe d'oubli n°1 du dépôt). La commande nue échoue en
# ModuleNotFoundError: app ; il faut l'incantation d'api-types-drift :
cd core && PYTHONPATH=. \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types     # → src/api/generated/core-schema.d.ts

# régénérer le bilan de fonctionnalités (SP-61) — À FAIRE à la clôture de
# tout SP qui livre une surface nouvelle (route REST, outil MCP, route
# shell), après l'avoir ajoutée à docs/revue/inventaire-fonctionnalites.jsonl.
# La commande nue échoue en ModuleNotFoundError: scripts — il faut PYTHONPATH=. :
cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write
# --check (sans --write) est la porte CI : sort en erreur si une surface
# n'est pas inventoriée ou si la santé médiane passe sous le plancher mesuré
# (core/scripts/feature_health_thresholds.json). La fraîcheur des rendus
# committés n'est plus bloquante (plus de commit bot ni de diff sur la PR) :
# le job CI publie le bilan frais en artefact `bilan-fonctionnalites` et
# avertit si le snapshot committé est périmé — le régénérer à la clôture d'un SP.
# --check-snapshot applique les mêmes planchers au dernier instantané committé
# (historique-sante.jsonl), sans artefact de couverture local ; il échoue aussi
# si une fonctionnalité inventoriée n'a pas de santé dans le journal.
# Rejeu sur stack réelle : scripts/replay/run.sh (runbook docs/runbooks/2026-10-04-*).

# garde-fou de taille CLAUDE.md (§ Livré) — câblé en pre-commit et en CI
python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold

# stack
docker compose up -d # nécessite .env (cf. .env.example) ; 14 services par
                     # défaut (postgis, db-init, pgbouncer, minio, minio-data-init,
                     # core, worker, etl-worker, cdc-worker, csp-dynamic-conf-init,
                     # keycloak, keycloak-db-check, shell, traefik) + 5 derrière un profil :
                     # export (export-worker), appexport
                     # (appexport-runtime-builder), observability
                     # (otel-lgtm, postgres-exporter), raster (titiler).
                     # Base sur images publiées (GEOSTUDIO_VERSION) ; depuis
                     # les sources : COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
```

## Feuille de route (état d'avancement)

Chaque SP a sa spec dans `docs/superpowers/specs/` et son plan dans
`docs/superpowers/plans/`.

### Livré

**Règle non négociable, sans exception : une ligne par chantier ci-dessous,
jamais plus.** Tout récit d'exécution — revue finale, défauts trouvés,
déviations de plan, décisions de scope, chiffres de suite de tests — va
exclusivement dans `docs/superpowers/2026-08-27-historique-execution-continu.md`
(archive continue, croît à chaque SP) : à lire avant de reprendre un chantier
ouvert ou de rouvrir une surface déjà livrée. Ne jamais coller un paragraphe
long ici — ce fichier est chargé à chaque session ; cette règle existait déjà
en prose avant le nettoyage du 2026-09-17 et a été ignorée pendant ~35 SP
d'affilée — voir `scripts/check_claude_md_size.py` (§ Commandes) pour le
garde-fou posé depuis.

- **SP-0** — shell (catalogue, partage/publication, éditeur de carte, builder) +
  cœur (configs versionnées + rollback). Renommage `→core/` (A14).
- **SP-1** (a→d) — socle du cœur : auth JWT OIDC + mock, tenants/audit_log,
  lint de frontières, module `items`, partage/publication (`can()`), shell
  basculé sur `CoreItemClient`, realm Keycloak. **Jalon M1 (GeoNode-free)**.
- **SP-2** (a+b) — MCP v0 (`/mcp` OAuth 2.1+PKCE) + 7 outils + schéma JSON
  `AppConfig`. **Jalon M2 (AI-operable)**.
- **SP-3** — registre de collections, rôle admin, RLS par collection, OGC API
  Features Part 1+4, shell lisant ses couches depuis le cœur.
- **SP-4** — formulaires dans le builder (widget Formulaire, édition depuis la
  sélection carte/table, `canWrite` par utilisateur).
- **SP-5** — moteur CEL : `visibleWhen`, colonnes calculées, actions
  composées, bindings généralisés + variables typées.
- **SP-6** — jobs procrastinate + ingestion GeoJSON/CSV/GeoPackage/Shapefile,
  `feature_count`. **Jalon M4** (GPKG 50k → carte).
- **SP-7** — recherche sémantique (pgvector, RRF trigram+vecteur) + MCP v1.
- **SP-8** — SDK widgets Web Components (contrat, `WidgetHost`, registre
  d'extensions + chargement dynamique ES). **Jalon M5 (SDK ouvrable)**.
- **SP-9** (6 sous-parties) — durcissement produit public v0.1 : gestion
  collections, gouvernance légale, CI publique/release, install/secrets,
  sécurité minimale, démo lecture seule.
- **SP-10** — OTel sur cœur/worker + observabilité packagée (profil
  `observability`, dashboards Grafana + SLO).
- **SP-11** — lakehouse : CDC→GeoParquet (réplication logique), compaction,
  module DuckDB (`POST /collections/{id}/aggregate`), SQL analyste sandboxé.
- **Storytelling** — mode narratif `story` sur `PageManager`.
- **SP-12** (a→g) — fédération STAC/DCAT : API STAC native, export DCAT-AP,
  moteur de moissonnage + 5 connecteurs (STAC, ArcGIS FS, GetCapabilities
  WMS/WFS/WMTS, CSW/OGC Records, CKAN), garde d'egress SSRF. **A22 complet**.
- **SP-13** — Portails & Sites : `/sites/{slug}`, widgets de contenu, fiche
  dataset + téléchargement. **Jalon M13**.
- **SP-14** (l/m/n/o) — MCP analytique, Bookmarks (5e kind), cross-filter
  inter-datasets, requête visuelle no-code Filtrer→Joindre→Résumer.
  **Jalon M11, SP-14 clos**.
- **SP-15** (a/c/d/e/f/g/h) — pipeline no-code (A39 phases 1+2) : socle
  headless (`kind="pipeline"`, runtime DuckDB, file `etl`,
  `CORE_ETL_ENABLED`), `transform.qgis` en sidecar isolé (allowlist 50 ids),
  coffre de secrets AES-GCM, `reader.connector.rest/postgres` (dlt, garde
  SSRF dédiée), canvas DAG, planification cron. Jalon M14 débloqué depuis par
  **SP-44** (cf. `### Livré` plus bas).
- **SP-16** (a+b) — exports secs CSV/XLSX/GeoJSON/GPKG ; `AlertRule` (8e
  kind, webhook/email sur transition d'état seulement). **Jalon M12** sous
  périmètre resserré — pas de SP-16c.
- **SP-17** (a+b) — worker d'export Playwright + `printLayout` déclarative
  (`CORE_EXPORT_ENABLED`) ; `ReportSchedule` (9e kind) : Bookmark rendu en
  PDF sur cron.
- **3D** — rendu (`kind: "tiles3d"` deck.gl + `MapConfig.terrain`
  raster-dem), puis hébergement de tilesets uploadés (zip S3 jamais extrait,
  proxy authentifié, `CORE_TILESET3D_ENABLED`).
- **SP-18** (a/b/c) — export d'apps : Statique, Connecté (CORS étroit),
  Autoporté (conteneur + snapshot GeoParquet). **Jalon M15**.
- **SP-19** — undo/redo général du builder (`useUndoableDraft`, pile de 50,
  coalescing 400 ms).
- **SP-20** — copilote IA dans le builder : 8 outils MCP allowlistés
  (`core/app/copilot/tools_allowlist.py` : lecture/recherche, `create_item`/
  `create_form_app`, `generate_sql_query`/`generate_visual_query`) en
  loopback HTTP réel sur `/mcp`, derrière `CORE_LLM_PROVIDER`. **Jalon
  M16**. Garde d'egress sur l'appel LLM posée par SP-45 (`REV-096` clos).
- **Release v0.1.0** — huit images `ghcr.io/tlenenao/geostudio-*` publiées,
  plus aucun `:latest` dans le compose de production résolu.
- **SP-21** — déployabilité : garde-fou `core/tests/test_deployability.py`,
  healthchecks sur 7 services, notices GPL/AGPL embarquées.
- **SP-22** — filet qualité statique : ruff, contrat de couches (40
  entrées), ESLint+Prettier, `mypy --strict` (4 modules), seuils de
  couverture non régressifs, pre-commit + commitlint, CodeQL/gitleaks/
  Trivy/SBOM/Dependabot.
- **SP-23** — agrégats manquants (countDistinct/median/percentile/stddev), 6
  grains temporels, catalogue à 12 types visibles, historique de versions
  (`ConfigHistoryPanel`) sur les cinq éditeurs.
- **SP-24** — carte interrogeable : popups (`PopupConfig`, gabarit CEL) +
  tuiles vectorielles servies par le cœur (`ST_AsMVT` sous `rls_scope`+
  `can()`, plafond 5000 lignes) ; route publique Martin retirée.
- **SP-25** — symbologie déclarative (catégoriel/continu/classé) partagée
  entre l'éditeur de carte et le widget carte.
- **SP-26** — durcissement pré-v0.1 : conteneurs non-root,
  `CORE_AUTH_MODE=mock` refusé hors `CORE_ENV=development`, erreurs RFC
  7807, rate limiting différencié, CSP/Permissions-Policy Report-Only,
  suite E2E sur OIDC réel (`shell/e2e-oidc/`).
- **SP-27** (20 tâches) — symbologie avancée de la carte : contour
  data-driven, opacité, icônes catégorielles (bibliothèque tenant-scoped),
  étiquettes CEL multi-champs, outil de mesure/croquis — éditeur et widget
  carte.
- **SP-28** — symbologie des couches `feature` (URL GeoJSON) :
  `LayerSymbologyEditor`/`LayerPopupEditor` ne retournent plus `null` sans
  `collectionId` ; `LayerPicker` gagne l'ajout par URL GeoJSON.
- **SP-29a** — fondation de la refonte UI (triptyque) : `decide()` extraite
  de `can()`, `ItemRead.permissions` calculé par le cœur, `capabilities.ts`
  (9 domaines dérivés du profil), i18n français seul, `styles/tokens.css`
  (contrat testé), Radix UI retenu pour SP-29b.
- **SP-29b** — kit ~40 primitives UI headless (Radix + tokens) sous
  `shell/src/ui/kit/`, additif à `ui/*` (intouchés), galerie interne
  `/internal/kit-gallery`.
- **SP-30** (a→l, 9 familles + chrome, spec
  `2026-08-29-refonte-ui-triptyque-design.md`) — bascule de tout le shell
  sur `TriptychLayout` : Cartes, Données, Apps & sites, Automatisation
  (Pipelines/Rapports/Requête visuelle), Analytique (SQL Lab),
  Administration (Extensions/Harvest/Collections), et le chrome
  (`ImportFileButton`/`NewItemButton`/`Tileset3DUploadButton` sur
  `ui/kit/Drawer`). Clôturé par **SP-33**.

**Jalons atteints : M1, M2, M4, M5, M11, M12, M13, M14, M15, M16.** M14
débloqué par SP-44 (cf. `### Livré` ci-dessus, `REV-095` clos).

- **SP-31** — rôles à privilèges : 18 privilèges catalogués
  (`app/roles/privileges.py`), 4 rôles prédéfinis immuables par tenant
  (Administrateur/Créateur/Analyste/Lecteur) + rôles sur mesure,
  `User.role_id` remplace `is_analyst` (`is_admin` survit, synchronisé par
  la logique de rôle), `RequirePrivilege` remplace `RequireRole`. **2 des 18
  privilèges (`automation.secrets.manage`, `tasks.view_all`) ne gardaient
  encore aucune route** — 8 des 10 trouvés par SP-42 ont été refermés
  pendant cette même revue ; les 2 restants (`REV-097`) fermés par **SP-47**
  (cf. `### Livré` plus bas).
- **SP-32** — passerelle `/admin/martin`, `/admin/titiler`, `/admin/grafana` :
  jeton de lancement HMAC (60s, non révocable) → cookie
  `gs_admin_session` (HttpOnly/Secure/SameSite=Strict, premier cookie du
  dépôt) → `forwardAuth` Traefik.
- **SP-33** — `TriptychLayout` : plancher CSS de 360px sur la colonne
  centrale, seuil étroit/large `NARROW_QUERY` relevé à 899px. Clôt SP-30.
- **SP-34** — tokens sémantiques sur `shell/src/map/*` (8 fichiers :
  `LayersPanel`, `MapSymbologyEditor`, `PopupEditor`, superpositions carte…)
  — plus de couleur Tailwind brute hors ambiance.
- **SP-35** — cohérence privilège/`is_admin` : 4 sites migrés de
  `user.is_admin` vers `has_privilege`/`require_privilege`
  (`list_visible_collections`, `CollectionPermissions` read/delete + les
  sous-ressources schema/sharing, `list_extensions`, `admin_tools`).
- **SP-36** — `LayersPanel` : `flex-wrap` sur le `<li>` de couche, le titre
  ne s'écrase plus à largeur nulle.
- **SP-37** — `LayersPanel`/`PopupEditor`/`MapSymbologyEditor` : deux
  offenseurs de largeur (ligne d'ajout de champ, input file d'icône)
  corrigés — la colonne `browse` à 900px ne clippe plus. Clôt le lot
  « Carte » ouvert depuis SP-28.
- **SP-38** — `UsersAdminPage` (`/admin/users`) : sélecteur de rôle par
  ligne, recherche (`GET /users?q=`), pagination.
- **SP-39** — notifications in-app : domaine `app/notifications/` (routes
  inconditionnelles, sans flag), écriture best-effort dans un `try/except`
  **séparé** de celui qui committe le statut du job (patron à respecter
  pour toute future tâche procrastinate), `NotificationBell` dans `TopBar`
  (sondage 45s).
- **SP-40** — pièces jointes sur une entité : domaine `app/attachments/`
  (entre `features` et `collections` dans le contrat de couches), upload
  S3 présigné, lecture en proxy authentifié (`tenant_id` résolu via la
  collection, jamais via l'utilisateur), `MAX_ATTACHMENT_BYTES` 25 Mo,
  popup carte + MCP `list_attachments`. **Piège : `ST_AsMVT(...,
  feature_id_name)` retire une PK entière de `properties` vers `feature.id`
  top-level — tout code qui lit un fid MVT doit lire les deux
  (`f.id ?? properties[pkColumn]`).**
- **SP-41** — licence/métadonnées ouvertes DCAT-AP+STAC par collection (10
  champs), licence/langue par item (2 champs) ; module `app/catalog/`
  (catalogues curatés, zéro dépendance), migration 0033.
- **SP-42** — revue globale du dépôt : matrice de fonctionnalités, analyse de
  79 gaps (`GAP-nn`), backlog unique (173 `REV-nnn`), rapport de revue,
  feuille de route révisée, spec SP-43.
- **SP-44** — débloque le jalon **M14** (GAP-01) : les 5 tests
  `@pytest.mark.qgis` exécutés pour la première fois contre un sidecar réel
  trouvent et corrigent 2 défauts de production jamais vus (`_lock_down()`
  bloquait `transform.qgis`, `fid` GeoPackage non filtré). Câblage CI
  (`core-qgis`) ajouté ensuite.
- **SP-43** — ferme 6 classes de duplication mécanique (registre de
  privilège, comparateur modèle↔Alembic, fixtures E2E, module de job
  partagé, ARIA) puis découpe les 3 fichiers les plus mélangés du dépôt
  (`itemClient.ts`, `mcp/tools.py`, `pipelines/runtime.py`) en domaines,
  avec 3 couches de service REST↔MCP partagées pour la première fois.
- **SP-47** — ferme `REV-097` (2 privilèges sans route) et `GAP-71`/`GAP-28` :
  `require_any_privilege`, garde OR sur `/secrets`, nouveau domaine
  `app/usage/` en lecture seule sur `audit_log`, `UsagePage` sur `/tasks`.
- **SP-49** — ferme GAP-56/63/64/76 : index manquants, batching des
  balayages cron, N+1 fermés sur `GET /harvest/*`, reprise périodique des
  jobs appexport/ingestion, sondes de healthcheck worker/export-worker/
  qgis-worker.
- **SP-46** — découvrabilité : ferme GAP-30/32/39/67, quatre écrans gardés
  côté serveur mais invisibles côté UI deviennent atteignables par un lien
  réel.
- **SP-45** — durcissement sécurité immédiat : garde d'egress SSRF sur
  l'appel LLM du copilote (GAP-02), retrait de `MARTIN_SECRET` inutilisé,
  rate-limit sur `POST /collections/empty`, purge d'historique git d'une
  clé `age` de test, réglages de sécurité GitHub activés.
- **SP-52** — 5 manques d'UX du builder d'App : suppression de
  widget/variable avec purge de câblage `ActionsPanel`, `setFilter` du
  copilote fusionne au lieu de remplacer, contenu réel de l'onglet actif
  sur le canevas, éditeur d'enregistrements JSON pour sources Statique,
  widget `variableInput`.
- **SP-56** — formats d'import manquants (GAP-09, GAP-29 partiel) : XLSX,
  KML/KMZ, GeoParquet.
- **SP-55** — catalogue : tri/facettes/recherche spatiale/SEO
  (GAP-05/06/07) : `sort`/`owner`/`keyword`/`GET /items/facets`, emprise
  spatiale persistée + filtre `bbox`, `sitemap.xml`/`robots.txt`/aperçu
  social côté serveur.
- **SP-58** — conformité RGPD : quotas de stockage par tenant,
  anonymisation d'utilisateur (RGPD Art. 17), `purge_tenant` (suppression
  irréversible complète, 27 tables), privilège `compliance.manage` exclu
  même de l'Administrateur.
- **SP-51** — parité carte App Builder / éditeur autonome : outils de
  mesure/croquis, opacité raster, basemap/terrain/caméra sur le widget
  carte, éditeur JSON avancé pour `layer.paint`, UI d'auteur pour une
  couche `deck`.
- **SP-54** — surfaces API shell (`ItemClient`) + partage avancé : schéma
  `AppConfig` factorisé, cache dataset TTL, recherche de
  collections/groupes côté MCP, `geomIntersects` sur `query_features`,
  liens de partage à échéance (`share_link`).
- **SP-59** — exploitation : rotation des secrets (atomique en 2 passes) +
  restauration scriptée (`deploy/backup/restore.sh`) ; trouvaille : 2 des 7
  buckets MinIO jamais reportés côté restauration, corrigé.
- **SP-48** — bascule de la CSP en enforcing sur img-src/connect-src
  (allowlist calculée dynamiquement, poussée à Traefik) ; `script-src` pour
  les widgets d'extension tiers reste une question produit ouverte.
- **SP-50** — robustesse des surfaces publiques de fédération
  (GAP-57/59/60/62) : pagination `/collections`/STAC/DCAT/historiques,
  plafond de taille sur l'egress de moissonnage, collection cassée ne fait
  plus échouer tout `/stac/collections`.
- **SP-60** — performance frontend & filets de test (GAP-68/69) : boucles
  de sondage annulées au démontage, découpage du bundle par route
  (`lazy()`), filet de non-régression sur la taille du bundle.
- **SP-57b** — ferme GAP-14 (contrat d'API `/v1/`, ADR rétroactifs,
  gabarits GitHub) : les 33 routeurs du cœur passent sous `/v1/` (health et
  `/mcp` exclus).
- **SP-57a** — i18n complète (1343 clés, détecteur de couverture câblé en
  CI) + audit d'accessibilité (axe-core sur 9 pages).
- **SP-53** — Automatisation : complète les éditeurs (secrets, moissonnage,
  alertes) + déclenchement de pipeline par webhook entrant
  (`PipelineWebhookToken`).
- **GAP-62 (reste) + GAP-15 (volet 1)** — `GET /dcat/datasets/{id}` dégrade
  sur collection cassée ; `core/app/sql_ident.py` factorise le quoting
  d'identifiant dupliqué sur 11 fichiers.
- **SP-61** — remplace la matrice de fonctionnalités écrite à la main par
  une commande rejouable (`feature_health_cli.py`) : santé 0-100 pondérée
  par fonctionnalité, CI refuse toute surface non inventoriée.
- **GAP-16** — connecteur entrepôt cloud analytique `reader.connector.snowflake`.
- **SP-62** — ferme GAP-17 (génération de requête en langage naturel avec
  revue humaine) : outils MCP `generate_sql_query`/`generate_visual_query`,
  copilote monté sur SQL Lab et la requête visuelle ; le brouillon généré
  n'est jamais exécuté ni écrit automatiquement.
- **GAP-29 (reste)** — 6 formats d'import supplémentaires (Excel
  multi-feuilles, Parquet non-géo, JSON Lines, CSV/WKT, GML/INSPIRE, XML
  générique) ; reste `Partiel` (positionnement produit face au marché non
  tranché).
- **GAP-19** — SDK d'embedding App/Dashboard : route publique
  `/embed/:token`, portée du lien de partage recoupée avec les droits
  réels de son créateur (contournement de `can()` trouvé et corrigé en
  revue finale), exemption `X-Frame-Options` dédiée.
- **GAP-22** — sécurité au niveau colonne : masquage de champ sensible par
  collection sur les 3 mécanismes de lecture (RLS Postgres par colonne,
  exclusion de la matérialisation DuckDB) ; revue finale a trouvé et
  corrigé 1 Critical (routes STAC non masquées).
- **`priorite-moyenne-sante-90`** — fait passer 32 des 33 fonctionnalités
  `priorite: "moyenne"` du bilan au-dessus de 90 de santé, plancher
  verrouillé en CI.
- **OperationContract** — remplace, pour les 19 op de pipeline déjà
  livrées, 5 structures parallèles par un registre unique `OPERATIONS`
  (schéma/moteur/licence/modèle d'exécution/compilateur/SRID).
- **IPC d'échange DuckDB↔Arrow** — pose le seam d'échange DuckDB↔futurs
  moteurs natifs (`app/pipelines/exchange.py`), non consommé par aucun
  moteur réel à ce stade.
- **Portage arm64 multi-arch** — `deploy/postgis` rebasé sur
  `postgres:16-bookworm` (multi-arch, + initdb restaurant `postgis`,
  perdu au rebasage puis corrigé en revue finale) ; `deploy/titiler`
  (nouveau) rapatrie la recette officielle 0.18.4 au lieu de l'image
  tierce mono-arch ; `deploy/backup` télécharge `mc` par arch cible
  depuis les GitHub Releases AGPL de `minio/mc` (`dl.min.io` mort,
  `curl -f` durci) ; `release.yml` publie 8/9 images en
  `linux/amd64,linux/arm64` (qgis-worker exclu, base mono-arch) derrière
  une nouvelle porte de tests native arm64 (`test-gate-arm64`, jamais
  sous QEMU). Détail complet (revue finale : 1 Critical + 1 Important
  trouvés et corrigés) dans l'archive.
- **Provisioning OCI** — module OpenTofu `deploy/oci/terraform/` (Ampere A1
  Flex arm64, tier gratuit), playbook Ansible extrait en commun
  (`deploy/ansible/`), `CORE_ETL_ENABLED` découplé du sidecar QGIS (jamais
  démarré sur cette cible arm64). Revue finale : 3 Critical (playbook cassé
  pour Proxmox et OCI par l'extraction, test de déployabilité et inventaire
  de fonctionnalités désynchronisés du chemin déplacé) + 4 Important trouvés
  et corrigés — détail dans l'archive.
- **Vague 1 transformers DuckDB** — 15 nouvelles op `transform.*` (permutation, translation,
  échelle, rotation, création/arrondi de géométrie, extraction/construction de coordonnées,
  SRID en lecture/écriture, formatage DMS), catalogue à 34 op ; 18 des 90 lignes `planned_duckdb`
  de la matrice FME passées à `implemented`.
- **Socle sidecar desktop-etl (seams SecretResolver + RunTracker)** —
  deux Protocol additifs dans `core/app/pipelines/` (`SecretResolver`/
  `PostgresSecretResolver` sur `connector_runtime.py`, `RunTracker`/
  `PostgresRunTracker` sur `jobs.py`) préparant la réutilisation de
  `run_pipeline()` par un futur sidecar desktop sans Postgres (design
  2026-09-17 §3/§4) ; comportement observable inchangé, pas encore
  consommé par une 2e implémentation.
- **`reader.file`/`writer.file` (desktop-etl)** — 2 op fichier-local via
  DuckDB spatial (`ST_Read`/`COPY GDAL`), gardées par
  `CORE_PIPELINE_FILE_IO_ENABLED` (défaut `false`, hors périmètre serveur) ;
  revue finale a trouvé et corrigé 1 Critical (élargissement de
  `allowed_directories` non gardé par le flag = lecture de fichier
  arbitraire même flag éteint, via un nœud `writer.file` jamais exécuté —
  variante du piège n°11 : le consommateur vérifié n'était pas le seul) +
  2 Important (colonnes `fid`/`OGC_FID` non exclues en lecture, collision
  de nom avec la colonne `geometry`).
- **Pipeline builder UX** — 22 tâches (undo/redo, connexion/suppression de
  nœud au clic, zones annotées persistées, palette recherchable + récents,
  tri/pagination/formatage de l'aperçu tableau, détail par run, prochaine
  exécution planifiée) + revue finale + 2 rondes de correctifs :
  autorisation de l'aperçu resserrée à `action="write"` (secrets
  connecteur non scopés par pipeline) et un vrai hang E2E trouvé et
  corrigé (`recordUse` dans `dragstart` gelait le drag natif Chromium,
  déplacé sur `dragend`).
- **Fiabilisation déploiement Proxmox + fraîcheur images** — realm
  Keycloak (`redirectUris`/`webOrigins`/`post.logout.redirect.uris`)
  resynchronisé à chaque lancement d'`install.sh`, service d'init dédié
  pour la propriété du volume `csp-dynamic-conf`, export OTel conditionné
  au profil `observability`, matrice de build extraite en workflow
  réutilisable `_build-and-push.yml` + `publish-edge.yml` (tag `edge` sur
  merge `main`) + porte de complétude `check_published_images.py`
  (authentifiée GHCR) sur les deux workflows de publication ; revue
  finale a trouvé et corrigé 1 Critical (permissions manquantes sur
  l'appel réutilisable) + 2 Important, puis un correctif de correctif
  (permission `contents` implicitement retirée par le premier correctif).
- **`cloture-rev-190-191-192-193`** — ferme 4 entrées indépendantes du
  backlog : durcissements exchange.py/parquet_writer.py, rattachement de
  preuve useOpenItem.ts, variante liste/array de bout en bout sur
  FieldType (collections). GAP-83 clos.
- **Page Paramètres fusionnée avec Administration** — remplace l'écran
  `/settings` « bientôt disponible » par une vraie page (profil,
  préférence de notifications, lien de compte Keycloak) ; fusionne la
  navigation Administration/Paramètres en un seul point d'entrée
  toujours visible (`SettingsNav`), visibilité des 7 destinations admin
  inchangée.
- **Vague 2 transformers DuckDB (schéma/cardinalité)** — 11 nouvelles op
  (bulkRemoveAttributes/bulkRenameAttributes/scanSchema/explodeList/
  explodeGeometry/exposeAttributes/validateAttributes/sort/detectChanges/
  mergeChildren/mapSchema), mécanisme `needs_columns` pour l'introspection
  de schéma à l'exécution ; catalogue exposé (`GET /pipelines/ops`) à 45 op,
  registre brut (`OPERATIONS`, `reader.file`/`writer.file` inclus derrière
  leur propre flag) à 47 ; 12 lignes `planned_duckdb` de la matrice FME
  passées à `implemented`.
- **Vague 2 lecteurs DuckDB (SQL + objet/stockage)** — 4 nouvelles op
  (reader.connector.bigquery/mssql/oracle/blob), catalogue exposé (`GET
  /pipelines/ops`) à 49 op, registre brut (`OPERATIONS`) à 51 ;
  `reader.connector.blob` résout la question « d'où vient le fichier »
  (Vague 1) par un secret de connexion lié à un bucket (`bucketUrl` du secret,
  préfixe imposé à `params.path`, REV-197), jamais un upload ni une URL
  arbitraire ; un secret blob antérieur sans `bucketUrl` reste lisible mais son
  exécution échoue avec un message explicite. 9 lignes `planned_duckdb` de la matrice FME
  passées à `implemented`.
- **Retrait complet du moteur `transform.qgis` (GPL-2.0-or-later)** — 12 des
  19 lignes `qgis_frozen` migrées (9 op DuckDB/Shapely neuves + composition
  Clipper/Dissolver), 7 lignes raster reclassifiées `capability_removed`
  (aucun support raster dans le moteur de pipeline). Sidecar, job CI
  `core-qgis`, image de publication retirés ; allowlist QGIS
  (`ops/qgis_algorithms.*`) gardée comme référentiel historique (plus aucun
  consommateur en exécution : 0 ligne `qgis_frozen`/`engine: "qgis"` dans la
  matrice FME depuis cette même clôture).
  Catalogue exposé (`GET /pipelines/ops`) à 57 op, brut à 59. **Rupture pour
  tout déploiement existant utilisant `transform.qgis`**, aucune migration
  automatique (cf. `CHANGELOG.md`).
- **Vague A diagnostic UI/UX (7 SP)** — découvrabilité `/bookmarks`/
  `/analytics/sql`, édition d'item Site, garde `automation.manage` +
  message d'indisponibilité sur la création de pipeline, auto-cadrage
  carte sur l'emprise des données (éditeur + widget), widget carte
  multi-couches (raster/deck/tiles3d additionnels), suppression de
  secret (UI+MCP), réouverture d'un pipeline wizard vers son éditeur
  d'origine. Ferme REV-201 à REV-206 et REV-249 (D18, auto-cadrage —
  revue finale a trouvé et corrigé 1 Critical : l'auto-cadrage ne se
  déclenchait en réalité jamais en production).
- **Reconstruction de l'image MinIO depuis les sources AGPL** — remplace
  `quay.io/minio/minio` (verrouillé en pull anonyme sur quay.io **et**
  Docker Hub, 401/pull access denied sur tous les tags, vérifié le
  2026-09-25) par `deploy/minio/Dockerfile` (build multi-stage
  `golang:1.24-bookworm` → `debian:bookworm-slim`, reproduit la cible
  `build` du Makefile amont, `RELEASE.2025-10-15T17-29-55Z`), publié
  `ghcr.io/tlenenao/geostudio-minio` (8 → 9 images) ; ferme `REV-194`.
- **Vague B états système et cohérence** — 12 chantiers (SP-B1→SP-B12) :
  états vides catalogue/admin, `ConfirmDialog` sur 4 sites de
  suppression, notifications de succès (`ToastProvider`), résilience
  réseau (timeout 15s, `CoreUnreachableError`, bannière de
  connectivité), `ApiError` porte le detail RFC 7807 jusqu'à l'UI,
  accessibilité des erreurs de formulaire, `LoadingState` uniforme,
  lisibilité des jobs (libellés traduits, badge de troncature MVT),
  état UI synchronisé à l'URL (`useUrlSyncedState`), tableaux
  accessibles/cliquables (`DataTable`), garde de navigation sur
  brouillon non enregistré (migration `createBrowserRouter`), dernières
  couleurs Tailwind brutes tokenisées + garde-fou CI.
- **Vague C polish, a11y AA, perf perçue, onboarding** — 6 chantiers
  (SP-C1→SP-C6, 27 défauts D-codes) : a11y clavier/focus (formulaire,
  popup carte, `Drawer`, réordonnancement de champs), filet de couverture
  d'audit a11y automatisé + respect de `prefers-reduced-motion`,
  cohérence visuelle (tokens de taille de texte, segmented-control,
  dernières pages `ui/*` legacy migrées), onboarding (palette de
  commandes ⌘K, aide contextuelle, quotas visibles), éditeur CodeMirror +
  erreurs DuckDB lisibles sur SQL Lab, finitions transverses (pluriel
  grammatical fr, widget carte, pipeline en lecture seule, historique du
  copilote, déclenchement manuel d'une évaluation d'alerte).
- **Audit pré-release P01–P05 (socle d'exécution)** — plan
  `docs/revue/audit-2026-09-29/PLAN-CONSOLIDE.md` : `.defer()` fonctionnel
  depuis l'API + reprise des jobs `pending`/`queued`, câblage worker (files,
  env, concurrence), S3 public/CORS/liens signés, nginx `.mjs`/cache, colonne
  géométrie du lac. Reste : `REV-266`/`267`/`268`.
- **Audit pré-release P06–P11 (exécution et intégrité)** — export-worker,
  session OIDC (`returnTo`, 401, historiques par compte), installation/
  release/secrets HMAC, `If-Match` 412 sur le builder d'app + FK `ON DELETE`
  (0043), builder d'app, export autoporté sous `/v1`. Reste : `REV-269`/`271`.
- **Audit pré-release P12–P15 (autorisation)** — plafond de privilèges,
  RGPD, fuites de lecture, partage/groupes/annuaire, masquage GAP-22 sur
  pipelines/exports/MCP (ferme les 2 bypass documentés). Revues finales :
  P01–P05 6 Important, P06–P15 2 Important. Reste : `REV-270`/`272`.
  Détail dans l'archive.
- **Audit pré-release P16–P21 + P24–P25 + P27–P29 + P31 + P33–P34 (secrets/egress, passerelle admin, pipelines, moissonnage, alertes, contrats d'API, index/balayages SQL, bornes DuckDB/lac)** —
  ACL du coffre, egress DSN/blob, plafonds des connecteurs ; Grafana Viewer,
  `GET /v1/instance/status` ; écriture de pipeline par lots, annulation de run,
  audit des runs planifiés, topologie validée ; moissonnage daté/dédoublonné/purgé,
  recherche STAC tolérante ; alertes (livraison tracée/rejouée/signée, cloche) ; 404/422 en RFC 7807, config stricte à l'écriture seulement, pagination bornée ; index `audit_log`/`configs`/`report_runs`, balayage des configs en 1 requête, catalogue public paginé en SQL, cache d'introspection ; agrégats DuckDB bornés (temps/threads/groupes), `asOf`/`pending`, compaction CDC par niveaux ; CI (base réelle exigée, actions épinglées par SHA, Node 22, timeouts, job `stack-smoke`), sauvegarde bornée + sonde de fraîcheur ; import de fichiers (bornes lat/lon, séparateur, typage CSV, item dataset, sondage borné) ; données complètes (carte importée en tuiles, tuile triée sur la PK, totaux annoncés, export WKT) ; accessibilité transverse (titres de route, repères `<main>`/`<h1>`, menu Actions Radix, `alertdialog`, jeton `--gs-control` 3:1, réglage de thème persistant) ; cohérence UI/i18n (glossaire, formats fr-FR, kit de page/état, détecteur i18n `.ts`). Reste : `REV-273`/`274`/`275`/`276`/`277`/`278`/`279`/`280`/`281`/`282`/`283`/`284`/`285`.
- **Audit pré-release P22/P23/P26/P30/P32/P35/P36 (clôture : plan P01–P36 intégralement exécuté)** — erreurs RFC 7807 et bannière de connectivité à sondage sur tout appel cœur (règle ESLint `fetch`) ; outils MCP hors boucle d'événements + audit `mcp.tool_call`/`copilot.turn` + écritures du copilote confirmées par clic ; quotas items/collections/stockage au point unique de création ; carte via `ItemClient`, fuite luma.gl corrigée, `MapView` découpé ; canevas de pipeline au clavier ; catalogue public `/public`, sitemap/og ; CLAUDE.md réaligné. Revue finale : 5 Important corrigés. Reste : `REV-287` à `REV-293` (journeys non rejoués sur stack OIDC réelle, `REV-266`).
- **Backlog plan A (L0 clôtures, L2 sécurité/intégrité, L3 pipelines)** — ferme REV-111/116/185/186/188/195/196/197/198/199/239/290 (`admin.collections.manage` en lecture, `bucketUrl` du secret blob, `authFetch` borné au cœur, `groupBy` + entrées dégénérées des transformers géométriques) ; partiels REV-271 (`If-Match` sur 4 éditeurs + MCP), REV-273 (épinglage DNS de l'egress, plafonds blob, SMTP TLS), REV-272/275 ; REV-269 inchangée ; reliquats `REV-294` à `REV-300`.
- **Backlog plan B (L4 reliquats backend, L5 shell UX/copilote/features)** — ferme REV-104/184/251/254/265/287/289/293 ; partiels REV-102/183 (géocodage BAN `GET /v1/geocode`, NL→CEL `generate_cel_expression` pour `visibleWhen`, animation temporelle `timePlayer`) et REV-274/276 à 286/288 (lettres restantes L1/L6) ; reliquats `REV-301` à `REV-307`.
- **Clôture des 38 REV partiellement fermées (lots A–E + rejeu sur stack réelle)** — spec `2026-10-04-cloture-backlog-38-rev-design.md` : 24 REV passées `fermé` (sécurité/intégrité A, données/lac/export/connecteurs B, shell UX/a11y C, rejeu D), 14 restent partiellement fermées (REV-164, 281 d, 284 d, 286 c externes ou non rejouées ; `bug()` persistants REV-308 à REV-321 pour le reste), 4 ADR (0012 connecteurs, 0013 `script-src` des extensions déclarées, 0014 cosign/digests — cible non implémentée, 0015 tombstone RGPD conditionnel DPO), catalogue de pipelines 58 op exposées / 60 brutes, migrations 0048-0049, rapport `docs/revue/2026-10-04-rapport-rejeu-stack-reelle.md` (`scripts/replay/run.sh`). Détail, défauts trouvés et items « pour Tanguy » dans l'archive.
- **Clôture de 27 REV + 6 partielles (plan `2026-10-10-cloture-40-rev.md`)** — 5 lots exécutés en parallèle (cœur lac/CDC, pipelines/sécurité, partage, shell, déploiement) : rôle de partage `manager` (migration 0050) et Lecteur créant des bookmarks (`analytics.view`), secrets REST liés à un `baseUrl`, verrou de run de pipeline, purge du lac CDC, annulation d'import/d'export (D6), garde `S3_PUBLIC_ENDPOINT_URL`, catalogue i18n par domaine (bundle 734 → 626 Ko). REV-112/114/115/120/296 fermées par décision ; reste `ouvert` : REV-117/119/121 (SP séparés) et REV-266/292/318/319 (rejeu stack réelle non exécuté). Détail et défauts de fusion dans l'archive.
- **Clôture REV (suite 2026-10-10/11)** — SP exploration automatique (`profile`, REV-117/GAP-23), limites géographiques v2 (découpage à la lecture, RLS restrictive, migration 0051, REV-121/GAP-27), `If-Match` sur `PATCH /items`, rejeu destructif sur stack réelle (REV-164/266/292 fermées ; 267/318/319 partielles, LCP 3,8 s). Détail, résiduels et décisions à valider dans l'archive et `docs/revue/2026-10-10-rapport-rejeu-stack-reelle.md`.
- **Clôture REV-27** — 10 REV fermées (183/268/285/295/299/305/315/317/323/324), 16 restent partielles (rejeu réel non exécuté : base de référence polluée, manuels REV-284 d/286 c, actions propriétaire REV-269), REV-119 différée (constat Cas 2) ; revue finale : 1 Critical (tileset3d bloqué en `finalizing`) + 3 Important corrigés. Détail et items « pour Tanguy » dans l'archive.
- **`transform.httpCall` (HTTPCaller)** — appel HTTP par ligne (op `execute` à contexte : secrets + aperçu), retry exponentiel/`Retry-After`, pagination agrégée, multipart, concurrence+débit bornés, erreurs par ligne, URL de chaque ligne bornée à la portée du secret (REV-294) ; aperçu limité aux GET ; catalogue 59 op exposées / 61 brutes.
- **Vague 0 « quick wins » ARC (rattrapage ArcGIS Enterprise)** — clustering de points, `sortby`/`datetime`/`crs` et ETag/`If-Match` sur OGC Features, géocodage par lot/reverse (synchrone), statut de contenu, clés d'API de service (ADR 0016), privilège `items.publish`, lecteur temps de la carte ; ferme REV-335/352/353/356/359. Fonds de carte par tenant, job de géocodage avec reprise et `transform.geocode` reportés ; reliquats `REV-366`/`367`. Migrations 0052-0054. Détail dans l'archive.
- **Vagues 2-3 ARC, voie F (style + OWS)** — export SLD 1.1 + import/export de style MapLibre (ARC-28), WMS 1.3.0/WMTS 1.0.0 rendus par le cœur (ARC-20, ADR 0020, `CORE_OWS_WMS_ENABLED`).
- **Vagues 2-3 ARC, voie G (builder + cartes)** — gabarits déclaratifs, widgets swipe/galerie de fonds/fiche d'entité (ARC-26), atlas d'impression (ARC-30), binning de tuiles (ARC-22) ; migration 0061.
- **Vagues 2-3 ARC, voie H (données)** — import FileGDB/DXF/DGN/MapInfo via GDAL, VRT refusés (ARC-23, ferme REV-333), relations entre collections (ARC-21, ADR 0021) ; migration 0060.
- **Vagues 2-3 ARC, voie I (identité + collecte)** — groupes alimentés par claims OIDC (ARC-24, ADR 0022), import XLSForm + collecte mobile + mes saisies (ARC-27) ; migration 0062.
- **Vagues 2-3 ARC, voie J (plateforme + analyse)** — chart Helm (ARC-29), widget Analyse sur 10 outils de pipeline (ARC-25). Détail, collisions de migration et défauts d'intégration dans l'archive.
- **Vague 4 ARC/FME (ETL robuste et ouverture, voies K1/K2/L/M)** — `writer.collection` upsert/update/delete + quarantaine `<cible>__rejected` (`succeeded_with_rejects`), paramètres de run, incrémental dlt, retry/reprise par nœud (`retrying`), webhooks sortants (outbox, ADR 0027) + déclencheur S3, lineage/impact (+ MCP `get_item_impact`), 6 op (geocode, `reader.wfs`, testFilter/sampler/neighborFinder/sqlExecutor) ; catalogue 65 op exposées / 67 brutes ; migrations 0063-0066. Rangs FME 1-8, 11, 15 livrés ; détail et limites dans l'archive.
- **Vague 5 ARC (raster, HA, routage)** — rasters COG hébergés + proxy TiTiler sous `can()` + `transform.zonalStats` (ARC-33), HA multi-réplicas : limiteur Postgres partagé, élection cdc-worker, MCP sans état, verrou de migration (ARC-32, ADR 0019), routage Valhalla + widget Directions (ARC-34) ; capacités `rasterEnabled`/`routingEnabled`. Détail et reliquats dans l'archive.
- **Fermeture FME (plan `2026-10-15-fme-fermeture-108-planned.md`, voies A→S)** — matrice FME à 215 `implemented` : ~85 op de pipeline (attributs/texte/MGRS, géométrie Shapely, raster, lecteurs NetCDF/GRIB/OSM/CityJSON/WMS/Sentinel-2…, messagerie email/Slack/SNS/Kinesis/RabbitMQ/`mcpCall`, fichiers cloud, `databaseJoin`, SRID 0, drapage 3D), kinds de secret `oauth2_client`/`mongodb_uri`, writers externes jamais rejoués ; registre brut 155 op, exposées 94 flags éteints (144 avec `CORE_RASTER_ENABLED` et op expérimentales ; mesuré 2026-12-06) ; PDAL/TCPIP/JMS/driver GDAL absent → `out_of_scope` (ADR 0028) ; reste HDFS + 10 lignes différées (OTB, PythonCaller, NLP, Autodesk, Trimble). Détail dans l'archive.
- **Métriques nommées sur le dataset (REV-119/GAP-25)** — `DatasetPayload.metrics` (champ + agrégat, sans CEL libre) résolues en `AggregateMeasure` par `resolve_metrics` (shell, MCP `run_analytics_query`, alertes, routes ArcGIS), éditeur + sélecteur de widget ; aucune migration. Détail dans l'archive.
- **Clôture REV, lot 4 (shell UX/a11y)** — REV-357/362/363/365 fermées (positions de pipeline fractionnaires, éditeur de rapport à bookmark obligatoire, mesure au clavier, minors shell) ; REV-364/367 partielles (bbox partagé, antiméridien, If-Match verrouillé, `/health` base) ; 278/284/286/304 vérifiées dans le code, restes précis dans le backlog.
- **Clôture lot 1 (secrets/egress/autorisation)** — 14 REV fermées (329/331/332/334/336-342/360/361/366) : secret S3 du lac illisible, usage de secret vérifié à l'écriture, garde d'egress SMTP, routes admin des clés d'API ; aucune migration. Détail dans l'archive.
- **Clôture REV, lot 2 (déploiement/exploitation)** — REV-343/344/345/346/347/348/354/355/358 fermées (verrou `rollback_config`, migrations 0070 FK `SET NULL` / 0071 HNSW / 0072 reçu de purge `status`, defer d'embedding après commit + balayages, purge de tenant idempotente à S3 post-commit, mode démo sans création de job d'export), REV-267/281 fermées avec résiduel (LCP 2,62 s, `stack-smoke` jamais joué sur PR) ; seuil de bundle 640 Ko. Détail dans l'archive.
- **Clôture REV, lot 3 (import et données)** — REV-349/350/351 fermées au point unique `_load_rows` (paramètres liés positionnels `p0…`, clés réservées `id`/`tenant_id`/`geom` renommées et `force_2d` pour tous les formats, import et ajout) ; quota de comptage dès `POST /v1/uploads` (REV-282d) ; fuseau UTC fixé à l'ouverture DuckDB (REV-280g) ; REV-280/282/283 restent partiellement fermées (rejeu sur stack réelle, lot 6). Mesures 10^6 dans `docs/revue/2026-10-16-mesures-rev283-1e6.md`. Détail dans l'archive.
- **Clôture REV, lot 5 (pipelines/fédération/alertes)** — REV-325/326/327/328/330 fermées (éditeur JSON des paramètres libres du pipeline, reprise de pagination `httpCall` + verrou OAuth2, multipart, `create_sidecar_app` sans écriture d'`os.environ` + handshake `PORT=` du sidecar réparé) ; REV-275/276/277 : lettres de code déjà livrées (piège n°12), reste le rejeu stack réelle (lot 6). Aucune migration.
- **Lot 7 clôture REV (automatismes de test + ADR)** — REV-284 d / REV-286 c fermées par `a11y-screen-reader.spec.ts` (arbre d'accessibilité) et `touch-map.spec.ts` (projets `mobile-touch`/`tablet-touch`, gestes CDP) ; vrai lecteur d'écran/appareil tactile = limite acceptée ; ADR 0013 « acceptée avec limite assumée », 0015 « conditionnelle » reportés dans `SECURITY.md`/`CHANGELOG.md` ; 2 défauts réels corrigés (`/apps/:pk` sans `<main>`/`<h1>`, cibles < 24 px). Détail dans l'archive.
- **Clôture REV, lot 4b (reliquats de code)** — REV-304/364/367 fermées : fonds de carte par tenant (`GET/POST/DELETE /v1/basemaps`, migration 0080), géocodage par lot asynchrone avec reprise (`/v1/geocode/jobs`, migration 0081, file `dataexport`), `crs`/`storageCrs` OGC Part 2, MCP `update_item` + `expectedUpdatedAt`, icônes sous `maps.manage` + quota, audit d'usage de clé d'API hors rollback, cellules `__agg` masquées pendant une fenêtre temporelle. Détail dans l'archive.
- **Lot 9 « op expérimentales » (release v0.2.0)** — 32 op de pipeline parlant à un service tiers sans rejeu réel (messagerie, entrepôts/bases externes, cloud, OGC, routage, géocodage) : `experimental` sur `OperationContract`, derrière `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED` (défaut `false`, `core` ET `worker`) — masquées du catalogue, refusées à l'écriture (422) et à l'exécution ; badge « Expérimental » dans la palette ; catalogue exposé 94 op (flags éteints) à 124 (flag allumé), brut 155 (mesuré 2026-12-06). Liste et preuves : `docs/revue/2026-10-16-ops-experimentales.md`.
- **SP-L0 chiffres justes** — 12 défauts AUD (151/005/006/007/020/129/002/001/003/133/069/075) : clé terrain3d, tampons aeqd, snap, detectChanges, CRS OGC, import MakeValid, badge d'échantillon, export attendu/dataset/filtres, collecte, item publié ; Step 6 (rejeu export réel) non exécuté, reliquats dans l'archive.
- **Lots L1a/L3/L5/L2/L1b/L6 (audit 2026-10-16)** — socle d'exécution (`defer_resilient`, reprise des jobs morts, battement de run, sondes), observabilité/exploitation, ETL correct + éditeur, sécurité sortante (`egress_guard`, clés d'API scopées `read_post`/`acts_as_admin`, 0083), CDC wal2json v2 + bornes lac/import en flux + `_RunGuard` + outbox de webhooks, standards OGC/STAC/Records/ISO 19139/udata + mode sans fond externe (0095) ; migrations 0082-0095 ; revues finales : Important corrigés par lot. AUD partiels et reliquats dans l'archive et `docs/revue/audit-2026-10-16/`.
- **SP-L4 multi-tenant et gouvernance (AUD-011/092/093/095/097/098/120/121)** — `audit_log` append-only scellé (trigger + chaîne asynchrone, payload effaçable, rétention S3), export RGPD et rattrapage S3 des purges, table supprimée avec sa collection, pièces jointes sensibles masquées, débit des surfaces de découverte, plafonds par tenant (`tenant_limits`), partages à échéance ; AUD-010 différé (D4) ; migrations 0120-0123. Détail dans l'archive.
- **Lot L7 (carte, 3D, tuiles, impression ; audit 2026-10-16)** — AUD-049/053/054/055/058/060/061 fermées, 051/056/057/059/099 partielles, 052 reportée : budget de limiteur `tiles` et échantillon de tuile déterministe, plage d'échelle par couche, filtre temps sur couches dérivées, tileset3d (cache LRU, validation), rapports planifiés PNG/PDF avec reprise, DPI d'export (défaut 150), atlas borné/trié côté serveur, pivot sans faux zéros, retard du lac signalé. Aucune migration. Détail dans l'archive.
- **Lot L11 « i18n et accessibilité » (audit 2026-10-16)** — mécanisme de langue fr/en (catalogue anglais lazy typé, sélecteur Paramètres, claim OIDC, `lib/format` localisé + règle ESLint de locale), buckets temporels au fuseau demandé (`timeZone` sur l'agrégat), graphiques accessibles (aria/decal/tableau/cross-filter clavier), liste d'entités de la carte au clavier, palette ⌘K accessible, polices d'identité et jetons sémantiques d'app ; AUD-019/114 fermés, 115/119/126 partiels, 116 reporté (D8). Aucune migration. Pièges : les 3 configs Playwright fixent `locale: "fr-FR"`, l'attente de niveau module de `i18n/index.ts` impose `es2022` sur toutes les configs vite. Détail dans l'archive.
- **Lot L9 « IA gouvernée » (audit 2026-10-16)** — confirmation d'écriture du copilote par jeton HMAC signé + audit complet des tours, SQL généré validé/réparé et données fencées dans les 5 générateurs, annotations/prompts MCP + `list_pipeline_ops`/`get_config_history`, quota LLM par tenant (`CORE_LLM_DAILY_TOKENS`) et fournisseur par tenant (API seule), jeu d'évaluation hors ligne (`core/scripts/copilot_eval.py`) ; AUD-102/103/105 fermés, 104/106/149 partiels (écran shell d'usage absent, résumé de contexte non fait) ; migration 0170. Détail dans l'archive.
- **Lot L12 « docs, onboarding, supply chain » (audit 2026-10-16)** — AUD-111/112/113/118/123/125/137/139 fermés (export-worker sur `uv.lock`, gardes de licences Python+Node, compose prod sans `latest`, `verify-images.sh` cosign, README sans chiffres figés, `docs/guides/` + catalogue MCP généré, seed de démo, lien « Aide », contrat de couches élargi + cliquet mypy `.mypy-baseline.json`) ; 138/150 partiels ; inventaire des reliquats dans `docs/revue/audit-2026-10-16/100-reliquats-partiels.md`. Aucune migration. Détail dans l'archive.
- **Reliquats AUD, vague 1 (section A de `100-reliquats-partiels.md`)** — AUD-097/001/133/002/129 + `defer_resilient` sur alerts/quality/harvest + seed de démo pipeline/alerte + `/admin/usage` avec `maxUsers`/`maxActiveRuns` + ⌘K cherche les items (119 partiel) ; 057/099/014/115 cadrés dans `101-reliquats-L-cadrage.md`. Aucune migration. Détail dans l'archive.
- **Lot L10 « SDK et extensions » + écran L9 (audit 2026-10-16)** — manifeste d'extension v1 (`sdkVersion`, `integrity` SRI appliqué au chargement, `connectHosts`/`imgHosts` élargissant la CSP, migration 0171), extensions rendues sur `/embed`, `/sites/:slug`, `/public/items/:pk` et runtime/builder d'app, contrat DOM v1 (`variables`/`theme`/`mode`/`setVariable`/`setFilter`/`gs:ready`), import/édition JSON du manifeste, guide SDK ; écran `/admin/copilot` (usage LLM + fournisseur par tenant). AUD-106/149/107/109/110 fermés, 108 = frontière documentée (pas de sandbox), `DatasetPage` non branchée. SDK ouvert en **préversion** (D5). Détail dans l'archive.
- **Lot L13 « parité long terme », tranche 1 (audit 2026-10-16)** — AUD-063 (top-N, opérateurs de filtre, cache d'agrégat clé = fichiers du lac), 062 (requêtes SQL Lab enregistrées, migration 0172), 131 (`refreshSeconds` par source, sans streaming), 142 (identify raster TiTiler), 143 partiel (import FlatGeobuf) ; classes (b)/(c) dans `102-l13-cadrage.md` (PythonCaller, Airbyte, Postgres HA, commentaires, RGAA/ProConnect à arbitrer ; notebooks/lakehouse/SaaS hors périmètre). Détail dans l'archive.
- **Reliquats AUD, vague 2 (carte, i18n serveur, plafonds)** — AUD-052/056 + marge de bundle + écriture des plafonds du tenant (privilège `admin.quotas.manage`) fermés ; 051/119/129/099(e) partiels ; AUD-115 a+b (`users.locale`/`timezone`, `GET/PUT /v1/me/preferences`, erreurs RFC 7807 traduites par `Accept-Language`, e-mails d'alertes/rapports localisés, migration 0180, `CORE_DEFAULT_LOCALE`, `CORE_DB_STATEMENT_TIMEOUT_MS`). Restes dans `100-reliquats-partiels.md`. Détail dans l'archive.
- **D7 temps réel + L13 tranche 2** — `GET /v1/notifications/stream` (SSE, relecture base toutes les 5 s sans état de process, 3 flux/utilisateur et 200/tenant, repli sur le sondage 45 s ; LISTEN/NOTIFY écarté derrière PgBouncer), cloche du shell alimentée par le flux (`subscribeNotifications` sur `ItemClient`), matérialisation SQL Lab limitée aux colonnes lues (`collect_column_refs`, masquage GAP-22 inchangé) ; AUD-131 tranche 2, AUD-062 fermée. SSE jamais rejoué derrière Traefik. Détail dans l'archive.
- **Lot L8 « collecte terrain hors-ligne » (audit 2026-10-16)** — AUD-004/070/071 fermés : idempotence de bout en bout (`Idempotency-Key`, `clientOpId`, table `collect_client_ops`), kit de collecte privé/public + preuve de travail (**rupture ARC-10 : exigée par défaut**), XLSForm fidèle + réimport, `/collect/:token`, file IndexedDB, PWA (service worker, manifeste), migrations 0160-0163, ADR 0029, runbook `docs/runbooks/2026-10-18-collecte-hors-ligne.md`. T18 (Background Sync) abandonné, T21 (rejeu stack réelle) non fait ; marge de bundle 6 Ko à l'époque (13,0 Ko mesurés le 2026-12-06). Détail dans l'archive.
- **V9 reliquats AUD (A)** — AUD-059 cross-filter multi-entrées (une entrée par widget émetteur, `Bookmark.crossFilter` imbriqué, lecture tolérante de l'ancienne forme) ; 052/056/119/`tenant_limits`/`invalidGeometry` déjà livrés (relus) ; 126/127, `jobs/common`, rapport par fid ouverts. Détail dans l'archive.
- **Reliquats AUD, vague 3** — AUD-014 (lecture en flux OGR/GeoParquet/XML par fenêtres de 10 000, import toujours atomique), 099 partiel (backfill CDC en flux, créneaux d'agrégat par tenant → 429 `too_many_concurrent_aggregates`), 115 (`users.timezone` consommé, traductions XLSForm), 126/127 partiels (fond vierge thémé, 64 `<select>` → `NativeSelect`, cliquet `rawControlGuard`), 059 partiel (comparaison de périodes garde les filtres d'origine) ; ouverts : 029 (sous-processus par nœud, SP à part), 057, cross-filter multi-entrées, cache de tuiles + index déclaratifs (spec 0181), RTL. Aucune migration. Détail dans l'archive.
- **V1 Relations (REV-371 à 375)** — vérification code : les 5 correctifs (AUD-163 à 167 : intégrité à la soumission/import/`writer.collection`, `parent_key`, suppression de collection, `sensitiveFields`/`FilterError`, total sous RLS) étaient déjà livrés sans mise à jour du backlog ; falsifiés et soldés. Aucune migration. Détail dans l'archive.
- **Voie V2 base et migrations (REV-376…383)** — curseur `/changes` avec recouvrement de 30 s (dédoublonner par `id`) ; 377-382 déjà livrés (vérifiés), REV-383 `If-Match` obligatoire laissé ouvert par décision. Aucune migration. Détail dans l'archive.
- **Voie V6 CI (REV-400/321)** — `push` CI limité à `main` puis **annulé** (revert `33f021e1`, REV-400 à arbitrer), clic extérieur du menu Actions rejoué par état ; REV-321 reste partielle (rejeu `--workers=2` non mesuré).
- **Voie V4 Desktop (REV-386 à 390)** — déjà livrées par `5afeefb4` (sidecar durci, `reader.file`, CSP Tauri) et job WebDriver vert ; backlog soldé, aucun code.
- **Voie V3 images et supply chain** — REV-384/385/394/395 fermées (relecture : déjà corrigées sauf la règle `cpus`/`pids_limit` de `test_deployability`), REV-392/393 partielles (digests des images tierces du compose et USER non-root postgis non faits, documentés dans le backlog). Aucune migration. Détail dans l'archive.

- **V10 reliquats pré-release (REV-275/276/277/278/280/282/283)** — relecture : toutes les lettres codables déjà livrées, specs `bug()` basculées (reste `t03-006`/`t03-009`) ; seuls restent les rejeux stack réelle ; aucun code, aucune migration.
- **Voie V5 « Core divers » (plan `2026-10-31-cloture-dettes-backlog`)** — REV-370/396/397/398/399 fermées, 401/402/403 partielles : limiteur horaire de soumission publique partagé via `rate_limit_counters` (groupes `:long`), cache public court OWS anonyme + `hits` borné, géocodage par lot (cadence partagée, `data.manage`, écriture incrémentale), erreurs de jobs sans détail brut, clé d'upload d'ingestion non rejouable, `/public/items` refuse `deprecated`. Aucune migration. Détail dans l'archive.
- **V8 majeures du shell** — deck.gl 9.4 (+ pairs luma.gl/loaders.gl directs), vitest 5, jsdom 30, msw 3, eslint 10 + react-hooks 7 (règles du compilateur React reportées), lucide-static 1.61 ; TypeScript 7 bloqué (typescript-eslint ne supporte pas TS 7.0), react-router 7 déjà en place. Détail dans l'archive.
- **V11-1 `If-Match` obligatoire (REV-383)** — `PUT /configs{,/by-item}` et `PATCH /items` : 428 RFC 7807 sans l'en-tête, 412 si périmé, `*` = écrasement explicite ; MCP `save_app_config.expectedVersion`/`update_item.expectedUpdatedAt` exigés ; le shell envoie `*` sans version connue. Aucune migration. Détail dans l'archive.
- **V11-2 rupture `create_bookmark`** — `crossFilter` imbriqué (datasetId → originSourceId → entrée) accepté et documenté au `CHANGELOG` (section non publiée), rien d'autre.
- **V11-3 signature v2 des webhooks sortants** — `X-GeoStudio-Timestamp` + `X-GeoStudio-Signature-V2` (HMAC de `timestamp.corps`) en parallèle de la v1 inchangée, sur outbox/alertes/rapports (`app/webhook_signing.py`) ; guide récepteur `docs/guides/webhooks-signature.md` (fenêtre 5 min).
- **V7 images tierces** — Keycloak 26.8.2 (santé sur :9000, `KC_CLI_PASSWORD`, `KC_BOOTSTRAP_ADMIN_*`), Martin 1.16.1 (`base_path` en config), otel-lgtm 0.42.0 (exportateurs renommés), pgbouncer v1.26.1-p0, Node 26, golang 1.26 ; rejeu stack réelle vert, défaut de redirection d'export corrigé, alertes Dependabot soldées (`docs/revue/2026-12-05-v7-relecture-images.md`).
- **Couloir URG (v0.2.1, feuille de route v1.0)** — 19 tâches : clé `age` exposée révoquée dans `backup.sh`, gitleaks sur tout l'historique, Martin retiré (contournait RLS/masquage ; `up -d --remove-orphans`), scope `mcp:write`, purge des jobs finis, bornes de transaction API, JWKS borné, limiteur clé sur l'appelant vérifié, rôle Lecteur par défaut (`CORE_DEFAULT_ROLE`), galerie du kit hors prod, version unique vérifiée (`scripts/check_versions.py`), drill sur liste de buckets unique + issue d'échec, Trivy bloquant, récits § 7 corrigés ; aucune migration, aucun tag (exécution continue jusqu'à 1.0). Détail dans l'archive.
- **Couloir C (v0.4) installation et exploitation** — 20 tâches : compose de base sur images publiées (surcouche `docker-compose.build.yml`), préréglages `GEOSTUDIO_SIZE=mini|standard`, entrées réseau ACME/proxy/Tailscale optionnel, `scripts/upgrade.sh` (sauvegarde, digests, cosign, `--abandon`, profils déduits pour pré-v0.4), PITR en option, release avec notes/SBOM/chart Helm, CI d'installation à froid, de montée N-1→N (consultative sauf `UPGRADE_GATE_BLOCKING`) et drill sur images publiées, `dev-push-verdict` (REV-400 partielle) ; revue finale : 1 Critical + 3 Important corrigés ; workflows jamais joués sur runner (REV-407). Détail dans l'archive.
- **Couloir A (v0.3) justesse des données** — 22 tâches : oracles `hypothesis` indépendants (agrégats, buckets, géométrie, reprojection, tuiles, filtres), plus de `row_number() OVER ()` sans `ORDER BY` (`pipelines/ordering.py`), `unit: meters|native` sur les distances (migration 0200 fige `native`), indicateur exact et tableau paginé côté serveur, `asOf`/`lagBytes` + « lac à jour », débit CDC v2 mesuré, bbox antiméridien (agrégat DuckDB, mini-serveur) ; revue finale : 2 Important corrigés. Détail dans l'archive.
- **Couloir B (v0.3) socle du cœur** — 18 tâches : configuration typée (`Settings`, validation au démarrage, garde AST sans `os.environ`, 15 interrupteurs `true` seul), catalogue `ErrorCode` + `ApiError`/`problem()`, tests sur PostGIS (`core_db`, SQLite retiré du code et des tests, `Depends(get_session, scope="function")`), 5 op supprimées + extras `connectors`/`export`, modules de pipeline renommés, `/geocode/batch` déprécié ; revue finale : 1 Critical de croisement DATA (`writer.slack` dans `ORDER_NEEDING_OPS`, import cassé) + 2 Important corrigés à la fusion. Détail dans l'archive.
- **Couloir E (v0.4) ETL isolé, réel en CI** — 18 tâches : exécution des pipelines dans un sous-processus par run (`pipelines/isolation.py`, superviseur, OOM → `memory`, annulation/reprise), service `etl-worker` (file `etl` seule, `mem_limit` par préréglage, Helm), `worker` sur `maintenance`, ETL activé par défaut (D8), mesure 10^6 lignes, E2E à `retries: 0` + quarantaine datée (`quarantine.json`, REV-410/411/412), au plus 20 attentes fixes justifiées (`check-e2e-waits`), 17 `bug()` basculés, nocturne des parcours sur stack OIDC réelle (jamais joué sur runner) ; revue finale : 2 Important corrigés ; widget Analyse non isolé (reliquat). Détail dans l'archive.
- **Couloir D (v0.4) sécurité et identité** — 16 tâches : rôles Postgres séparés (`db-init`, migrateur/applicatif, SCRAM, `CORE_MIGRATION_DATABASE_URL` retiré avant l'`exec` des processus longs), base Keycloak déplacée, realm durci + OTP admin, comptes désactivés refusés à toutes les entrées + synchro Keycloak chaque minute (file `maintenance`, migration 0230), SRI obligatoire sur les extensions, DAST bloquant, modèle de menace, matrice ASVS 5.0 L2 (REV-414 à 463) ; 2 défauts exploitables trouvés et corrigés (gabarit `str.format` REV-444, zip bomb REV-450) ; revue finale : 3 Important corrigés ; nocturne/parcours OIDC jamais rejoués. Détail dans l'archive.
- **Couloir G (v0.5) shell rapide et typé** — 18 tâches : deck.gl/3D Tiles chargés à la demande + budgets de bundle par chunk (charge initiale 607,4 Ko pour 640), préchargement au survol, `placeholderData`/`memo` sur `DataContext`/`WidgetHost`, repli `unsupported` unique, schéma `x-widgetProps` publié et props de widget typées refusées en 422 (toute prop scalaire accepte une liaison `$expr`), `ui/{button,card,input}` supprimés, plages prédéfinies du filtre de période, déclaration d'accessibilité `/accessibilite`, cliquet de parité DTO↔OpenAPI (100 types `pending`, REV-464/465/466/467) ; revue finale : 1 Critical + 2 Important corrigés ; audit RGAA manuel non fait. Détail dans l'archive.
- **Couloir J (v0.6) op graduées, banc agentique, docs** — 11 op sans rejeu retirées (`REMOVED_OPS` refuse 16 op, rupture), 16 op expérimentales graduées sur services réels en CI (`EXPERIMENTAL_OPS` vide, registre 150 → 139 op brutes, 108 exposées par défaut), palette « Essentiels », fournisseur vLLM, banc de 40 tâches MCP (mesure réelle non faite, REV-484), docs 1.0 (site MkDocs FR/EN, références générées, DCO, `make test`) ; workflows jamais joués sur runner (REV-485). Détail dans l'archive.
- **Couloir F (v0.5) parcours et navigation** — 22 tâches : 4 espaces (Accueil, Créer, Données, Administration), type visible « App », jeux d'exemple + 5 gabarits avec données + dashboard dérivé d'une carte (`app/starter/`, migration 0250), widget carte sur item `map` (D13, partage strict, migration 0251), requête visuelle = mode du pipeline, copilote visible `create`/`map_editor`/`reader`, installeur demandant le LLM, parcours V11 en 8 clics (spec mockée) ; REV-468 à REV-475 ; rejeu j06/j10/j14 sur stack réelle jamais fait. Détail dans l'archive.
- **Couloir I (v0.6) standards OGC et tuiles** — 17 tâches : job `ogc-conformance` (ETS TeamEngine Features/Tiles, WMS informatif, ISO 19139, SHACL DCAT-AP ; ADR 0032, OpenAPI 3.0 dérivé `GET /v1/api`, 422 → 400 sur `/items`), assets STAC + collection `geostudio-rasters`, cache serveur des tuiles vectorielles (`CORE_TILE_CACHE_BYTES`, journal de versions par trigger, migration 0280), index d'attribut déclaratifs (`/indexes`, migration 0281) ; porte P4 non attestée, workflows jamais joués sur runner (REV-492). Détail dans l'archive.
- **Couloir H (v0.6) contrats gelés** — 17 tâches : OpenAPI exporté toutes capacités allumées + `x-experimental`/`x-stability-level` et catalogue d'erreurs (ADR 0030), oasdiff bloquant contre le dernier tag (`core/api-breaking-accepted.txt`), `schemaVersion` + migrateur 1→2 des documents (corpus v0.2, `unsupported_schema_version`), schémas par kind (`/v1/schemas*`, MCP `schema://config/{kind}`), props de widget natives et d'extension fermées (`x-widgetProps`), extensions en iframe sandbox par défaut (`/sandbox/`, CSP dédiée, `trusted` réservé à `CORE_EXTENSIONS_TRUSTED_ORIGINS`, ADR 0031, migration 0282) ; REV-520 à 531, décisions à valider dans l'archive.
- **Moteur de dépendances (D13, couloir DEPS)** — 13 tâches : graphe étendu (couches, URL hébergées, `mapItemId`, profondeur 5), `GET /v1/items/{id}/dependencies` (accès manquants par audience, références indisponibles) et `POST …/dependencies/fixes` (partage `viewer` ou retrait de référence morte, jamais de retrait de partage), MCP `get_item_dependencies`/`fix_item_dependencies`, panneau + graphe clavier et suggestions de partage ; `sharing/propagate` retiré ; fuites anonymes fermées (`anonymous_can_read`, dont COG et STAC rasters de I) ; aucune migration ; REV-500 à 508, Q15 à valider dans l'archive.
- **Couloir K (v0.6) enrichissements produit** — 21 tâches : fond Plan IGN par défaut + référentiels (cadastre, ADMIN EXPRESS, `POST /v1/referentiels/communes`), import SLD, export GeoParquet/FlatGeobuf, OGC en lecture actif par défaut (ADR 0033, hors `experimental()`), webhooks `item.deleted`/`item.published`/`feature.changed`/`alert.fired` filtrés par `can()`, MCP `create_feature`/`update_feature`/`create_collection`/`export_collection`/`search_stac`/`render_map`, copilote en flux SSE, `frame-ancestors` par lien via nginx (migration 0310), kit de conformité, paquet `@geostudio/sdk` non publié, `transform.assert`, filtre de dataset partout ; REV-540 à 575, P1–P14 à valider dans l'archive.

### Conventions tranchées (2026-09-01)

- **Hauteur des contrôles de formulaire** : `h-9` par défaut (aligné
  `Button size="default"`, `ui/kit/Input`/`Select`) ; `h-8` réservé aux
  contextes explicitement denses, **gardé par `shell/src/test/hGuard.test.ts`**
  (liste blanche : `Button` `sm`, `Avatar`, `indicator.tsx`) —
  tout nouveau `h-8` hors liste fait échouer vitest (REV-285 b).
- **`<button>` natif vs `Button` du kit** : `Button` pour toute action
  autonome (variant selon son rôle) ; `<button>` natif réservé à un lien
  inline dans une phrase, ou une action répétée par ligne dans une liste
  dense.
- **`aria-expanded`/`aria-controls`** : obligatoire sur tout déclencheur de
  panneau en ligne — **outillé par la règle ESLint locale
  `geostudio/panel-trigger-aria`** (`shell/eslint-rules/`, REV-059/088 fermés) ;
  la règle jumelle `geostudio/label-no-aria-label` interdit l'`aria-label`
  doublon d'un contrôle dans un `<label>`. `check-aria-panel-coverage.mjs` et
  `lint:aria-panel` n'existent plus.

La dette de tokens `LayersPanel`/`MapSymbologyEditor` et voisins évoquée par
cette décision a été fermée par SP-34 (cf. `### Livré` ci-dessus).

### Suivis et dette non bloquante

Détail complet (entrées `REV-nnn` ; compteurs dans son sommaire, non dupliqués ici) dans
**`docs/revue/2026-09-04-backlog.md`** — revalidé le 2026-09-06 après une
dérive documentaire (piège n°12, ce document était resté 21 SP sans être
retouché). Ce qui suit est un **pointeur**, pas un résumé — ne pas y
recoller le détail que le backlog porte déjà :

- Jalon **M14** atteint (SP-44, `REV-095`) : `@pytest.mark.qgis` tournait
  contre un sidecar réel, câblé en CI (`core-qgis`) — capacité
  intégralement retirée depuis (sidecar QGIS, GPL-2.0-or-later), cf.
  `### Livré`.
- `REV-073`/`075`/`076`/`077` + GAP-68/69 clos par **SP-60** : filets de
  déployabilité/E2E/perf frontend.
- `REV-096` clos par **SP-45** : garde d'egress SSRF sur l'appel LLM du
  copilote.
- `REV-097` clos par **SP-47** : `automation.secrets.manage` garde
  `/secrets`, domaine `app/usage/` créé.
- `aria-expanded`/`aria-controls` : règle ESLint `geostudio/panel-trigger-aria`
  (clôture des 38 REV, `REV-059`/`088` fermés) ; limites de la règle (faux
  négatifs `onClick={ref}`, composants du kit) dans `REV-323`.
- Restauration de sauvegarde : succès partiel, reconnexion OIDC jamais
  vérifiée (`REV-164`) ; `scripts/replay/restore-oidc.sh` existe mais exige
  `down -v` (non exécuté pendant la clôture des 38 REV).
- 4 index fonctionnels pgvector/trgm restent filtrés nommément par le
  comparateur modèle/Alembic (décision actée, `REV-175` clos).
- GAP-72 fermé : **SP-48** (CSP `enforce` par défaut en prod, `report-only`
  en dev, rollback via `CORE_CSP_MODE`) + ADR 0013 : `script-src` = `'self'`
  + origines des extensions **activées** de la table `extensions` (CSP
  globale, union de tous les tenants — limite assumée). Vérification Traefik
  bout-en-bout toujours à faire sur un vrai déploiement (limitation SP-55).
- GAP-57/59/60/62 clos par **SP-50** (fédération : pagination, plafond de
  taille d'egress, dégradation gracieuse sur collection cassée).
  Pagination shell close ensuite par `REV-151` ; `GET /dcat/datasets/{id}`
  reste hors périmètre.
- i18n (SP-29a) + a11y (SP-57a) outillés : `npm run lint` bloque le
  français en dur, `a11y-audit.spec.ts` audite ~17 pages
  (`REV-176`/`177`/`178`).
- Audit pré-release (P01–P15) : reliquats `REV-266` à `REV-272` du backlog
  (stack réelle non rejouée, perf shell, orphelins S3, release/Keycloak,
  décisions produit, `If-Match` partiel, tombstone RGPD) ; le plan
  `docs/revue/audit-2026-09-29/PLAN-CONSOLIDE.md` (P01–P36) est intégralement exécuté,
  reliquats `REV-266` à `REV-293` du backlog.
- Bilan de fonctionnalités outillé (SP-61) : `docs/revue/
  bilan-fonctionnalites.{html,md}`, régénéré par
  `feature_health_cli.py --write`, CI refuse toute surface non
  inventoriée. Matrice `2026-09-04-matrice-fonctionnalites.md` **gelée**,
  ne plus l'éditer (`REV-179`/`180`).
- Questions produit ouvertes : Q10 temps réel (`REV-114`), Q11 offline
  (`REV-120`). Q2 répondue 2026-09-15 : produit horizontal, parité de
  couverture de connecteurs comme différenciateur face à FME —
  `OperationContract` envisagé pour `core/app/pipelines/`, pas encore
  lancé.
- `REV-194` (dérive MinIO vers l'offre commerciale) close par la
  **reconstruction de l'image MinIO depuis les sources AGPL** : ce n'était
  plus une simple veille, `quay.io/minio/minio` ET `minio/minio` (Docker
  Hub) sont devenus totalement injoignables en pull anonyme (vérifié le
  2026-09-25).

### Suivis non bloquants — ce qu'il faut savoir avant de toucher la stack

Contexte détaillé par SP dans l'archive. Pointeurs seulement — ce qui
change le comportement d'une session sur la stack/l'environnement de dev :

- Stack vérifiée de bout en bout (11 services `healthy`, avant `etl-worker`) ; `libexpat1`
  manquant sur `python:3.12-slim`/trixie, corrigé dans `core/Dockerfile`.
- `core` applique `alembic upgrade head` avant `uvicorn`. `shell` restant
  `Created` = généralement `CORE_SECRETS_MASTER_KEY` vide — `docker logs
  core` avant de soupçonner `pg-data`.
- `deploy/postgis/Dockerfile`/`pg_hba.conf` (non commités) sont inertes —
  ne pas les câbler, affaibliraient `scram-sha-256`.
- Conteneur `postgis-test` non tracké par Alembic — `ALTER TABLE` manuel
  après une migration qui ajoute des colonnes, sinon échecs
  `UndefinedColumn` sans rapport.
- Rate limiter clé sur le sujet vérifié (SEC-07) : un jeton non encore validé compte sur
  l'IP ; registre par process (cf. `ratelimit/limiter.py`).
- Ne pas réintroduire `dependency-type` sur l'entrée Dependabot `uv`
  (silencieusement ignoré par GitHub).
- Clé privée `age` de test **toujours lisible** dans l'historique public (`0b4733a1`,
  `b4402f6c`) : révoquée par SEC-01 (refus dans `backup.sh`, D4 sans réécriture),
  cf. `SECURITY.md`. `secret_scanning` est **activé** sur ce dépôt.
- Couverture shell : mesurer après nettoyage de `dist/`/`dist-export/`
  (comptés comme source non couverte sinon).
- Régénération OpenAPI/TS : commande nue échoue, incantation réelle dans
  `ci.yml` (`PYTHONPATH=.` + `CORE_SECRETS_MASTER_KEY` de test).

## Pièges récurrents de ce dépôt (classes de défauts déjà payées plusieurs fois)

1. **Régénérer la spec OpenAPI et les types TS** dès qu'une route ou un modèle
   change — classe d'oubli la plus fréquente du dépôt (≥5 occurrences, chaque
   fois trouvée en revue finale). Diff **vide** attendu, et légitime, quand la
   surface est derrière un flag éteint en CI.
2. **Livré + testé + mergé ≠ câblé.** Vérifier `docker compose config` **par
   valeur** (la variable est-elle dans l'`environment:` du bon service ?) — 5
   occurrences, dont une capacité entière inactivable en pratique
   (`CORE_ETL_ENABLED`), et une variable documentée dans `.env.example` qui
   donnait l'illusion du câblage. `core/tests/test_deployability.py` outille
   désormais cette classe (19 règles, 35 tests avec les paramétrages).
3. **Le texte littéral d'un plan ou d'un brief est régulièrement faux** sur les
   interfaces tierces : knobs d'action GitHub, ids d'algorithmes QGIS,
   commandes de sonde de healthcheck, signatures de fonctions, formes de
   schémas d'outils LLM. Vérifier contre la **source réelle** (l'image, le code
   du paquet, un conteneur qui tourne) — jamais contre la doc ou la mémoire.
   Corriger sans re-demander, en le consignant.
4. **Revue par tâche ≠ revue finale de branche.** Les défauts de croisement
   entre tâches (un garde-fou écrit sur une surface et jamais reporté sur sa
   jumelle, un chemin de lecture qui ne round-trippe pas un nouveau champ, un
   validateur ouvert par un élargissement voisin) ne sont visibles qu'à la
   revue de branche. Faire les deux, systématiquement.
5. **Chemin de lecture oublié** : un nouveau champ de config doit être ajouté à
   `toFrontLayer()` dans `shell/src/api/itemClient.ts`, sinon il ne survit pas
   à un rechargement (déjà arrivé pour `popup`, puis pour `symbology`).
6. **Lancer la suite E2E complète avant de clore un plan** : plusieurs
   régressions cross-tâches (mock périmé, changement cassant non propagé) n'ont
   été trouvées qu'à la première exécution complète, en toute fin de plan.
7. **Une assertion de durée ne prouve jamais une propriété de concurrence** —
   elle mesure la machine. Mesurer le recouvrement des intervalles.
8. **Tester une migration sur base non vide**, dans les deux sens : plusieurs
   `downgrade()` ne passaient que parce que la CI teste sur base vide.
9. **Sessions concurrentes sur le même arbre** : Tanguy en lance parfois
   plusieurs. Nommer les ledgers `.superpowers/sdd/sp<XX>-*`, jamais
   `task-N-report.md` générique — une contamination de rapport a déjà été
   observée.
10. **jsdom n'implémente pas plusieurs API navigateur consommées par Radix
    UI** (`ResizeObserver`, `hasPointerCapture`, `scrollIntoView`,
    `PointerEvent`) et ne fait jamais converger le repositionnement
    `shift`/`flip` de `@floating-ui/react-dom` (Popover/Select/Combobox/
    Menu/Tooltip) — stub/polyfill toujours **local au fichier de test**
    (jamais `shell/src/test/setup.ts` : un stub global y a cassé 2 tests
    sans rapport ailleurs, SP-29b/Task 8). **Un correctif de filet de test
    doit être vérifié par falsification** (injecter délibérément le défaut
    visé, confirmer que le test échoue, puis retirer) — « les tests
    passent toujours » ne prouve rien : sur SP-29b, un correctif qui
    semblait réparer `expectTokenizedClasses()` sur 7 fichiers ne
    vérifiait en réalité toujours rien sur 3 d'entre eux après le premier
    passage (baseElement pointant sur un `container` custom, contenu
    vérifié après démontage, contenu jamais ouvert).
11. **Un `grep` sur un mot ne prouve pas l'absence d'un comportement** quand
    le dépôt route par des primitives partagées (`Gate`, `hasPermission`,
    `require_privilege`) — une notation de la revue SP-42 s'est trompée
    ainsi en cherchant un nom de garde littéral plutôt qu'en suivant l'appel
    réel. Vérifier le chemin d'exécution, pas seulement le vocabulaire.
12. **Le récit prime trop souvent sur le code.** Pendant la revue SP-42,
    plusieurs agents — et le contrôleur lui-même — ont affirmé un état du
    dépôt démenti par une lecture directe du fichier. `CLAUDE.md`, les specs
    et les plans sont des récits d'intention, jamais une source de vérité :
    revérifier dans le code avant d'écrire qu'un point est réglé ou ouvert.
13. **Découper `shell/` en packages npm workspace fait fuir des bugs dans des
    endroits sans rapport apparent** (scan de sources Tailwind, contexte de
    build Docker, lockfile, seuils de couverture, conception de ports
    d'interface non vérifiée contre les signatures réelles) — chantier tenté
    (Tasks 1-5) puis abandonné le 2026-09-08 faute de besoin de réutilisation
    externe concret, intégralement annulé sur `dev`. Détail des 7 classes de
    défauts rencontrées avant de retenter :
    [`docs/superpowers/specs/2026-09-08-app-builder-package-extraction-postmortem.md`](docs/superpowers/specs/2026-09-08-app-builder-package-extraction-postmortem.md).
14. **Commit puis defer, et jumelle de garde oubliée** (audit pré-release,
    2026-10-02). Une ligne de job commitée puis un `.defer()` qui échoue
    reste `pending` à jamais : toute tâche différée a un balayage de reprise.
    Un correctif posé sur une surface se reporte sur ses jumelles (`/health`,
    mini-serveur `geometry`, garde `/export`↔`/uploads`↔`/tileset3d`, URL
    multipart, `pool_pre_ping`, `catalog.manage` vs Analyste) — 8 trouvées
    en revue finale seulement ; lister les jumelles avant de clore.
