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
6. `docs/superpowers/specs/` + `plans/` — génération 1.0 ; avant : `docs/archive/v0/superpowers/` (note d'archive).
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
  aux tiers avant ça ; **amendé 2026-12-22 (ADR 0040)** : plateforme universelle retenue.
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
  push direct sur `main`. Les worktrees/branches éphémères sont supprimés dès
  leur fusion dans `dev` (piège 2026-09-06 : 29 worktrees orphelins, certains
  root-owned par Docker, supprimables sur confirmation explicite).
- **PR : surveillance systématique, cause racine, verte** (Tanguy, 2026-12-23) :
  `gh pr checks` après chaque push et à chaque check-up ; tout rouge est corrigé
  **à la source** (reproduire, lire les journaux), jamais par retry, `|| true`,
  baseline relevée ou test non bloquant ; fusion proposée PR **entièrement verte**.
- **À la clôture d'un SP** : une ligne dans `docs/superpowers/livre.md`, et l'entrée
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
                     # PG_DUMP doit désigner un pg_dump de même version majeure
                     # (ex. "docker exec -i gs-v1-test pg_dump"), sinon test_baseline_schema échoue.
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

# garde-fou de taille CLAUDE.md + livre.md — câblé en pre-commit et en CI
python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold \
  --entries docs/superpowers/livre.md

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

Une ligne par chantier, **dans [`docs/superpowers/livre.md`](docs/superpowers/livre.md)**
(déplacé par le couloir v0.6-L, QDC-18, ce fichier est chargé à chaque session). Récit d'exécution :
`docs/superpowers/2026-08-27-historique-execution-continu.md`.

**Jalons atteints : M1, M2, M4, M5, M11, M12, M13, M14, M15, M16.**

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
cette décision a été fermée par SP-34 (cf. `docs/superpowers/livre.md`).

### Suivis et dette non bloquante

Détail complet (entrées `REV-nnn` ; compteurs dans son sommaire, non dupliqués ici) dans
**`docs/revue/2026-09-04-backlog.md`** — revalidé le 2026-09-06 après une
dérive documentaire (piège n°12, ce document était resté 21 SP sans être
retouché). Ce qui suit est un **pointeur**, pas un résumé — ne pas y
recoller le détail que le backlog porte déjà :

- Jalon **M14** atteint (SP-44, `REV-095`) : `@pytest.mark.qgis` tournait
  contre un sidecar réel, câblé en CI (`core-qgis`) — capacité
  intégralement retirée depuis (sidecar QGIS, GPL-2.0-or-later), cf.
  `docs/superpowers/livre.md`.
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
    [`docs/archive/v0/superpowers/specs/2026-09-08-app-builder-package-extraction-postmortem.md`](docs/archive/v0/superpowers/specs/2026-09-08-app-builder-package-extraction-postmortem.md).
14. **Commit puis defer, et jumelle de garde oubliée** (audit pré-release,
    2026-10-02). Une ligne de job commitée puis un `.defer()` qui échoue
    reste `pending` à jamais : toute tâche différée a un balayage de reprise.
    Un correctif posé sur une surface se reporte sur ses jumelles (`/health`,
    mini-serveur `geometry`, garde `/export`↔`/uploads`↔`/tileset3d`, URL
    multipart, `pool_pre_ping`, `catalog.manage` vs Analyste) — 8 trouvées
    en revue finale seulement ; lister les jumelles avant de clore.
