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

Contexte et raisons de chaque règle ci-dessous (historique E2E, incident des
branches, dérive documentaire), commandes commentées en entier et pointeurs de
suivi : **[`docs/superpowers/guide-de-travail.md`](docs/superpowers/guide-de-travail.md)**.

- **Workflow superpowers** : brainstorm → spec (`docs/superpowers/specs/`) → plan
  (`docs/superpowers/plans/`) → exécution TDD → E2E → review. Fichiers datés
  `YYYY-MM-DD-spX…`.
- **TDD systématique** ; chaque feature visible a sa spec E2E Playwright. La
  suite E2E complète est entièrement verte depuis le 2026-09-06 : il n'y a plus
  d'échec E2E « connu » à qui imputer une régression, **tout rouge est
  désormais réel.**
- Exécution en **subagent-driven-development** : une revue par tâche **et** une
  revue finale de branche, systématiquement — ce ne sont pas les mêmes défauts
  (cf. `## Pièges récurrents`).
- Commits **conventional** (`feat(shell): …`, `fix(core): …`), petits, un sujet.
- Docs et messages utilisateur en **français** ; code/identifiants en anglais.
- Branche de travail : **`dev` uniquement, en local** ; pas de branche `main`
  locale. Promotion vers `main` = **PR GitHub `origin/dev` → `origin/main`**
  (`git push origin dev` puis `gh pr create --base main --head dev`), jamais
  un merge local suivi d'un push direct sur `main`. Worktrees/branches
  éphémères supprimés dès leur fusion dans `dev`.
- **PR : surveillance systématique, cause racine, verte** (Tanguy, 2026-12-23) :
  `gh pr checks` après chaque push et à chaque check-up ; tout rouge est corrigé
  **à la source** (reproduire, lire les journaux), jamais par retry, `|| true`,
  baseline relevée ou test non bloquant ; fusion proposée PR **entièrement verte**.
- **À la clôture d'un SP**, dans le même geste, jamais différé : une ligne dans
  `docs/superpowers/livre.md` ; l'entrée détaillée dans
  `docs/superpowers/2026-08-27-historique-execution-continu.md` (pas de récit
  ici) ; l'état des `GAP-nn` concernés dans `docs/revue/2026-09-04-analyse-gaps.md`
  (ouvert → fermé, référence à la SP) ; toute surface nouvelle (route REST,
  outil MCP, route shell) ajoutée à `docs/revue/inventaire-fonctionnalites.jsonl`
  (porte CI : `core/tests/test_feature_inventory.py`) puis bilan régénéré par
  `feature_health_cli.py --repo .. --write`. La matrice
  `2026-09-04-matrice-fonctionnalites.md` est **gelée**.

## Commandes

Version commentée (pièges d'installation, tests intermittents connus, options
du bilan, services du compose) : `docs/superpowers/guide-de-travail.md`.

```bash
# shell (d'abord, car commitlint en dépend)
cd shell && npm ci
npm run test         # Vitest, couverture ≥ shell/.coverage-threshold
npm run e2e          # Playwright (VITE_AUTH_MODE=mock) ; e2e-oidc/ = vrai Keycloak
npm run build        # tsc --noEmit + vite build ; puis node scripts/check-bundle-size.mjs
                     # dist/.vite/manifest.json .bundle-size-threshold

# pre-commit (une fois par poste, après npm ci ; ni pip ni uvx pre-commit install)
uv tool install pre-commit
pre-commit install --hook-type pre-commit --hook-type commit-msg

# cœur
cd core && uv sync
uv run pytest        # couverture ≥ .coverage-threshold. CORE_TEST_DATABASE_URL doit
                     # pointer un postgis-test réel, sinon les tests postgis skippent
                     # SILENCIEUSEMENT ; ce conteneur n'est PAS tracké par Alembic
                     # (ALTER TABLE manuel après une migration qui ajoute des colonnes).
                     # Sessions concurrentes ou échec « intermittent » : rejouer en
                     # isolation avant de s'imputer une régression (liste dans le guide).

# portes de qualité (mêmes invocations qu'en CI — cf. .github/workflows/ci.yml)
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py app/ratelimit app/sql_ident.py app/bbox.py app/errors.py app/filter_values.py app/cell_safety.py app/job_timeouts.py app/ogc_crs.py app/egress_guard.py app/job_errors.py app/jobs/engine.py app/jobs/after_commit.py app/jobs/enqueue.py app/settings.py app/error_codes.py app/clock.py app/items app/sharing
uv run lint-imports                      # contrat de couches
uv run python scripts/check_coverage.py coverage.xml .coverage-threshold
cd ../shell
npm run lint && npm run format:check
npm run tokens                           # régénère styles/tokens/build/ (jetons, looks)
node scripts/check-coverage.mjs coverage/coverage-summary.json \
  .coverage-threshold                    # nettoyer dist/ + dist-export/ avant
uvx pre-commit run --all-files

# régénérer la spec OpenAPI + les types TS — dès qu'une route ou un modèle
# change (piège n°1) ; la commande nue échoue en ModuleNotFoundError: app :
cd core && PYTHONPATH=. \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types     # → src/api/generated/core-schema.d.ts

# bilan de fonctionnalités (clôture d'un SP livrant une surface) ; --check = porte CI
cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write

# garde-fou de taille CLAUDE.md + livre.md — câblé en pre-commit et en CI
python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold \
  --entries docs/superpowers/livre.md

# stack (nécessite .env, cf. .env.example) ; depuis les sources :
# COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml
docker compose up -d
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

- **Hauteur des contrôles de formulaire** (amendé 2026-12-24, refonte UI T7) : jeton
  **`h-control`** (`--gs-control-h` : 36 px en densité normale, multiplié par
  `data-density`, 44 px minimum sous `pointer: coarse`), carrés en `h-control w-control` ;
  **`h-9` littéral interdit**, `h-8` réservé aux contextes explicitement denses — les deux
  gardés par `shell/src/test/hGuard.test.ts`. Les échelles nommées générées (`control`,
  `control-x`, `panel`, `stack`, formes) sont déclarées à tailwind-merge dans `cn()`
  (`src/lib/utils.ts`) ; toute nouvelle échelle s'y ajoute.
- **Jetons de design** : source unique `shell/src/styles/tokens/tokens.json` +
  `themes/*.json` (Bento par défaut, Nordique, Terroir, geostudio hérité) ; `npm run tokens`
  génère `styles/tokens/build/` ; ne jamais éditer `build/` ni écrire de valeur dans
  `tokens.css` ; `npm run lint` refuse une sortie périmée (`build-tokens.mjs --check`), toute
  fuite de style dans le CSS compilé (`check-compiled-css.mjs`, cliquet) et les `style={{}}`
  littéraux (`eslint-rules/no-literal-style`). Marque blanche par tenant : `core/app/looks`,
  `/admin/brand`.
- **`<button>` natif vs `Button` du kit** : `Button` pour toute action
  autonome (variant selon son rôle) ; `<button>` natif réservé à un lien
  inline dans une phrase, ou une action répétée par ligne dans une liste
  dense.
- **`aria-expanded`/`aria-controls`** : obligatoire sur tout déclencheur de
  panneau en ligne — **outillé par la règle ESLint locale
  `geostudio/panel-trigger-aria`** (`shell/eslint-rules/`, REV-059/088 fermés) ;
  la règle jumelle `geostudio/label-no-aria-label` interdit l'`aria-label`
  doublon d'un contrôle dans un `<label>`.

### Suivis, dette et stack

Dette non bloquante : **`docs/revue/2026-09-04-backlog.md`** (entrées `REV-nnn`,
compteurs dans son sommaire) — la source, ne pas en recoller le détail ici.
Pointeurs historiques et « à savoir avant de toucher la stack » :
`docs/superpowers/guide-de-travail.md`. Les règles qui en découlent :

- `shell` restant `Created` = généralement `CORE_SECRETS_MASTER_KEY` vide —
  `docker logs core` avant de soupçonner `pg-data`.
- `deploy/postgis/Dockerfile`/`pg_hba.conf` (non commités) sont inertes —
  ne pas les câbler, affaibliraient `scram-sha-256`.
- Couverture shell : mesurer après nettoyage de `dist/`/`dist-export/`.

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
